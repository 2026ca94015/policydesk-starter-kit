"""PolicyDesk — single command entry point.

  python run.py                      check set-up, build the index if needed, start the web app
  python run.py doctor               check set-up only
  python run.py index                rebuild the index from the corpus folder
  python run.py ask "question"       ask one question (add --json for the raw response)
  python run.py eval                 run the practice questions and write a report to reports/
  python run.py eval --questions FILE
"""
import argparse
import json
import sys

if sys.version_info < (3, 9):
    sys.exit("PolicyDesk needs Python 3.9 or newer (3.12 recommended). Run `python --version` to check.")
try:
    from policydesk import config as cfgmod
    from policydesk import doctor
    from policydesk import index as idx
    from policydesk.pipeline import PolicyDesk, build_index
except ModuleNotFoundError as e:
    sys.exit(f"A required package is missing ({e.name}).\n"
             "Activate your virtual environment, then run:\n"
             "    pip install -r requirements.txt\n"
             "and check again with:  python run.py doctor")


def main(argv=None):
    ap = argparse.ArgumentParser(description="PolicyDesk starter kit")
    ap.add_argument("command", nargs="?", default="start", choices=["start", "doctor", "index", "ask", "eval", "serve"])
    ap.add_argument("question", nargs="?")
    ap.add_argument("--json", action="store_true", help="print the raw JSON response (ask)")
    ap.add_argument("--questions", default="data/practice_questions.csv", help="question bank CSV (eval)")
    ap.add_argument("--config", default=None, help="alternative config file")
    a = ap.parse_args(argv)
    cfg = cfgmod.load(a.config)
    index_dir = cfgmod.resolve(cfg, cfg["vector_store"]["path"])

    if a.command == "doctor":
        sys.exit(1 if doctor.check(cfg) else 0)

    if a.command == "index":
        build_index(cfg)
        return

    if a.command in ("start", "serve"):
        if doctor.check(cfg, quiet=True):
            sys.exit("Fix the problems above, then run `python run.py` again.")
        if not idx.matches(index_dir, cfg):
            print("Building the index (first run, or settings changed)...")
            build_index(cfg)
        from policydesk.server import serve
        serve(PolicyDesk(cfg), cfg["server"]["host"], int(cfg["server"]["port"]))
        return

    if not idx.matches(index_dir, cfg):
        build_index(cfg)
    if a.command == "ask":
        if not a.question:
            sys.exit('Usage: python run.py ask "your question"')
        r = PolicyDesk(cfg).answer(a.question).to_dict()
        if a.json:
            print(json.dumps(r, indent=2, ensure_ascii=False))
        else:
            print(f"\n[{r['status']}] {r['answer']}\n")
            for c in r["citations"]:
                print(f"  source: {c['document']} — {c['section']}")
            print(f"\n  {r['query_id']} · cost Rs {r['cost_rs']:.4f} · {r['latency_ms']} ms\n")
        return

    if a.command == "eval":
        from policydesk.evaluate import run
        run(cfgmod.resolve(cfg, a.questions), cfg)


if __name__ == "__main__":
    main()
