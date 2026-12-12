"""Read the corpus folder into text blocks.

Baseline behaviour:
  * DOCX, PDF (with a text layer) and HTML are read.
  * Scanned PDFs (no text layer) are skipped and logged, unless OCR is enabled in config.toml.
  * Every other format (for example .pptx) is skipped and logged.
  * Every file is treated as equally valid. Nothing here knows about versions,
    dates, owners or which document is authoritative.
"""
import csv
import datetime as dt
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Block:
    document: str      # file name, e.g. Leave_Policy_v3_2025.docx
    path: str          # path relative to the corpus folder
    title: str         # document title (first heading, or the file name)
    section: str       # nearest heading, or "page N" for PDFs
    text: str
    modified: str      # file modification time (ISO 8601)


@dataclass
class FileResult:
    path: str
    format: str
    status: str        # loaded | skipped | error
    blocks: int
    reason: str = ""


def _docx(path):
    import docx
    d = docx.Document(str(path))
    title, section, out = None, "", []
    for p in d.paragraphs:
        text = p.text.strip()
        if not text:
            continue
        style = (p.style.name or "").lower() if p.style is not None else ""
        if style.startswith("title") or style.startswith("heading"):
            if title is None:
                title = text
            section = text
            continue
        out.append((section, text))
    for t in d.tables:
        for row in t.rows:
            cells = [c.text.strip() for c in row.cells if c.text.strip()]
            if cells:
                out.append((section, " | ".join(cells)))
    return title, out


def _pdf(path, cfg):
    from pypdf import PdfReader
    reader = PdfReader(str(path))
    pages = [(f"page {i + 1}", (pg.extract_text() or "").strip()) for i, pg in enumerate(reader.pages)]
    if sum(len(t) for _, t in pages) < 40:
        if cfg["ocr"].get("enabled"):
            from . import ocr
            pages = ocr.ocr_pdf(path, cfg["ocr"].get("language", "eng"))
        else:
            raise _Skip("scanned PDF with no text layer (enable OCR in config.toml to read it)")
    out, title = [], None
    for sec, text in pages:
        for para in [p.strip() for p in text.split("\n") if p.strip()]:
            if title is None:
                title = para
            out.append((sec, para))
    return title, out


def _html(path):
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(Path(path).read_text(encoding="utf-8", errors="replace"), "html.parser")
    for tag in soup(["script", "style", "nav", "footer"]):
        tag.decompose()
    title = soup.title.get_text(" ", strip=True) if soup.title else None
    section, out, seen = "", [], set()
    for el in soup.find_all(["h1", "h2", "h3", "h4", "p", "li", "td"]):
        text = el.get_text(" ", strip=True)
        if not text or text in seen:
            continue
        seen.add(text)
        if el.name in ("h1", "h2", "h3", "h4"):
            section = text[:120]
            if el.name in ("h3", "h4"):
                out.append((section, text))  # FAQ questions are content
            continue
        out.append((section, text))
    return title, out


class _Skip(Exception):
    pass


READERS = {".docx": "docx", ".pdf": "pdf", ".html": "html", ".htm": "html"}


def load_corpus(cfg, corpus_dir):
    """Return (blocks, file_results). Writes the ingest report to logs/."""
    corpus_dir = Path(corpus_dir)
    blocks, results = [], []
    for path in sorted(p for p in corpus_dir.rglob("*") if p.is_file() and not p.name.startswith(".")):
        rel = path.relative_to(corpus_dir).as_posix()
        fmt = path.suffix.lower().lstrip(".")
        kind = READERS.get(path.suffix.lower())
        if kind is None:
            results.append(FileResult(rel, fmt, "skipped", 0, "unsupported format"))
            continue
        try:
            if kind == "docx":
                title, items = _docx(path)
            elif kind == "pdf":
                title, items = _pdf(path, cfg)
            else:
                title, items = _html(path)
        except _Skip as e:
            results.append(FileResult(rel, fmt, "skipped", 0, str(e)))
            continue
        except Exception as e:  # a broken file should not stop the whole index
            results.append(FileResult(rel, fmt, "error", 0, f"{type(e).__name__}: {e}"))
            continue
        modified = dt.datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec="seconds")
        title = title or path.stem
        for section, text in items:
            blocks.append(Block(path.name, rel, title, section, text, modified))
        results.append(FileResult(rel, fmt, "loaded", len(items)))
    return blocks, results


def write_report(results, report_path):
    report_path = Path(report_path)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    with open(report_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["path", "format", "status", "blocks", "reason"])
        for r in results:
            w.writerow([r.path, r.format, r.status, r.blocks, r.reason])
