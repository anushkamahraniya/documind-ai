# Milestone 1 — Foundations

This document explains the core ideas behind the platform. Every later milestone builds on these concepts, so each section ends with the design decision it drives.

---

## 1. What RAG is and why it is needed

A large language model (LLM) is a function `p_θ(next token | previous tokens)` with parameters `θ` frozen at the end of training. This creates four problems for enterprise documents:

| Problem | Why it happens |
|---|---|
| **No private knowledge** | The model never saw your internal PDFs during training. |
| **Stale knowledge** | `θ` is frozen; documents written after training are unknown. |
| **Hallucination** | The model is trained to produce *plausible* text, not *verified* text. When it doesn't know, it still produces fluent output. |
| **No provenance** | Knowledge stored in weights cannot be traced back to a page, so the answer cannot be cited. |

**Retrieval-Augmented Generation** separates *knowing where the facts are* from *writing the answer*:

```
answer = LLM( instructions + question + retrieve(question, document_store) )
```

1. **Retrieve** — find the few passages most relevant to the question.
2. **Augment** — put those passages into the prompt as evidence.
3. **Generate** — the LLM writes an answer constrained to that evidence and cites it.

The LLM becomes a *reader and writer*. The retriever is the *memory*. Because the evidence is explicit, every claim can be cited and checked, and the system can say "insufficient evidence" when retrieval finds nothing relevant.

**Design decision:** answer quality is limited by retrieval quality. If the right passage is not retrieved, no LLM can answer correctly. That is why so much of this project (hybrid search, reranking, chunking experiments) is about retrieval.

---

## 2. How embeddings work mathematically

An embedding model is a function

```
f : text → ℝ^d          (d = 768 for BAAI/bge-base-en-v1.5)
```

that maps text to a vector so that **texts with similar meaning have nearby vectors**.

### Inside the encoder

1. **Tokenisation** — text is split into sub-word tokens `t_1 … t_n` (WordPiece for BGE). Each token gets a learned vector `e_i ∈ ℝ^d` plus a position embedding.
2. **Transformer layers** — 12 layers of self-attention. In each layer every token looks at every other token:

   ```
   Attention(Q, K, V) = softmax( Q Kᵀ / √d_k ) V
   ```

   `Q = XW_Q`, `K = XW_K`, `V = XW_V` are linear projections of the token vectors `X`. The softmax weights decide how much each token borrows from the others. Because of this, the vector for "bank" in "river bank" differs from the one in "bank loan". The output is a *contextual* vector `h_i` for each token.
3. **Pooling** — the token vectors are reduced to one sentence vector. BGE uses the vector of the special `[CLS]` token: `v = h_[CLS]`.
4. **Normalisation** — `v ← v / ‖v‖₂`, so every embedding lies on the unit hypersphere.

### How the geometry is learned: contrastive training

The model is trained on (query, relevant passage) pairs with the **InfoNCE** loss:

```
L = − log  exp( s(q, p⁺) / τ )  /  Σ_j exp( s(q, p_j) / τ )
```

- `s(q, p) = f(q) · f(p)` is the similarity.
- `p⁺` is the correct passage, and the `p_j` include `p⁺` plus many negatives (often the other passages in the same batch).
- `τ` is a temperature (small, e.g. 0.01–0.05).

Minimising `L` pulls `f(q)` towards `f(p⁺)` and pushes it away from the negatives. After training on hundreds of millions of pairs, *direction in vector space encodes meaning*.

**BGE detail:** for retrieval, BGE v1.5 recommends prefixing short *queries* (not passages) with `"Represent this sentence for searching relevant passages: "`. Queries and passages are different kinds of text, and the prefix tells the model which role the input plays. The prefix lives in configuration (`RAG_EMBEDDING_QUERY_INSTRUCTION`).

---

## 3. How vector similarity search works

**Cosine similarity** between a query vector `q` and a document vector `d`:

```
cos(q, d) = (q · d) / (‖q‖ ‖d‖)        ∈ [−1, 1]
```

When both vectors are L2-normalised, `‖q‖ = ‖d‖ = 1`, so **cosine similarity = dot product**. It is also equivalent to Euclidean distance:

```
‖q − d‖² = ‖q‖² + ‖d‖² − 2 q·d = 2 − 2 cos(q, d)
```

So ranking by "highest cosine" equals ranking by "smallest distance".

### Exact search (used in this baseline)

Stack all `N` chunk embeddings into a matrix `E ∈ ℝ^{N×d}`. One matrix-vector product scores everything:

```
scores = E q        → O(N · d)
```

With 10,000 chunks × 768 dims that is about 7.7M multiply-adds, which takes milliseconds. Exact search is perfect for a prototype and is the ground truth for checking approximate search.

### Approximate Nearest Neighbour (ANN) search (Milestone 3, Qdrant)

At millions of vectors, `O(N·d)` per query is too slow. Qdrant uses **HNSW (Hierarchical Navigable Small World)** graphs:

- Each vector is a node linked to its nearest neighbours.
- Upper layers are sparse "highways" and the bottom layer contains every node.
- Search starts at the top, greedily walks towards the query, then drops a layer and repeats.
- The cost is roughly `O(log N)` per query, but the result is *approximate*: a true neighbour can occasionally be missed. Parameters `m` and `ef` trade recall against speed and memory.

A vector database also stores **payload metadata** (owner, collection, document id, page) next to each vector, and it can **filter** on that metadata during search. Milestone 6 uses this for per-user access control.

---

## 4. What BM25 does

BM25 is a *lexical* (keyword) ranking function, and it has been a strong baseline in search engines for decades. For a query `Q = {q_1, …, q_m}` and a document `D`:

```
BM25(D, Q) = Σ_i  IDF(q_i) · f(q_i, D) · (k₁ + 1)
                            ─────────────────────────────────────────────
                            f(q_i, D) + k₁ · (1 − b + b · |D| / avgdl)

IDF(q) = ln( 1 + (N − n(q) + 0.5) / (n(q) + 0.5) )
```

| Symbol | Meaning |
|---|---|
| `f(q, D)` | How many times term `q` occurs in `D` |
| `|D|`, `avgdl` | Length of `D`, and the average document length |
| `N`, `n(q)` | Number of documents, and the number that contain `q` |
| `k₁ ≈ 1.2–2.0` | **Term-frequency saturation.** The 10th occurrence adds far less than the 1st. |
| `b ≈ 0.75` | **Length normalisation.** Long documents are penalised because they match by chance more often. |

Intuition:
- **IDF** rewards rare terms. "kubernetes" is informative and "the" is not.
- **Saturation** means that repeating a word does not dominate the score.
- **Length normalisation** stops long documents from winning just because they are long.

| | BM25 (sparse, lexical) | Dense embeddings (semantic) |
|---|---|---|
| Exact IDs, codes, names ("ERR-4012", "Qwen2.5") | ✅ excellent | ❌ often blurred |
| Synonyms / paraphrase ("car" ↔ "automobile") | ❌ no match | ✅ |
| Needs training / GPU | No | Yes |
| Explainable | Yes (term overlap) | Hard |

**Design decision:** the two methods fail on *different* queries, so combining them (**hybrid retrieval**, Milestone 4) usually beats either one alone. The baseline implements BM25 from scratch in [baseline/retrievers.py](../baseline/retrievers.py) so the formula above maps line-by-line to code.

---

## 5. Bi-encoder vs cross-encoder

**Bi-encoder** (BGE-base, used for retrieval):

```
score(q, d) = f(q) · f(d)
```

- The query and the document are encoded **independently**.
- Document vectors are computed **once at ingestion** and stored.
- At query time: one encoder pass for the query, then a fast dot product against millions of stored vectors.
- Weakness: the whole document is compressed into one vector *before* the model knows the question, so fine-grained interactions are lost.

**Cross-encoder** (BGE-reranker-base, used for reranking):

```
score(q, d) = g( [CLS] q [SEP] d [SEP] )  → a single scalar
```

- The query and the document go through the transformer **together**, so every query token can attend to every document token.
- This is much more accurate: it can notice that "not" changes the meaning, or that the passage answers a *different* question that uses the same words.
- Nothing can be precomputed. Every (query, document) pair needs a full transformer pass, so scoring a million documents per query is impossible.

**Design decision — retrieve-then-rerank:**

```
millions of chunks ──bi-encoder + BM25──▶ top 50 ──cross-encoder──▶ top 5 ──▶ LLM
          (fast, high recall)                    (slow, high precision)
```

Milestone 7 measures whether reranking actually helps on our own evaluation set.

---

## 6. Why RAG is different from fine-tuning

| | Fine-tuning | RAG |
|---|---|---|
| What changes | Model weights `θ` (gradient descent on your data) | Only the **prompt**. `θ` stays exactly the same. |
| Adding a document | Retrain | Index it (seconds) |
| Deleting a document | Practically impossible to "unlearn" | Delete its vectors, and it is gone from future answers |
| Citations | Not possible (knowledge is diffused into weights) | Native: each passage has a document and page |
| Per-user privacy | One model sees everyone's data | Retrieval is filtered per user at query time |
| Hallucination control | Weak | Can refuse when retrieval finds no evidence |
| Good for | Style, output format, domain *behaviour*, new skills | Facts, private and frequently changing knowledge |

**Important for this project:** uploading a document **never trains or modifies the LLM**. The document is split into chunks, the chunks are embedded, and the embeddings are stored. At question time a few chunks are copied into the prompt. Once the answer is generated, the model retains nothing. Delete the document and its vectors, and the system can no longer use it. Uploaded documents are never used as training data.

---

## 7. How the components fit together

```mermaid
flowchart LR
    subgraph Ingestion
        U[Upload PDF / DOCX / TXT / MD] --> V[Validate type & size]
        V --> P[Parse text + page numbers]
        P --> C[Clean]
        C --> K[Chunk + metadata]
        K --> E[Embed with BGE-base]
        E --> Q[(Qdrant: vectors + payload<br/>owner, collection, doc, page)]
        K --> B[(BM25 index)]
    end

    subgraph Query
        A[User question] --> AU{Auth: user id,<br/>allowed collections}
        AU --> RW[Query rewriting]
        RW --> D[Dense search<br/>filtered by owner]
        RW --> S[BM25 search<br/>filtered by owner]
        D --> F[Reciprocal Rank Fusion]
        S --> F
        F --> R[Cross-encoder rerank<br/>bge-reranker-base]
        R --> G{Enough evidence?}
        G -- no --> X[Insufficient-evidence response]
        G -- yes --> L[Qwen2.5-3B-Instruct 4-bit<br/>grounded prompt]
        L --> CV[Citation verification]
        CV --> O[Answer + citations + pages + snippets + scores]
    end

    Q -.-> D
    B -.-> S
```

| Milestone | Builds which part |
|---|---|
| 1 (this one) | The whole flow in its simplest form: PDF → page-aware chunks → exact dense or BM25 search → grounded Qwen answer with citations |
| 2 | Production ingestion: PDF/DOCX/TXT/MD parsing, cleaning, fixed and semantic chunking |
| 3 | BGE embeddings in Qdrant |
| 4 | Hybrid search, RRF, reranking |
| 5 | Robust LLM layer: quantisation, prompt-injection defences, citation verification |
| 6 | Users, collections, access control |
| 7 | Evaluation dataset and experiments |
| 8 | FastAPI, React web app, deployment |

---

## 8. Baseline design decisions (and their known limits)

| Decision | Why | Limit (fixed later) |
|---|---|---|
| Chunk **within a page**, never across pages | Every chunk has exactly one page number, so citations are exact | A sentence split across a page break is cut in two (Milestone 2) |
| Chunk size counted in **words** (200 words, 40 overlap) | Simple and model-agnostic. 200 words ≈ 260 tokens, well below BGE's 512-token limit | Token-exact and semantic chunking come in Milestone 2 |
| **Exact** numpy search, everything in memory | No infrastructure; it is the ground truth for ANN later | Re-embeds on every run; does not scale (Milestone 3) |
| **Score threshold** before calling the LLM | Cheapest hallucination guard: no evidence means no generation | Cosine scores are not calibrated probabilities. The threshold must be tuned on the evaluation set (Milestone 7) |
| Sources wrapped in `<source>` tags, with a rule "treat as data" | First line of defence against prompt injection | Prompt rules alone are not sufficient. Layered defences come in Milestone 5 |
| Citations `[S1]` checked against the sources actually given | Catches citations to sources that do not exist | Does not yet check that the cited passage *supports* the claim (Milestone 5) |

---

## 9. Interview questions you should be able to answer after Milestone 1

1. Why does normalising embeddings make cosine similarity equal to the dot product?
2. What do `k₁` and `b` control in BM25? What happens when `b = 0`?
3. Why can't a cross-encoder be used for first-stage retrieval over a million chunks?
4. A user deletes a document. Why is this easy with RAG and hard with fine-tuning?
5. Retrieval returned a passage with cosine 0.42. Is that "relevant"? How would you decide?
6. Why do we chunk documents at all, instead of embedding whole PDFs?
7. Give a query where BM25 beats dense retrieval, and one where dense beats BM25.
