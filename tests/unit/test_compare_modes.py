"""compare_modes: masked-id credit, correct abstentions and paired differences."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from engram.config import Settings
from eval import compare_modes as cm
from eval.run_eval import judgment_key

S = Settings(_env_file=None, judge_model="meta-llama-3.1-8b-instruct")


def _row(qid: str, answer: str, gold: str = "jobs.reg@okfake", **kw: Any) -> dict[str, Any]:
    base = {
        "key": f"k_{qid}_{abs(hash(answer)) % 999}",
        "system": "engram",
        "ablation": "full",
        "qid": qid,
        "category": "multi-hop",
        "abstention_q": False,
        "abstained": False,
        "question": f"Q {qid}?",
        "answer": answer,
        "gold": gold,
        "answer_model": "qwen2.5-7b-instruct",
        "latency_ms": 1000,
        "llm_calls": 2,
        "tokens_in": 500,
    }
    return {**base, **kw}


def _cache(rows: list[dict[str, Any]], verdicts: dict[str, bool]) -> dict[str, dict[str, Any]]:
    out = {}
    for r in rows:
        if r["qid"] in verdicts:
            k = judgment_key(r, S)
            out[k] = {"key": k, "parsed": True, "correct": verdicts[r["qid"]]}
    return out


def _default() -> list[dict[str, Any]]:
    return [
        _row("a", "I don't know.", abstained=True),  # answerable, abstained -> wrong (rule)
        _row("b", "The id is job•••@okfake."),  # masked, consistent -> right (rule)
        _row("c", "It is 42.", gold="42"),  # judged
        _row("u1", "I don't know.", gold="I don't know", abstention_q=True, category="abstention"),
        _row("u2", "I don't know.", gold="I don't know", abstention_q=True, category="abstention"),
    ]


def test_summary_counts_masked_credit_and_abstentions() -> None:
    rows = _default()
    cache = _cache(rows, {"c": True, "u1": True, "u2": False})
    x = cm.summarize(rows, S, cache)
    assert x["n"] == 5 and x["correct"] == 3  # b (mask), c (judge), u1
    a = x["answerable"]
    assert (a["n"], a["abstained"], a["correct"]) == (3, 1, 2)
    assert a["masked_only_correct"] == 1 and a["masked_only_qids"] == ["b"]
    assert a["exact_or_judged_correct"] == 1
    assert x["unanswerable"] == {"n": 2, "correct_abstentions": 1, "wrong": ["u2"]}


def test_unjudged_answer_stops_the_comparison() -> None:
    rows = _default()
    try:
        cm.summarize(rows, S, {})
    except SystemExit as e:
        assert "no parsed judgment" in str(e)
    else:
        raise AssertionError("expected SystemExit")


def test_paired_difference_lists_gained_and_lost() -> None:
    rows = _default()
    base = cm.summarize(rows, S, _cache(rows, {"c": True, "u1": True, "u2": True}))
    other_rows = [
        _row("a", "The id is job•••@okfake."),  # gained (was abstention)
        *rows[1:3],
        _row("u1", "Rs 5", gold="I don't know", abstention_q=True, category="abstention"),  # lost
        rows[4],
    ]
    other = cm.summarize(other_rows, S, _cache(other_rows, {"c": True, "u1": False, "u2": True}))
    p = cm.paired(other, base, S)
    assert p["gained"] == ["a"] and p["lost"] == ["u1"] and p["n"] == 5
    assert cm.paired(other, base, S, ["u1", "u2"])["diff"] == -0.5


def test_main_writes_markdown_and_json(tmp_path: Path, monkeypatch: Any) -> None:
    rows = _default()
    other = [{**r, "system": "engram"} for r in rows]
    for name, rs in (("d.jsonl", rows), ("m.jsonl", other)):
        (tmp_path / name).write_text("".join(json.dumps(r) + "\n" for r in rs))
    cache = _cache(rows, {"c": True, "u1": True, "u2": True})
    jp = tmp_path / "j.jsonl"
    jp.write_text("".join(json.dumps(v) + "\n" for v in cache.values()))
    monkeypatch.setattr(cm, "get_settings", lambda: S)
    out = tmp_path / "out"
    rc = cm.main(
        [
            f"engram={tmp_path / 'd.jsonl'}:engram",
            f"engram_x={tmp_path / 'm.jsonl'}:engram",
            "--out",
            str(out),
            "--judgments",
            str(jp),
        ]
    )
    text = (out / "modes_comparison.md").read_text()
    assert rc == 0 and "Correct only via a masked id" in text and "Correct abstentions" in text
    data = json.loads((out / "modes_comparison.json").read_text())
    assert data["systems"]["engram"]["unanswerable"]["correct_abstentions"] == 2
    assert "verdicts" not in data["systems"]["engram"]
