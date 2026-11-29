"""BM25 index over fact sentences + episode chunks, per namespace.

Spec: docs/16 §3. ``rank_bm25.BM25Okapi``, lowercase word tokens, stopwords kept (short queries
need them). Indexes are rebuilt lazily when the namespace's write counter changes ("BM25 dirty"
flag, docs/17 §7); per-namespace corpora are small.
"""

from __future__ import annotations

import re
import threading

from rank_bm25 import BM25Okapi

from engram.graph.store import Store
from engram.retrieve.corpus import Doc, all_docs

_TOKEN = re.compile(r"[a-z0-9@._+-]+|[^\W\d_]+", re.I)


def tokenize(text: str) -> list[str]:
    return [t.lower().strip("._-") for t in _TOKEN.findall(text) if t.strip("._-")]


class BM25Index:
    def __init__(self, docs: list[Doc]) -> None:
        self.docs = docs
        self._tokens = [tokenize(d.text) for d in docs]
        self._bm25 = BM25Okapi(self._tokens) if docs else None

    def search(self, query: str, k: int) -> list[tuple[Doc, float]]:
        if self._bm25 is None:
            return []
        q = tokenize(query)
        if not q:
            return []
        scores = self._bm25.get_scores(q)
        qs = set(q)
        ranked = sorted(
            (
                (d, float(s))
                for d, s, toks in zip(self.docs, scores, self._tokens, strict=True)
                if qs & set(toks)
            ),
            key=lambda x: (-x[1], x[0].node_id),
        )
        return ranked[:k]


class BM25Cache:
    """One index per namespace, invalidated by the store's write counter."""

    def __init__(self, store: Store) -> None:
        self.store = store
        self._cache: dict[str, tuple[int, BM25Index]] = {}
        self._lock = threading.Lock()

    def get(self, ns: str) -> BM25Index:
        wc = self.store.write_counter(ns)
        with self._lock:
            hit = self._cache.get(ns)
            if hit and hit[0] == wc:
                return hit[1]
        idx = BM25Index(all_docs(self.store, ns))
        with self._lock:
            self._cache[ns] = (wc, idx)
        return idx

    def invalidate(self, ns: str) -> None:
        with self._lock:
            self._cache.pop(ns, None)
