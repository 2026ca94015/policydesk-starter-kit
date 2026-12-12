"""Chunking, local embeddings and the vector index (Design Document v2.0 §5.1, §8.2).

Embeddings: sentence-transformers, running locally.
Vector store: FAISS (default), Qdrant in local mode, or Chroma — chosen in config.toml.
Which one you use, and why, is an architecture decision for your dossier.
"""
import json
import time
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np


@dataclass
class Chunk:
    id: int
    document: str
    path: str
    title: str
    section: str
    text: str
    modified: str


def make_chunks(blocks, chunk_words=180, overlap_words=30):
    """Group consecutive blocks from the same document and section, then split long groups."""
    groups, cur, key = [], [], None
    for b in blocks:
        k = (b.path, b.section)
        if k != key and cur:
            groups.append(cur); cur = []
        key = k
        cur.append(b)
    if cur:
        groups.append(cur)
    chunks = []
    for g in groups:
        words = " ".join(b.text for b in g).split()
        step = max(1, chunk_words - overlap_words)
        for start in range(0, max(1, len(words)), step):
            piece = words[start:start + chunk_words]
            if not piece:
                break
            b = g[0]
            chunks.append(Chunk(len(chunks), b.document, b.path, b.title, b.section, " ".join(piece), b.modified))
            if start + chunk_words >= len(words):
                break
    return chunks


def embed_text(c):
    """What gets embedded: title and section give short policy clauses useful context."""
    return f"{c.title}. {c.section}. {c.text}"


# ───────────────────────── embeddings ─────────────────────────
class Embedder:
    """sentence-transformers, local. Loading is deferred until first use."""

    def __init__(self, model):
        self.model_name, self._m = model, None

    @property
    def model(self):
        if self._m is None:
            from sentence_transformers import SentenceTransformer
            try:
                self._m = SentenceTransformer(self.model_name)
            except Exception as e:
                raise SystemExit(
                    f"Could not load the embedding model '{self.model_name}'.\n"
                    "The first index build downloads it once (about 90 MB) from Hugging Face. Check your internet\n"
                    "connection (or proxy settings on a work network), then run `python run.py index` again.\n"
                    f"Details: {type(e).__name__}: {str(e)[:200]}") from None
        return self._m

    def encode(self, texts):
        return np.asarray(self.model.encode(list(texts), normalize_embeddings=True, show_progress_bar=False), dtype=np.float32)


# ───────────────────────── vector stores ─────────────────────────
class FaissStore:
    name = "faiss"

    def __init__(self, folder):
        self.folder, self.index = Path(folder), None

    def build(self, vectors, chunks):
        import faiss
        self.index = faiss.IndexFlatIP(vectors.shape[1])   # inner product on normalised vectors = cosine
        self.index.add(vectors)
        faiss.write_index(self.index, str(self.folder / "faiss.index"))

    def load(self):
        import faiss
        self.index = faiss.read_index(str(self.folder / "faiss.index"))

    def search(self, qvec, k):
        scores, ids = self.index.search(qvec.reshape(1, -1), k)
        return [(int(i), float(s)) for i, s in zip(ids[0], scores[0]) if i >= 0]


class QdrantStore:
    name = "qdrant"
    COLL = "policydesk"

    def __init__(self, folder):
        self.folder, self.client = Path(folder), None

    def _client(self):
        if self.client is None:
            from qdrant_client import QdrantClient
            self.client = QdrantClient(path=str(self.folder / "qdrant"))   # local mode: no server
        return self.client

    def build(self, vectors, chunks):
        from qdrant_client.models import Distance, PointStruct, VectorParams
        c = self._client()
        if c.collection_exists(self.COLL):
            c.delete_collection(self.COLL)
        c.create_collection(self.COLL, vectors_config=VectorParams(size=vectors.shape[1], distance=Distance.COSINE))
        c.upsert(self.COLL, points=[PointStruct(id=ch.id, vector=v.tolist(), payload={"document": ch.document})
                                    for ch, v in zip(chunks, vectors)])

    def load(self):
        self._client()

    def search(self, qvec, k):
        res = self._client().query_points(self.COLL, query=qvec.tolist(), limit=k).points
        return [(int(p.id), float(p.score)) for p in res]


class ChromaStore:
    name = "chroma"
    COLL = "policydesk"

    def __init__(self, folder):
        self.folder, self.coll = Path(folder), None

    def _coll(self, reset=False):
        import chromadb
        client = chromadb.PersistentClient(path=str(self.folder / "chroma"))
        if reset:
            try:
                client.delete_collection(self.COLL)
            except Exception:
                pass
        self.coll = client.get_or_create_collection(self.COLL, metadata={"hnsw:space": "cosine"})
        return self.coll

    def build(self, vectors, chunks):
        coll = self._coll(reset=True)
        for s in range(0, len(chunks), 1000):
            part = chunks[s:s + 1000]
            coll.add(ids=[str(c.id) for c in part], embeddings=vectors[s:s + 1000].tolist(),
                     metadatas=[{"document": c.document} for c in part])

    def load(self):
        self._coll()

    def search(self, qvec, k):
        r = self.coll.query(query_embeddings=[qvec.tolist()], n_results=k)
        return [(int(i), 1.0 - float(d)) for i, d in zip(r["ids"][0], r["distances"][0])]


STORES = {"faiss": FaissStore, "qdrant": QdrantStore, "chroma": ChromaStore}


def make_store(name, folder):
    if name not in STORES:
        raise SystemExit(f"Unknown vector_store backend '{name}' in config.toml (use faiss, qdrant or chroma)")
    return STORES[name](folder)


class VectorIndex:
    def __init__(self, chunks, store, embedder, meta):
        self.chunks, self.store, self.embedder, self.meta = chunks, store, embedder, meta

    @classmethod
    def build(cls, chunks, cfg, folder, info):
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        emb = Embedder(cfg["embeddings"]["model"])
        t0 = time.perf_counter()
        vectors = emb.encode([embed_text(c) for c in chunks]) if chunks else np.zeros((0, 384), dtype=np.float32)
        store = make_store(cfg["vector_store"]["backend"], folder)
        if len(chunks):
            store.build(vectors, chunks)
        meta = dict(info, embedder=f"sentence-transformers/{emb.model_name}", vector_store=store.name, chunks=len(chunks),
                    dimensions=int(vectors.shape[1]) if len(chunks) else 0, embed_secs=round(time.perf_counter() - t0, 3),
                    built_at=time.strftime("%Y-%m-%dT%H:%M:%S"))
        (folder / "chunks.json").write_text(json.dumps([asdict(c) for c in chunks], ensure_ascii=False), encoding="utf-8")
        (folder / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
        return cls(chunks, store, emb, meta)

    @classmethod
    def load(cls, folder, cfg):
        folder = Path(folder)
        meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
        if meta.get("vector_store") != cfg["vector_store"]["backend"] or meta.get("embedder") != f"sentence-transformers/{cfg['embeddings']['model']}":
            raise SystemExit("The index was built with different embeddings or vector store settings. Run `python run.py index`.")
        chunks = [Chunk(**c) for c in json.loads((folder / "chunks.json").read_text(encoding="utf-8"))]
        store = make_store(meta["vector_store"], folder)
        if chunks:
            store.load()
        return cls(chunks, store, Embedder(cfg["embeddings"]["model"]), meta)

    def search(self, qvec, k):
        if not self.chunks:
            return []
        return [(self.chunks[i], s) for i, s in self.store.search(qvec, k)]


def exists(folder):
    return (Path(folder) / "meta.json").exists()


def matches(folder, cfg):
    """True if the saved index was built with the current embeddings and vector-store settings."""
    try:
        m = json.loads((Path(folder) / "meta.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return m.get("vector_store") == cfg["vector_store"]["backend"] and m.get("embedder") == f"sentence-transformers/{cfg['embeddings']['model']}"
