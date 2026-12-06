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


def test_a_key_accepts_like_enter(tmp_path: Path) -> None:
    c = _run(tmp_path, [_item(0), _item(1)], _keys("a", "A"))
    assert c["accepted"] == 2
    assert [g["review"] for g in read_jsonl(tmp_path / "gold_test.jsonl")] == ["accepted"] * 2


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


# ---- --only (re-review selected items) -------------------------------------------------------


def _ids_item(n: int) -> dict[str, Any]:
    it = _item(n)
    it["id"] = f"s4242_{n:05d}"
    return it


def test_select_only_matches_id_numbers_and_reports_missing() -> None:
    from scripts.review_gold import select_only

    items = [_ids_item(n) for n in (1, 3, 18)]
    ids, missing = select_only(items, "003, 18,012,x,")
    assert ids == {"s4242_00003", "s4242_00018"} and missing == ["012", "x"]


def test_only_reopens_accepted_items_and_keeps_the_rest(tmp_path: Path) -> None:
    items = [_ids_item(n) for n in (1, 3, 18)]
    _run(tmp_path, items, _keys("", "", ""))  # first pass: all accepted
    fixed = _result(confidence=0.5)
    seen: list[str] = []

    def ask(prompt: str) -> str:
        seen.append(prompt)
        return {1: "e", 2: "s"}[len(seen)]

    c = review(
        items,
        tmp_path / "progress.jsonl",
        tmp_path / "gold_test.jsonl",
        only={"s4242_00003", "s4242_00018"},
        ask=ask,
        edit=_editor(fixed),
        say=lambda _s: None,
    )
    assert len(seen) == 2  # only the two selected items were shown
    gold = {g["id"]: g for g in read_jsonl(tmp_path / "gold_test.jsonl")}
    assert gold["s4242_00003"]["review"] == "edited"  # re-reviewed and edited
    assert gold["s4242_00018"]["review"] == "accepted"  # skipped → earlier decision kept
    assert gold["s4242_00001"]["review"] == "accepted"  # not selected → unchanged
    assert c == {"accepted": 2, "edited": 1, "deleted": 0, "skipped": 0}


def test_only_can_delete_a_previously_accepted_item(tmp_path: Path) -> None:
    items = [_ids_item(n) for n in (1, 3)]
    _run(tmp_path, items, _keys("", ""))
    review(
        items,
        tmp_path / "progress.jsonl",
        tmp_path / "gold_test.jsonl",
        only={"s4242_00003"},
        ask=_keys("d"),
        say=lambda _s: None,
    )
    assert [g["id"] for g in read_jsonl(tmp_path / "gold_test.jsonl")] == ["s4242_00001"]


def _write_gold(path: Path, rows: list[dict[str, Any]]) -> None:
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), "utf-8")


def _gold_rows(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """A gold file produced elsewhere (e.g. prefix_gold / template fixes): extra fields, own
    content, and no matching decisions in the progress log."""
    rows = []
    for it in items:
        content = _result(confidence=0.7)
        rows.append({**it, "completion": [{"role": "assistant", "content": content}],
                     "review": "accepted", "extra": it["id"]})  # fmt: skip
    return rows


def test_only_merges_into_existing_gold_and_never_truncates(tmp_path: Path) -> None:
    items = [_ids_item(n) for n in (1, 3, 18, 26)]
    gold_path = tmp_path / "gold_test.jsonl"
    before = _gold_rows(items)
    _write_gold(gold_path, before)
    # empty progress log: the --only run's decisions are the only ones it will ever hold
    fixed = _result(confidence=0.5)
    review(
        items,
        tmp_path / "progress.jsonl",
        gold_path,
        only={"s4242_00018", "s4242_00026"},
        ask=_keys("e", "s"),
        edit=_editor(fixed),
        say=lambda _s: None,
    )
    after = read_jsonl(gold_path)
    assert [g["id"] for g in after] == [g["id"] for g in before]  # nothing dropped, same order
    by_id = {g["id"]: g for g in after}
    edited = by_id["s4242_00018"]
    assert edited["review"] == "edited" and edited["extra"] == "s4242_00018"
    assert json.loads(edited["completion"][0]["content"])["facts"][0]["confidence"] == 0.5
    for g, b in zip(after, before, strict=True):  # every other row unchanged, skipped one too
        if g["id"] != "s4242_00018":
            assert g == b
    assert not (tmp_path / "gold_test.jsonl.tmp").exists()


def test_only_starts_from_current_gold_content_not_the_raw_draft(tmp_path: Path) -> None:
    items = [_ids_item(n) for n in (1, 3)]
    gold_path = tmp_path / "gold_test.jsonl"
    _write_gold(gold_path, _gold_rows(items))
    shown: list[str] = []

    def edit(content: str, _source: str) -> str:
        shown.append(content)
        return content

    review(
        items,
        tmp_path / "progress.jsonl",
        gold_path,
        only={"s4242_00003"},
        ask=_keys("e"),
        edit=edit,
        say=lambda _s: None,
    )
    assert json.loads(shown[0])["facts"][0]["confidence"] == 0.7  # gold content, not raw 0.9
    assert len(read_jsonl(gold_path)) == 2


def test_only_quit_and_delete_merge_without_touching_other_rows(tmp_path: Path) -> None:
    items = [_ids_item(n) for n in (1, 3, 18)]
    gold_path = tmp_path / "gold_test.jsonl"
    before = _gold_rows(items)
    _write_gold(gold_path, before)
    review(
        items,
        tmp_path / "progress.jsonl",
        gold_path,
        only={"s4242_00003", "s4242_00018"},
        ask=_keys("d", "q"),
        say=lambda _s: None,
    )
    assert read_jsonl(gold_path) == [before[0], before[2]]
