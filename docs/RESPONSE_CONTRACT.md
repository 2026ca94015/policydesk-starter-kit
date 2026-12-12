# Response contract

Faculty run the holdout questions through `POST /api/ask` and score the JSON that comes back.
You may change everything about *how* PolicyDesk reaches an answer. Keep this shape.

```json
{
  "query_id":  "q_00042",
  "question":  "What is the hotel limit for Mumbai?",
  "status":    "answered | abstained | conflict | pending_review",
  "answer":    "Text shown to the employee (for pending_review: the draft awaiting review)",
  "citations": [ { "document": "Travel_Expense_Policy_2024.pdf", "section": "2. Hotel accommodation", "passage": "..." } ],
  "cost_rs":   0.0123,
  "latency_ms": 840
}
```

| status | Use it when | How it is scored |
|---|---|---|
| `answered` | The system gives the employee an answer | Must cite an expected document and contain the expected facts |
| `abstained` | The corpus does not contain the answer, or you have scoped the topic out | Passes abstain questions; fails everything else |
| `conflict` | Documents disagree and you are surfacing it | Passes conflict questions if every conflicting figure is in `answer` |
| `pending_review` | Your card routes the answer to a human first | Scored on the draft in `answer`, exactly as `answered` |

Rules:

1. `document` is the file name exactly as it appears in the corpus folder.
2. A conflict can also be surfaced with status `answered`, if both figures appear and both sources are cited.
3. `query_id` must match the row written to `logs/cost_log.csv` for that query.
4. `GET /health` must return `{"status": "ok", ...}` once the app is ready.

The full scoring rules are in `policydesk/scoring.py`. Faculty use their own copy of that file.
