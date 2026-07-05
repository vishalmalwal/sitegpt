


# SiteGPT — Website-to-Chatbot Platform

Watch the demo: https://github.com/user-attachments/assets/7e5ec480-06df-4002-bca6-6172562ee8ca

Paste a URL → get an embeddable support chatbot backed by a real RAG pipeline, plus a
dashboard that measures whether it's actually trustworthy: answer accuracy, grounding
(faithfulness), and hallucination rate.

The point of difference is **the eval harness**. Anyone can wrap an LLM around a vector
search; this project *measures* the result on the customer's own content and reports it.

## What's inside

**RAG pipeline** (the resume signal)
- **Crawl** — same-domain BFS crawler with clean text extraction (`crawler.py`)
- **Chunk** — paragraph-aware chunking with overlap (`chunker.py`)
- **Embed** — local bi-encoder, vectors stored as float32 blobs in SQLite (`embeddings.py`, `vectorstore.py`)
- **Hybrid retrieval** — BM25 (sparse) + cosine (dense), score-fused (`retrieval.py`)
- **Rerank** — cross-encoder over the fused shortlist (`retrieval.py`)
- **Generate** — grounded answer with inline citations; declines when unsupported (`rag.py`)

**Eval harness** (the differentiator)
- Auto-generates a gold Q&A set from the site's own chunks — no manual labeling
- Grades every answer on two axes: **correctness** vs a reference, and **faithfulness** vs retrieved context
- Reports **accuracy**, **avg faithfulness**, **hallucination rate**, **answer rate** (`evals.py`)

**Analytics + widget** (the freelance signal)
- Every live question is logged: answered/deflected, confidence, latency, grounding
- Dashboard surfaces top questions, coverage gaps, volume, and the eval scorecard (`analytics.py`, `dashboard/`)
- One-line embeddable widget, no dependencies (`widget/widget.js`)

## Architecture

```
Browser widget ─┐
                ├─► FastAPI (main.py)
Dashboard ──────┘        │
                         ├─ indexer.py ─► crawler → chunker → embeddings → SQLite
                         ├─ rag.py ─────► retrieval (BM25 + dense + rerank) → LLM answer
                         ├─ evals.py ───► gen Q&A → run RAG → LLM judge → scorecard
                         └─ analytics.py► aggregate query logs
                         │
                    SQLite (database.py): sites, documents, chunks, query_logs, eval_runs
```

## Runs 100% free & local

Nothing here needs a paid API. Retrieval uses local sentence-transformers models, and
answer generation uses a local LLM through **Ollama**. No key, no bill, works offline.
(You can optionally switch to Anthropic in `.env` — see the bottom of this section.)

### Setup

**1. Install Ollama and pull a model** (one time). Download from <https://ollama.com>,
install it, then in a terminal:

```bash
ollama pull llama3.1        # ~4.7 GB. Low on RAM? use: ollama pull llama3.2:3b
```

Ollama runs as a background service after install. Verify it's up:

```bash
ollama list
```

If you pick a different model, set `OLLAMA_MODEL` in `.env` to match.

**2. Python environment + dependencies.**

macOS / Linux:
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Windows (PowerShell):
```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
py -m pip install -r requirements.txt
copy .env.example .env
```

The defaults in `.env` already point at Ollama, so there's nothing to edit. First site
you index also downloads two small retrieval models (~120 MB) from HuggingFace; after
that, retrieval is fully offline.

### Run

```bash
uvicorn backend.main:app --reload --port 8000     # or: py -m uvicorn ...
```

The local model is slow on its first call (it loads into memory), then speeds up.
Evals make several calls in a row, so a 12-question run may take a couple of minutes.

### Optional: use Anthropic instead

Set `LLM_PROVIDER=anthropic` and `ANTHROPIC_API_KEY=...` in `.env`, and uncomment
`anthropic` in `requirements.txt` (`pip install anthropic`). Faster and higher quality,
but pay-as-you-go. Everything else stays the same.

- Dashboard: <http://localhost:8000/>
- API docs: <http://localhost:8000/docs>

**The dashboard has five pages** (sidebar nav):
- **Sites** — add a URL to index; see all sites and their status
- **Dashboard** — trust gauge, live traffic KPIs, volume, top questions, coverage gaps
- **Playground** — chat with the bot in-app to test it (logs into analytics)
- **Evaluations** — run an eval and read the graded, question-by-question scorecard
- **Install** — build and copy the embed snippet, with a live widget preview

Index a site from the dashboard, or from the CLI:

```bash
python -m scripts.ingest https://example.com --max-pages 30
```

## Embed the widget

```html
<script src="http://localhost:8000/widget.js"
        data-site-id="1"
        data-api="http://localhost:8000"
        data-accent="#2f6f5e"
        data-title="Ask us anything"></script>
```

## Tuning

All knobs live in `.env`: `CHUNK_SIZE`, `CHUNK_OVERLAP`, `RETRIEVE_TOP_K`, `RERANK_TOP_N`,
`HYBRID_ALPHA` (1.0 = pure dense, 0.0 = pure BM25), `CRAWL_MAX_PAGES`.

## Scaling notes (what to say in an interview)

- **Vector store**: in-memory numpy matmul per site is fine to low-thousands of chunks;
  swap `vectorstore.py` for FAISS or pgvector per tenant beyond that.
- **BM25**: rebuilt per query today; cache per site for high traffic.
- **Ingestion**: runs as a FastAPI background task; move to a real queue (Celery/RQ) for
  large sites or many tenants.
- **Multi-tenancy**: every table is already scoped by `site_id`.

## API reference

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/sites` | Start crawling + indexing a URL |
| GET | `/api/sites/{id}` | Ingest status + counts |
| POST | `/api/chat` | Ask a question (used by the widget) |
| GET | `/api/analytics/{id}` | Dashboard metrics |
| POST | `/api/evals/{id}/run` | Generate + grade an eval set |
| GET | `/api/evals/{id}/latest` | Latest scorecard + per-question detail |
