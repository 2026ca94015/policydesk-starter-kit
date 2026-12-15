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
import time
from dataclasses import asdict, dataclass, field

from . import config as cfgmod
from . import index as idx
from .cost import CostLog
from .llm import make_llm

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


class PolicyDesk:
    def __init__(self, cfg=None):
        self.cfg = cfg or cfgmod.load()
        folder = cfgmod.resolve(self.cfg, self.cfg["vector_store"]["path"])
        if not idx.exists(folder):
            raise SystemExit("No index found. Run `python run.py index` first (or just `python run.py`).")
        self.index = idx.VectorIndex.load(folder, self.cfg)
        self.llm = make_llm(self.cfg)
        self.cost_log = CostLog(cfgmod.resolve(self.cfg, self.cfg["logs"]["cost_log"]))
        self.top_k = self.cfg["retrieval"].get("top_k", 4)
        self._embed_secs = 0.0

    # ── stage 1: retrieval ──
    def retrieve(self, question):
        t0 = time.perf_counter()
        qvec = self.index.embedder.encode([question])[0]
        hits = self.index.search(qvec, self.top_k)
        self._embed_secs = time.perf_counter() - t0
        return hits

    def build_prompt(self, question, hits):
        extracts = "\n".join(f"[{i + 1}] ({c.document} — {c.section}) {c.text}" for i, (c, _) in enumerate(hits))
        return PROMPT.format(extracts=extracts, question=question)

    # ── stage 2: generation ──
    def generate(self, question, hits):
        return self.llm.generate(self.build_prompt(question, hits), hits, question)

    # ── stage 3: answer ──
    def respond(self, query_id, question, hits, gen):
        """Decide status and citations. Abstain when no verified document supports the answer."""
        q = question.lower()
        if not hits or hits[0][1] < ABSTAIN_BELOW or any(t in q for t in SCOPED_OUT):
            team = next((v for keys, v in TEAMS.items() if any(k in q for k in keys)), "HR")
            return Response(query_id, question, "abstained", ABSTAIN_TEXT.format(team=team), [])
        citations = []
        if hits:
            c, _ = hits[0]
            citations.append(Citation(c.document, c.section, c.text))
        return Response(query_id, question, "answered", gen.text, citations)

    # ── whole pipeline ──
    def answer(self, question, query_id=None):
        t0 = time.perf_counter()
        query_id = query_id or self.cost_log.new_query_id()
        hits = self.retrieve(question)
        gen = self.generate(question, hits)
        resp = self.respond(query_id, question, hits, gen)
        assert resp.status in STATUSES, f"status must be one of {STATUSES}"
        # The query embedding runs on a local model, so it is costed per compute-minute (§8.1) as well.
        resp.cost_rs = self.cost_log.write(query_id, gen.model, gen.tokens_in, gen.tokens_out, 0, gen.local_secs + self._embed_secs)
        resp.latency_ms = int((time.perf_counter() - t0) * 1000)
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
