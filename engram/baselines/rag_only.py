"""RAG-only baseline: BM25 + dense -> RRF -> rerank over raw chunks (docs/08 §1).

Raw sessions (the stored, redacted episodes) are chunked turn-aligned at ~400 tokens with
~60 tokens of overlap. No extracted facts, no graph, no supersession, no time filter — this is
the "naive RAG" the claim is measured against. Every turn inside a chunk keeps its ``[ep_…]``
tag so answers can cite real episodes.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING

from engram.baselines.common import answer_with_evidence
from engram.extract.lmstudio import count_tokens
from engram.graph.store import Store
from engram.guardrails.injection import indexable
from engram.models import AskResult, EvidenceItem, Meter
from engram.retrieve.bm25 import BM25Index
from engram.retrieve.corpus import Doc
from engram.retrieve.fusion import rrf
from engram.retrieve.rerank import pack

if TYPE_CHECKING:
    from engram.api import Engram

CHUNK_TOKENS = 400
OVERLAP_TOKENS = 60


@dataclass
class Chunk:
    id: str
    text: str
    episode_ids: list[str]


def build_chunks(
    store: Store, ns: str, chunk_tokens: int = CHUNK_TOKENS, overlap_tokens: int = OVERLAP_TOKENS
) -> list[Chunk]:
    by_src: dict[str, list] = {}
    for ep in store.list_episodes(ns):
        by_src.setdefault(ep.source_id, []).append(ep)
    out: list[Chunk] = []
    for src in sorted(by_src):
        eps = sorted(by_src[src], key=lambda e: (e.turn_index or 0, e.occurred_at))
        lines = []
        for e in eps:
            body = indexable(e.text_redacted)
            if body:
                date = e.occurred_at.date().isoformat()
                lines.append(
                    (
                        e.id,
                        f"[{e.id}] ({date}) {e.speaker or e.source_type.value}: {body}",
                        count_tokens(body) + 8,
                    )
                )
        i = 0
        while i < len(lines):
            j, used = i, 0
            while j < len(lines) and (used + lines[j][2] <= chunk_tokens or j == i):
                used += lines[j][2]
                j += 1
            seg = lines[i:j]
            out.append(
                Chunk(
                    id=f"ck_{seg[0][0][3:]}_{len(out)}",
                    text="\n".join(x[1] for x in seg),
                    episode_ids=[x[0] for x in seg],
                )
            )
            if j >= len(lines):
                break
            back, k = 0, j
            while k - 1 > i and back + lines[k - 1][2] <= overlap_tokens:
                k -= 1
                back += lines[k][2]
            i = max(k, i + 1)
    return out


class _Cache:
    def __init__(self) -> None:
        self.wc: dict[str, int] = {}
        self.chunks: dict[str, list[Chunk]] = {}
        self.bm25: dict[str, BM25Index] = {}


def _state(engram: Engram, ns: str) -> tuple[list[Chunk], BM25Index, str]:
    cache: _Cache = engram.__dict__.setdefault("_rag_cache", _Cache())
    wc = engram.store.write_counter(ns)
    key = f"rag-{ns}"[:64]
    if cache.wc.get(ns) != wc:
        chunks = build_chunks(engram.store, ns)
        docs = [Doc(c.id, "episode", c.text, c.episode_ids, None, None, 1) for c in chunks]
        cache.chunks[ns], cache.bm25[ns], cache.wc[ns] = chunks, BM25Index(docs), wc
        try:
            engram.indexes.dense.delete_namespace(key)
            for i in range(0, len(docs), 128):
                engram.indexes.dense.upsert(key, docs[i : i + 128])
        except Exception:  # dense is optional for the baseline; BM25 still works
            if engram.settings.strict_backends:  # eval: never silently drop dense retrieval
                raise
    return cache.chunks[ns], cache.bm25[ns], key


def answer(engram: Engram, ns: str, question: str, *, as_of: datetime) -> AskResult:
    t0 = time.perf_counter()
    s = engram.settings
    meter = Meter()
    chunks, bm25, key = _state(engram, ns)
    by_id = {c.id: c for c in chunks}
    b = [d.node_id for d, _ in bm25.search(question, s.bm25_top_k)]
    try:
        dn = [i for i, _ in engram.indexes.dense.query(key, question, s.dense_top_k) if i in by_id]
    except Exception:
        if s.strict_backends:
            raise
        dn = []
    fused = rrf([b, dn], k=s.rrf_k)[: s.rerank_top_n]
    meter.stages["retrieve"] = int((time.perf_counter() - t0) * 1000)
    tr = time.perf_counter()
    texts = [by_id[i].text for i, _ in fused]
    scores = engram.reranker.score(question, texts) if texts else []
    ranked = sorted(zip([i for i, _ in fused], scores, strict=True), key=lambda x: -x[1])
    meter.stages["rerank"] = int((time.perf_counter() - tr) * 1000)
    packed = pack([(i, by_id[i].text, sc) for i, sc in ranked], s.max_evidence_tokens)
    evidence = [
        EvidenceItem(ref_id=ep, node_id=ep, text=line, tokens=count_tokens(line), score=sc)
        for cid, _, sc, _ in packed
        for ep, line in zip(by_id[cid].episode_ids, by_id[cid].text.split("\n"), strict=False)
    ]
    # dedupe turns shared by overlapping chunks, keep first (highest-ranked) occurrence
    seen: set[str] = set()
    unique: list[EvidenceItem] = []
    for e in evidence:
        if e.ref_id not in seen:
            seen.add(e.ref_id)
            unique.append(e)
    evidence = unique
    return answer_with_evidence(engram, ns, question, evidence, as_of, meter, t0, "rag_only")
