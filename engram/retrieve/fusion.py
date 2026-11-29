"""Reciprocal Rank Fusion, k=60.

Spec: docs/16 §3: ``score = Σ 1/(k + rank)`` with 1-based ranks.
"""

from __future__ import annotations

from collections.abc import Sequence


def rrf(rankings: Sequence[Sequence[str]], k: int = 60) -> list[tuple[str, float]]:
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, item in enumerate(ranking, start=1):
            scores[item] = scores.get(item, 0.0) + 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda x: (-x[1], x[0]))


def normalize(values: dict[str, float]) -> dict[str, float]:
    """Divide by the max (docs/16 §3 step 4: seed weight = rrf_score / max_rrf)."""
    if not values:
        return {}
    top = max(values.values())
    return {k: (v / top if top > 0 else 0.0) for k, v in values.items()}
