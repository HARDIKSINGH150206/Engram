"""scripts/fix_sft_labels.py: gold template corrections applied to the SFT splits (ADR-0026)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from scripts import fix_sft_labels
from scripts.fix_sft_labels import fix_rows
from scripts.review_gold import MARKER, draft_content, input_text, read_jsonl, validate

DATA = Path("training/data")


def _row(text: str, entities: list[dict], facts: list[dict], iid: str = "s1") -> dict:
    return {
        "id": iid,
        "slice": "x",
        "prompt": [
            {"role": "system", "content": "sys"},
            {"role": "user", "content": f"Speaker: user (chat_user)\n{MARKER}{text}"},
        ],
        "completion": [
            {"role": "assistant", "content": json.dumps({"entities": entities, "facts": facts})}
        ],
    }


def _f(s: str, p: str, o: str, ent: bool, ev: str) -> dict[str, Any]:
    return {
        "subject": s,
        "predicate": p,
        "object": o,
        "object_is_entity": ent,
        "qualifier": None,
        "valid_from": None,
        "confidence": 1.0,
        "evidence": ev,
    }


def _facts(row: dict) -> list[tuple[str, str, str, Any]]:
    d = json.loads(draft_content(row))
    return [(f["subject"], f["predicate"], f["object"], f["qualifier"]) for f in d["facts"]]


HI = "Hi, I'm Divya. I live in Surat and I work at Teal Robotics as a nurse."
FEE = "There is a penalty fee of Rs 7,300. Pay to UPI ID bansal.pay@testfake."
PLAIN = "Pranav's new role is chef starting Monday."


def test_first_person_facts_use_user_subject() -> None:
    teacher = _row(
        HI,
        [
            {"name": "Divya", "type": "person", "aliases": []},
            {"name": "Surat", "type": "place", "aliases": []},
        ],
        [_f("Divya", "lives_in", "Surat", True, "I live in Surat")],
    )
    (out,), rep = fix_rows([teacher], set())
    assert out["fixed"] == ["hi_im"] and "prefixed" not in out
    assert ("User", "name", "Divya", None) in _facts(out)
    assert {s for s, *_ in _facts(out)} == {"User"}
    assert validate(draft_content(out), input_text(out))[0] is not None
    assert rep.changed == 1 and rep.per_rule["hi_im"] == 1


def test_scam_fee_text_gets_payment_facts_instead_of_empty() -> None:
    (out,), rep = fix_rows([_row(FEE, [], [])], set())
    assert _facts(out) == [
        ("caller", "requested_payment", "Rs 7,300", "penalty fee"),
        ("caller", "uses_payment_id", "bansal.pay@testfake", None),
    ]
    assert rep.per_rule["scam_payment"] == 1
    assert validate(draft_content(out), input_text(out))[0] is not None


def test_untouched_row_is_unchanged() -> None:
    row = _row(
        PLAIN,
        [{"name": "Pranav", "type": "person", "aliases": []}],
        [_f("Pranav", "job_title", "chef", False, PLAIN)],
    )
    (out,), rep = fix_rows([row], set())
    assert out == row and rep.changed == 0


def test_rows_whose_text_is_in_gold_are_dropped() -> None:
    gold_keys = {fix_sft_labels._key("  pranav's NEW role is chef starting monday. ")}
    out, rep = fix_rows([_row(PLAIN, [], []), _row(FEE, [], [], iid="s2")], gold_keys)
    assert [r["id"] for r in out] == ["s2"] and rep.dropped_gold == 1


def test_invalid_fix_keeps_the_original(monkeypatch: pytest.MonkeyPatch) -> None:
    row = _row(FEE, [], [])
    monkeypatch.setattr(fix_sft_labels, "correct", lambda r: (r, ["scam_payment"], ["bad"]))
    (out,), rep = fix_rows([row], set())
    assert out == row and rep.failed == [("s1", ["scam_payment"], "bad")] and rep.changed == 0


def _write(p: Path, rows: list[dict]) -> None:
    p.write_text("".join(json.dumps(r) + "\n" for r in rows), "utf-8")


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def test_main_writes_fixed_files_and_never_touches_inputs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _write(tmp_path / "train.jsonl", [_row(FEE, [], []), _row(PLAIN, [], [], iid="s2")])
    _write(tmp_path / "val.jsonl", [_row(HI, [], [], iid="s3")])
    _write(tmp_path / "gold_test.jsonl", [_row(PLAIN, [], [], iid="g1")])
    before = {p.name: _sha(p) for p in tmp_path.iterdir()}
    monkeypatch.setattr(
        "sys.argv", ["x", "--data", str(tmp_path), "--gold", str(tmp_path / "gold_test.jsonl")]
    )
    assert fix_sft_labels.main() == 0
    assert {p.name: _sha(p) for p in tmp_path.iterdir() if p.name in before} == before
    train = read_jsonl(tmp_path / "train_fixed.jsonl")
    assert [r["id"] for r in train] == ["s1"] and train[0]["fixed"] == ["scam_payment"]
    assert read_jsonl(tmp_path / "val_fixed.jsonl")[0]["fixed"] == ["hi_im"]
    out = capsys.readouterr().out
    assert "1 dropped" in out and "scam_payment" in out


def test_main_refuses_without_gold(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _write(tmp_path / "train.jsonl", [_row(FEE, [], [])])
    monkeypatch.setattr(
        "sys.argv", ["x", "--data", str(tmp_path), "--gold", str(tmp_path / "missing.jsonl")]
    )
    assert fix_sft_labels.main() == 1
    assert not (tmp_path / "train_fixed.jsonl").exists()


@pytest.mark.parametrize("name", ["train_fixed.jsonl", "val_fixed.jsonl"])
def test_committed_fixed_splits_validate_and_avoid_gold(name: str) -> None:
    rows = read_jsonl(DATA / name)
    assert rows, f"{name} missing: run python scripts/fix_sft_labels.py"
    for r in rows:
        if "fixed" in r:
            res, errors, _ = validate(draft_content(r), input_text(r))
            assert res is not None, (r["id"], errors)
    gold = read_jsonl(DATA / "gold_test.jsonl")
    if gold:  # gold is local-only until committed
        keys = {fix_sft_labels._key(input_text(g)) for g in gold}
        assert not [r["id"] for r in rows if fix_sft_labels._key(input_text(r)) in keys]


def test_train_py_uses_the_fixed_splits() -> None:
    from training import train

    assert train.TRAIN_FILE.name == "train_fixed.jsonl"
    assert train.VAL_FILE.name == "val_fixed.jsonl"
    assert train.TRAIN_FILE.exists() and train.VAL_FILE.exists()
