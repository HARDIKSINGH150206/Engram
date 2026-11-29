"""Ops scripts: throughput projection math and the synthetic-data scan (docs/07 H0.8, 11 §7)."""

import subprocess

import pytest

from scripts.bench_lmstudio import project


def test_projection_formula() -> None:
    # 3.6M prompt tokens at 1,000 tok/s = 1 h; 36k episodes × 120 out tokens at 1,200 tok/s = 1 h
    assert project(3_600_000, 36_000, 1000.0, 1200.0) == pytest.approx(2.0)


def test_scan_names_is_clean() -> None:
    r = subprocess.run(["bash", "scripts/scan_names.sh"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout
