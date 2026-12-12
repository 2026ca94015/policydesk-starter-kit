# Where things live

This is a map, not a solution. Which of these you touch, and how, depends on your card and on
the scope you declared in your constraint response memo.

| If your work involves… | Start reading here |
|---|---|
| Telling current documents from superseded ones | `ingest.py` (what is read about each file), `index.py` (what is stored with each chunk), `PolicyDesk.retrieve` |
| Abstaining when the corpus has no answer | `PolicyDesk.respond` (status), `PolicyDesk.retrieve` (scores) |
| Surfacing conflicts between documents | `PolicyDesk.respond`, `PolicyDesk.build_prompt` (used by `generate`) |
| Citing more than one source | `PolicyDesk.respond` |
| A human review queue | `PolicyDesk.respond` (return `pending_review`), plus a new module for the queue |
| An audit record per answer | `PolicyDesk.answer` (everything about a query is in scope there) |
| Caching answers | `PolicyDesk.answer` — and think about what makes a cached answer stale |
| Scanned PDFs | `[ocr]` in `config.toml`, then `ocr.py` |
| A different or smaller model | `[llm]` in `config.toml` |
| Embedding model or vector store | `[embeddings]` and `[vector_store]` in `config.toml` (FAISS, Qdrant local mode or Chroma) |
| Cost per query | `cost.py` writes the log — keep it truthful; do not change `RATES` (see `docs/RATE_CARD.md`) |
| Latency | `python run.py eval` reports p95 latency; measure before and after every change |

Keep `docs/RESPONSE_CONTRACT.md` intact, and keep `python run.py` as the single start-up command.
