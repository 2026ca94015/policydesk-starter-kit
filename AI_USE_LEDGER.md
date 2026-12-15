# AI Use Ledger

Using AI tools is expected. Concealing their use is the violation. Add a row every time an AI
tool produces something you use, change or throw away: code, tests, text, analysis.

| # | Date | Tool | What I asked for (task brief) | What it produced | Decision | Why | Evidence (commit / file) |
|---|---|---|---|---|---|---|---|
| 1 | 2026-12-15 | Claude Code (Opus 5.5) | Change 2, conflict: when Policy and FAQ disagree return status conflict with both documents and "contact Ask <dept>" (scope map P05–P07) | Resolved merge conflict in `pipeline.py` (kept HEAD abstain logic); added `find_conflict()` (FAQ vs latest sister policy, same-topic sentence match, compare figures) and conflict response in `respond()`. Eval unchanged at 12/22: corpus has no ₹4,000 / 60-day figures, so P05–P07 cannot pass; detector flags the two real disagreements, P03 (40 vs 55 days) and P18 (₹1,200 vs ₹1,600) | accepted / corrected / rejected | | `policydesk/pipeline.py`, `reports/eval_20261215-224558.md` |
| 2 | | | | | | | |

Decision definitions: **accepted**, used as produced; **corrected**, used after changes you made
(say what); **rejected**, not used (say what was wrong, and how you found out).

## Review gates

How do you check agent output before it is merged? Describe your gates here and keep them current
(for example: run `python run.py eval` before and after; read every changed function; no merge if
any behaviour class regresses).

## The three entries that most changed my thinking

Mark three rows by number at submission, with one paragraph each.

1. Row __ —
2. Row __ —
3. Row __ —

2026-12-15 – Claude provided a step-by-step workflow (setup, branch/brief/review/eval/commit loop, four-change sequence, final checks) and an EC-2 deliverables checklist; brief template only, no code or submittable text written.