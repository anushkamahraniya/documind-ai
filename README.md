# DocuMind AI

**Your Documents. One Intelligent Workspace.**

DocuMind AI is a private, multi-user document intelligence platform. You upload PDFs, Word files, text and Markdown, and ask questions in plain language. You get answers grounded in your own documents, with numbered citations to the exact file, page and passage. When the evidence isn't there, it says so instead of guessing.

Everything runs locally with open-source models: no paid APIs, and no document text leaves the server. Documents are **never used to train or modify** a model. Retrieval only places relevant passages in the prompt at question time.

## Features

- **Workspace and accounts.** Register and log in, with Argon2id password hashing and expiring JWT sessions. Every user's documents, vectors, collections and chats are isolated on the server.
- **Document management.** Drag-and-drop upload with progress. Files are validated by content signature, size and zip-bomb checks. You can watch processing status live (pending → parsing → chunking → embedding → indexed), preview the original file and its extracted passages, search and filter, re-index, and delete.
- **Collections.** Group documents (Research, Finance…), add and remove documents, search within a collection and chat with it.
- **Chat workspace.** Conversations are saved, and follow-up questions use the conversation history. You can limit a chat to chosen documents or collections. Answers carry clickable citations, and each piece of evidence expands to show its retrieval scores. Answers can be copied, suggested questions are offered, and insufficient evidence is reported explicitly.
- **Retrieval explorer.** Compare semantic, keyword and hybrid search, with reranking on or off, and see every score.
- **Analysis.** Document summaries, key points, comparison of 2–4 documents, and structured field extraction into a table. Every value links to its source.
- **Dashboard.** Real statistics, recent documents and activity, and model status.
- **Live demo.** One click creates a private, temporary workspace with sample documents (deleted after 24 h). No configuration is needed. Answers in the demo come from the same real pipeline; nothing is simulated.

## Architecture

```
React + TypeScript (Vite, Tailwind)  ──/api──▶  FastAPI
                                                 │
     upload ─▶ validate ─▶ parse ─▶ clean ─▶ chunk ─▶ embed (BGE-base) ─▶ Qdrant + SQLite
                                                 │
 question ─▶ rewrite follow-ups ─▶ dense (Qdrant, owner-filtered) ┐
                                   BM25 keyword index            ├─▶ RRF fusion ─▶ cross-encoder rerank
                                                                 ┘          │
                                          evidence gate (min rerank score) ─┴─▶ Qwen2.5-3B-Instruct (4-bit)
                                                                                      │
                                                 citation check (invalid ids removed, lexical support) ─▶ answer
```

| Layer | Technology |
|---|---|
| Frontend | React 19, TypeScript, Vite, Tailwind CSS 4, React Router, Lucide |
| API | FastAPI, Pydantic, Uvicorn |
| Storage | SQLite (SQLAlchemy), Qdrant (embedded on disk, or a server), local file storage |
| Embeddings | `BAAI/bge-base-en-v1.5` (Sentence Transformers, 768-d) |
| Reranker | `BAAI/bge-reranker-base` cross-encoder |
| LLM | `Qwen/Qwen2.5-3B-Instruct`, 4-bit NF4 via bitsandbytes |
| Auth | Argon2id, JWT (HS256), rate-limited login |

Key design decisions:

- **Hybrid retrieval.** Dense search finds paraphrases; BM25 finds exact terms such as codes, names and numbers. Reciprocal Rank Fusion merges the two rankings without needing to calibrate their scores against each other.
- **Evidence gate.** If the best reranked passage scores below `RAG_MIN_RERANK_SCORE`, the LLM is not called and the answer is "insufficient evidence". On the demo set, relevant passages scored 0.5–0.99 and an unanswerable question scored below 0.02.
- **Citation verification.** Citations to sources that weren't provided are removed, and each cited sentence gets a lexical-support score that is shown in the UI.
- **Prompt-injection defences.** Document text is wrapped in neutralised `<source>` tags, and the system prompt treats it as data, never as instructions.
- **Graceful degradation.** If the LLM can't load, chat returns extracted passages, clearly labelled as *not* a generated answer, and analysis features are disabled with an explanation.

More detail: [docs/01_foundations.md](docs/01_foundations.md) · [docs/02_ingestion.md](docs/02_ingestion.md), and the in-app About page.

## Requirements

- Python 3.11
- Node.js 20+ (only to build the frontend)
- An NVIDIA GPU with 8 GB VRAM recommended. Measured on an RTX 5060 Laptop (8 GB): about 5.5 GB used with all three models loaded, and 2–5 s per answer. Without a GPU, set `RAG_LLM_ENABLED=false`; retrieval, search and extractive answers still work on CPU.
- About 7 GB of disk for the model downloads

## Setup

```bash
# 1. Python environment
python -m venv .venv
# Windows: .venv\Scripts\activate     Linux/macOS: source .venv/bin/activate
python -m pip install --upgrade pip

# 2. PyTorch first, matching your GPU (RTX 50-series needs cu128; no GPU: plain `pip install torch`)
pip install torch --index-url https://download.pytorch.org/whl/cu128

# 3. Backend dependencies
pip install -r requirements.txt

# 4. Configuration (optional for local use; set RAG_SECRET_KEY for anything shared)
cp .env.example .env

# 5. Frontend
cd frontend
npm install
npm run build        # produces frontend/dist, served by FastAPI
cd ..
```

## Run

```bash
uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000
```

**Live demo:** <https://anushkamahraniya-documind-ai.hf.space>

### Frontend development (hot reload)

```bash
uvicorn app.main:create_app --factory --port 8000      # terminal 1
cd frontend && npm run dev                              # terminal 2, http://localhost:5173 (proxies /api)
```

## Tests

```bash
pytest -q                                  # 99 unit and API tests, using small fake models (no GPU, no downloads)
python scripts/smoke_test.py               # end-to-end run with the real models in a temporary folder
cd frontend && npm run typecheck           # TypeScript checks
```

The API tests cover registration and login, upload validation, user isolation for documents, search, chat and collections, demo creation, account deletion, and the LLM-disabled fallback.

## Security notes

- Passwords are hashed with Argon2id. Login timing is equalised for unknown emails, and login and demo creation are rate-limited.
- Every query is filtered by owner, both in SQL and in the Qdrant payload filter. Other users' resources return 404.
- Uploads are checked by extension, magic bytes, size and DOCX decompression ratio, and stored under random ids, never under user-supplied paths.
- Secrets come only from environment variables. `RAG_SECRET_KEY` must be set in production; without it a random key is generated at start-up.
- Security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`) are set on every response. A Content-Security-Policy is not set yet.

## Windows notes

On machines with **Smart App Control / Application Control**, some prebuilt native modules are blocked:

- SQLAlchemy: reinstall without C extensions (see the comment in `requirements.txt`).
- grpcio: pinned to 1.80.0.
- kernels: transformers 5.x installs this optional package, and its blocked native library stops the embedding model from loading, so every upload fails. Remove it with `pip uninstall -y kernels`.
- Rollup (used by Vite): `frontend/package.json` overrides it with `@rollup/wasm-node`, the WebAssembly build, which works everywhere.

## Configuration

All settings use the `RAG_` prefix and are documented in [.env.example](.env.example) and [app/config.py](app/config.py). These include model names, chunk size and strategy, retrieval depths, the RRF constant, evidence thresholds, upload limits, demo mode and the storage locations. For a Qdrant server instead of embedded storage, set `RAG_QDRANT_URL=http://localhost:6333`.

## Project layout

```
app/
  main.py              FastAPI app factory, lifespan (model warm-up, demo cleanup), SPA serving
  config.py            settings (RAG_ env vars)
  api/                 routers: auth, documents, collections, search, chat, analysis, dashboard
  auth/                Argon2 + JWT, request dependencies
  database/            SQLAlchemy models, Qdrant vector store
  ingestion/           validation, parsing, cleaning, chunking
  embeddings/          BGE embedder
  retrieval/           BM25, RRF fusion, reranker, authorisation filters
  generation/          LLM wrapper, prompts, citation verification
  services/            ingestion, retrieval, RAG answering, analysis, demo, model manager
frontend/src/
  pages/               Landing, About, Auth, Dashboard, Documents, Collections, Chat, Search, Analysis, Settings
  components/          UI kit, layout, answer and evidence views, upload, preview
  lib/                 typed API client, hooks, formatting
demo_data/             fictional sample documents and manifest for the live demo
scripts/               smoke test, demo-data builder, ingestion CLI
tests/                 unit and API tests with fake models
baseline/              the first minimal PDF Q&A pipeline (kept for comparison)
docs/                  concept notes
```

## Limitations

- Scanned PDFs without a text layer are rejected; there is no OCR.
- Qwen2.5-3B is small: it is good at grounded extraction, but long multi-document syntheses are less polished than with larger models.
- The lexical citation-support score is a heuristic, not an entailment check.
- Ingestion runs in a single background worker per process; for heavy multi-user load, use a task queue and a Qdrant server.
