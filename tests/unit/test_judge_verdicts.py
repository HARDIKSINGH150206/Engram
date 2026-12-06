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
    assert data["judge"] == {"verdicts": 2, "parsed": 1, "errors": 1}
    assert "JUDGE ERRORS: 1" in text and "verdicts parsed: **1/2**" in text
