"""Bootstrap CI vs a known binomial case (docs/08 §5)."""

import math

import pytest

from eval.stats import bootstrap_ci, median_p90, paired_diff_ci


def test_bootstrap_matches_normal_approximation() -> None:
    p, n = 0.6, 400
    values = [1.0] * int(p * n) + [0.0] * int((1 - p) * n)
    ci = bootstrap_ci(values)
    se = math.sqrt(p * (1 - p) / n)
    assert ci.mean == pytest.approx(p)
    assert ci.lo == pytest.approx(p - 1.96 * se, abs=0.01)
    assert ci.hi == pytest.approx(p + 1.96 * se, abs=0.01)


def test_deterministic_with_seed() -> None:
    v = [1, 0, 1, 1, 0, 1, 0, 0, 1, 1]
    assert bootstrap_ci(v) == bootstrap_ci(v)


def test_paired_difference() -> None:
    a = [1.0] * 70 + [0.0] * 30
    b = [1.0] * 50 + [0.0] * 50
    d = paired_diff_ci(a, b)
    assert d.mean == pytest.approx(0.2) and d.excludes_zero
    same = paired_diff_ci(a, a)
    assert same.mean == 0 and same.lo == 0 and same.hi == 0 and not same.excludes_zero
    with pytest.raises(ValueError):
        paired_diff_ci([1, 0], [1])


def test_empty_and_percentiles() -> None:
    assert bootstrap_ci([]).n == 0
    med, p90 = median_p90([1, 2, 3, 4, 5, 6, 7, 8, 9, 10])
    assert med == 5.5 and p90 == pytest.approx(9.1)
    assert bootstrap_ci([0.5] * 10).fmt() == "50.0 [50.0, 50.0]"
