"""scripts/prefix_gold.py: template-level corrections of the gold drafts (ADR-0023)."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pytest

from scripts import prefix_gold
from scripts.prefix_gold import RULES, correct
from scripts.review_gold import MARKER, draft_content, input_text, read_jsonl, render, validate


def _item(text: str, entities: list[dict], facts: list[dict], iid: str = "g1") -> dict:
    return {
        "id": iid,
        "slice": "x",
        "prompt": [
            {"role": "system", "content": "sys"},
            {"role": "user", "content": f"Speaker: user\n{MARKER}{text}"},
        ],
        "completion": [
            {"role": "assistant", "content": json.dumps({"entities": entities, "facts": facts})}
        ],
        "needs_review": True,
    }


def _f(s: str, p: str, o: str, ent: bool, ev: str, q: str | None = None) -> dict[str, Any]:
    return {
        "subject": s,
        "predicate": p,
        "object": o,
        "object_is_entity": ent,
        "qualifier": q,
        "confidence": 0.9,
        "evidence": ev,
    }


def _facts(rec: dict) -> list[tuple]:
    d = json.loads(draft_content(rec))
    return [(f["subject"], f["predicate"], f["object"], f["qualifier"]) for f in d["facts"]]


def _check(rec: dict) -> None:
    assert validate(draft_content(rec), input_text(rec))[0] is not None


def test_hi_im_puts_facts_on_user_with_name() -> None:
    text = "Hi, I'm Revathi. I live in Bhopal and I work at Indigo Looms as a accountant."
    ents = [{"name": "Revathi", "type": "person"}, {"name": "Bhopal", "type": "place"}]
    item = _item(text, ents, [_f("Revathi", "lives_in", "Bhopal", True, "I live in Bhopal")])
    rec, fired, errors = correct(item)
    assert fired == ["hi_im"] and errors == []
    assert _facts(rec) == [
        ("User", "name", "Revathi", None),
        ("User", "lives_in", "Bhopal", None),
        ("User", "works_at", "Indigo Looms", None),
        ("User", "job_title", "accountant", None),
    ]
    _check(rec)


def test_scam_fee_gets_amount_as_written_and_upi_id() -> None:
    text = "There is a release fee of Rs 6,100. Pay to UPI ID bansal.pay@testfake."
    ev = "There is a release fee of Rs 6,100."
    item = _item(
        text,
        [{"name": "caller", "type": "person"}],
        [_f("caller", "requested_payment", "6100 INR", False, ev)],
    )
    rec, fired, _ = correct(item)
    assert fired == ["scam_payment"]
    assert _facts(rec) == [
        ("caller", "requested_payment", "Rs 6,100", "release fee"),
        ("caller", "uses_payment_id", "bansal.pay@testfake", None),
    ]
    _check(rec)


def test_empty_scam_draft_is_filled() -> None:
    text = "There is a processing fee of Rs 4,200. Pay to UPI ID lal.pay@testfake."
    rec, fired, _ = correct(_item(text, [], []))
    assert fired == ["scam_payment"] and len(_facts(rec)) == 2
    _check(rec)


def test_relationship_adds_qualifier_and_replaces_wrong_predicate() -> None:
    text = "My manager Zoya is visiting next week."
    ents = [{"name": "User", "type": "person"}, {"name": "Zoya", "type": "person"}]
    facts = [
        _f("User", "claims_affiliation", "Zoya", True, "My manager Zoya"),
        _f("Zoya", "scheduled", "visit", False, "is visiting next week"),
    ]
    rec, fired, _ = correct(_item(text, ents, facts))
    assert fired == ["relationship"]
    assert _facts(rec) == [
        ("User", "has_relationship", "Zoya", "manager"),
        ("Zoya", "scheduled", "visit", None),  # unrelated facts are kept
    ]
    _check(rec)


def test_drop_none_when_new_value_given_or_nothing_ended() -> None:
    text = "I don't work at Banyan Foods anymore, I joined Saffron Analytics."
    ents = [{"name": "User", "type": "person"}, {"name": "Saffron Analytics", "type": "org"}]
    facts = [
        _f("User", "works_at", "<none>", False, "I don't work at Banyan Foods anymore"),
        _f("User", "works_at", "Saffron Analytics", True, "I joined Saffron Analytics"),
    ]
    rec, fired, _ = correct(_item(text, ents, facts))
    assert fired == ["drop_none"] and _facts(rec) == [
        ("User", "works_at", "Saffron Analytics", None)
    ]
    # invented: nothing in the text ended
    text2 = "Revathi paid Rs 2500 at Teal Robotics."
    ents2 = [{"name": "Teal Robotics", "type": "org"}]
    rec2, fired2, _ = correct(
        _item(text2, ents2, [_f("Teal Robotics", "works_at", "<none>", False, text2)])
    )
    assert fired2 == ["drop_none"] and _facts(rec2) == []


def test_real_retraction_is_kept() -> None:
    text = "I don't live in Delhi anymore."
    ents = [{"name": "User", "type": "person"}]
    facts = [_f("User", "lives_in", "<none>", False, "I don't live in Delhi anymore.")]
    rec, fired, _ = correct(_item(text, ents, facts))
    assert fired == [] and rec["completion"] == _item(text, ents, facts)["completion"]


def test_user_case_and_amounts() -> None:
    text = "My new number is +91 00000 78169. I paid Rs 2,000 yesterday."
    ents = [{"name": "user", "type": "person"}]
    facts = [
        _f("user", "phone_number", "+91 00000 78169", False, "My new number is +91 00000 78169."),
        _f("user", "paid", "2000 INR", False, "I paid Rs 2,000 yesterday."),
    ]
    rec, fired, _ = correct(_item(text, ents, facts))
    assert fired == ["user_case", "amounts"]
    assert _facts(rec) == [
        ("User", "phone_number", "+91 00000 78169", None),
        ("User", "paid", "Rs 2,000", None),
    ]
    _check(rec)


def test_untouched_item_is_returned_as_is() -> None:
    text = "Omkar's new role is nurse starting Monday."
    ents = [{"name": "Omkar", "type": "person"}]
    item = _item(text, ents, [_f("Omkar", "job_title", "nurse", False, text)])
    rec, fired, errors = correct(item)
    assert rec is item and fired == [] and errors == [] and "prefixed" not in rec


def test_invalid_correction_keeps_the_original(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(_text: str, d: dict) -> bool:
        d["facts"].append(_f("Nobody", "likes", "x", False, "not in text"))
        return True

    monkeypatch.setattr(prefix_gold, "RULES", {"broken": broken})
    item = _item("Hello.", [], [])
    rec, fired, errors = correct(item)
    assert rec is item and fired == ["broken"] and errors


def test_cli_writes_new_file_never_the_input(tmp_path: Path, monkeypatch: Any) -> None:
    raw = tmp_path / "raw.jsonl"
    text = "My cousin Dev is visiting next week."
    item = _item(text, [], [])
    raw.write_text(json.dumps(item) + "\n")
    before = raw.read_bytes()
    monkeypatch.setattr(sys, "argv", ["x", "--raw", str(raw), "--out", str(raw)])
    assert prefix_gold.main() == 2 and raw.read_bytes() == before
    out = tmp_path / "out.jsonl"
    monkeypatch.setattr(sys, "argv", ["x", "--raw", str(raw), "--out", str(out)])
    assert prefix_gold.main() == 0 and raw.read_bytes() == before
    rec = read_jsonl(out)[0]
    assert rec["prefixed"] == ["relationship"]
    assert "auto-corrected by scripts/prefix_gold.py: relationship" in render(
        rec, draft_content(rec), "[1/1]"
    )


def test_rule_names_are_stable() -> None:
    assert list(RULES) == [
        "hi_im",
        "user_case",
        "relationship",
        "scam_payment",
        "drop_none",
        "amounts",
    ]


@pytest.mark.skipif(
    not Path("training/data/gold_test_raw.jsonl").exists(), reason="gold drafts not generated"
)
def test_every_real_correction_validates() -> None:
    for it in read_jsonl(Path("training/data/gold_test_raw.jsonl")):
        _, _, errors = correct(it)
        assert errors == [], (it["id"], errors)
