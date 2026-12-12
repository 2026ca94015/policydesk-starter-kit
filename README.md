<<<<<<< HEAD
# PolicyDesk starter kit — STL ZG686 Mini-Project I

Built to Design Document v2.0, §5.1. A deliberately naive PolicyDesk that works from the first command:

- reads the DOCX, PDF and HTML files in the corpus folder; scanned PDFs are skipped and logged,
  and an optional OCR module reads them (Card 4 in particular)
- chunks the documents, embeds them locally with sentence-transformers, and stores them in a
  local vector index (FAISS by default; Qdrant local mode or Chroma as alternatives)
- answers with a small local model under Ollama and cites the document it answered from
- writes the per-query cost log in the required format (`logs/cost_log.csv`, rate card in `docs/RATE_CARD.md`)
- runs the practice set and reports scores by behaviour class
- starts from a single command and offers a minimal web interface (FastAPI)

What it deliberately does **not** do: tell a superseded policy from a current one, detect conflicts,
abstain, or enforce any card row (review queue, audit logging, caching, in-region handling, retention).
See `docs/BASELINE_SCORES.md`. **The project is the gap between this baseline and your card.**

**Full step-by-step instructions are in the Student Getting Started Guide** (`docs/`). The short version:

```bash
python -m venv .venv                     # Windows: py -3.12 -m venv .venv
source .venv/bin/activate                # Windows: .venv\Scripts\activate
pip install -r requirements.txt
ollama pull qwen2.5:1.5b                 # Ollama from https://ollama.com/download
python run.py doctor                     # says exactly what is missing
python run.py                            # builds the index on first run, then http://127.0.0.1:8000
```

| Command | What it does |
|---|---|
| `python run.py` | Check set-up, build the index if needed, start the web app |
| `python run.py doctor` | Check set-up only |
| `python run.py index` | Rebuild the index (after changing the corpus, chunking, embeddings or vector store) |
| `python run.py ask "question"` | Ask one question in the terminal (`--json` for the raw response) |
| `python run.py eval` | Run the practice questions; report in `reports/` |

| Path | What is in it |
|---|---|
| `config.toml` | Model, embeddings, vector store, chunking, OCR, port — change these before changing code |
| `policydesk/pipeline.py` | The three stages: retrieve → generate → respond |
| `policydesk/ingest.py` | Reads DOCX, PDF and HTML; skips scanned PDFs unless OCR is on |
| `policydesk/index.py` | Chunking, sentence-transformers embeddings, FAISS / Qdrant / Chroma stores |
| `policydesk/llm.py` | Ollama (default) and OpenAI-compatible hosted backends |
| `policydesk/cost.py` | Rate card and cost log (do not edit the rates) |
| `policydesk/scoring.py` | Exactly how practice and holdout answers are scored |
| `policydesk/server.py` | The FastAPI app: `/`, `/health`, `/api/ask` |
| `docs/RESPONSE_CONTRACT.md` | The response format faculty test against — keep it |
| `docs/WHERE_TO_CHANGE.md` | Where in the code each kind of card requirement lives |
| `docs/CODING_AGENT_PRIMER.md` | How to brief, gate and log your coding agents |
| `docs/RATE_CARD.md` | The cost rate card |
| `AI_USE_LEDGER.md` | Your ledger template |
| `logs/` | `cost_log.csv` (one row per query) and `ingest_report.csv` |

Optional extras: `requirements-qdrant.txt`, `requirements-chroma.txt`, `requirements-ocr.txt`.
=======

>>>>>>> b854b4d97789e7564e57c611cf4dc7a4abd26715
