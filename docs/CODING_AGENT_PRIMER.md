# Coding-agent primer (Design Document v2.0 §5.3)

You lead a team of AI coding agents. Delegation strategy, review gates and rejected output are all
graded (EC-3: AI delegation and validation evidence; AI Use Ledger). This page is the 60-minute
week 5 primer in writing.

## 1. Write a task brief
Give the agent one bounded task at a time. A good brief names:

```
Goal:        Abstain when the corpus does not contain the answer.
Card row:    Who checks answers — nobody (Card 2). The CHRO prefers "ask HR" to a guess.
Where:       policydesk/pipeline.py, PolicyDesk.respond. Do not change the response format
             (docs/RESPONSE_CONTRACT.md) or the rates in cost.py.
Done when:   python run.py eval shows abstain > 0 and no answerable question regresses.
Constraints: No new dependencies. Explain every change in plain language.
```

## 2. Set a review gate
Before you accept anything, all of these must hold:
1. You can explain every changed line. If you cannot, do not accept it.
2. `python run.py eval` before and after: no behaviour class goes backwards without a reason.
3. Cost and latency in the eval report stay within your card (p95, not average).
4. `python run.py` still starts from scratch (`python run.py index` first if ingestion changed).

## 3. Record it
Add a row to `AI_USE_LEDGER.md`: the brief, what the agent produced, accepted / corrected / rejected,
and why. Commit with a message that says why, and put the commit id in the ledger row.

## 4. Keep at least one rejection
Your dossier must show at least one AI-generated artifact you rejected, and how you found the
problem (a failing eval, a cost spike, a card row it broke, code you could not explain).
