"""Sufficiency gate variants (docs/16 §6, ADR-0032): rule_only (default), llm_check, fail_open.

A multi-hop question (plan.hops == 2) with an LLM gate that always says "not sufficient".
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any

import pytest

from engram.api import Engram
from engram.config import Settings

NS = "scamshield"
Q = "Which phone number did the person who claimed to be from the Cyber Cell use?"


@pytest.fixture
def make(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    opened: list[Engram] = []

    def _make(mode: str, **extra: Any) -> tuple[Engram, list[str]]:
        upd = {"user_aliases": "Asha", "sufficiency_mode": mode, **extra}
        s = settings.model_copy(update=upd)
        e = Engram(s)
        opened.append(e)
        for d in (1, 2, 3):
            e.ingest_jsonl(f"data/scam_chats/day{d}.jsonl", namespace=NS)
        real = e.llm.chat
        tasks: list[str] = []

        def chat(messages: list[dict[str, str]], *, task: str, **kw: Any) -> Any:
            tasks.append(task)
            resp = real(messages, task=task, **kw)
            if task == "sufficiency":
                resp.text = json.dumps({"sufficient": False, "missing": "the caller's number"})
            return resp

        monkeypatch.setattr(e.llm, "chat", chat)
        return e, tasks

    yield _make
    for e in opened:
        e.close()


def _sufficiency(res_trace: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [t["details"] for t in res_trace if t["stage"] == "sufficiency"]


def _trace_ns(e: Engram, res: Any, ns: str) -> list[dict[str, Any]]:
    return e.store.get_ask(ns, res.ask_id)["payload"]["trace"]


def _trace(e: Engram, res: Any) -> list[dict[str, Any]]:
    return _trace_ns(e, res, NS)


def test_llm_check_abstains_when_the_llm_gate_says_no_twice(make: Any) -> None:
    e, tasks = make("llm_check")
    res = e.ask(Q, namespace=NS)
    assert res.abstained and res.abstain_reason == "insufficient_evidence"
    assert tasks.count("sufficiency") == 2 and "answer" not in tasks
    first = _sufficiency(_trace(e, res))[0]
    # the reason is logged: mode, the model's "missing" text and its raw reply
    assert first["mode"] == "llm_check" and first["missing"] == "the caller's number"
    assert '"sufficient": false' in first["raw"] and first["fail_open"] is False


def test_rule_only_skips_the_llm_when_the_rule_gate_passes(make: Any) -> None:
    e, tasks = make("rule_only", suff_min_score=0.0)  # the (lexical) test reranker scores ~0.33
    res = e.ask(Q, namespace=NS)
    assert not res.abstained and "answer" in tasks
    assert "sufficiency" not in tasks  # the rule gate passed on the first pass


def test_fail_open_answers_after_the_rewrite_instead_of_abstaining(make: Any) -> None:
    e, tasks = make("fail_open")
    res = e.ask(Q, namespace=NS)
    assert not res.abstained and "answer" in tasks
    assert tasks.count("sufficiency") == 2  # still asked, still said no, twice
    last = _sufficiency(_trace(e, res))[-1]
    assert last["fail_open"] is True
    assert any("fail-open" in w for w in res.warnings)


def test_rule_only_still_asks_the_llm_when_the_rule_gate_fails(make: Any) -> None:
    e, tasks = make("rule_only", suff_min_score=0.99)
    res = e.ask(Q, namespace=NS)
    assert res.abstained and tasks.count("sufficiency") == 2


def test_fail_open_needs_evidence(make: Any) -> None:
    e, tasks = make("fail_open")
    res = e.ask(Q, namespace="nothing_here")  # no episodes -> no evidence
    assert res.abstained and "answer" not in tasks
    assert all(not t["fail_open"] for t in _sufficiency(_trace_ns(e, res, "nothing_here")))


def test_rule_only_is_the_default_mode() -> None:
    assert Settings(_env_file=None).sufficiency_mode == "rule_only"
