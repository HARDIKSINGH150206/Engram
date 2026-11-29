"""Eval datasets: scam_30 shape, stratified sampler, disjointness checker (docs/08 §2)."""

from __future__ import annotations

import json
import re
from pathlib import Path

from eval.check_disjoint import check
from eval.datasets import load_scam, parse_lme_date, scam_files
from eval.sample_questions import stratified


def test_scam_30_shape_and_synthetic_rules() -> None:
    qs = load_scam()
    assert len(qs) == 30
    cats = {c: sum(q.category == c for q in qs) for c in {q.category for q in qs}}
    assert cats == {"knowledge-update": 10, "multi-hop": 10, "abstention": 10}
    for q in qs:
        assert scam_files(q.namespace), q.namespace
        assert q.abstention or q.evidence_ids


def test_synthetic_numbers_only() -> None:
    real_mobile = re.compile(r"\+91[ -]?[6-9]\d{4}[ -]?\d{5}")
    for p in Path("data/scam_chats").rglob("*.jsonl"):
        assert not real_mobile.search(p.read_text()), p
    for line in Path("data/scam_chats/variants/v01_courier.jsonl").read_text().splitlines()[1:]:
        assert json.loads(line)["text"]


def test_lme_date_parse() -> None:
    d = parse_lme_date("2023/05/30 (Tue) 23:40")
    assert (d.year, d.month, d.day, d.hour, d.minute) == (2023, 5, 30, 23, 40)


def test_stratified_floors_and_determinism() -> None:
    items = [
        {"question_id": f"q{i}", "question_type": t}
        for i, t in enumerate(
            ["knowledge-update"] * 78
            + ["multi-session"] * 133
            + ["temporal-reasoning"] * 133
            + ["single-session-user"] * 70
            + ["single-session-assistant"] * 56
            + ["single-session-preference"] * 30
        )
    ]
    a, b = stratified(items, 40), stratified(items, 40)
    assert a == b and len(a) == 40
    counts = {t: sum(q["question_type"] == t for q in a) for t in {q["question_type"] for q in a}}
    for floor_cat in ("knowledge-update", "multi-session", "temporal-reasoning"):
        assert counts[floor_cat] >= 12


def test_disjointness_detects_copies() -> None:
    evals = ["Hello madam, I am Rahul Verma calling from Kaveri National Bank."]
    assert check(["hello madam,  i am rahul verma calling from kaveri national bank."], evals)
    assert not check(["I moved to Pune last month and started a new job."], evals)
