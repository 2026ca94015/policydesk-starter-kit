"""Rate card and the per-query cost log.

The rate card is fixed for the semester (Design Document §8.1). Do not edit RATES:
faculty recompute cost from your log using the same figures, and a mismatch is
treated as an unexplained cost.
"""
import csv
import threading
from pathlib import Path

RATES = {
    "small_in": 0.02,      # ₹ per 1,000 input tokens, small hosted model
    "small_out": 0.06,     # ₹ per 1,000 output tokens, small hosted model
    "large_in": 0.25,
    "large_out": 0.75,
    "embed": 0.002,        # ₹ per 1,000 tokens, hosted embedding call
    "local_min": 0.30,     # ₹ per compute-minute of local model execution
    "store_gb_month": 0.50,
}

# Design Document v2.0 §8.1 — required per-query log, exactly these columns in this order
COLUMNS = ["query_id", "tokens_in", "tokens_out", "model", "embed_tokens", "local_secs", "cost_rs"]


def query_cost(model, tokens_in, tokens_out, embed_tokens, local_secs):
    cost = embed_tokens / 1000 * RATES["embed"] + local_secs / 60 * RATES["local_min"]
    if model in ("small", "large"):   # "local" and "cache_hit" have no token charge
        cost += tokens_in / 1000 * RATES[f"{model}_in"] + tokens_out / 1000 * RATES[f"{model}_out"]
    return round(cost, 4)


class CostLog:
    """Appends one row per query in the §8.1 format."""

    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._next = self._last_id() + 1

    def _last_id(self):
        if not self.path.exists():
            return 0
        last = 0
        with open(self.path, encoding="utf-8") as f:
            for row in csv.DictReader(f):
                try:
                    last = max(last, int(row["query_id"].split("_")[-1]))
                except (KeyError, ValueError):
                    pass
        return last

    def new_query_id(self):
        with self._lock:
            qid = f"q_{self._next:05d}"
            self._next += 1
            return qid

    def write(self, query_id, model, tokens_in, tokens_out, embed_tokens, local_secs):
        cost = query_cost(model, tokens_in, tokens_out, embed_tokens, local_secs)
        with self._lock:
            new = not self.path.exists()
            with open(self.path, "a", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                if new:
                    w.writerow(COLUMNS)
                w.writerow([query_id, tokens_in, tokens_out, model, embed_tokens, round(local_secs, 3), f"{cost:.4f}"])
        return cost
