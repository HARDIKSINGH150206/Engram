"""Extractor evaluation on the hand-corrected gold set: prompt-only vs QLoRA. Spec: docs/09 §7.

Metrics: JSON validity (first try / after repair), entity F1 (normalized name, rapidfuzz ≥ 90,
same type), fact F1 (subject, predicate after synonym map, normalized object), invented-fact rate
(evidence not in input), secret leakage (must be 0), median latency. Writes
eval/results/extractor.{json,md} (Table 5).

    python eval/eval_extractor.py --models prompt=qwen2.5-1.5b-instruct,qlora=engram-extractor
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from rapidfuzz import fuzz

from engram.config import get_settings
from engram.extract.extractor import Extractor
from engram.extract.lmstudio import get_llm
from engram.graph.predicates import normalize_predicate
from engram.graph.resolve import match_key
from engram.graph.schema import ExtractionResult, normalize_text
from engram.guardrails.pii import detect_secrets

GOLD = Path("training/data/gold_test.jsonl")
OUT = Path("eval/results")


def _prf(tp: int, n_pred: int, n_gold: int) -> dict[str, float]:
    p = tp / n_pred if n_pred else (1.0 if n_gold == 0 else 0.0)
    r = tp / n_gold if n_gold else 1.0
    return {"p": p, "r": r, "f1": 0.0 if p + r == 0 else 2 * p * r / (p + r)}


def entity_matches(pred: ExtractionResult, gold: ExtractionResult) -> int:
    used: set[int] = set()
    tp = 0
    for e in pred.entities:
        for i, g in enumerate(gold.entities):
            if (
                i not in used
                and g.type == e.type
                and fuzz.ratio(match_key(e.name), match_key(g.name)) >= 90
            ):
                used.add(i)
                tp += 1
                break
    return tp


def fact_key(f: Any) -> tuple[str, str, str]:
    return (
        match_key(f.subject),
        normalize_predicate(f.predicate),
        normalize_text(f.object).casefold(),
    )


def score(pairs: list[tuple[ExtractionResult, ExtractionResult]]) -> dict[str, Any]:
    e_tp = e_pred = e_gold = f_tp = f_pred = f_gold = 0
    for pred, gold in pairs:
        e_tp += entity_matches(pred, gold)
        e_pred, e_gold = e_pred + len(pred.entities), e_gold + len(gold.entities)
        gk = {fact_key(f) for f in gold.facts}
        pk = {fact_key(f) for f in pred.facts}
        f_tp += len(gk & pk)
        f_pred, f_gold = f_pred + len(pk), f_gold + len(gk)
    return {"entity": _prf(e_tp, e_pred, e_gold), "fact": _prf(f_tp, f_pred, f_gold)}


def run(label: str, model: str, gold: list[dict[str, Any]], mode: str) -> dict[str, Any]:
    s = get_settings().model_copy(update={"extractor_model": model, "extractor_mode": mode})
    ex = Extractor(get_llm(s), s)
    pairs, first, repaired, invented, n_pred, leaks, lat = [], 0, 0, 0, 0, 0, []
    for g in gold:
        user = g["prompt"][-1]["content"]
        text = user.split("TEXT (extract facts from this only):\n", 1)[-1]
        speaker = user.split("Speaker: ", 1)[1].split(" (", 1)[0]
        st = user.split("(", 1)[1].split(")", 1)[0]
        t0 = time.perf_counter()
        out = ex.extract(
            text,
            speaker=None if speaker == "unknown" else speaker,
            source_type=st,
            occurred_at=datetime(2025, 1, 1),
        )
        lat.append((time.perf_counter() - t0) * 1000)
        first += out.status == "ok" and out.attempts == 1
        repaired += out.status == "ok" and out.attempts == 2
        invented += out.invented
        n_pred += len(out.result.facts) + out.invented
        leaks += sum(detect_secrets(f.object).found for f in out.result.facts)
        pairs.append(
            (out.result, ExtractionResult.model_validate_json(g["completion"][0]["content"]))
        )
    m = score(pairs)
    return {
        "label": label,
        "model": model,
        "n": len(gold),
        **m,
        "json_valid_first": first / len(gold),
        "json_valid_after_repair": (first + repaired) / len(gold),
        "invented_rate": invented / max(1, n_pred),
        "secret_leaks": leaks,
        "latency_median_ms": statistics.median(lat) if lat else 0,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", default="prompt=qwen2.5-1.5b-instruct")
    ap.add_argument("--gold", type=Path, default=GOLD)
    a = ap.parse_args()
    if not a.gold.exists():
        print(
            f"{a.gold} missing: label with training/make_labels.py --gold, hand-correct, save "
            "as gold_test.jsonl",
            file=sys.stderr,
        )
        return 1
    gold = [json.loads(x) for x in a.gold.read_text(encoding="utf-8").splitlines() if x.strip()]
    rows = []
    for spec in a.models.split(","):
        label, model = spec.split("=", 1)
        rows.append(run(label, model, gold, "finetuned" if label != "prompt" else "prompt"))
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "extractor.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
    md = [
        "| Extractor | n | Entity F1 | Fact F1 | JSON valid (1st / repaired) | Invented-fact "
        "rate | Secret leaks | Median latency |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        md.append(
            f"| {r['label']} (`{r['model']}`) | {r['n']} | {r['entity']['f1']:.3f} | "
            f"{r['fact']['f1']:.3f} | {r['json_valid_first']:.0%} / "
            f"{r['json_valid_after_repair']:.0%} | {r['invented_rate']:.1%} | "
            f"{r['secret_leaks']} | {r['latency_median_ms']:.0f} ms |"
        )
    (OUT / "extractor.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
