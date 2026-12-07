"""Chroma persistent collection, bge-small on CPU; always filter by namespace.

Spec: docs/16 §3, docs/18 §5 (every query carries ``where={"ns": ns}``). Embeddings are computed
in-process on CPU so the GPU stays free for LM Studio (CLAUDE.md rule 13). The ``hash`` backend
is a deterministic hashing embedder for tests, CI and machines without the model downloaded.
"""

from __future__ import annotations

import hashlib
import itertools
import logging
import math
import os
import re
import threading
from collections.abc import Sequence
from functools import lru_cache
from pathlib import Path
from typing import Any, Protocol

from engram.config import Settings
from engram.errors import BackendUnavailable
from engram.retrieve.corpus import Doc

LOG = logging.getLogger("engram.dense")
os.environ.setdefault("ANONYMIZED_TELEMETRY", "False")

COLLECTION = "engram"


class Embedder(Protocol):
    name: str
    dim: int

    def embed(self, texts: Sequence[str], *, query: bool = False) -> list[list[float]]: ...


class HashEmbedder:
    """Feature hashing of word unigrams + bigrams + char trigrams, L2-normalized (384-d)."""

    name = "hash-384"
    dim = 384

    def embed(self, texts: Sequence[str], *, query: bool = False) -> list[list[float]]:
        return [self._one(t) for t in texts]

    def _one(self, text: str) -> list[float]:
        v = [0.0] * self.dim
        words = re.findall(r"\w+", text.lower())
        feats = words + [f"{a}_{b}" for a, b in itertools.pairwise(words)]
        feats += [w[i : i + 3] for w in words for i in range(max(1, len(w) - 2))]
        for f in feats:
            h = int.from_bytes(hashlib.md5(f.encode()).digest()[:8], "little")
            v[h % self.dim] += 1.0 if (h >> 63) & 1 else -1.0
        n = math.sqrt(sum(x * x for x in v)) or 1.0
        return [x / n for x in v]


class STEmbedder:
    """sentence-transformers bge-small-en-v1.5 on CPU (query prefix per bge-v1.5 convention)."""

    def __init__(self, model: str, device: str, query_prefix: str) -> None:
        from sentence_transformers import SentenceTransformer

        self._m = SentenceTransformer(model, device=device)
        self.name = model
        self.dim = int(self._m.get_sentence_embedding_dimension() or 384)
        self.prefix = query_prefix

    def embed(self, texts: Sequence[str], *, query: bool = False) -> list[list[float]]:
        items = [self.prefix + t for t in texts] if query else list(texts)
        vecs = self._m.encode(
            items, normalize_embeddings=True, batch_size=32, show_progress_bar=False
        )
        return [list(map(float, v)) for v in vecs]


@lru_cache(maxsize=4)
def _st(model: str, device: str, prefix: str) -> STEmbedder:
    return STEmbedder(model, device, prefix)


def get_embedder(settings: Settings) -> Embedder:
    if settings.embed_backend == "hash":
        if settings.strict_backends:
            raise BackendUnavailable("strict_backends is on but EMBED_BACKEND=hash")
        return HashEmbedder()
    try:
        return _st(settings.embed_model, settings.torch_device, settings.embed_query_prefix)
    except Exception as exc:  # model not downloaded and no network
        if settings.strict_backends:
            raise BackendUnavailable(
                f"embedding model {settings.embed_model!r} failed to load ({exc!r}); "
                "refusing the hashing fallback (strict_backends)"
            ) from exc
        LOG.warning("embedding model unavailable (%s); falling back to hashing embedder", exc)
        return HashEmbedder()


class DenseIndex:
    """One persistent Chroma collection for all namespaces; ids are ``<ns>:<node_id>`` and every
    query and delete is filtered by namespace metadata."""

    def __init__(self, path: Path, embedder: Embedder) -> None:
        import chromadb
        from chromadb.config import Settings as ChromaSettings

        self.embedder = embedder
        path.mkdir(parents=True, exist_ok=True)
        self._client = chromadb.PersistentClient(
            path=str(path), settings=ChromaSettings(anonymized_telemetry=False)
        )
        name = f"{COLLECTION}-{re.sub(r'[^a-z0-9]+', '-', embedder.name.lower())}"[:60]
        self._col = self._client.get_or_create_collection(
            name, metadata={"hnsw:space": "cosine"}, embedding_function=None
        )
        self._lock = threading.Lock()
        self.last_where: dict[str, Any] | None = None  # asserted by the isolation test

    @staticmethod
    def _cid(ns: str, node_id: str) -> str:
        return f"{ns}:{node_id}"

    def upsert(self, ns: str, docs: Sequence[Doc]) -> None:
        if not docs:
            return
        embs = self.embedder.embed([d.text for d in docs])
        with self._lock:
            self._col.upsert(
                ids=[self._cid(ns, d.node_id) for d in docs],
                embeddings=embs,  # type: ignore[arg-type]
                documents=[d.text for d in docs],
                metadatas=[
                    {"ns": ns, "kind": d.kind, "id": d.node_id, "trust": d.trust} for d in docs
                ],
            )

    def query(self, ns: str, text: str, k: int) -> list[tuple[str, float]]:
        """``[(node_id, cosine_similarity)]`` within one namespace."""
        if not text.strip():
            return []
        where: dict[str, Any] = {"ns": ns}
        self.last_where = where
        emb = self.embedder.embed([text], query=True)[0]
        with self._lock:
            n = self._col.count()
            if n == 0:
                return []
            res = self._col.query(query_embeddings=[emb], n_results=min(k, n), where=where)  # type: ignore[arg-type]
        ids = (res.get("ids") or [[]])[0]
        dists = (res.get("distances") or [[]])[0]
        metas = (res.get("metadatas") or [[]])[0]
        out = []
        for _cid, dist, meta in zip(ids, dists, metas, strict=False):
            if meta and meta.get("ns") == ns:  # belt and braces
                out.append((str(meta["id"]), 1.0 - float(dist)))
        return out

    def delete(self, ns: str, node_ids: Sequence[str]) -> None:
        if not node_ids:
            return
        with self._lock:
            self._col.delete(ids=[self._cid(ns, i) for i in node_ids])

    def delete_namespace(self, ns: str) -> None:
        with self._lock:
            self._col.delete(where={"ns": ns})

    def count(self, ns: str) -> int:
        with self._lock:
            got = self._col.get(where={"ns": ns}, include=[])
        return len(got.get("ids") or [])

    def documents(self, ns: str) -> list[str]:
        with self._lock:
            got = self._col.get(where={"ns": ns}, include=["documents"])
        return [d for d in (got.get("documents") or []) if d]
