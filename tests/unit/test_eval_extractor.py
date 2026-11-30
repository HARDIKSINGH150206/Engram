"""eval/eval_extractor.py: request header parsing, per-slice fact scoring, Table 5 rendering."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from engram.extract import prompts
from engram.graph.schema import ExtractionResult
from eval.eval_extractor import (
    drop_reasons,
    parse_header,
    raw_fact_keys,
    render_md,
    score,
    summarize,
)

GOLD = Path("training/data/gold_test.jsonl")


def _res(*facts: tuple[str, str, str]) -> ExtractionResult:
    ents = {s for s, _, _ in facts}
    return ExtractionResult.model_validate(
        {
            "entities": [{"name": n, "type": "person"} for n in sorted(ents)],
            "facts": [
                {
                    "subject": s,
                    "predicate": p,
                    "object": o,
                    "object_is_entity": False,
                    "confidence": 1.0,
                    "evidence": o,
                }
                for s, p, o in facts
            ],
        }
    )


def test_parse_header_rebuilds_the_gold_prompt_exactly() -> None:
    rows = [json.loads(x) for x in GOLD.read_text(encoding="utf-8").splitlines() if x.strip()]
    for g in rows:
        text, speaker, st, occurred = parse_header(g["prompt"][-1]["content"])
        msgs = prompts.extractor_messages(
            text, speaker=speaker, source_type=st, occurred_at=occurred, context=None
        )
        assert [m["content"] for m in msgs] == [m["content"] for m in g["prompt"]], g["id"]


def test_parse_header_fields() -> None:
    user = "Speaker: unknown (document)\nTime: 2025-05-01T00:00:00\n" + parse_marker("Hi.")
    assert parse_header(user) == ("Hi.", None, "document", datetime(2025, 5, 1))


def parse_marker(text: str) -> str:
    return "TEXT (extract facts from this only):\n" + text


def test_score_reports_per_slice_and_facts_not_in_gold() -> None:
    a = ("Zoya", "lives_in", "Jaipur")
    b = ("Zoya", "works_at", "Teal Robotics")
    pairs = [(_res(a, b), _res(a)), (_res(), _res(b))]
    m = score(pairs, ["personal", "scam"])
    assert m["fact_counts"] == {"matched": 1, "predicted": 2, "gold": 2}
    assert m["facts_not_in_gold"] == 1
    assert m["fact_by_slice"]["personal"]["f1"] == 2 * 0.5 * 1.0 / 1.5
    assert m["fact_by_slice"]["scam"]["r"] == 0.0 and m["fact_by_slice"]["scam"]["predicted"] == 0
    md = "\n".join(
        render_md(
            [
                {
                    "label": "prompt",
                    "model": "m",
                    "n": 2,
                    **m,
                    "json_valid_first_n": 2,
                    "json_valid_after_repair_n": 2,
                    "invented": 0,
                    "predicted_incl_invented": 2,
                    "quarantined": 0,
                    "dropped_by_reason": {
                        "undeclared_subject": 0,
                        "undeclared_object": 0,
                        "evidence_not_in_input": 0,
                    },
                    "fact_pre_guard": {"p": 0.5, "r": 0.5, "f1": 0.5},
                    "invented_rate": 0.0,
                    "secret_leaks": 0,
                    "latency_median_ms": 5,
                }
            ]
        )
    )
    assert "| personal |" in md and "| scam |" in md and "1/2" in md


SRC = "I live in Jaipur and work at Teal Robotics."


def _raw(entities: list[str], subject: str, obj: str, evidence: str) -> str:
    return json.dumps(
        {
            "entities": [{"name": n, "type": "person"} for n in entities],
            "facts": [
                {
                    "subject": subject,
                    "predicate": "works_at",
                    "object": obj,
                    "object_is_entity": True,
                    "confidence": 0.9,
                    "evidence": evidence,
                }
            ],
        }
    )


def test_drop_reasons_separates_the_three_guard_rules() -> None:
    ok = "work at Teal Robotics"
    assert drop_reasons(_raw(["Teal Robotics"], "User", "Teal Robotics", ok), SRC) == {
        "undeclared_subject": 1,
        "undeclared_object": 0,
        "evidence_not_in_input": 0,
    }
    assert drop_reasons(_raw(["User"], "User", "Teal Robotics", ok), SRC)["undeclared_object"] == 1
    both = ["User", "Teal Robotics"]
    assert (
        drop_reasons(_raw(both, "User", "Teal Robotics", "works at Teal"), SRC)[
            "evidence_not_in_input"
        ]
        == 1
    )
    assert drop_reasons("not json", SRC) == dict.fromkeys(
        ("undeclared_subject", "undeclared_object", "evidence_not_in_input"), 0
    )


def test_raw_fact_keys_ignore_schema_errors() -> None:
    raw = '{"facts": [{"subject": "User", "predicate": "works_at", "object": "X", "confidence": 100}]}'
    assert len(raw_fact_keys(raw)) == 1
    assert raw_fact_keys("```nope") == set()


def test_summarize_rescoring_counts_guard_drops_and_pre_guard_f1() -> None:
    user = "Speaker: user (chat_user)\nTime: 2025-05-01T00:00:00\n" + parse_marker(SRC)
    gold_json = _raw(["User", "Teal Robotics"], "User", "Teal Robotics", "work at Teal Robotics")
    gold = [
        {
            "id": "g1",
            "slice": "personal",
            "prompt": [{"role": "user", "content": user}],
            "completion": [{"role": "assistant", "content": gold_json}],
        }
    ]
    raw = _raw(["User"], "User", "Teal Robotics", "work at Teal Robotics")  # object undeclared
    items = [{"id": "g1", "slice": "personal", "status": "ok", "attempts": 1, "raw": raw}]
    r = summarize("qlora", "m", "finetuned", gold, items)
    assert r["fact"]["f1"] == 0.0 and r["invented"] == 1
    assert r["dropped_by_reason"]["undeclared_object"] == 1
    assert r["fact_pre_guard"]["f1"] == 1.0  # the raw triple was right
