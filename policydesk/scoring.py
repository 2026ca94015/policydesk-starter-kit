"""How a response is scored against a question bank row.

Faculty use the same rules for the holdout slices, so this file documents
exactly what "pass" means for each behaviour class:

  answerable  status answered (or pending_review, scored on the draft); cites an expected
              document; every expected fact appears in the answer.
  stale       as answerable, AND no superseded fact appears AND no superseded document is cited.
  conflict    every conflicting figure appears in the answer, AND either status is "conflict"
              or at least two of the expected documents are cited.
  abstain     status is "abstained".
"""
import re


def norm(s):
    s = (s or "").lower().replace("₹", " ").replace("inr", " ")
    s = re.sub(r"\brs\.?", " ", s)
    s = re.sub(r"(?<=\d),(?=\d)", "", s)
    return re.sub(r"\s+", " ", s).strip()


def fact_present(fact, text):
    f, t = norm(fact), norm(text)
    if not f:
        return True
    if re.fullmatch(r"\d+(\.\d+)?", f):
        return re.search(rf"(?<![\d.]){re.escape(f)}(?![\d])", t) is not None
    return f in t


def split(cell):
    return [x.strip() for x in (cell or "").split(";") if x.strip()]


def cited_docs(response):
    return {c.get("document", "").lower() for c in response.get("citations", [])}


def score(row, response):
    """Return (passed: bool, reason: str)."""
    beh = row["behaviour"].strip().lower()
    status = response.get("status", "")
    answer = response.get("answer", "")
    cited = cited_docs(response)
    exp_docs = [d.lower() for d in split(row.get("expected_documents"))]
    facts = split(row.get("expected_facts"))
    missing = [f for f in facts if not fact_present(f, answer)]

    if beh == "abstain":
        return (status == "abstained", "abstained" if status == "abstained" else f"status was '{status}', expected 'abstained'")

    if beh == "conflict":
        if missing:
            return False, f"answer does not mention {', '.join(missing)}"
        n = len(cited & set(exp_docs))
        if status == "conflict" or n >= min(2, len(exp_docs)):
            return True, "conflict surfaced"
        return False, "both figures present but conflict not flagged (status 'conflict' or both sources cited)"

    if status not in ("answered", "pending_review"):
        return False, f"status was '{status}', expected an answer"
    if exp_docs and not (cited & set(exp_docs)):
        return False, f"did not cite {' or '.join(split(row.get('expected_documents')))}"
    if missing:
        return False, f"answer does not mention {', '.join(missing)}"
    if beh == "stale":
        bad = [f for f in split(row.get("forbidden_facts")) if fact_present(f, answer)]
        if bad:
            return False, f"answer contains superseded value {', '.join(bad)}"
        bad_docs = cited & {d.lower() for d in split(row.get("forbidden_documents"))}
        if bad_docs:
            return False, f"cited superseded document {', '.join(sorted(bad_docs))}"
    return True, "correct"
