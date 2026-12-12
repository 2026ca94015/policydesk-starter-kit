"""`python run.py doctor` — checks the set-up and says exactly what to fix."""
import importlib
import json
import sys
from collections import Counter

from . import config as cfgmod
from . import index as idx

OK, WARN, FAIL = "[ OK ]", "[WARN]", "[FAIL]"

REQUIRED = [("docx", "python-docx"), ("pypdf", "pypdf"), ("bs4", "beautifulsoup4"), ("numpy", "numpy"),
            ("sentence_transformers", "sentence-transformers"), ("fastapi", "fastapi"), ("uvicorn", "uvicorn")]
STORE_PKG = {"faiss": ("faiss", "faiss-cpu", "requirements.txt"),
             "qdrant": ("qdrant_client", "qdrant-client", "requirements-qdrant.txt"),
             "chroma": ("chromadb", "chromadb", "requirements-chroma.txt")}


def check(cfg, quiet=False):
    lines, fails, warns = [], 0, 0

    def say(tag, msg, fix=None):
        nonlocal fails, warns
        fails += tag == FAIL
        warns += tag == WARN
        lines.append(f"{tag} {msg}")
        if fix and tag != OK:
            lines.append(f"       -> {fix}")

    v = sys.version_info
    say(OK if v >= (3, 9) else FAIL, f"Python {v.major}.{v.minor}.{v.micro}" + ("" if v >= (3, 9) else " (3.9 or newer needed)"),
        "Install Python 3.12 from python.org, delete the .venv folder, and recreate the virtual environment.")
    in_venv = sys.prefix != getattr(sys, "base_prefix", sys.prefix)
    say(OK if in_venv else WARN, "Running inside a virtual environment" if in_venv else "Not running inside a virtual environment",
        "Activate it first: .venv\\Scripts\\activate (Windows) or source .venv/bin/activate (macOS/Linux).")

    for mod, pkg in REQUIRED:
        try:
            importlib.import_module(mod)
            say(OK, f"Package {pkg} installed")
        except Exception:
            say(FAIL, f"Package {pkg} missing", "Run: pip install -r requirements.txt")

    store = cfg["vector_store"]["backend"]
    mod, pkg, req = STORE_PKG.get(store, (None, None, None))
    if mod is None:
        say(FAIL, f"Unknown vector store '{store}'", "Set [vector_store] backend to faiss, qdrant or chroma.")
    else:
        try:
            importlib.import_module(mod)
            say(OK, f"Vector store: {store} ({pkg} installed)")
        except Exception:
            say(FAIL, f"Vector store set to {store} but {pkg} is not installed", f"Run: pip install -r {req}")

    corpus = cfgmod.resolve(cfg, cfg["corpus"]["path"])
    if corpus.exists():
        files = [p for p in corpus.rglob("*") if p.is_file() and not p.name.startswith(".")]
        kinds = Counter(p.suffix.lower() for p in files)
        say(OK if files else FAIL, f"Corpus folder {cfg['corpus']['path']}: {len(files)} files ({', '.join(f'{n} {k}' for k, n in kinds.most_common())})",
            "Unzip the corpus you were given into this folder.")
    else:
        say(FAIL, f"Corpus folder not found: {cfg['corpus']['path']}", "Check [corpus] path in config.toml.")

    logs = cfgmod.resolve(cfg, cfg["logs"]["cost_log"]).parent
    try:
        logs.mkdir(parents=True, exist_ok=True)
        (logs / ".write_test").write_text("ok"); (logs / ".write_test").unlink()
        say(OK, f"Log folder {logs.name}/ is writable")
    except OSError as e:
        say(FAIL, f"Cannot write to {logs}: {e}", "Move the kit to a folder you own, e.g. Documents.")

    llm = cfg["llm"].get("backend", "ollama")
    if llm == "ollama":
        from .llm import Ollama
        try:
            models = Ollama(cfg["llm"]).ping()
            want = cfg["llm"]["model"]
            have = any(m == want or m == f"{want}:latest" for m in models)
            say(OK if have else FAIL, f"Ollama reachable at {cfg['llm']['host']}; model {want} {'available' if have else 'NOT pulled'}",
                f"Run: ollama pull {want}")
        except Exception:
            say(FAIL, f"Ollama is not reachable at {cfg['llm']['host']}",
                "Install Ollama from https://ollama.com/download and start it (open the Ollama app, or run `ollama serve`).")
    elif llm == "openai":
        import os
        env = cfg["llm"].get("api_key_env", "POLICYDESK_API_KEY")
        say(OK if os.environ.get(env) else FAIL, f"Hosted API key in {env}: {'set' if os.environ.get(env) else 'not set'}",
            f"Set the environment variable {env} to your API key.")
    else:
        say(FAIL, f"Unknown llm backend '{llm}'", "Set [llm] backend to ollama or openai.")

    if cfg["ocr"].get("enabled"):
        try:
            import pytesseract
            pytesseract.get_tesseract_version()
            say(OK, "OCR enabled; Tesseract found")
        except Exception:
            say(FAIL, "OCR enabled but pytesseract or the Tesseract program is missing",
                "pip install -r requirements-ocr.txt, then install Tesseract (Getting Started guide, Step 12).")
    else:
        say(OK, "OCR disabled (scanned PDFs will be skipped and listed in logs/ingest_report.csv)")

    folder = cfgmod.resolve(cfg, cfg["vector_store"]["path"])
    if idx.exists(folder):
        m = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
        stale = m.get("vector_store") != store or m.get("embedder") != f"sentence-transformers/{cfg['embeddings']['model']}"
        say(WARN if stale else OK, f"Index present: {m.get('documents')} documents, {m.get('chunks')} chunks, {m.get('embedder')}, {m.get('vector_store')}, built {m.get('built_at')}",
            "Settings changed since the index was built. Run: python run.py index")
    else:
        say(WARN, "No index yet", "It is built automatically by `python run.py`, or run `python run.py index`. "
            f"The first build downloads the {cfg['embeddings']['model']} embedding model (about 90 MB).")

    if not quiet or fails:
        print("\nPolicyDesk set-up check\n" + "\n".join(lines))
        print(f"\n{fails} problem(s), {warns} warning(s).\n" if fails or warns else "\nAll checks passed.\n")
    return fails
