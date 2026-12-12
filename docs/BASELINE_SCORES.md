# Baseline scores (published with the kit — Design Document v2.0 §5.1)

| Behaviour class | Practice questions | Baseline | Why |
|---|---:|---:|---|
| answerable | 11 | [measured at release] | Retrieval usually finds the right document |
| abstain | 4 | 0 | The baseline never abstains: its status is always `answered` |
| conflict | 3 | 0 | It cites one passage only and never sets status `conflict` |
| stale | 4 | [measured at release] — close to zero | It retrieves whichever version of a policy matches best, often the superseded one |

Faculty fill in the bracketed figures after running `python run.py eval` with the default
configuration on a reference laptop (Faculty Setup Guide, Step 4).

Try it: `python run.py ask "How many casual leaves do I get in a year?"` and look at which leave
policy it cites. A confident answer, with a citation, from a superseded policy is the project's
signature failure.
