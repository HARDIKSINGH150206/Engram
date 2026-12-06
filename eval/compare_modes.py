"""Compare okf, rag and Engram's sufficiency modes on the same questions (ADR-0032).

Reads answer files and the judgment cache only (no LLM, no database); run the ``judge`` command on
every file first. A verdict is either deterministic (``judge_prompts.rule_verdict``: abstaining on
an answerable question is wrong; a masked id counts only if it can be unmasked to the gold id) or
the cached LLM verdict. Writes ``modes_comparison.{md,json}``.

    python eval/compare_modes.py --out eval/results/new_prompt \\
        okf=eval/cache/answers.jsonl:okf rag=eval/cache/answers.jsonl:rag \\
        engram=eval/cache/answers.jsonl:engram \\
        engram_rule_only=eval/cache/answers.rule_only.jsonl:engram ...

Each argument is ``label=path[:system]``; ``system`` filters rows (full runs only).
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from engram.config import Settings, get_settings
from engram.extract import prompts
from eval import judge_prompts
from eval.run_eval import judgment_key
from eval.stats import bootstrap_ci, paired_diff_ci

JUDGMENTS = Path("eval/cache/judgments.jsonl")
MASKED = "masked id consistent with gold"


def read_rows(path: Path, system: str | None) -> list[dict[str, Any]]:
    rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]
    return [
        r for r in rows if r["ablation"] == "full" and (system is None or r["system"] == system)
    ]


def category(r: dict[str, Any]) -> str:
    return "abstention" if r["abstention_q"] else str(r["category"])


def verdict(r: dict[str, Any], s: Settings, cache: dict[str, dict[str, Any]]) -> tuple[bool, str]:
    """(correct, how). ``how``: the rule's reason, or ``judge``. Raises if not judged yet."""
    ruled = judge_prompts.rule_verdict(r)
    if ruled is not None:
        return ruled
    j = cache.get(judgment_key(r, s))
    if j is None or not j.get("parsed") or j.get("correct") is None:
        raise SystemExit(f"{r['qid']} ({r['system']}) has no parsed judgment; run `judge` first")
    return bool(j["correct"]), "judge"


def is_abstention(r: dict[str, Any]) -> bool:
    return bool(r.get("abstained")) or judge_prompts.is_abstention_text(r["answer"])


def summarize(
    rows: list[dict[str, Any]], s: Settings, cache: dict[str, dict[str, Any]]
) -> dict[str, Any]:
    v = {r["qid"]: verdict(r, s, cache) for r in rows}
    by_q = {r["qid"]: r for r in rows}
    ans = [q for q, r in by_q.items() if category(r) != "abstention"]
    una = [q for q, r in by_q.items() if category(r) == "abstention"]
    cats: dict[str, list[float]] = defaultdict(list)
    for q, r in by_q.items():
        cats[category(r)].append(float(v[q][0]))
    masked_only = [q for q in ans if v[q][0] and v[q][1] == MASKED]
    ci = bootstrap_ci(
        [float(v[q][0]) for q in by_q], seed=s.bootstrap_seed, resamples=s.bootstrap_resamples
    )
    return {
        "n": len(rows),
        "correct": sum(x[0] for x in v.values()),
        "accuracy": ci.mean,
        "ci": [ci.lo, ci.hi],
        "by_category": {
            c: {"n": len(x), "correct": int(sum(x)), "accuracy": sum(x) / len(x)}
            for c, x in sorted(cats.items())
        },
        "answerable": {
            "n": len(ans),
            "correct": sum(v[q][0] for q in ans),
            "abstained": sum(is_abstention(by_q[q]) for q in ans),
            "masked_only_correct": len(masked_only),
            "exact_or_judged_correct": sum(v[q][0] for q in ans) - len(masked_only),
            "masked_only_qids": masked_only,
        },
        "unanswerable": {
            "n": len(una),
            "correct_abstentions": sum(v[q][0] for q in una),
            "wrong": [q for q in una if not v[q][0]],
        },
        "cost": {
            "median_latency_ms": int(statistics.median(r["latency_ms"] for r in rows)),
            "mean_llm_calls": round(statistics.fmean(r["llm_calls"] for r in rows), 2),
            "median_tokens_in": int(statistics.median(r["tokens_in"] for r in rows)),
        },
        "verdicts": {q: x[0] for q, x in v.items()},
    }


def paired(
    a: dict[str, Any], b: dict[str, Any], s: Settings, qids: list[str] | None = None
) -> dict[str, Any]:
    ids = sorted(set(a["verdicts"]) & set(b["verdicts"]) if qids is None else qids)
    d = paired_diff_ci(
        [float(a["verdicts"][q]) for q in ids],
        [float(b["verdicts"][q]) for q in ids],
        seed=s.bootstrap_seed,
        resamples=s.bootstrap_resamples,
    )
    return {
        "n": len(ids),
        "diff": d.mean,
        "ci": [d.lo, d.hi],
        "gained": [q for q in ids if a["verdicts"][q] and not b["verdicts"][q]],
        "lost": [q for q in ids if b["verdicts"][q] and not a["verdicts"][q]],
    }


def pct(x: float) -> str:
    return f"{x * 100:.1f}"


def delta(d: dict[str, Any]) -> str:
    return f"{d['diff'] * 100:+.1f} [{d['ci'][0] * 100:.1f}, {d['ci'][1] * 100:.1f}]"


def render(data: dict[str, Any], base: str) -> str:
    sy = data["systems"]
    labels = list(sy)
    L = [
        "# Engram sufficiency modes vs okf and rag (new answer prompt)",
        "",
        f"Generated by `eval/compare_modes.py`. Answerer `{data['answer_model']}`, judge "
        f"`{data['judge_model']}`, prompt hash `{data['prompt_hash']}`, "
        f"{sy[labels[0]]['n']} questions per system. Judge rules (ADR-0031): abstaining on an "
        "answerable question is incorrect; a masked id (`job•••@okfake`) counts only if it can be "
        "unmasked to the gold id. **No default was changed**; this is for choosing one.",
        "",
        "## Table A. Accuracy (%) with 95% bootstrap CI",
        "",
        "| System | n | Correct | Accuracy [CI] | Accuracy without masked-id credit |",
        "|---|---|---|---|---|",
    ]
    for k in labels:
        x = sy[k]
        strict = (x["correct"] - x["answerable"]["masked_only_correct"]) / x["n"]
        L.append(
            f"| {k} | {x['n']} | {x['correct']} | {pct(x['accuracy'])} "
            f"[{pct(x['ci'][0])}, {pct(x['ci'][1])}] | {pct(strict)} |"
        )
    cats = sorted({c for x in sy.values() for c in x["by_category"]})
    L += [
        "",
        "## Table B. Accuracy (%) by question type",
        "",
        "| Type | n | " + " | ".join(labels) + " |",
        "|---|---|" + "---|" * len(labels),
    ]
    for c in cats:
        n = next(x["by_category"][c]["n"] for x in sy.values() if c in x["by_category"])
        cells = [
            pct(x["by_category"][c]["accuracy"]) if c in x["by_category"] else "-"
            for x in sy.values()
        ]
        L.append(f"| {c} | {n} | " + " | ".join(cells) + " |")
    L += [
        "",
        "## Table C. Unanswerable questions: correct abstentions",
        "",
        "`fail_open` must not turn correct abstentions into wrong answers.",
        "",
        "| System | Unanswerable n | Correct abstentions | Rate | Wrong (answered or judged wrong) |",
        "|---|---|---|---|---|",
    ]
    for k in labels:
        u = sy[k]["unanswerable"]
        rate = u["correct_abstentions"] / u["n"] if u["n"] else float("nan")
        wrong = ", ".join(u["wrong"]) or "-"
        L.append(f"| {k} | {u['n']} | {u['correct_abstentions']} | {pct(rate)}% | {wrong} |")
    L += [
        "",
        "## Table D. Answerable questions: abstentions and masked-id credit",
        "",
        "| System | Answerable n | Abstained | Correct | Correct only via a masked id | "
        "Correct otherwise |",
        "|---|---|---|---|---|---|",
    ]
    for k in labels:
        a = sy[k]["answerable"]
        L.append(
            f"| {k} | {a['n']} | {a['abstained']} | {a['correct']} | "
            f"{a['masked_only_correct']} | {a['exact_or_judged_correct']} |"
        )
    L += [
        "",
        f"## Table E. Paired difference vs `{base}` (accuracy points, 95% paired bootstrap CI)",
        "",
        "| System | All questions | Answerable only | Unanswerable only | Gained | Lost |",
        "|---|---|---|---|---|---|",
    ]
    for k, p in data["paired"].items():
        L.append(
            f"| {k} | {delta(p['all'])} | {delta(p['answerable'])} | {delta(p['unanswerable'])} | "
            f"{', '.join(p['all']['gained']) or '-'} | {', '.join(p['all']['lost']) or '-'} |"
        )
    L += [
        "",
        "## Table F. Cost per question",
        "",
        "| System | Median latency (ms) | Mean LLM calls | Median tokens in |",
        "|---|---|---|---|",
    ]
    for k in labels:
        c = sy[k]["cost"]
        L.append(
            f"| {k} | {c['median_latency_ms']} | {c['mean_llm_calls']} | {c['median_tokens_in']} |"
        )
    L += [""]
    return "\n".join(L)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("specs", nargs="+", help="label=path[:system]")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--base", default="engram", help="label the others are compared against")
    ap.add_argument("--judgments", type=Path, default=JUDGMENTS)
    a = ap.parse_args(argv)
    s = get_settings()
    cache = {
        r["key"]: r
        for r in (
            json.loads(x) for x in a.judgments.read_text(encoding="utf-8").splitlines() if x.strip()
        )
    }
    systems: dict[str, Any] = {}
    rows_by: dict[str, list[dict[str, Any]]] = {}
    for spec in a.specs:
        label, rest = spec.split("=", 1)
        path, _, system = rest.partition(":")
        rows_by[label] = read_rows(Path(path), system or None)
        systems[label] = summarize(rows_by[label], s, cache)
    qsets = {label: {r["qid"] for r in rows} for label, rows in rows_by.items()}
    if len({frozenset(q) for q in qsets.values()}) != 1:
        raise SystemExit(
            f"systems answered different question sets: { {k: len(v) for k, v in qsets.items()} }"
        )
    base = systems[a.base]
    una = [
        q for q, r in {r["qid"]: r for r in rows_by[a.base]}.items() if category(r) == "abstention"
    ]
    ans = [q for q in base["verdicts"] if q not in set(una)]
    pair = {
        k: {
            "all": paired(x, base, s),
            "answerable": paired(x, base, s, sorted(ans)),
            "unanswerable": paired(x, base, s, sorted(una)),
        }
        for k, x in systems.items()
        if k != a.base
    }
    any_row = next(iter(rows_by.values()))[0]
    data = {
        "answer_model": any_row["answer_model"],
        "judge_model": s.judge_model,
        "prompt_hash": prompts.prompt_hash(),
        "base": a.base,
        "systems": systems,
        "paired": pair,
    }
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "modes_comparison.md").write_text(render(data, a.base), encoding="utf-8")
    slim = {k: {kk: vv for kk, vv in x.items() if kk != "verdicts"} for k, x in systems.items()}
    (a.out / "modes_comparison.json").write_text(
        json.dumps({**data, "systems": slim}, indent=1, default=str), encoding="utf-8"
    )
    print(f"wrote {a.out / 'modes_comparison.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
