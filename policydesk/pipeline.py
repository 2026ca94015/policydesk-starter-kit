"""The PolicyDesk question-answering pipeline (Design Document v2.0 §5.1).

    retrieve  ->  generate  ->  respond

This is a deliberately NAIVE baseline. It:
  * always answers (status "answered") — it never abstains;
  * cites only the single best-matching passage;
  * cannot tell a current policy from a superseded one;
  * does not notice when two documents disagree;
  * enforces none of your constraint card's rows.

Closing the gap between this baseline and your card is the project.
The response format (docs/RESPONSE_CONTRACT.md) must stay the same, because
faculty run their holdout questions against it.
"""
import re
import time
from dataclasses import asdict, dataclass, field

from . import config as cfgmod
from . import index as idx
from .audit import AuditLog
from .cost import CostLog
from .llm import Generation, make_llm

ABSTAIN_TEXT = ("I could not find this in Meridian's policy documents, so I cannot give you a verified answer. "
                "Please check with HR.")

STATUSES = ("answered", "abstained", "conflict", "pending_review")


@dataclass
class Citation:
    document: str
    section: str
    passage: str


@dataclass
class Response:
    query_id: str
    question: str
    status: str
    answer: str
    citations: list = field(default_factory=list)
    cost_rs: float = 0.0
    latency_ms: int = 0

    def to_dict(self):
        return asdict(self)


PROMPT = """You are PolicyDesk, the policy assistant for Meridian Group employees.
Answer the employee's question using the policy extracts below. Keep the answer short.

Extracts:
{extracts}

Question: {question}
Answer:"""

# Abstain rules (docs/scope_map_v2.xlsx rows P15, P16, P19-P22; Memo 4 "If the document is missing").
ABSTAIN_BELOW = 0.41   # top retrieval score below this = no verified supporting document
# Topics whose verified source (remote-work-notes.html) is missing from the corpus.
SCOPED_OUT = ("work from home", "working from home", "remote work")
# Team to contact (scope map column C); anything else goes to HR.
TEAMS = {("stock option", "vesting", "esop"): "HR and Finance"}
ABSTAIN_TEXT = "I can't verify this from an approved policy document. Please contact Ask {team}."

# Conflict rule (scope map rows P05-P07; Memo 4 "If the document is providing conflicting information").
# A retrieved FAQ is checked against its sister policy (same name prefix, latest year); if the matching
# sentences give different figures, report both sources and send the employee to the owning department.
DEPARTMENTS = {"finance": "Finance", "hr": "HR", "it": "IT"}   # corpus folder -> team (scope map column C)
CONFLICT_TEXT = ("Conflict: Meridian's documents give different information on this, so I cannot give you "
                 "a single answer.\n- {doc_a} says: \"{text_a}\"\n- {doc_b} says: \"{text_b}\"\n"
                 "Please contact Ask {team} for the correct answer.")
_SENTENCE = re.compile(r"(?<=[.?!])(?<!Rs\.)\s+")
_STOP = {"the", "and", "for", "are", "per", "you", "your", "can", "what", "how", "many", "much", "must",
         "with", "this", "that", "from", "into", "does", "have", "will", "get", "who"}


def _words(s):
    """Content words, crudely stemmed (carried/carry, cities/city, metros/metro)."""
    return {re.sub(r"i(es|ed)$", "y", w).rstrip("s")[:5] for w in re.findall(r"[a-z]+", s.lower())
            if len(w) > 2 and w not in _STOP}


_DATE = re.compile(r"\d+\s+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*", re.I)


# Stale rule (scope map rows P01-P04; Memo 4): when several versions of one policy are retrieved
# (same file name once "_vN" and the year are removed), use only the newest one. Newest = latest
# "Effective" date inside the document, then the year in the file name.
_VERSIONED = re.compile(r"(_v\d+)?_((?:19|20)\d\d)\.\w+$")
_EFFECTIVE = re.compile(r"Effective\s+(\d{1,2})\s+([A-Za-z]{3})[a-z]*\s+((?:19|20)\d\d)")
_MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()


def _versions(chunks):
    """{document: (family, newness)} for documents whose file name carries a year."""
    out = {}
    for c in chunks:
        m = _VERSIONED.search(c.document)
        if not m or c.document in out and out[c.document][1][0]:
            continue
        e = _EFFECTIVE.search(c.text)
        eff = (int(e[3]), _MONTHS.index(e[2].lower()) + 1, int(e[1])) if e and e[2].lower() in _MONTHS else ()
        out[c.document] = (c.document[:m.start()], (eff, int(m[2])))   # family ignores version, year, extension
    return out


def _figures(s):
    return {n.replace(",", "") for n in re.findall(r"\d[\d,]*\d|\d", _DATE.sub(" ", s))}


def _best_sentence(chunks, words):
    """(chunk, sentence) with figures that shares the most words with `words`, or None."""
    cands = [(c, s) for c in chunks for s in _SENTENCE.split(c.text) if _figures(s)]
    return max(cands, key=lambda cs: len(_words(cs[1]) & words), default=None)


class PolicyDesk:
    def __init__(self, cfg=None):
        self.cfg = cfg or cfgmod.load()
        folder = cfgmod.resolve(self.cfg, self.cfg["vector_store"]["path"])
        if not idx.exists(folder):
            raise SystemExit("No index found. Run `python run.py index` first (or just `python run.py`).")
        self.index = idx.VectorIndex.load(folder, self.cfg)
        self.llm = make_llm(self.cfg)
        self.cost_log = CostLog(cfgmod.resolve(self.cfg, self.cfg["logs"]["cost_log"]))
        self.audit_log = AuditLog(cfgmod.resolve(self.cfg, self.cfg["logs"]["audit_log"]),
                                  cfgmod.resolve(self.cfg, self.cfg["corpus"]["path"]), self.index.chunks)
        self.top_k = self.cfg["retrieval"].get("top_k", 4)
        self.min_score = self.cfg["retrieval"].get("min_score", 0.0)
        self._embed_secs = 0.0
        self.versions = _versions(self.index.chunks)
        self._newest = set()   # newest versions chosen for the current question

    # ── stage 1: retrieval ──
    def retrieve(self, question):
        t0 = time.perf_counter()
        qvec = self.index.embedder.encode([question])[0]
        hits = self.index.search(qvec, self.top_k)
        self._embed_secs = time.perf_counter() - t0
        # Several versions of one policy retrieved: keep only the newest, drop superseded ones.
        families = {}
        for d in {c.document for c, _ in hits if c.document in self.versions}:
            families.setdefault(self.versions[d][0], []).append(d)
        self._newest = {max(ds, key=lambda d: self.versions[d][1]) for ds in families.values() if len(ds) > 1}
        stale = {d for ds in families.values() if len(ds) > 1 for d in ds} - self._newest
        return [(c, s) for c, s in hits if c.document not in stale]

    def relevant(self, hits):
        """True if the best passage scores at least [retrieval] min_score."""
        return bool(hits) and hits[0][1] >= self.min_score

    def build_prompt(self, question, hits):
        extracts = "\n".join(f"[{i + 1}] ({c.document} — {c.section}) {c.text}" for i, (c, _) in enumerate(hits))
        return PROMPT.format(extracts=extracts, question=question)

    # ── stage 2: generation ──
    def generate(self, question, hits):
        return self.llm.generate(self.build_prompt(question, hits), hits, question)

    def find_conflict(self, question, hits):
        """((policy chunk, sentence), (faq chunk, sentence)) when a retrieved FAQ and its policy disagree."""
        faq = next((c for c, _ in hits if "faq" in c.document.lower()), None)
        if faq is None:
            return None
        prefix = faq.document.split("_")[0].lower() + "_"
        policies = [c for c in self.index.chunks
                    if c.document.lower().startswith(prefix) and "policy" in c.document.lower()]
        if not policies:
            return None
        # Latest version of each policy family (Leave_Policy_v1_2019 / _v3_2025 -> v3_2025).
        latest = {}
        for d in sorted({c.document for c in policies}, key=lambda d: re.findall(r"(?:19|20)\d\d", d)[-1:]):
            latest[re.sub(r"(_v\d+)?_(?:19|20)\d\d", "", d)] = d
        policy = [c for c in policies if c.document in latest.values()]
        f = _best_sentence([faq], _words(question))
        p = _best_sentence(policy, _words(question))
        # Same topic only: the policy sentence that best fits the question must also best fit the FAQ entry.
        if f is None or p is None or p != _best_sentence(policy, _words(faq.text)):
            return None
        if len(_words(p[1]) & _words(question)) < 2:
            return None
        return (p, f) if _figures(p[1]) != _figures(f[1]) else None

    # ── stage 3: answer ──
    def respond(self, query_id, question, hits, gen):
        """Decide status and citations. Abstain when no verified document supports the answer."""
        q = question.lower()
        if not hits or hits[0][1] < ABSTAIN_BELOW or any(t in q for t in SCOPED_OUT):
            team = next((v for keys, v in TEAMS.items() if any(k in q for k in keys)), "HR")
            return Response(query_id, question, "abstained", ABSTAIN_TEXT.format(team=team), [])
        conflict = self.find_conflict(question, hits)
        if conflict:
            (pc, ps), (fc, fs) = conflict
            team = DEPARTMENTS.get(pc.path.split("/")[0].lower(), "HR")
            text = CONFLICT_TEXT.format(doc_a=pc.document, text_a=ps, doc_b=fc.document, text_b=fs, team=team)
            return Response(query_id, question, "conflict", text,
                            [Citation(pc.document, pc.section, ps), Citation(fc.document, fc.section, fs)])
        citations = []
        if hits:
            # Cite the newest version of the policy the best passage is about (Leave_FAQ -> Leave_Policy_v3),
            # else the best passage itself.
            topic = hits[0][0].document.split("_")[0]
            c, _ = next(((c, s) for c, s in hits if c.document in self._newest
                         and c.document.split("_")[0] == topic), hits[0])
            citations.append(Citation(c.document, c.section, c.text))
        return Response(query_id, question, "answered", gen.text, citations)

    # ── whole pipeline ──
    def answer(self, question, query_id=None):
        t0 = time.perf_counter()
        query_id = query_id or self.cost_log.new_query_id()
        hits = self.retrieve(question)
        if self.relevant(hits):
            gen = self.generate(question, hits)
        else:   # nothing to answer from: skip the language model, so only the query embedding is charged
            gen = Generation(ABSTAIN_TEXT, "local")
        resp = self.respond(query_id, question, hits, gen)
        assert resp.status in STATUSES, f"status must be one of {STATUSES}"
        # The query embedding runs on a local model, so it is costed per compute-minute (§8.1) as well.
        resp.cost_rs = self.cost_log.write(query_id, gen.model, gen.tokens_in, gen.tokens_out, 0, gen.local_secs + self._embed_secs)
        resp.latency_ms = int((time.perf_counter() - t0) * 1000)
        self.audit_log.write(resp, gen.model)
        return resp


def build_index(cfg, verbose=True):
    """Read the corpus, chunk it, embed it and save the index. Returns the index metadata."""
    from .ingest import load_corpus, write_report
    corpus = cfgmod.resolve(cfg, cfg["corpus"]["path"])
    if not corpus.exists():
        raise SystemExit(f"Corpus folder not found: {corpus}")
    blocks, results = load_corpus(cfg, corpus)
    write_report(results, cfgmod.resolve(cfg, cfg["logs"]["ingest_report"]))
    chunks = idx.make_chunks(blocks, cfg["index"].get("chunk_words", 180), cfg["index"].get("overlap_words", 30))
    loaded = [r for r in results if r.status == "loaded"]
    folder = cfgmod.resolve(cfg, cfg["vector_store"]["path"])
    import shutil
    shutil.rmtree(folder, ignore_errors=True)
    vi = idx.VectorIndex.build(chunks, cfg, folder, {"documents": len(loaded), "files_seen": len(results)})
    if verbose:
        print(f"Indexed {len(loaded)} of {len(results)} files into {len(chunks)} chunks "
              f"({vi.meta['embedder']}, {vi.meta['vector_store']}).")
        for r in results:
            if r.status != "loaded":
                print(f"  {r.status:7s} {r.path} — {r.reason}")
        print(f"Full ingest report: {cfg['logs']['ingest_report']}")
    return vi.meta
