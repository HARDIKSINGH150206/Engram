"""Bootstrap CIs (10,000 resamples, percentile, paired differences). Spec: docs/08 §5.

Questions are resampled with replacement (``BOOTSTRAP_SEED=7``). For the paired difference
Engram - RAG-only, both systems are evaluated on the *same* resampled question ids. A difference
is called significant only if the paired CI excludes 0.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

BOOTSTRAP_SEED = 7
RESAMPLES = 10_000


@dataclass(frozen=True)
class CI:
    mean: float
    lo: float
    hi: float
    n: int

    @property
    def excludes_zero(self) -> bool:
        return self.lo > 0 or self.hi < 0

    def fmt(self, pct: bool = True) -> str:
        k = 100.0 if pct else 1.0
        return f"{self.mean * k:.1f} [{self.lo * k:.1f}, {self.hi * k:.1f}]"


def bootstrap_ci(
    values: Sequence[float],
    *,
    resamples: int = RESAMPLES,
    seed: int = BOOTSTRAP_SEED,
    alpha: float = 0.05,
) -> CI:
    x = np.asarray(values, dtype=float)
    if x.size == 0:
        return CI(float("nan"), float("nan"), float("nan"), 0)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, x.size, size=(resamples, x.size))
    means = x[idx].mean(axis=1)
    lo, hi = np.quantile(means, [alpha / 2, 1 - alpha / 2])
    return CI(float(x.mean()), float(lo), float(hi), int(x.size))


def paired_diff_ci(
    a: Sequence[float],
    b: Sequence[float],
    *,
    resamples: int = RESAMPLES,
    seed: int = BOOTSTRAP_SEED,
    alpha: float = 0.05,
) -> CI:
    """CI of mean(a) - mean(b) with a and b aligned per question."""
    xa, xb = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    if xa.shape != xb.shape:
        raise ValueError("paired samples must be aligned (same questions, same order)")
    if xa.size == 0:
        return CI(float("nan"), float("nan"), float("nan"), 0)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, xa.size, size=(resamples, xa.size))
    diffs = xa[idx].mean(axis=1) - xb[idx].mean(axis=1)
    lo, hi = np.quantile(diffs, [alpha / 2, 1 - alpha / 2])
    return CI(float(xa.mean() - xb.mean()), float(lo), float(hi), int(xa.size))


def median_p90(values: Sequence[float]) -> tuple[float, float]:
    x = np.asarray(values, dtype=float)
    if x.size == 0:
        return float("nan"), float("nan")
    return float(np.median(x)), float(np.quantile(x, 0.9))
