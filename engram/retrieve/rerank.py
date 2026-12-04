"""Cross-encoder rerank (bge-reranker-base, CPU) + score blending + evidence packing.

Spec: docs/16 §5. Final score = 0.7·rerank + 0.2·ppr + 0.1·rrf (graph/both modes), rerank only
for rag mode, 0.6·ppr + 0.4·rrf for the ``no_rerank`` ablation. Evidence is packed in score order
until ``max_evidence_tokens`` (approximate cl100k counts).
"""

from __future__ import annotations

import logging
import math
import re
from collections.abc import Sequence
from functools import lru_cache
from typing import Protocol

from engram.config import Settings
from engram.errors import BackendUnavailable
from engram.extract.lmstudio import count_tokens
from engram.models import Candidate

LOG = logging.getLogger("engram.rerank")


class Reranker(Protocol):
    name: str

    def score(self, question: str, texts: Sequence[str]) -> list[float]: ...


_W = re.compile(r"\w+")
_STOP = frozenset(
    [
        "a",
        "an",
        "the",
        "is",
        "are",
        "was",
        "were",
        "be",
        "to",
        "of",
        "in",
        "on",
        "for",
        "and",
        "or",
        "what",
        "who",
        "which",
        "when",
        "how",
        "did",
        "does",
        "do",
        "has",
        "have",
        "had",
        "i",
        "me",
        "my",
        "you",
        "your",
        "it",
        "this",
        "that",
        "so",
        "far",
    ]
)


class LexicalReranker:
    """Token-overlap scorer in [0, 1] (tests / CI / offline). Not a cross-encoder."""

    name = "lexical"

    def score(self, question: str, texts: Sequence[str]) -> list[float]:
        q = {w for w in _W.findall(question.lower()) if w not in _STOP}
        out = []
        for t in texts:
            words = {w for w in _W.findall(t.lower()) if w not in _STOP}
            if not q or not words:
                out.append(0.0)
                continue
            inter = len(q & words)
            prec, rec = inter / len(words), inter / len(q)
            out.append(0.0 if inter == 0 else 2 * prec * rec / (prec + rec))
        return out


class CrossEncoderReranker:
    def __init__(self, model: str, device: str, batch: int) -> None:
        from sentence_transformers import CrossEncoder

        self._m = CrossEncoder(model, device=device)
        self.name = model
        self.batch = batch

    def score(self, question: str, texts: Sequence[str]) -> list[float]:
        if not texts:
            return []
        logits = self._m.predict(
            [(question, t) for t in texts], batch_size=self.batch, show_progress_bar=False
        )
        return [1.0 / (1.0 + math.exp(-float(x))) for x in logits]  # sigmoid → [0, 1]


@lru_cache(maxsize=2)
def _ce(model: str, device: str, batch: int) -> CrossEncoderReranker:
    return CrossEncoderReranker(model, device, batch)


def get_reranker(settings: Settings) -> Reranker:
    if settings.rerank_backend == "lexical":
        if settings.strict_backends:
            raise BackendUnavailable("strict_backends is on but RERANK_BACKEND=lexical")
        return LexicalReranker()
    try:
        return _ce(settings.rerank_model, settings.torch_device, settings.rerank_batch)
    except Exception as exc:
        if settings.strict_backends:
            raise BackendUnavailable(
                f"reranker {settings.rerank_model!r} failed to load ({exc!r}); "
                "refusing the lexical fallback (strict_backends)"
            ) from exc
        LOG.warning("reranker unavailable (%s); using lexical scorer", exc)
        return LexicalReranker()


def _norm(xs: list[float]) -> list[float]:
    top = max(xs) if xs else 0.0
    return [x / top if top > 0 else 0.0 for x in xs]


def blend(cands: list[Candidate], settings: Settings, *, mode: str, use_rerank: bool) -> None:
    """Set ``Candidate.score`` in place."""
    ppr = _norm([c.ppr for c in cands])
    rrf = _norm([c.rrf for c in cands])
    for c, p, r in zip(cands, ppr, rrf, strict=True):
        if not use_rerank:
            c.score = 0.6 * p + 0.4 * r
        elif mode == "rag":
            c.score = c.rerank
        else:
            c.score = (
                settings.blend_rerank * c.rerank + settings.blend_ppr * p + settings.blend_rrf * r
            )


def rerank(question: str, cands: list[Candidate], reranker: Reranker, top_n: int) -> None:
    """Score up to ``top_n`` candidates (highest prior first) with the cross-encoder."""
    pool = sorted(cands, key=lambda c: (-(c.ppr + c.rrf), c.node_id))[:top_n]
    scores = reranker.score(question, [c.text for c in pool])
    for c, s in zip(pool, scores, strict=True):
        c.rerank = s


def pack(items: Sequence[tuple[str, str, float]], budget: int) -> list[tuple[str, str, float, int]]:
    """Greedy packing of ``(key, text, score)`` in order until ``budget`` tokens."""
    out, used = [], 0
    for key, text, score in items:
        t = count_tokens(text) + 2
        if used + t > budget:
            continue
        out.append((key, text, score, t))
        used += t
    return out
