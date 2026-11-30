"""Extractor evaluation on the hand-corrected gold set: prompt-only vs QLoRA. Spec: docs/09 §7.

Metrics: JSON validity (first try / after repair), entity F1 (normalized name, rapidfuzz ≥ 90,
same type), fact F1 (subject, predicate after synonym map, normalized object) overall and per
slice, invented-fact rate (evidence not in input), facts not in gold, secret leakage (must be 0),
median latency. Each request is rebuilt from the record's Speaker/Time header, so it equals the
record's own prompt. Writes eval/results/extractor.{json,md} (Table 5).

Diagnostics next to the spec metrics: why the guard dropped facts (undeclared subject, undeclared
entity object, evidence not in the input; the guard counts all three as "invented") and the
pre-guard fact F1 on the raw model output (separates extraction quality from schema compliance).
All metrics are computed from the stored raw outputs, so ``--rescore`` recomputes them from an
existing extractor.json without calling LM Studio.

    python eval/eval_extractor.py --models prompt=qwen2.5-1.5b-instruct,qlora=engram-extractor
    python eval/eval_extractor.py --rescore eval/results/extractor.json
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from rapidfuzz import fuzz

from engram.config import get_settings
from engram.extract.extractor import Extractor
from engram.extract.lmstudio import get_llm
from engram.graph.predicates import normalize_predicate
from engram.graph.resolve import match_key
from engram.graph.schema import ExtractionResult, evidence_in_source, normalize_text
from engram.guardrails.pii import detect_secrets
from engram.guardrails.rails import SchemaGuard, extract_json

GOLD = Path("training/data/gold_test.jsonl")
OUT = Path("eval/results")
MARKER = "TEXT (extract facts from this only):\n"


def parse_header(user: str) -> tuple[str, str | None, str, datetime]:
    """(text, speaker, source_type, occurred_at) from a ``Speaker: s (type)\\nTime: t`` turn."""
    head, text = user.split(MARKER, 1)
    speaker = head.split("Speaker: ", 1)[1].split(" (", 1)[0]
    source_type = head.split("(", 1)[1].split(")", 1)[0]
    occurred = datetime.fromisoformat(head.split("Time: ", 1)[1].split("\n", 1)[0])
    return text, None if speaker == "unknown" else speaker, source_type, occurred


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


def fact_counts(pred: ExtractionResult, gold: ExtractionResult) -> tuple[int, int, int]:
    """(matched, predicted, gold) distinct fact keys for one item."""
    gk = {fact_key(f) for f in gold.facts}
    pk = {fact_key(f) for f in pred.facts}
    return len(gk & pk), len(pk), len(gk)


def score(
    pairs: list[tuple[ExtractionResult, ExtractionResult]], slices: list[str] | None = None
) -> dict[str, Any]:
    e_tp = e_pred = e_gold = f_tp = f_pred = f_gold = 0
    by_slice: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])
    for i, (pred, gold) in enumerate(pairs):
        e_tp += entity_matches(pred, gold)
        e_pred, e_gold = e_pred + len(pred.entities), e_gold + len(gold.entities)
        tp, n_p, n_g = fact_counts(pred, gold)
        f_tp, f_pred, f_gold = f_tp + tp, f_pred + n_p, f_gold + n_g
        if slices is not None:
            c = by_slice[slices[i]]
            c[0], c[1], c[2] = c[0] + tp, c[1] + n_p, c[2] + n_g
    out: dict[str, Any] = {
        "entity": _prf(e_tp, e_pred, e_gold),
        "fact": _prf(f_tp, f_pred, f_gold),
        "fact_counts": {"matched": f_tp, "predicted": f_pred, "gold": f_gold},
        "facts_not_in_gold": f_pred - f_tp,
    }
    if slices is not None:
        out["fact_by_slice"] = {
            k: {**_prf(*c), "matched": c[0], "predicted": c[1], "gold": c[2]}
            for k, c in by_slice.items()
        }
    return out


def raw_facts(raw: str) -> list[dict[str, Any]]:
    """Fact dicts from a raw output, leniently (no schema validation); [] if not JSON."""
    try:
        data = json.loads(extract_json(raw))
    except (json.JSONDecodeError, ValueError):
        return []
    facts = data.get("facts") if isinstance(data, dict) else None
    return [f for f in facts if isinstance(f, dict)] if isinstance(facts, list) else []


def raw_fact_keys(raw: str) -> set[tuple[str, str, str]]:
    keys = set()
    for f in raw_facts(raw):
        try:
            keys.add(
                (
                    match_key(str(f.get("subject", ""))),
                    normalize_predicate(str(f.get("predicate", ""))),
                    normalize_text(str(f.get("object", ""))).casefold(),
                )
            )
        except ValueError:
            continue
    return keys


def drop_reasons(raw: str, source: str) -> dict[str, int]:
    """Why ``post_validate`` drops facts of a schema-valid output (same checks, same order)."""
    out = {"undeclared_subject": 0, "undeclared_object": 0, "evidence_not_in_input": 0}
    try:
        result = ExtractionResult.model_validate_json(extract_json(raw))
    except ValueError:
        return out
    names = {e.name.casefold() for e in result.entities}
    for e in result.entities:
        names.update(a.casefold() for a in e.aliases)
    for f in result.facts:
        if f.subject.casefold() not in names:
            out["undeclared_subject"] += 1
        elif f.object_is_entity and f.object.casefold() not in names:
            out["undeclared_object"] += 1
        elif not evidence_in_source(f.evidence, source):
            out["evidence_not_in_input"] += 1
    return out


def run(label: str, model: str, gold: list[dict[str, Any]], mode: str) -> dict[str, Any]:
    s = get_settings().model_copy(update={"extractor_model": model, "extractor_mode": mode})
    ex = Extractor(get_llm(s), s)
    items: list[dict[str, Any]] = []
    for g in gold:
        text, speaker, st, occurred = parse_header(g["prompt"][-1]["content"])
        t0 = time.perf_counter()
        out = ex.extract(text, speaker=speaker, source_type=st, occurred_at=occurred)
        items.append(
            {
                "id": g["id"],
                "slice": g["slice"],
                "status": out.status,
                "attempts": out.attempts,
                "latency_ms": round((time.perf_counter() - t0) * 1000),
                "raw": out.raw,
            }
        )
    return summarize(label, model, mode, gold, items)


def summarize(
    label: str, model: str, mode: str, gold: list[dict[str, Any]], items: list[dict[str, Any]]
) -> dict[str, Any]:
    """All metrics from the stored raw outputs (the guard is deterministic)."""
    guard = SchemaGuard(use_guardrails_ai=get_settings().use_guardrails_ai)
    by_id = {g["id"]: g for g in gold}
    pairs, raw_pairs, slices = [], [], []
    first = repaired = invented = n_pred = leaks = 0
    reasons = {"undeclared_subject": 0, "undeclared_object": 0, "evidence_not_in_input": 0}
    for it in items:
        g = by_id[it["id"]]
        text = parse_header(g["prompt"][-1]["content"])[0]
        gold_result = ExtractionResult.model_validate_json(g["completion"][0]["content"])
        result = ExtractionResult()
        it["invented"] = 0
        if it["status"] == "ok":
            outcome = guard.validate(it["raw"], text)
            if outcome.result is None:
                raise ValueError(f"{it['id']}: stored ok output no longer validates")
            result = outcome.result
            first += it["attempts"] == 1
            repaired += it["attempts"] == 2
            invented += outcome.invented
            it["invented"] = outcome.invented
            n_pred += len(result.facts) + outcome.invented
            for k, v in drop_reasons(it["raw"], text).items():
                reasons[k] += v
        leaks += sum(detect_secrets(f.object).found for f in result.facts)
        pairs.append((result, gold_result))
        slices.append(g["slice"])
        tp, n_p, n_g = fact_counts(result, gold_result)
        it.update({"matched": tp, "predicted": n_p, "gold": n_g})
        rk = raw_fact_keys(it["raw"])
        gk = {fact_key(f) for f in gold_result.facts}
        raw_pairs.append((len(rk & gk), len(rk), len(gk), g["slice"]))
    m = score(pairs, slices)
    r_tp, r_p, r_g = (sum(x[i] for x in raw_pairs) for i in range(3))
    raw_slice: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])
    for tp, n_p, n_g, sl in raw_pairs:
        c = raw_slice[sl]
        c[0], c[1], c[2] = c[0] + tp, c[1] + n_p, c[2] + n_g
    lat = [it["latency_ms"] for it in items if "latency_ms" in it]
    n = len(items)
    return {
        "label": label,
        "model": model,
        "mode": mode,
        "n": n,
        **m,
        "json_valid_first": first / n,
        "json_valid_after_repair": (first + repaired) / n,
        "json_valid_first_n": first,
        "json_valid_after_repair_n": first + repaired,
        "quarantined": n - first - repaired,
        "invented": invented,
        "predicted_incl_invented": n_pred,
        "invented_rate": invented / max(1, n_pred),
        "dropped_by_reason": reasons,
        "fact_pre_guard": {
            **_prf(r_tp, r_p, r_g),
            "matched": r_tp,
            "predicted": r_p,
            "gold": r_g,
        },
        "fact_pre_guard_by_slice": {
            k: {**_prf(*c), "matched": c[0], "predicted": c[1], "gold": c[2]}
            for k, c in raw_slice.items()
        },
        "secret_leaks": leaks,
        "latency_median_ms": statistics.median(lat) if lat else 0,
        "items": items,
    }


def render_md(rows: list[dict[str, Any]]) -> list[str]:
    md = [
        "| Extractor | n | Fact P / R / F1 | Entity F1 | JSON valid (1st / repaired) | "
        'Dropped by guard ("invented") | Facts not in gold | Secret leaks | Median latency |',
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        f, n = r["fact"], r["n"]
        md.append(
            f"| {r['label']} (`{r['model']}`) | {n} | {f['p']:.3f} / {f['r']:.3f} / "
            f"**{f['f1']:.3f}** | {r['entity']['f1']:.3f} | {r['json_valid_first_n']}/{n} / "
            f"{r['json_valid_after_repair_n']}/{n} | {r['invented']}/"
            f"{r['predicted_incl_invented']} ({r['invented_rate']:.1%}) | "
            f"{r['facts_not_in_gold']}/{r['fact_counts']['predicted']} | {r['secret_leaks']} | "
            f"{r['latency_median_ms']:.0f} ms |"
        )
    md += [
        "",
        "Guard drops by reason, and fact F1 on the raw output before the guard (diagnostic):",
        "",
        "| Extractor | Quarantined (invalid JSON/schema) | Undeclared subject | "
        "Undeclared entity object | Evidence not in input | Pre-guard fact P / R / F1 |",
        "|---|---|---|---|---|---|",
    ]
    for r in rows:
        d, pg = r["dropped_by_reason"], r["fact_pre_guard"]
        md.append(
            f"| {r['label']} | {r['quarantined']}/{r['n']} | {d['undeclared_subject']} | "
            f"{d['undeclared_object']} | {d['evidence_not_in_input']} | "
            f"{pg['p']:.3f} / {pg['r']:.3f} / {pg['f1']:.3f} |"
        )
    slices = sorted({s for r in rows for s in r["fact_by_slice"]})
    md += ["", "Fact F1 by slice, after the guard (P / R / F1; matched / predicted / gold):", ""]
    md.append("| Slice | " + " | ".join(r["label"] for r in rows) + " |")
    md.append("|---|" + "---|" * len(rows))
    for s in slices:
        cells = []
        for r in rows:
            c = r["fact_by_slice"].get(s)
            cells.append(
                f"{c['p']:.2f} / {c['r']:.2f} / **{c['f1']:.2f}** "
                f"({c['matched']}/{c['predicted']}/{c['gold']})"
                if c
                else "—"
            )
        md.append(f"| {s} | " + " | ".join(cells) + " |")
    return md


def write(report: dict[str, Any]) -> list[str]:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "extractor.json").write_text(
        json.dumps(report, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    md = render_md(report["systems"])
    (OUT / "extractor.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    return md


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", default="prompt=qwen2.5-1.5b-instruct")
    ap.add_argument("--gold", type=Path, default=GOLD)
    ap.add_argument(
        "--rescore", type=Path, help="recompute metrics from a saved extractor.json (no LLM)"
    )
    a = ap.parse_args()
    if not a.gold.exists():
        print(
            f"{a.gold} missing: label with training/make_labels.py --gold, hand-correct, save "
            "as gold_test.jsonl",
            file=sys.stderr,
        )
        return 1
    gold = [json.loads(x) for x in a.gold.read_text(encoding="utf-8").splitlines() if x.strip()]
    if a.rescore:
        report = json.loads(a.rescore.read_text(encoding="utf-8"))
        rows = []
        for r in report["systems"]:
            row = summarize(r["label"], r["model"], r["mode"], gold, r["items"])
            if not any("latency_ms" in it for it in r["items"]):  # saved before per-item latency
                row["latency_median_ms"] = r["latency_median_ms"]
            rows.append(row)
        report["systems"] = rows
        report["rescored_utc"] = datetime.now(UTC).isoformat(timespec="seconds")
    else:
        rows = []
        for spec in a.models.split(","):
            label, model = spec.split("=", 1)
            rows.append(run(label, model, gold, "finetuned" if label != "prompt" else "prompt"))
        report = {
            "gold": a.gold.name,
            "gold_rows": len(gold),
            "temperature": 0,
            "created_utc": datetime.now(UTC).isoformat(timespec="seconds"),
            "systems": rows,
        }
    print("\n".join(write(report)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
