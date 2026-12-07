"""Stratified LongMemEval-S sample (seed 13, category floors) -> eval/datasets/lme_s_100.json.

Spec: docs/08 §2.1. Proportional to the full set by ``question_type``, with a floor of 12 for
knowledge-update, multi-session and temporal-reasoning (the categories the claim is about).
Only ids + category are written (the data itself is downloaded at runtime).

    python eval/sample_questions.py [--n 100]
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eval.eval_data import LME_PATH, LME_SAMPLE

FLOORS = {"knowledge-update": 12, "multi-session": 12, "temporal-reasoning": 12}
SEED = 13


def stratified(items: list[dict], n: int, seed: int = SEED) -> list[dict]:
    by: dict[str, list[dict]] = defaultdict(list)
    for q in sorted(items, key=lambda x: x["question_id"]):
        by[q["question_type"]].append(q)
    total = len(items)
    quota = {c: max(FLOORS.get(c, 1), round(n * len(v) / total)) for c, v in by.items()}
    while sum(quota.values()) > n:  # shave the largest non-floored categories
        c = max((c for c in quota if quota[c] > FLOORS.get(c, 1)), key=lambda c: quota[c])
        quota[c] -= 1
    while sum(quota.values()) < n:
        c = max(by, key=lambda c: len(by[c]) - quota[c])
        quota[c] += 1
    rng = random.Random(seed)
    out = []
    for c in sorted(by):
        out += rng.sample(by[c], min(quota[c], len(by[c])))
    return sorted(out, key=lambda q: (q["question_type"], q["question_id"]))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=100)
    ap.add_argument("--out", type=Path, default=LME_SAMPLE)
    a = ap.parse_args()
    if not LME_PATH.exists():
        print(f"{LME_PATH} missing; run `python -m eval.download` first", file=sys.stderr)
        raise SystemExit(1)
    items = json.loads(LME_PATH.read_text(encoding="utf-8"))
    sample = stratified(items, a.n)
    counts: dict[str, int] = defaultdict(int)
    for q in sample:
        counts[q["question_type"]] += 1
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(
        json.dumps(
            {
                "_comment": "LongMemEval-S (xiaowu0162/longmemeval-cleaned, MIT) stratified sample; "
                "ids only. See docs/08 §2.1.",
                "seed": SEED,
                "n": len(sample),
                "counts": dict(sorted(counts.items())),
                "abstention": sum(q["question_id"].endswith("_abs") for q in sample),
                "questions": [
                    {"question_id": q["question_id"], "question_type": q["question_type"]}
                    for q in sample
                ],
            },
            indent=1,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"wrote {a.out}: {dict(counts)}")


if __name__ == "__main__":
    main()
