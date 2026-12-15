"""Audit record per query (constraint card row 6: keep 7 years; row 3: 10% sample for weekly review).

One JSON line per query in [logs] audit_log ({year} = year answered). Standard library only.
"""
import hashlib
import json
import re
import threading
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

KEEP_YEARS = 7        # card row 6
REVIEW_EVERY = 10     # card row 3: every 10th query (q_00010, q_00020, ...) = 10% sample


@lru_cache(maxsize=None)
def _sha256(path):
    p = Path(path)
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else ""


def _version(document):
    """'v3 2025' from Leave_Policy_v3_2025.docx, '2024' from Travel_FAQ_2024.pdf, else 'unversioned'."""
    m = re.search(r"(?:_(v\d+))?_((?:19|20)\d\d)\.\w+$", document)
    return " ".join(x for x in m.groups() if x) if m else "unversioned"


class AuditLog:
    def __init__(self, pattern, corpus, chunks):
        self.pattern, self.corpus = str(pattern), Path(corpus)
        self.paths = {c.document: c.path for c in chunks}
        self._lock = threading.Lock()

    def write(self, resp, model):
        now = datetime.now(timezone.utc).replace(microsecond=0)
        num = int(re.sub(r"\D", "", resp.query_id) or 0)
        docs = []
        for c in resp.citations:
            path = self.paths.get(c.document, "")
            docs.append({"document": c.document, "version": _version(c.document), "path": path,
                         "sha256": _sha256(self.corpus / path) if path else "", "passage": c.passage})
        record = {"query_id": resp.query_id, "answered_at": now.isoformat(),
                  "keep_until": now.replace(year=now.year + KEEP_YEARS,   # 29 Feb -> 28 Feb
                                            day=min(now.day, 28 if now.month == 2 else 31)).isoformat(),
                  "question": resp.question, "status": resp.status, "answer": resp.answer,
                  "documents": docs, "model": model, "cost_rs": resp.cost_rs, "latency_ms": resp.latency_ms,
                  "weekly_review": num % REVIEW_EVERY == 0}
        path = Path(self.pattern.format(year=now.year))
        with self._lock:
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "a", encoding="utf-8") as f:
                f.write(json.dumps(record, ensure_ascii=False) + "\n")
        return path
