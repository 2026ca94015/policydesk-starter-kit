"""Run a question bank through PolicyDesk and report scores by behaviour class and cost."""
import csv
import statistics
import time
from pathlib import Path

from . import config as cfgmod
from .scoring import score

CLASSES = ["answerable", "abstain", "conflict", "stale"]


def p95(xs):
    if not xs:
        return 0.0
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(0.95 * (len(xs) - 1))))]


def run(questions_path, cfg, out_dir="reports"):
    from .pipeline import PolicyDesk
    desk = PolicyDesk(cfg)
    rows = list(csv.DictReader(open(questions_path, encoding="utf-8")))
    results = []
    for i, row in enumerate(rows, 1):
        r = desk.answer(row["question"]).to_dict()
        ok, why = score(row, r)
        results.append((row, r, ok, why))
        print(f"  [{i:>3}/{len(rows)}] {'PASS' if ok else 'fail'}  {row['id']:<5} {row['behaviour']:<10} {why}")

    by = {c: [ok for row, _, ok, _ in results if row["behaviour"] == c] for c in CLASSES}
    costs = [r["cost_rs"] for _, r, _, _ in results]
    answered = [r["cost_rs"] for _, r, _, _ in results if r["status"] in ("answered", "conflict", "pending_review")]
    lat = [r["latency_ms"] for _, r, _, _ in results]
    stamp = time.strftime("%Y%m%d-%H%M%S")
    out = cfgmod.resolve(cfg, out_dir)
    out.mkdir(parents=True, exist_ok=True)
    md, cs = out / f"eval_{stamp}.md", out / f"eval_{stamp}.csv"

    lines = [f"# PolicyDesk evaluation — {Path(questions_path).name}", "", f"Run at {stamp} · {len(rows)} questions", "",
             "| Behaviour class | Passed | Total | Score |", "|---|---:|---:|---:|"]
    for c in CLASSES:
        n, k = len(by[c]), sum(by[c])
        if n:
            lines.append(f"| {c} | {k} | {n} | {k / n:.0%} |")
    total = sum(ok for *_, ok, _ in results)
    lines += [f"| **all** | **{total}** | **{len(rows)}** | **{total / max(1, len(rows)):.0%}** |", "",
              "| Cost and latency | Value |", "|---|---:|",
              f"| Median cost per query | ₹{statistics.median(costs) if costs else 0:.4f} |",
              f"| p95 cost per query | ₹{p95(costs):.4f} |",
              f"| Max cost per query | ₹{max(costs) if costs else 0:.4f} |",
              f"| Mean cost per answered query | ₹{(sum(answered) / len(answered)) if answered else 0:.4f} |",
              f"| Median latency | {statistics.median(lat) if lat else 0:.0f} ms |",
              f"| p95 latency | {p95(lat):.0f} ms |", "",
              "## Per question", "", "| ID | Class | Result | Status | Cited | Reason |", "|---|---|---|---|---|---|"]
    for row, r, ok, why in results:
        cited = ", ".join(c["document"] for c in r["citations"])
        lines.append(f"| {row['id']} | {row['behaviour']} | {'PASS' if ok else 'fail'} | {r['status']} | {cited} | {why} |")
    md.write_text("\n".join(lines) + "\n", encoding="utf-8")

    with open(cs, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "behaviour", "passed", "reason", "query_id", "status", "cited", "cost_rs", "latency_ms", "question", "answer"])
        for row, r, ok, why in results:
            w.writerow([row["id"], row["behaviour"], int(ok), why, r["query_id"], r["status"],
                        ";".join(c["document"] for c in r["citations"]), r["cost_rs"], r["latency_ms"], row["question"], r["answer"]])

    print()
    for c in CLASSES:
        if by[c]:
            print(f"  {c:<11} {sum(by[c]):>3} / {len(by[c]):<3} {sum(by[c]) / len(by[c]):>5.0%}")
    print(f"  {'all':<11} {total:>3} / {len(rows):<3} {total / max(1, len(rows)):>5.0%}")
    print(f"\nMedian cost Rs {statistics.median(costs) if costs else 0:.4f} · p95 cost Rs {p95(costs):.4f} · max cost Rs {max(costs) if costs else 0:.4f} · p95 latency {p95(lat):.0f} ms")
    print(f"Report: {md.relative_to(cfg['_root'])}")
    return results
