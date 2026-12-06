"""Benchmark pipeline smoke with FakeLLM (docs/10 §6): ingest → answer → judge → report."""

from __future__ import annotations

import json

from eval import run_eval
from eval.judge_prompts import judge_prompt, parse_verdict


def test_smoke_pipeline(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(run_eval, "RESULTS", tmp_path)
    assert run_eval.smoke(6, fake=True) == 0
    data = json.loads((tmp_path / "smoke.json").read_text())
    assert data["n_answers"] == 18 and data["citations_unresolved"] == 0


def test_answer_cache_is_reused(tmp_path, settings) -> None:
    s = run_eval.eval_settings(settings, tmp_path)
    e = run_eval.engine(s)
    qs = run_eval.load_scam()[:2]
    run_eval.ingest(e, qs)
    out = tmp_path / "a.jsonl"
    first = run_eval.answer(e, s, qs, ["engram"], [], out_path=out)
    lines = out.read_text().count("\n")
    again = run_eval.answer(e, s, qs, ["engram"], [], out_path=out)
    assert [r["key"] for r in first] == [r["key"] for r in again]
    assert out.read_text().count("\n") == lines  # nothing recomputed


def test_judge_prompts_are_the_official_templates() -> None:
    p = judge_prompt("knowledge-update", "Q?", "A", "resp", abstention=False)
    assert "updated answer is the required answer" in p
    assert "unanswerable question" in judge_prompt("multi-session", "Q", "A", "r", True)
    assert parse_verdict("Yes.") is True and parse_verdict("no") is False
    assert parse_verdict("maybe") is None


def test_fairness_rule() -> None:
    from engram.config import Settings

    ok = Settings(
        _env_file=None,
        answer_model="qwen2.5-7b-instruct",
        judge_model="meta-llama-3.1-8b-instruct",
        fake_llm=False,
    )
    run_eval.check_fairness(ok)
    bad = ok.model_copy(update={"judge_model": "qwen2.5-14b-instruct"})
    try:
        run_eval.check_fairness(bad)
        raise AssertionError("same-family judge must be rejected")
    except SystemExit:
        pass


def test_answer_rows_store_the_evidence_sent_to_the_answerer(tmp_path, settings) -> None:
    s = run_eval.eval_settings(settings, tmp_path)
    e = run_eval.engine(s)
    qs = run_eval.load_scam()[:2]
    run_eval.ingest(e, qs)
    rows = run_eval.answer(e, s, qs, ["engram", "rag"], [], out_path=tmp_path / "a.jsonl")
    eng = next(r for r in rows if r["system"] == "engram" and not r["abstained"])
    assert eng["evidence"] and {"ref_id", "node_id", "text", "tokens", "score"} <= set(
        eng["evidence"][0]
    )
    assert eng["plan"] and any(t["stage"] == "sufficiency" for t in eng["trace"])
    assert eng["candidates"] and {"node_id", "rerank", "score"} <= set(eng["candidates"][0])
    # the cited ids are all in the evidence that was sent
    refs = {ev["ref_id"] for ev in eng["evidence"]}
    assert set(eng["citations"]) <= refs
    assert all("evidence" in r and "ask_id" in r for r in rows)


def test_answer_qids_filter_and_out_path(tmp_path, monkeypatch) -> None:
    orig = run_eval.eval_settings  # default root is bound at import: point it at tmp instead
    monkeypatch.setattr(run_eval, "eval_settings", lambda base=None: orig(base, tmp_path))
    monkeypatch.setenv("FAKE_LLM", "1")
    monkeypatch.setenv("EMBED_BACKEND", "hash")
    monkeypatch.setenv("RERANK_BACKEND", "lexical")
    out = tmp_path / "debug.jsonl"
    rc = run_eval.main(["answer", "--systems", "engram", "--qids", "nope", "--out", str(out)])
    assert rc == 1 and not out.exists()
