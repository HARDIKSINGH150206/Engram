"""Eval datasets: scam_30 shape, stratified sampler, disjointness checker (docs/08 §2)."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from eval.check_disjoint import check
from eval.eval_data import load_scam, parse_lme_date, scam_files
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


# ---- gold-vs-train disjointness (ADR-0023) ---------------------------------------------------

_MARK = "TEXT (extract facts from this only):\n"


def _sft(text: str) -> str:
    return json.dumps(
        {
            "id": "x",
            "prompt": [
                {"role": "system", "content": "s"},
                {"role": "user", "content": f"Speaker: user\n{_MARK}{text}"},
            ],
        }
    )


def test_check_gold_flags_exact_text_at_any_length() -> None:
    from eval.check_disjoint import check_gold

    train = ["Okay, thanks.", "I moved to Bhopal last month."]
    gold = ["okay,  THANKS.", "I moved to Bhopal last month.", "I moved to Pune last month."]
    assert check_gold(train, gold) == ["okay,  THANKS.", "I moved to Bhopal last month."]
    assert check_gold(train, ["Something new entirely."]) == []


def test_turns_read_sft_prompts_and_keep_gold_separate(tmp_path: Path) -> None:
    from eval.check_disjoint import check_gold, gold_turns, training_turns

    (tmp_path / "inputs.jsonl").write_text(json.dumps({"text": "raw input"}) + "\n")
    (tmp_path / "train.jsonl").write_text(_sft("I have two cats at home.") + "\n")
    (tmp_path / "labels_checkpoint.jsonl").write_text(json.dumps({"id": "x"}) + "\n")
    (tmp_path / "gold_inputs.jsonl").write_text(json.dumps({"text": "I have two cats at home."}))
    (tmp_path / "gold_test_raw.jsonl").write_text(_sft("gold only sentence") + "\n")
    # any gold_* file is test data, e.g. the local prefixed drafts (not training)
    (tmp_path / "gold_test_prefixed.jsonl").write_text(_sft("gold only sentence") + "\n")
    train, gold = training_turns(tmp_path), gold_turns(tmp_path)
    assert sorted(train) == ["I have two cats at home.", "raw input"]  # prompt body, not header
    assert sorted(gold) == ["I have two cats at home.", "gold only sentence", "gold only sentence"]
    assert check_gold(train, gold) == ["I have two cats at home."]


def test_generated_gold_has_no_training_text() -> None:
    from eval.check_disjoint import check_gold
    from training import gen_inputs

    train = gen_inputs.generate(gen_inputs.SLICES, 42, gen_inputs.PERSONAS_TRAIN)
    n = gen_inputs.GOLD_N
    slices = {
        k: max(1, v * n // sum(gen_inputs.SLICES.values())) for k, v in gen_inputs.SLICES.items()
    }
    raw = gen_inputs.generate(slices, 4242, gen_inputs.PERSONAS_GOLD)
    gold = gen_inputs.drop_overlap(raw, train)
    assert check_gold([x["text"] for x in train], [x["text"] for x in raw])  # templates collide
    assert check_gold([x["text"] for x in train], [x["text"] for x in gold]) == []
    assert 0 < len(gold) < len(raw)


def test_eval_n_picks_the_committed_stratified_sample() -> None:
    from eval.eval_data import lme_sample_path

    for n in (40, 100):
        d = json.loads(lme_sample_path(n).read_text(encoding="utf-8"))
        assert d["n"] == len(d["questions"]) == n and d["seed"] == 13
        for c in ("knowledge-update", "multi-session", "temporal-reasoning"):  # docs/08 floors
            assert d["counts"][c] >= 12


def test_questions_fails_loudly_without_a_sample_for_eval_n() -> None:
    from eval.run_eval import questions

    with pytest.raises(SystemExit, match=r"lme_s_7\.json missing for EVAL_N=7"):
        questions("lme", None, 7)


def test_no_eval_module_shadows_an_installed_package() -> None:
    """``python eval/run_eval.py`` puts ``eval/`` first on sys.path: a module there named like an
    installed package (the old ``eval/datasets.py`` vs Hugging Face ``datasets``) hides it and
    sentence-transformers silently fails to import (STATUS 2026-12-01)."""
    import importlib.machinery
    import site
    import sysconfig

    roots = [*site.getsitepackages(), sysconfig.get_paths()["purelib"]]
    names = {p.stem for p in Path("eval").glob("*.py")} | {
        p.parent.name for p in Path("eval").glob("*/__init__.py")
    }
    clashes = sorted(n for n in names if importlib.machinery.PathFinder.find_spec(n, roots))
    assert not clashes, f"eval/ modules shadow installed packages: {clashes}"


def test_hf_datasets_resolves_with_eval_first_on_path() -> None:
    import subprocess
    import sys

    pytest.importorskip("datasets")
    code = (
        "import sys; sys.path.insert(0, 'eval'); import datasets; "
        "print(getattr(datasets, '__file__', None))"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert "site-packages" in out.stdout, out.stdout
