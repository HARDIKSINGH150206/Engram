"""Ablation deltas next to the run-to-run noise (ADR-0034 follow-up).

LM Studio is not deterministic at temperature 0, so the same system run twice answers a few
questions differently. This puts every ablation's paired difference vs the full system beside the
difference between two runs of the *same* system (Engram and rag), on the same questions, so a
reader can tell a real effect from drift. Reads answer files and the judgment cache only; run
``judge`` on every file first.

    python eval/ablation_noise.py --out eval/results/rule_only_ablations \\
        --full1 eval/results/new_prompt/answers.rule_only.jsonl \\
        --full2 eval/cache/answers.rerun.jsonl \\
        --ablations eval/cache/answers.ablations.jsonl \\
        --rag1 eval/results/new_prompt/answers.jsonl --rag2 eval/cache/answers.rerun.jsonl
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from engram.config import Settings, get_settings
from eval import judge_prompts
from eval.compare_modes import verdict
from eval.stats import paired_diff_ci

ABLATIONS = ("no_graph", "no_rerank", "no_supersession", "no_trust")


def load(path: Path, system: str | None, ablation: str) -> dict[str, dict[str, Any]]:
    rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]
    return {
        r["qid"]: r
        for r in rows
        if r["ablation"] == ablation and (system is None or r["system"] == system)
    }


def scored(
    rows: dict[str, dict[str, Any]], s: Settings, cache: dict[str, dict[str, Any]]
) -> dict[str, tuple[bool, bool]]:
    """qid -> (correct, correct without masked-id credit)."""
    out = {}
    for q, r in rows.items():
        ok, how = verdict(r, s, cache)
        out[q] = (ok, ok and how != judge_prompts.MASKED_REASON)
    return out


def diff(
    a: dict[str, tuple[bool, bool]],
    b: dict[str, tuple[bool, bool]],
    s: Settings,
    qids: list[str],
    idx: int,
) -> dict[str, Any]:
    d = paired_diff_ci(
        [float(a[q][idx]) for q in qids],
        [float(b[q][idx]) for q in qids],
        seed=s.bootstrap_seed,
        resamples=s.bootstrap_resamples,
    )
    return {
        "n": len(qids),
        "diff": d.mean,
        "ci": [d.lo, d.hi],
        "gained": sum(a[q][idx] and not b[q][idx] for q in qids),
        "lost": sum(b[q][idx] and not a[q][idx] for q in qids),
    }


def fmt(d: dict[str, Any]) -> str:
    return (
        f"{d['diff'] * 100:+.1f} [{d['ci'][0] * 100:.1f}, {d['ci'][1] * 100:.1f}] "
        f"(+{d['gained']}/-{d['lost']})"
    )


def verdict_word(effect: dict[str, Any], noise: dict[str, Any]) -> str:
    """Compare the ablation's net question change with the noise run's, same question set."""
    net, flips = effect["gained"] - effect["lost"], noise["gained"] + noise["lost"]
    if abs(net) <= flips:
        return "within noise"
    return (
        "beyond noise"
        if effect["ci"][0] > 0 or effect["ci"][1] < 0
        else "beyond noise (CI spans 0)"
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--full1", type=Path, required=True, help="Engram full, run 1")
    ap.add_argument("--full2", type=Path, required=True, help="Engram full, run 2")
    ap.add_argument("--ablations", type=Path, required=True)
    ap.add_argument("--rag1", type=Path, required=True)
    ap.add_argument("--rag2", type=Path, required=True)
    ap.add_argument("--judgments", type=Path, default=Path("eval/cache/judgments.jsonl"))
    a = ap.parse_args(argv)
    s = get_settings()
    cache = {
        r["key"]: r
        for r in (
            json.loads(x) for x in a.judgments.read_text(encoding="utf-8").splitlines() if x.strip()
        )
    }
    full1 = scored(load(a.full1, "engram", "full"), s, cache)
    full2 = scored(load(a.full2, "engram", "full"), s, cache)
    rag1 = scored(load(a.rag1, "rag", "full"), s, cache)
    rag2 = scored(load(a.rag2, "rag", "full"), s, cache)
    if not (set(full1) == set(full2) == set(rag1) == set(rag2)):
        raise SystemExit("the four full runs must cover the same questions")
    all_q = sorted(full1)
    scam_q = sorted(q for q, r in load(a.full1, "engram", "full").items() if r["source"] == "scam")
    data: dict[str, Any] = {"n_questions": len(all_q), "runs": {}, "ablations": {}}
    L = [
        "# Ablations and run-to-run noise (rule_only, new prompt)",
        "",
        f"Answerer and judge as in `../new_prompt/README.md`; Engram runs use `SUFFICIENCY_MODE="
        f"rule_only` (ADR-0034). {len(all_q)} questions; `no_trust` exists only for the "
        f"{len(scam_q)} Scam Shield questions, so every comparison for it uses those questions "
        "and its noise row is restricted to them too. `(+g/-l)` = questions gained / lost "
        "relative to the second system in the pair. Judge rules ADR-0031; the second number in "
        "each cell is the accuracy difference without masked-id credit.",
        "",
        "## Table 1. Run-to-run noise (same system, run 2 minus run 1)",
        "",
        "| System | Questions | Run 1 correct | Run 2 correct | Δ accuracy pts [paired 95% CI] | "
        "Δ without masked-id credit | Identical answer text |",
        "|---|---|---|---|---|---|---|",
    ]
    noise: dict[str, dict[str, dict[str, Any]]] = {}
    texts = {
        "engram": (load(a.full1, "engram", "full"), load(a.full2, "engram", "full")),
        "rag": (load(a.rag1, "rag", "full"), load(a.rag2, "rag", "full")),
    }
    for name, (r1, r2) in (("engram", (full1, full2)), ("rag", (rag1, rag2))):
        for label, qids in (("all", all_q), ("scam only", scam_q)):
            d = diff(r2, r1, s, qids, 0)
            ds = diff(r2, r1, s, qids, 1)
            noise.setdefault(name, {})[label] = d
            same = sum(texts[name][0][q]["answer"] == texts[name][1][q]["answer"] for q in qids)
            L.append(
                f"| {name} ({label}) | {len(qids)} | {sum(r1[q][0] for q in qids)} | "
                f"{sum(r2[q][0] for q in qids)} | {fmt(d)} | {fmt(ds)} | {same}/{len(qids)} |"
            )
            data["runs"][f"{name}:{label}"] = {
                "noise": d,
                "noise_no_masked": ds,
                "identical_text": same,
            }
    L += [
        "",
        "## Table 2. Ablation vs full Engram (run 1), with the noise on the same questions beside it",
        "",
        "| Ablation | Questions | Accuracy | Δ vs full [paired 95% CI] (+g/-l) | "
        "Δ without masked-id credit | Noise: Engram run 2 vs run 1 (+g/-l) | Reading |",
        "|---|---|---|---|---|---|---|",
    ]
    for ab in ABLATIONS:
        rows = scored(load(a.ablations, "engram", ab), s, cache)
        qids = sorted(rows)
        if not qids:
            raise SystemExit(f"no answers for ablation {ab} in {a.ablations}")
        if set(qids) - set(full1):
            raise SystemExit(f"{ab} answered questions outside the full run")
        eff = diff(rows, full1, s, qids, 0)
        eff_s = diff(rows, full1, s, qids, 1)
        nz = diff(full2, full1, s, qids, 0)  # noise on exactly these questions
        word = verdict_word(eff, nz)
        data["ablations"][ab] = {
            "n": len(qids),
            "accuracy": sum(rows[q][0] for q in qids) / len(qids),
            "effect": eff,
            "effect_no_masked": eff_s,
            "noise_same_questions": nz,
            "reading": word,
        }
        L.append(
            f"| {ab} | {len(qids)} | {sum(rows[q][0] for q in qids) / len(qids) * 100:.1f}% | "
            f"{fmt(eff)} | {fmt(eff_s)} | {fmt(nz)} | {word} |"
        )
    L += [
        "",
        "Reading rule: an ablation is called *beyond noise* only if its net change in questions "
        "(gained minus lost) is larger than the number of questions that flipped between the two "
        "full runs on the same questions. This is a coarse screen, not a significance test: the "
        "noise estimate is one rerun.",
        "",
    ]
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "ablation_noise.md").write_text("\n".join(L), encoding="utf-8")
    (a.out / "ablation_noise.json").write_text(json.dumps(data, indent=1), encoding="utf-8")
    print(f"wrote {a.out / 'ablation_noise.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
