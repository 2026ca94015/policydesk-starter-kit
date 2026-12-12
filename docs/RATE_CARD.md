# Cost rate card (Design Document v2.0 §8.1)

Fixed for the semester. It need not match live market pricing; it is a common ruler.

| Item | Rate |
|---|---|
| Small hosted model — input | ₹0.02 per 1,000 tokens |
| Small hosted model — output | ₹0.06 per 1,000 tokens |
| Large hosted model — input | ₹0.25 per 1,000 tokens |
| Large hosted model — output | ₹0.75 per 1,000 tokens |
| Embedding call | ₹0.002 per 1,000 tokens |
| Local model execution | ₹0.30 per compute-minute |
| Vector store | ₹0.50 per GB per month |

Cost per query is computed by your code (the kit does it from the start), logged per query, and
measured by faculty during holdout runs. Required per-query log (`logs/cost_log.csv`):

```
query_id | tokens_in | tokens_out | model     | embed_tokens | local_secs | cost_rs
q_00871  | 2,400     | 180        | small     | 0            | 0          | 0.059
q_00872  | 3,100     | 95         | small     | 640          | 0          | 0.069
q_00873  | 0         | 0          | cache_hit | 0            | 0          | 0.000
```

`model` is `local` (Ollama: local_secs charged per compute-minute, including the local query
embedding), `small` or `large` (hosted: tokens charged at the rows above), or `cache_hit` if you add caching.
Faculty report median cost per query, p95 cost per query, and cost per answered query. Card ceilings
are judged against p95, not the mean.

Common cost failures: context stuffing (pasting large extracts into a large model); un-amortised
re-indexing (re-embedding the whole corpus on every change); treating local execution as free.
