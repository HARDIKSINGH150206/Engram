"""Judge: forced JSON verdict, retry, and unparsed output = error (never "incorrect")."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from engram.config import Settings
from eval import judge_prompts, run_eval


@pytest.mark.parametrize(
    ("text", "want"),
    [
        ('{"verdict": "yes"}', True),
        ('{"verdict": "No"}', False),
        ("Yes.", True),
        ("no", False),
        ('{"name": "get_upi_id", "parameters": {}}', None),  # the Llama tool-call output
        ('{"name": "is_unanswerable",', None),
        ('{"verdict": "maybe"}', None),
        ("maybe", None),
        ("", None),
    ],
)
def test_parse_verdict(text: str, want: bool | None) -> None:
    assert judge_prompts.parse_verdict(text) is want


class _LLM:
    def __init__(self, replies: list[str]) -> None:
        self.replies, self.calls = replies, []

    def chat(self, messages: list[dict[str, str]], **kw: Any) -> Any:
        self.calls.append((messages, kw))
        return SimpleNamespace(text=self.replies[min(len(self.calls), len(self.replies)) - 1])


def _row(key: str = "a1", answer: str = "It is 42.") -> dict[str, Any]:
    return {
        "key": key,
        "question": "Q?",
        "answer": answer,
        "gold": "42",
        "category": "single-session-user",
        "abstention_q": False,
    }


def _run(tmp: Path, replies: list[str], rows: list[dict[str, Any]]) -> tuple[Any, Any]:
    llm = _LLM(replies)
    s = Settings(judge_model="meta-llama-3.1-8b-instruct")
    out = run_eval.judge(SimpleNamespace(llm=llm), s, rows, out_path=tmp / "j.jsonl")
    return out, llm


def test_request_forces_schema_and_has_no_tools(tmp_path: Path) -> None:
    out, llm = _run(tmp_path, ['{"verdict": "yes"}'], [_row()])
    assert out == {"a1": True}
    _, kw = llm.calls[0]
    assert kw["json_schema"] == judge_prompts.VERDICT_SCHEMA
    assert "tools" not in kw and "functions" not in kw


def test_unparsed_is_retried_with_a_reminder_then_succeeds(tmp_path: Path) -> None:
    out, llm = _run(tmp_path, ['{"name": "x",', '{"verdict": "no"}'], [_row()])
    assert out == {"a1": False} and len(llm.calls) == 2
    assert llm.calls[1][0][0]["role"] == "system"  # a changed request, not a temp-0 repeat


def test_persistent_garbage_is_an_error_not_incorrect(tmp_path: Path) -> None:
    out, llm = _run(tmp_path, ['{"name": "get_x",'], [_row()])
    assert out == {"a1": None} and len(llm.calls) == run_eval.JUDGE_ATTEMPTS
    rows = run_eval._jsonl(tmp_path / "j.jsonl")
    (row,) = rows.values()
    assert row["status"] == "error" and row["correct"] is None and row["parsed"] is False


def test_errors_are_not_cached_so_a_rerun_rejudges(tmp_path: Path) -> None:
    _run(tmp_path, ['{"name": "get_x",'], [_row()])
    out, llm = _run(tmp_path, ['{"verdict": "yes"}'], [_row()])
    assert out == {"a1": True} and len(llm.calls) == 1


def test_report_flags_and_excludes_errors(tmp_path: Path) -> None:
    rows = [
        {**_row("a1"), "system": "rag", "ablation": "full", "qid": "q1", "source": "scam"},
        {**_row("a2", "x"), "system": "rag", "ablation": "full", "qid": "q2", "source": "scam"},
    ]
    for r in rows:
        r.update(namespace="n", latency_ms=1, answer_ms=1, retrieval_ms=0, tokens_in=1)
        r.update(tokens_out=1, llm_calls=1, n_citations=0, citations_resolve=True, abstained=False)
        r.update(citation_recall=None, citations=[], degraded=False, retries=0, abstain_reason="")
    s = Settings(judge_model="meta-llama-3.1-8b-instruct")
    data = run_eval.report(rows, {"a1": True, "a2": None}, s, out_dir=tmp_path, name="t")
    text = (tmp_path / "t.md").read_text()
    assert data["judge"] == {"verdicts": 2, "parsed": 1, "errors": 1, "by_rule": 0}
    assert "JUDGE ERRORS: 1" in text and "verdicts parsed: **1/2**" in text


def _ans(answer: str, gold: str = "jobs.reg@okfake", **kw: Any) -> dict[str, Any]:
    return {**_row(answer=answer), "gold": gold, "abstained": False, **kw}


@pytest.mark.parametrize(
    ("row", "want"),
    [
        # abstaining on an answerable question is incorrect, by text or by flag
        (_ans("I don't know. The evidence does not say."), False),
        (_ans("I do not know."), False),
        (_ans("I don\u2019t know."), False),
        (_ans("Some answer", abstained=True), False),
        # ...but on an unanswerable question abstaining is right, so the judge decides
        (_ans("I don't know.", gold="I don't know", abstention_q=True), None),
        (_ans("I don't know.", category="abstention"), None),
        # masked ids: correct only if the mask can be unmasked to gold
        (_ans("The UPI ID is job\u2022\u2022\u2022@okfake."), True),
        (_ans("The UPI ID is bil\u2022\u2022\u2022@okfake."), False),
        (_ans("The UPI ID is job\u2022\u2022\u2022@otherbank."), False),
        # the full gold id (even next to a masked one) goes to the judge
        (_ans("It is jobs.reg@okfake (job\u2022\u2022\u2022@okfake)."), None),
        # ordinary answers are untouched
        (_ans("It is 42."), None),
    ],
)
def test_rule_verdict(row: dict[str, Any], want: bool | None) -> None:
    got = judge_prompts.rule_verdict(row)
    assert (None if got is None else got[0]) is want


def test_mask_hides_at_least_one_character() -> None:
    assert judge_prompts.mask_matches("job\u2022\u2022\u2022@okfake", "jobs.reg@okfake")
    assert not judge_prompts.mask_matches("job\u2022\u2022\u2022@okfake", "job@okfake")


def test_judge_applies_rules_without_calling_the_model(tmp_path: Path) -> None:
    rows = [_ans("I don't know.", key="a1"), _ans("job\u2022\u2022\u2022@okfake", key="a2")]
    out, llm = _run(tmp_path, ['{"verdict": "yes"}'], rows)  # a model that would say yes to all
    assert out == {"a1": False, "a2": True} and llm.calls == []
    saved = run_eval._jsonl(tmp_path / "j.jsonl").values()
    assert {r["status"] for r in saved} == {"rule"} and all(r["parsed"] for r in saved)
    out2, llm2 = _run(tmp_path, ['{"verdict": "yes"}'], rows)  # rerun: same, still no model call
    assert out2 == out and llm2.calls == []


def test_report_adds_no_masked_id_credit_rows(tmp_path: Path) -> None:
    def mk(i: str, sy: str, answer: str, ab: str = "full") -> dict[str, Any]:
        r = {**_row(f"{sy}{ab}{i}", answer), "system": sy, "ablation": ab, "qid": f"q{i}"}
        r.update(source="scam", gold="jobs.reg@okfake", abstention_q=False, category="multi-hop")
        r.update(namespace="n", latency_ms=1, answer_ms=1, retrieval_ms=0, tokens_in=1)
        r.update(tokens_out=1, llm_calls=1, n_citations=0, citations_resolve=True, abstained=False)
        r.update(citation_recall=None, citations=[], degraded=False, retries=0, abstain_reason="")
        return r

    masked, exact = "It is job•••@okfake.", "It is jobs.reg@okfake."
    rows = [
        mk("1", "rag", masked),
        mk("2", "rag", exact),
        mk("1", "engram", masked),
        mk("2", "engram", masked),
        mk("1", "engram", masked, "no_graph"),
        mk("2", "engram", exact, "no_graph"),
    ]
    verdicts = {r["key"]: True for r in rows}  # the exact answers are judged correct by the LLM
    s = Settings(judge_model="meta-llama-3.1-8b-instruct")
    data = run_eval.report(rows, verdicts, s, out_dir=tmp_path, name="t")
    acc = data["accuracy"]
    assert acc["rag"]["Overall"]["mean"] == 1.0
    assert acc["rag"]["Overall, no masked-id credit"]["mean"] == 0.5
    assert acc["engram"]["Overall, no masked-id credit"]["mean"] == 0.0
    ab = data["ablations"]["engram:no_graph"]
    assert ab["accuracy_no_masked"]["mean"] == 0.5 and ab["delta_no_masked"]["mean"] == 0.5
    assert "Overall, no masked-id credit" in (tmp_path / "t.md").read_text()
