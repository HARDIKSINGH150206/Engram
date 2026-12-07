"""Index manager: BM25 (lazy, per namespace) + Chroma dense, kept in sync with SQLite.

Spec: docs/16 §3, docs/17 §7 (post-commit side effects). Both indexes are derived and can be
rebuilt from SQLite at any time (``python -m engram reindex``).
"""

from __future__ import annotations

import logging
from collections.abc import Iterable
from dataclasses import dataclass

from engram.config import Settings
from engram.graph.store import Store
from engram.retrieve.bm25 import BM25Cache
from engram.retrieve.corpus import Doc, all_docs, episode_docs, fact_docs
from engram.retrieve.dense import DenseIndex, get_embedder
from engram.retrieve.fusion import rrf

LOG = logging.getLogger("engram.indexes")


@dataclass
class Hit:
    node_id: str
    kind: str
    rrf: float
    bm25_rank: int | None
    dense_rank: int | None


class Indexes:
    def __init__(self, store: Store, settings: Settings) -> None:
        self.store = store
        self.settings = settings
        self.bm25 = BM25Cache(store)
        self._dense: DenseIndex | None = None

    @property
    def dense(self) -> DenseIndex:
        if self._dense is None:
            self._dense = DenseIndex(self.settings.chroma_dir, get_embedder(self.settings))
        return self._dense

    # ------------------------------------------------------------------ write side
    def upsert_nodes(self, ns: str, fact_ids: Iterable[str], episode_ids: Iterable[str]) -> None:
        facts = self.store.list_facts(ns, ids=list(fact_ids))
        eps = self.store.list_episodes(ns, ids=list(episode_ids))
        docs: list[Doc] = fact_docs(self.store, ns, facts) + episode_docs(self.store, ns, eps)
        # facts whose status changed (e.g. superseded) are re-upserted with their new text
        self.dense.upsert(ns, docs)
        stale = [f.id for f in facts if f.id not in {d.node_id for d in docs}]
        self.dense.delete(ns, stale)
        self.bm25.invalidate(ns)

    def delete_nodes(self, ns: str, node_ids: Iterable[str]) -> None:
        self.dense.delete(ns, list(node_ids))
        self.bm25.invalidate(ns)

    def reindex(self, ns: str) -> int:
        self.dense.delete_namespace(ns)
        docs = all_docs(self.store, ns)
        for i in range(0, len(docs), 128):
            self.dense.upsert(ns, docs[i : i + 128])
        self.bm25.invalidate(ns)
        return len(docs)

    # ------------------------------------------------------------------ read side
    def hybrid(
        self, ns: str, query: str, *, k: int | None = None, use_dense: bool = True
    ) -> list[Hit]:
        """BM25 top-k + dense top-k over facts and episodes, fused with RRF (docs/16 §3)."""
        kb = k or self.settings.bm25_top_k
        kd = k or self.settings.dense_top_k
        idx = self.bm25.get(ns)
        kinds = {d.node_id: d.kind for d in idx.docs}
        b = [d.node_id for d, _ in idx.search(query, kb)]
        dn: list[str] = []
        if use_dense:
            try:
                dn = [i for i, _ in self.dense.query(ns, query, kd) if i in kinds]
            except Exception as exc:  # derived index: degrade to BM25 rather than fail
                if self.settings.strict_backends:  # eval: never silently drop dense retrieval
                    raise
                LOG.warning("dense query failed (%s); BM25 only", exc)
        fused = rrf([b, dn], k=self.settings.rrf_k)
        brank = {n: i + 1 for i, n in enumerate(b)}
        drank = {n: i + 1 for i, n in enumerate(dn)}
        return [Hit(n, kinds.get(n, "episode"), s, brank.get(n), drank.get(n)) for n, s in fused]
