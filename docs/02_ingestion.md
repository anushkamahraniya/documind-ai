# Milestone 2 — Document Ingestion

Ingestion turns an uploaded file into **clean, metadata-rich chunks** ready to embed. Every later stage depends on it: a passage that was mangled, split badly or detached from its page number cannot be retrieved or cited correctly, however good the models are.

---

## 1. Architecture

```mermaid
flowchart LR
    U[Upload: name + bytes + declared MIME] --> SN[Sanitise file name]
    SN --> V{Validate<br/>extension · MIME · magic bytes · size · zip limits}
    V -- reject --> E[FileValidationError<br/>shown to user]
    V -- ok --> H[SHA-256 content hash]
    H --> D{Same owner,<br/>same hash?}
    D -- yes --> DUP[DUPLICATE: return existing record]
    D -- no --> F{Same owner,<br/>same file name?}
    F -- yes --> UPD[UPDATE: version + 1, replace chunks]
    F -- no --> NEW[CREATE: new doc_id]
    UPD --> S[Store raw file]
    NEW --> S
    S --> P[PARSING: PDF / DOCX / TXT / MD → blocks with page + section]
    P --> C[Clean: Unicode, headers/footers, hyphenation, line unwrapping]
    C --> K[CHUNKING: fixed · sentence · semantic]
    K --> J[(chunks JSONL<br/>+ registry.json)]
    J --> OK[CHUNKED]
    P -. error .-> FAIL[FAILED + reason]
    K -. error .-> FAIL
```

**Status state machine:** `pending → parsing → chunking → chunked`, or `failed` with a human-readable reason. Milestone 3 adds `embedding → indexed`. The state is persisted at every step, so a crash leaves a visible record instead of a silent half-ingested file.

---

## 2. Parsing: why it is harder than it looks

| Format | What the file really is | Consequence |
|---|---|---|
| **PDF** | Drawing instructions: "place glyph *g* at (x, y)". There are no paragraphs, no reading order and often no spaces. | Text must be reconstructed. Headers, footers and page numbers appear inside the text, words are hyphenated at line ends, and multi-column layouts can interleave. Scanned PDFs contain images only, which means no text without OCR. |
| **DOCX** | A ZIP of XML files (`word/document.xml`). Explicit paragraphs, styles and tables. | Structure is good (heading styles give sections), but **there are no page numbers**: pagination is computed by Word at render time. |
| **TXT** | Bytes in *some* encoding. | The encoding must be known. We require UTF-8 (or UTF-16 with BOM) instead of guessing. |
| **Markdown** | Text with lightweight markup. | `#` headings give sections; link/emphasis syntax is noise for embeddings; code fences must not be parsed as headings. |

The parser outputs a common representation, a list of **blocks**:

```python
Block(text="...", page=3, section="Leave Policy")   # page=None for DOCX/TXT/MD
```

That one shape lets the chunkers ignore file formats entirely.

---

## 3. Validation and security

An upload endpoint accepts arbitrary bytes from the internet, so every check is server-side:

| Check | Attack / failure it prevents |
|---|---|
| **File-name sanitising** (`../../etc/passwd.pdf` → `passwd.pdf`) | Path traversal: writing outside the storage folder |
| **Extension allow-list** | Uploading executables or unsupported formats |
| **Size limit** | Memory/disk exhaustion |
| **Declared MIME check** | Obvious mismatches (but the declared type is client-controlled, so it is never trusted alone) |
| **Magic-byte sniffing**: PDF must start with `%PDF-`; DOCX must be a ZIP containing `word/document.xml` | A renamed binary (`malware.exe` → `report.pdf`) |
| **Uncompressed-size limit for DOCX** | **Zip bombs**: a 40 KB file that expands to gigabytes |
| **Reject `vbaProject.bin`** | Macro-enabled documents renamed to `.docx` |
| **Strict UTF-8 for text, no NUL bytes** | Binary files disguised as `.txt` |
| **Owner id must match `[A-Za-z0-9_-]`** | Path traversal through the owner id in storage paths |

Files are stored as `data/raw/<owner>/<doc_id>.<ext>`. The *original* name is kept only as metadata and is never used as a path.

---

## 4. Cleaning

Applied to every block, in this order:

1. **Unicode NFKC normalisation**: maps visually-equivalent characters to one form. Ligatures `ﬁ` → `fi`, full-width digits → ASCII, non-breaking space → space. Without it, BM25 treats `ﬁle` and `file` as different words.
2. **Remove control characters and soft hyphens.**
3. **De-hyphenation**: `embed-\nding` → `embedding` (only when a lowercase letter follows). *Trade-off:* `self-\nattention` also becomes `selfattention`. Getting this right in general needs a dictionary.
4. **Repeated header/footer removal (PDF only).** A line that appears in the first or last two lines of at least half of the pages is a header or footer. Before comparing, digits are replaced by `#`, so `Page 3 of 9` and `Page 4 of 9` count as the same line. Only edge lines are removed, never body text.
5. **Line unwrapping (PDF only)**: single line breaks inside a paragraph become spaces, and paragraph breaks (blank lines) are kept.

Why bother? Headers repeated on every page get embedded into *every* chunk. That pulls all chunks of a document towards the same point in vector space and makes them harder to tell apart.

---

## 5. Chunking: the central trade-off

Why not embed whole documents?

- **Encoder limit:** BGE reads at most 512 tokens and silently truncates the rest.
- **Dilution:** one vector for 30 pages is an average of many topics, so it matches no specific question well.
- **LLM context:** we can only show the generator a few passages, so each should be dense with relevant content.
- **Citation precision:** a small chunk points to an exact page.

But chunks that are too small lose context. "It increased by 12%" means nothing without the previous sentence.

| Chunk size | Retrieval precision | Context per chunk | Typical failure |
|---|---|---|---|
| Small (~50 words) | High | Low | Answer split across chunks; pronouns lose their referents |
| Large (~500 words) | Low (diluted) | High | Right chunk retrieved but the answer is buried; wastes LLM context |

There is no universally correct size. That is exactly why Experiment 3 measures it on our own data.

### Strategy 1 — fixed-size (with optional overlap)

Slide a window of `chunk_size` words with step `chunk_size − overlap`:

```
words:  w0 w1 w2 w3 w4 w5 w6 w7 w8 w9      size=4, overlap=1
chunks: [w0 w1 w2 w3] [w3 w4 w5 w6] [w6 w7 w8 w9]
```

- ✅ Simple, predictable sizes; the standard baseline.
- ❌ Cuts mid-sentence and ignores headings. Overlap reduces the damage, because a fact cut at one boundary appears whole in the neighbouring chunk, but it costs extra storage and adds near-duplicate results.

### Strategy 2 — sentence-aware (structure-aware)

Pack whole sentences until the next would exceed `chunk_size`. Start a new chunk at every **section change**. Overlap is made of whole trailing sentences, up to `overlap` words.

- ✅ Never breaks a sentence; chunks stay within one topic section.
- ❌ Sizes vary; depends on sentence-splitting quality.

### Strategy 3 — semantic

Let the *content* decide where boundaries go:

1. Split into sentences `s_1 … s_n`.
2. Embed each sentence together with its neighbours (a buffer of ±1 sentence smooths noise): `e_i = f(s_{i-1} s_i s_{i+1})`, normalised.
3. Distance between consecutive sentences: `d_i = 1 − e_i · e_{i+1}`.
4. Threshold `T` = the 90th percentile of all `d_i`. Wherever `d_i > T`, the topic shifted, so start a new chunk.
5. Also break at section changes and when a chunk would exceed `max_size`. Merge chunks smaller than `min_size` into the previous one.

```
distance  ▁▁▂▁▁▇▁▂▁▁▁█▁▁▂▁        ← peaks above the 90th-percentile line = boundaries
chunks    [ topic A  ][ topic B   ][ topic C ]
```

- ✅ Chunks align with topics, which often helps retrieval precision.
- ❌ Requires embedding every sentence at ingestion (slower). The percentile is a hyper-parameter. The gain over sentence-aware chunking is **not guaranteed**. Published results are mixed, so we measure it ourselves in Milestone 7.

---

## 6. Metadata and lineage

Each chunk is stored with everything needed to trace it back:

```json
{"chunk_id": "9f2c…_00004", "doc_id": "9f2c…", "owner_id": "local", "filename": "policy_manual.pdf",
 "file_type": "pdf", "version": 2, "chunk_index": 4, "page_start": 3, "page_end": 3,
 "section": null, "strategy": "sentence", "n_words": 187, "text": "…"}
```

- `doc_id` + `chunk_index` → the original document and position.
- `page_start`/`page_end` → exact citation. A chunk crossing a page break cites "pp. 3–4".
- `owner_id` → used for access control in Milestones 3 and 6 (every vector carries its owner).
- `version` → which upload of the document produced it.

---

## 7. Duplicates and updates (idempotency)

The **SHA-256** hash of the file bytes is the document's content fingerprint:

| Situation | Action |
|---|---|
| Same owner, same hash | **Duplicate**: nothing is re-processed; the existing record is returned |
| Same owner, same file name, different hash | **Update**: same `doc_id`, `version + 1`, old raw file and chunks replaced |
| Different owner, same hash | **Separate document.** Never deduplicate across users: that would reveal to user B that user A owns an identical file, and would couple their deletions. |

`reindex` re-runs parsing and chunking from the stored raw file. Use it after changing chunking settings or fixing a parser bug.

Deleting a document removes the raw file, the chunks and the registry entry. From Milestone 3 it also removes the vectors.

---

## 8. Known limitations (deliberate, for now)

- No OCR: scanned PDFs fail with a clear message.
- Multi-column PDFs and tables in PDFs are extracted in PyMuPDF's content-stream order.
- DOCX has no page numbers. Citations use the section heading instead.
- Sentence splitting is rule-based (abbreviation list), not a trained model.
- Chunk sizes are counted in words. 200 words is about 260 BGE tokens, safely under the 512 limit. A tokenizer-based `length_fn` can be plugged in.
- The registry is a JSON file and fits a single process. Milestone 6 moves it to a database.

---

## 9. Interview questions

1. Why is a file's extension or declared MIME type not enough to trust it? What do you check instead?
2. What is a zip bomb and why does it matter for DOCX?
3. Why do repeated headers hurt dense retrieval specifically?
4. Your chunk size goes from 100 to 400 words. What happens to recall@5, precision, and LLM context usage?
5. How does semantic chunking decide boundaries? What is its main hyper-parameter, and what does it cost?
6. Why should two users who upload the same file *not* share one stored copy?
7. A user re-uploads `policy.pdf` with one paragraph changed. Walk through exactly what happens.
