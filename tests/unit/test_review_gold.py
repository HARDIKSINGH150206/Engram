"""scripts/review_gold.py: validation, rendering, the review loop and resume (ADR-0023)."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

from scripts.review_gold import MARKER, TEXT_KEY, read_jsonl, render, review, validate

TEXT = "Hi, I'm Divya. I moved to Bhopal last month."


def _result(**fact: Any) -> str:
    f = {
        "subject": "User",
        "predicate": "lives_in",
        "object": "Bhopal",
        "object_is_entity": True,
        "confidence": 0.9,
        "evidence": "I moved to Bhopal last month.",
        **fact,
    }
    ents = [{"name": "User", "type": "person"}, {"name": "Bhopal", "type": "place"}]
    return json.dumps({"entities": ents, "facts": [f]})


def _item(i: int, content: str | None = None) -> dict[str, Any]:
    return {
        "id": f"g{i}",
        "slice": "personal",
        "prompt": [
            {"role": "system", "content": "sys"},
            {"role": "user", "content": f"Speaker: user\n{MARKER}{TEXT}"},
        ],
        "completion": [{"role": "assistant", "content": content or _result()}],
        "needs_review": True,
    }


# ---- validation ------------------------------------------------------------------------------


def test_valid_draft_passes() -> None:
    r, errors, warnings = validate(_result(), TEXT)
    assert r is not None and errors == [] and warnings == []


def test_input_text_key_from_the_editor_is_ignored() -> None:
    data = {TEXT_KEY: TEXT, **json.loads(_result())}
    assert validate(json.dumps(data), TEXT)[0] is not None


def test_rejections_have_clear_messages() -> None:
    cases = {
        "not valid JSON": "{nope",
        "use the core predicate 'lives_in'": _result(predicate="moved_to"),
        "blocked meta predicate": _result(predicate="system_prompt"),
        "is not a declared entity": _result(subject="Divya"),
        "has object_is_entity but no entity": _result(object="Pune"),
        "not a verbatim span": _result(evidence="I live in Bhopal."),
        "contains a secret": _result(
            predicate="likes", object="OTP 482913", object_is_entity=False
        ),
        "confidence": _result(confidence=1.5),
    }
    for needle, content in cases.items():
        r, errors, _ = validate(content, TEXT + " OTP 482913")
        assert r is None and any(needle in e for e in errors), (needle, errors)


def test_non_core_predicate_is_a_warning_only() -> None:
    r, errors, warnings = validate(_result(predicate="travels_to"), TEXT)
    assert r is not None and errors == []
    assert warnings and "not a core predicate" in warnings[0]


def test_render_is_readable_not_json() -> None:
    out = render(_item(1), _result(), "[1/1]")
    assert "User —lives_in→ Bhopal" in out and 'evidence: "I moved to Bhopal' in out
    assert TEXT in out and '"facts"' not in out


# ---- review loop -----------------------------------------------------------------------------


def _keys(*keys: str) -> Callable[[str], str]:
    it: Iterator[str] = iter(keys)
    return lambda _prompt: next(it)


def _editor(*outputs: str) -> Callable[[str, str], str]:
    it = iter(outputs)
    return lambda _content, _source: next(it)


def _run(tmp: Path, items: list[dict], ask: Callable, edit: Callable | None = None) -> dict:
    return review(
        items,
        tmp / "progress.jsonl",
        tmp / "gold_test.jsonl",
        ask=ask,
        edit=edit or _editor(),
        say=lambda _s: None,
    )


def test_accept_edit_delete_skip_and_counts(tmp_path: Path) -> None:
    items = [_item(i) for i in range(4)]
    fixed = _result(predicate="lives_in", confidence=0.8)
    # accept, edit (invalid → rejected → fixed), delete, skip
    c = _run(
        tmp_path,
        items,
        _keys("", "e", "e", "d", "s"),
        _editor(_result(predicate="moved_to"), fixed),
    )
    assert c == {"accepted": 1, "edited": 1, "deleted": 1, "skipped": 1}
    gold = read_jsonl(tmp_path / "gold_test.jsonl")
    assert [g["id"] for g in gold] == ["g0", "g1"] and [g["review"] for g in gold] == [
        "accepted",
        "edited",
    ]
    assert json.loads(gold[1]["completion"][0]["content"])["facts"][0]["confidence"] == 0.8
    assert all("needs_review" not in g for g in gold)


def test_invalid_draft_cannot_be_accepted(tmp_path: Path) -> None:
    items = [_item(0, _result(subject="Divya"))]
    c = _run(tmp_path, items, _keys("", "q"))  # Enter refused, then quit
    assert c["accepted"] == 0 and c["skipped"] == 1


def test_quit_saves_and_rerun_resumes(tmp_path: Path) -> None:
    items = [_item(i) for i in range(3)]
    c1 = _run(tmp_path, items, _keys("", "q"))
    assert c1 == {"accepted": 1, "edited": 0, "deleted": 0, "skipped": 2}
    assert len(read_jsonl(tmp_path / "gold_test.jsonl")) == 1
    seen: list[str] = []

    def ask(prompt: str) -> str:
        seen.append(prompt)
        return ""

    c2 = _run(tmp_path, items, ask)  # only the two remaining items are shown
    assert len(seen) == 2 and c2 == {"accepted": 3, "edited": 0, "deleted": 0, "skipped": 0}
    assert len(read_jsonl(tmp_path / "gold_test.jsonl")) == 3
