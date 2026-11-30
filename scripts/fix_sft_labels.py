"""Apply the gold template corrections to the SFT splits (ADR-0026).

The teacher's repeated template mistakes that ``scripts/prefix_gold.py`` corrects in the gold
drafts are also in ``train.jsonl`` / ``val.jsonl``, so the fine-tuned extractor learned them
(e.g. "Hi, I'm X …" → subject X instead of User; scam fee + UPI texts → no facts). This script
runs the **same rules** (``prefix_gold.RULES`` via ``prefix_gold.correct``) over the SFT splits:

    hi_im, user_case   first-person facts use the subject "User"
    relationship       "My <rel> X is visiting next week." → has_relationship, qualifier <rel>
    scam_payment       fee + UPI texts → caller requested_payment + uses_payment_id
    drop_none          invented "<none>" facts removed
    amounts            amount objects as written in the text

Every changed row is re-validated with ``scripts/review_gold.validate`` (extractor schema,
secrets, declared entities, verbatim evidence, core predicate forms); a row whose correction
does not validate keeps its original label and is reported. Rows whose normalized input text
also occurs in the gold test set are dropped, so gold stays disjoint (ADR-0023). Gold files
are only read. Inputs are never overwritten; changed rows get ``"fixed": [rules]``.

    python scripts/fix_sft_labels.py   # train/val.jsonl → train_fixed/val_fixed.jsonl
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from engram.graph.schema import normalize_text
from scripts.prefix_gold import RULES, correct
from scripts.review_gold import input_text, read_jsonl

DATA = Path("training/data")
SPLITS = {"train.jsonl": "train_fixed.jsonl", "val.jsonl": "val_fixed.jsonl"}
GOLD = DATA / "gold_test.jsonl"


def _key(text: str) -> str:
    """Same normalization as ``eval/check_disjoint.py``."""
    return normalize_text(text).casefold()


@dataclass
class Report:
    rows: int = 0
    changed: int = 0
    dropped_gold: int = 0
    per_rule: Counter[str] = field(default_factory=Counter)
    failed: list[tuple[str, list[str], str]] = field(default_factory=list)


def fix_rows(rows: Iterable[dict[str, Any]], gold_keys: set[str]) -> tuple[list[dict], Report]:
    """Corrected rows (gold-overlapping rows dropped) and per-rule counts."""
    rep = Report()
    out: list[dict[str, Any]] = []
    for row in rows:
        rep.rows += 1
        if _key(input_text(row)) in gold_keys:
            rep.dropped_gold += 1
            continue
        rec, fired, errors = correct(row)
        if errors:
            rep.failed.append((row["id"], fired, errors[0]))
            out.append(row)
            continue
        if fired:
            rec = {k: v for k, v in rec.items() if k != "prefixed"}
            rec["fixed"] = fired
            rep.changed += 1
            rep.per_rule.update(fired)
        out.append(rec)
    return out, rep


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--data", type=Path, default=DATA)
    ap.add_argument("--gold", type=Path, default=GOLD)
    a = ap.parse_args()
    gold = read_jsonl(a.gold)
    if not gold:
        print(
            f"no gold test set at {a.gold}; refusing to run without the disjointness check",
            file=sys.stderr,
        )
        return 1
    gold_keys = {_key(input_text(g)) for g in gold}
    status = 0
    for src, dst in SPLITS.items():
        rows = read_jsonl(a.data / src)
        if not rows:
            print(f"no rows in {a.data / src}", file=sys.stderr)
            return 1
        out, rep = fix_rows(rows, gold_keys)
        (a.data / dst).write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in out), "utf-8"
        )
        print(
            f"{src}: {rep.rows} rows, {rep.changed} changed, {rep.dropped_gold} dropped "
            f"(text in gold), {len(rep.failed)} kept original (invalid fix) → {a.data / dst} "
            f"({len(out)} rows)"
        )
        for name in RULES:
            print(f"  {name:13s} {rep.per_rule[name]:4d} rows")
        for iid, fired, err in rep.failed:
            print(f"  KEPT ORIGINAL {iid} ({', '.join(fired)}): {err}", file=sys.stderr)
            status = 1
    return status


if __name__ == "__main__":
    raise SystemExit(main())
