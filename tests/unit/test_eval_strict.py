"""eval/run_eval.py and `make ablate` refuse to run on hashing / lexical fallback backends."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from engram.config import Settings
from engram.retrieve import dense, rerank
from eval import run_eval
from eval.eval_data import EvalQuestion

REAL = {"embed_backend": "st", "rerank_backend": "cross_encoder"}  # tests default to hash/lexical
ABLATE = ["answer", "--systems", "engram", "--ablations", "no_graph,no_rerank,no_supersession"]


def _broken(*_a: object, **_k: object) -> None:
    raise OSError("model not found")


def _no_engine(_s: Settings) -> None:
    raise AssertionError("the engine must not be built when a backend is missing")


@pytest.fixture
def strict_run(monkeypatch: pytest.MonkeyPatch) -> None:
    """run_eval with live (non-fake) settings, but no LM Studio, judge or engine needed."""
    s = run_eval.eval_settings(Settings(fake_llm=False, **REAL))
    monkeypatch.setattr(run_eval, "eval_settings", lambda: s)
    monkeypatch.setattr(run_eval, "configure_logging", lambda _s: None)
    monkeypatch.setattr(run_eval, "check_fairness", lambda _s: None)
    monkeypatch.setattr(run_eval, "engine", _no_engine)


def test_eval_settings_are_strict_unless_fake() -> None:
    assert run_eval.eval_settings(Settings(fake_llm=False)).strict_backends
    assert not run_eval.eval_settings(Settings(fake_llm=True)).strict_backends


@pytest.mark.parametrize("argv", [["answer"], ABLATE, ["reindex"], ["ingest"]])
@pytest.mark.parametrize("broken", ["embedder", "reranker"])
def test_fallback_backend_fails_loudly(
    strict_run: None,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    argv: list[str],
    broken: str,
) -> None:
    if broken == "embedder":
        monkeypatch.setattr(dense, "_st", _broken)
        monkeypatch.setattr(rerank, "_ce", lambda *a: rerank.LexicalReranker())  # loads fine
    else:
        monkeypatch.setattr(dense, "_st", lambda *a: dense.HashEmbedder())  # loads fine
        monkeypatch.setattr(rerank, "_ce", _broken)
    assert run_eval.main(argv) == 2
    err = capsys.readouterr().err
    assert f"run_eval {argv[0]}: ERROR" in err and "model not found" in err
    assert "real embedder and reranker" in err


def test_preflight_rejects_a_stand_in_that_loads(strict_run: None) -> None:
    # even if a loader "succeeds" with a stand-in, the names give it away
    s = run_eval.eval_settings()
    with pytest.raises(run_eval.BackendUnavailable):
        run_eval.preflight_backends(s.model_copy(update={"embed_backend": "hash"}))


def _q(ns: str) -> EvalQuestion:
    return EvalQuestion("q1", ns, "q?", "a", "c", datetime(2025, 1, 1, tzinfo=UTC), "scam")


def test_answer_cache_key_depends_on_backends() -> None:
    s = run_eval.eval_settings(Settings(fake_llm=False, **REAL))
    lenient = s.model_copy(update={"strict_backends": False})
    other = s.model_copy(update={"embed_model": "some/other-embedder"})
    keys = {run_eval.answer_key("engram", "full", _q("scam_main"), x) for x in (s, lenient, other)}
    assert len(keys) == 3


def test_reindex_covers_ablation_namespaces() -> None:
    existing = ["lme_a", "scam_main", "scam_main__notrust", "scam_v01", "unrelated"]
    assert run_eval.reindex_namespaces(existing, [_q("scam_main"), _q("lme_a")]) == [
        "lme_a",
        "scam_main",
        "scam_main__notrust",
    ]
