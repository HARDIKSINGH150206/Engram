"""Benchmark orchestrator: ingest | answer | judge | report | smoke.

Spec: docs/08 §3. Caches extraction (the eval SQLite store itself: re-ingesting an episode is a
no-op by hash), answers (``eval/cache/answers.jsonl`` keyed by system, ablation, question,
answerer and prompt hash) and judgments (``eval/cache/judgments.jsonl`` keyed by answer hash,
judge and judge-prompt hash). Reruns are free; ``--force`` invalidates.

    python eval/run_eval.py ingest  [--set all|lme|scam] [--limit N]
    python eval/run_eval.py reindex [--set all|lme|scam]   # derived indexes, real embedder only
    python eval/run_eval.py answer  --systems okf,rag,engram [--ablations no_graph,...]
    python eval/run_eval.py judge
    python eval/run_eval.py report
    python eval/run_eval.py smoke   --n 20 [--fake]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import re
import subprocess
import sys
import tempfile
import time
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from engram.config import Settings, configure_logging, get_settings
from engram.errors import BackendUnavailable, LMUnavailable, NotFound
from engram.extract import prompts
from engram.graph.schema import SourceType
from eval import judge_prompts
from eval.eval_data import (
    EvalQuestion,
    lme_sample_path,
    lme_sessions,
    load_lme,
    load_scam,
    scam_files,
)
from eval.stats import bootstrap_ci, median_p90, paired_diff_ci
from eval.systems import SYSTEMS

LOG = logging.getLogger("engram.eval")
JUDGE_ATTEMPTS = 3
CACHE = Path("eval/cache")
RESULTS = Path("eval/results")
ABLATIONS = ["no_graph", "no_rerank", "no_supersession", "no_trust"]
FAMILIES = ("qwen", "llama", "gemma", "mistral", "phi", "deepseek", "fake")


# ---------------------------------------------------------------------------- setup
def eval_settings(base: Settings | None = None, root: Path = CACHE) -> Settings:
    s = base or get_settings()
    return s.model_copy(
        update={
            "engram_db_path": root / "engram_eval.db",
            "chroma_dir": root / "chroma",
            "okf_dir": root / "okf",
            "log_dir": Path("data/logs"),
            "okf_autowrite": False,
            "user_aliases": "Asha",
            "strict_backends": not (base or get_settings()).fake_llm,
        }
    )


def backend_tag(s: Settings) -> str:
    """Retrieval backends an answer was produced with; part of the answer cache key."""
    emb = s.embed_model if s.embed_backend == "st" else "hash-384"
    rr = s.rerank_model if s.rerank_backend == "cross_encoder" else "lexical"
    return f"{emb}|{rr}|{'strict' if s.strict_backends else 'lenient'}"


def reindex_namespaces(existing: list[str], qs: list[EvalQuestion]) -> list[str]:
    """Namespaces of these questions that exist, including ablation copies (``<ns>__notrust``),
    whose vectors may still sit in a fallback embedder's collection."""
    wanted = {q.namespace for q in qs}
    return sorted(ns for ns in existing if ns.split("__", 1)[0] in wanted)


def preflight_backends(s: Settings) -> None:
    """Load the real embedder and reranker or fail: a benchmark must never run on the hashing /
    lexical stand-ins (they silently replaced bge in the 2026-12-01 run, see STATUS)."""
    if not s.strict_backends:
        return
    from engram.retrieve.dense import get_embedder
    from engram.retrieve.rerank import get_reranker

    emb, rr = get_embedder(s), get_reranker(s)
    LOG.info("backends: embedder=%s reranker=%s", emb.name, rr.name)
    if emb.name.startswith("hash") or rr.name == "lexical":
        raise BackendUnavailable(f"fallback backend in use: embedder={emb.name} reranker={rr.name}")


def family(model: str) -> str:
    m = model.lower()
    return next((f for f in FAMILIES if f in m), m.split("-")[0])


def check_fairness(s: Settings) -> None:
    """CLAUDE.md rule 9: judge ≠ answerer, different family."""
    if s.fake_llm:
        return
    if s.judge_model == s.answer_model or family(s.judge_model) == family(s.answer_model):
        raise SystemExit(
            f"judge model {s.judge_model!r} must be a different family from the "
            f"answerer {s.answer_model!r}"
        )


def engine(s: Settings) -> Any:
    from engram.api import Engram

    return Engram(s)


def questions(which: str, limit: int | None, eval_n: int = 100) -> list[EvalQuestion]:
    """Scam set + the stratified LongMemEval sample for ``EVAL_N`` (docs/08 §2.1, §3.4)."""
    out: list[EvalQuestion] = []
    if which in ("all", "scam"):
        out += load_scam()
    if which in ("all", "lme"):
        sample = lme_sample_path(eval_n)
        if not sample.exists():
            raise SystemExit(
                f"{sample} missing for EVAL_N={eval_n}: run "
                f"python eval/sample_questions.py --n {eval_n} --out {sample}"
            )
        try:
            out += load_lme(sample=sample)
        except FileNotFoundError as exc:
            if which == "lme":
                raise SystemExit(str(exc)) from exc
            LOG.warning("%s; LongMemEval skipped", exc)
    return out[:limit] if limit else out


def git_sha() -> str:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"], text=True, stderr=subprocess.DEVNULL
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def metadata(s: Settings) -> dict[str, Any]:
    import os

    return {
        "git_sha": git_sha(),
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "answer_model": s.answer_model,
        "judge_model": s.judge_model,
        "extractor_model": s.extractor_model,
        "extractor_mode": s.extractor_mode,
        "embed_model": s.embed_model if s.embed_backend == "st" else "hash-384",
        "rerank_model": s.rerank_model if s.rerank_backend == "cross_encoder" else "lexical",
        "lmstudio_version": os.environ.get("LMSTUDIO_VERSION", "unrecorded"),
        "seeds": {"eval": s.eval_seed, "bootstrap": s.bootstrap_seed},
        "eval_n": s.eval_n,
        "lme_sample": str(lme_sample_path(s.eval_n)),
        "answer_prompt_hash": prompts.prompt_hash(),
        "judge_prompt_hash": judge_prompts.prompt_set_hash(),
        "fake_llm": s.fake_llm,
        "strict_backends": s.strict_backends,
    }


# ---------------------------------------------------------------------------- ingest
def ingest(e: Any, qs: list[EvalQuestion], *, no_trust: bool = False) -> None:
    done: set[str] = set()
    t0 = time.time()
    todo = sorted({q.namespace for q in qs})
    for i, ns in enumerate(todo, 1):
        target = ns + "__notrust" if no_trust else ns
        if target in done or e.store.get_meta(target, "eval_ingested") == "1":
            continue
        if ns.startswith("scam_"):
            for f in scam_files(ns):
                e.ingest_jsonl(f, namespace=target, actor="eval", no_trust=no_trust)
            if ns == "scam_main":  # the user's confirmed judgement, as in the demo (docs/05 §3)
                for f in e.list_facts(namespace=target, predicate="assessed_as"):
                    if f.object == "scammer":
                        e.confirm_fact(f.id, namespace=target, actor="eval")
        else:
            qid = next(q.id for q in qs if q.namespace == ns)
            for sid, when, turns in lme_sessions(qid):
                for j, turn in enumerate(turns):
                    role = turn["role"]
                    st = SourceType.CHAT_USER if role == "user" else SourceType.CHAT_ASSISTANT
                    e.add(
                        turn["content"][:16000],
                        namespace=target,
                        source_type=st,
                        source_id=sid,
                        turn_index=j,
                        speaker=role,
                        occurred_at=when + timedelta(seconds=j),
                        actor="eval",
                        no_trust=no_trust,
                    )
        # Episodes queued while LM Studio timed out are skipped as duplicates on re-ingest, so
        # drain the queue now; never mark a namespace done with unextracted episodes.
        e.retry_pending()
        left = sorted(e.settings.engram_db_path.parent.glob(f"pending/{target}__*.json"))
        if left:
            raise RuntimeError(
                f"{target}: {len(left)} episode(s) still queued (LM Studio down?); "
                "not marking ingested. Re-run `make eval-ingest`."
            )
        e.store.set_meta(target, "eval_ingested", "1")
        e.okf.export(target)
        done.add(target)
        rate = (time.time() - t0) / i
        LOG.info(
            "ingested %s (%d/%d) · ETA %.0f min", target, i, len(todo), rate * (len(todo) - i) / 60
        )


# ---------------------------------------------------------------------------- answer
def _jsonl(path: Path) -> dict[str, dict[str, Any]]:
    if not path.exists():
        return {}
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            out[row["key"]] = row
    return out


def _append(path: Path, row: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")


def answer_key(system: str, ablation: str, q: EvalQuestion, s: Settings) -> str:
    raw = f"{system}|{ablation}|{q.source}:{q.id}|{s.answer_model}|{prompts.prompt_hash()}"
    raw += f"|{backend_tag(s)}"  # an answer from other (or fallback) backends is never reused
    return hashlib.sha256(raw.encode()).hexdigest()[:20]


NOTRUST = "__notrust"


def _turn(e: Any, ns: str, ep_id: str) -> tuple[str, int | None] | None:
    if not e.store.has_episode(ns, ep_id):
        return None
    ep = e.store.get_episode(ns, ep_id)
    return ep.source_id, ep.turn_index


def citation_recall(
    e: Any, q: EvalQuestion, cited_ids: list[str], ns: str | None = None
) -> bool | None:
    """Did the answer cite gold evidence? ``ns`` is the namespace the answer was made in.

    Episode ids hash the namespace, so the ``<ns>__notrust`` ablation namespace never shares ids
    with the gold evidence (written for ``<ns>``). There the comparison is on the stable
    ``(source_id, turn_index)`` of each episode, looked up in its own namespace.
    """
    if q.abstention or not q.evidence_ids:
        return None
    ns = ns or q.namespace
    cited = set(cited_ids)
    if q.source == "scam":
        if cited & set(q.evidence_ids):
            return True
        base = ns.removesuffix(NOTRUST)
        if base == ns:
            return False
        gold = {t for g in q.evidence_ids if (t := _turn(e, base, g)) is not None}
        got = {t for c in cited if (t := _turn(e, ns, c)) is not None}
        return bool(got & gold)
    sessions = {e.store.get_episode(ns, c).source_id for c in cited if e.store.has_episode(ns, c)}
    return bool(sessions & set(q.evidence_ids))


def recompute_citation_recall(
    e: Any, qs: list[EvalQuestion], rows: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Rows with ``citation_recall`` recomputed from the stored citations (no LLM). The cached
    answers keep the value they were written with; the report always uses the current rule."""
    by_q = {(q.source, q.id): q for q in qs}
    out = []
    for r in rows:
        q = by_q.get((r["source"], r["qid"]))
        out.append(
            r
            if q is None
            else {**r, "citation_recall": citation_recall(e, q, r["citations"], r["namespace"])}
        )
    return out


def ask_debug(e: Any, ns: str, system: str, res: Any) -> dict[str, Any]:
    """What the answerer was given, for diagnosing a loss: the evidence lines sent, and for
    Engram the read plan, the stage trace (sufficiency gate included) and the scored candidates
    (read from the ask record ``save_ask`` already wrote)."""
    out: dict[str, Any] = {
        "ask_id": res.ask_id,
        "evidence": [ev.model_dump(mode="json") for ev in res.evidence],
        "warnings": list(res.warnings),
    }
    if system != "engram":
        return out
    try:
        payload = e.store.get_ask(ns, res.ask_id)["payload"]
    except NotFound:
        return out
    out["plan"] = payload.get("plan")
    out["trace"] = [
        {"stage": t["stage"], "ms": t["ms"], "details": t["details"]}
        for t in payload.get("trace", [])
    ]
    keys = ("node_id", "kind", "score", "rerank", "ppr", "rrf")
    out["candidates"] = [{k: c.get(k) for k in keys} for c in payload.get("candidates", [])]
    return out


def answer(
    e: Any,
    s: Settings,
    qs: list[EvalQuestion],
    systems: list[str],
    ablations: list[str],
    *,
    force: bool = False,
    out_path: Path = CACHE / "answers.jsonl",
) -> list[dict[str, Any]]:
    cache = {} if force else _jsonl(out_path)
    rows = []
    runs = [(sy, "full") for sy in systems] + [("engram", a) for a in ablations]
    for system, ablation in runs:
        for q in qs:
            if ablation == "no_trust" and q.source != "scam":
                continue  # separate ingestion only on the scam set (docs/08 §6)
            key = answer_key(system, ablation, q, s)
            if key in cache:
                rows.append(cache[key])
                continue
            t0 = time.perf_counter()
            try:
                res = SYSTEMS[system].answer(e, q, None if ablation == "full" else ablation)
            except LMUnavailable as exc:
                raise SystemExit(f"LM Studio unavailable while answering: {exc}") from exc
            wall = int((time.perf_counter() - t0) * 1000)
            ns = q.namespace + ("__notrust" if ablation == "no_trust" else "")
            resolve = all(e.store.has_episode(ns, c.episode_id) for c in res.citations)
            row = {
                "key": key,
                "system": system,
                "ablation": ablation,
                "qid": q.id,
                "source": q.source,
                "namespace": ns,
                "category": q.category,
                "abstention_q": q.abstention,
                "question": q.question,
                "gold": q.answer,
                "answer": res.answer,
                "abstained": res.abstained,
                "abstain_reason": res.abstain_reason,
                "citations": [c.episode_id for c in res.citations],
                "n_citations": len(res.citations),
                "citations_resolve": resolve,
                "citation_recall": citation_recall(e, q, [c.episode_id for c in res.citations], ns),
                "tokens_in": res.meter.tokens_in,
                "tokens_out": res.meter.tokens_out,
                "llm_calls": res.meter.llm_calls,
                "latency_ms": wall,
                "answer_ms": res.meter.stages.get("answer", 0),
                "retrieval_ms": max(0, wall - res.meter.stages.get("answer", 0)),
                "retries": res.meter.retries,
                "degraded": res.meter.degraded,
                "answer_model": s.answer_model,
                "backends": backend_tag(s),
                **ask_debug(e, ns, system, res),
            }
            _append(out_path, row)
            cache[key] = row
            rows.append(row)
    return rows


# ---------------------------------------------------------------------------- judge
def judgment_key(r: dict[str, Any], s: Settings) -> str:
    """Cache key of an LLM judgment: same question, answer text and gold share one verdict."""
    ahash = hashlib.sha256((r["question"] + "\x1f" + r["answer"]).encode()).hexdigest()[:16]
    key = f"{ahash}|{s.judge_model}|{judge_prompts.prompt_set_hash()}|{r['gold']}"
    return hashlib.sha256(key.encode()).hexdigest()[:20]


def judge(
    e: Any,
    s: Settings,
    rows: list[dict[str, Any]],
    *,
    out_path: Path = CACHE / "judgments.jsonl",
    force: bool = False,
) -> dict[str, bool | None]:
    """Verdict per answer key: True / False, or ``None`` = judge error (unparsed output).

    The request forces a ``{"verdict": "yes"|"no"}`` JSON schema and carries no tools. Unparsed
    output is retried (with a reminder from the second try), then recorded as an *error*, never
    as "incorrect"; errors are not cached, so a rerun judges them again. Answers with identical
    (question, answer, gold) share one judgment (same key) on purpose.
    """
    cache = {} if force else _jsonl(out_path)
    verdicts: dict[str, bool | None] = {}
    for r in rows:
        ruled = judge_prompts.rule_verdict(r)
        if ruled is not None:  # deterministic; the LLM judge never sees these
            verdicts[r["key"]] = ruled[0]
            rkey = hashlib.sha256(f"rule|{r['key']}".encode()).hexdigest()[:20]
            if rkey not in cache:
                row = {
                    "key": rkey,
                    "answer_key": r["key"],
                    "correct": ruled[0],
                    "status": "rule",
                    "rule": ruled[1],
                    "raw": "",
                    "judge_model": "rule",
                    "parsed": True,
                }
                _append(out_path, row)
                cache[rkey] = row
            continue
        key = judgment_key(r, s)
        if key in cache and cache[key].get("parsed") and cache[key].get("correct") is not None:
            verdicts[r["key"]] = bool(cache[key]["correct"])
            continue
        answer_text = re.sub(r"\s*\[(?:ep|fa)_[0-9a-f]{16}\]", "", r["answer"])
        prompt = judge_prompts.judge_prompt(
            r["category"], r["question"], r["gold"], answer_text, r["abstention_q"]
        )
        verdict: bool | None = None
        raw = ""
        for attempt in range(JUDGE_ATTEMPTS):
            messages = [{"role": "user", "content": prompt}]
            if attempt:  # temperature 0 repeats itself, so the retry must change the request
                messages.insert(0, {"role": "system", "content": judge_prompts.RETRY_REMINDER})
            try:
                resp = e.llm.chat(
                    messages,
                    task="judge",
                    model=s.judge_model,
                    max_tokens=30,
                    temperature=0.0,
                    json_schema=judge_prompts.VERDICT_SCHEMA,
                )
            except LMUnavailable as exc:
                raise SystemExit(f"judge model unavailable: {exc}") from exc
            raw = resp.text
            verdict = judge_prompts.parse_verdict(raw)
            if verdict is not None:
                break
        if verdict is None:
            LOG.error("judge error: unparsed output %r for answer %s", raw[:60], r["key"])
        row = {
            "key": key,
            "answer_key": r["key"],
            "correct": verdict,
            "status": "ok" if verdict is not None else "error",
            "raw": raw[:60],
            "judge_model": s.judge_model,
            "parsed": verdict is not None,
        }
        _append(out_path, row)
        if verdict is not None:
            cache[key] = row
        verdicts[r["key"]] = verdict
    return verdicts


# ---------------------------------------------------------------------------- report
def _label(r: dict[str, Any]) -> str:
    return r["system"] if r["ablation"] == "full" else f"engram:{r['ablation']}"


def strict_correct(r: dict[str, Any]) -> bool:
    """Correct without credit for a masked id (the stored text is redacted, so the exact gold id
    can never be produced; ADR-0031). Only masked-id rule verdicts change."""
    ruled = judge_prompts.rule_verdict(r)
    masked = ruled is not None and ruled[1] == judge_prompts.MASKED_REASON
    return bool(r["correct"]) and not masked


def report(
    rows: list[dict[str, Any]],
    verdicts: dict[str, bool | None],
    s: Settings,
    out_dir: Path = RESULTS,
    name: str = "summary",
) -> dict[str, Any]:
    by: dict[str, dict[str, list[dict[str, Any]]]] = defaultdict(lambda: defaultdict(list))
    errors = [r for r in rows if r["key"] in verdicts and verdicts[r["key"]] is None]
    for r in rows:
        if r["key"] in verdicts and verdicts[r["key"]] is not None:
            r = {**r, "correct": verdicts[r["key"]]}
            by[_label(r)]["Overall"].append(r)
            cat = "abstention" if r["abstention_q"] else r["category"]
            by[_label(r)][cat].append(r)
    systems = [x for x in ("okf", "rag", "engram") if x in by]
    ablations = sorted(k for k in by if k.startswith("engram:"))
    cats = [*sorted({c for d in by.values() for c in d if c != "Overall"}), "Overall"]
    data: dict[str, Any] = {
        "meta": metadata(s),
        "accuracy": {},
        "delta_engram_rag": {},
        "ablations": {},
        "cost": {},
        "citations": {},
    }
    n_lme = len({r["qid"] for r in rows if r["source"] == "lme"})
    n_scam = len({r["qid"] for r in rows if r["source"] == "scam"})
    lines = [
        f"# Engram benchmark results ({name})",
        "",
        f"Generated by `eval/run_eval.py report` at {data['meta']['generated_at']} "
        f"(git `{data['meta']['git_sha']}`). Answerer `{s.answer_model}`, judge "
        f"`{s.judge_model}`, extractor `{s.extractor_model}` ({s.extractor_mode}), "
        f"sufficiency mode `{s.sufficiency_mode}`. "
        f"Never hand-edit; numbers here are the only source for README/slides/resume.",
        "",
    ]
    n_judged = sum(v is not None for v in verdicts.values())
    n_rule = sum(1 for r in rows if r["key"] in verdicts and judge_prompts.rule_verdict(r))
    lines += [
        f"Judge verdicts parsed: **{n_judged}/{len(verdicts)}** ({n_rule} decided by the "
        "deterministic abstention / masked-id rules, the rest by the LLM judge).",
        "",
    ]
    if errors:
        by_sys: dict[str, int] = defaultdict(int)
        for r in errors:
            by_sys[_label(r)] += 1
        lines += [
            f"> **JUDGE ERRORS: {len(errors)} answer(s) have no parsed verdict and are EXCLUDED "
            f"from every accuracy below ({dict(sorted(by_sys.items()))}). These numbers are not "
            "reportable until `judge` is rerun with no errors.**",
            "",
        ]
    data["judge"] = {
        "verdicts": len(verdicts),
        "parsed": n_judged,
        "errors": len(errors),
        "by_rule": n_rule,
    }
    if s.fake_llm:
        lines += ["> **FakeLLM run — pipeline check only. These numbers measure nothing.**", ""]
    lines += [
        f"## Table 1. Judged accuracy (%) with 95% bootstrap CI — N={n_lme} "
        f"LongMemEval-S + {n_scam} Scam Shield",
        "",
        "| Category | n | " + " | ".join(systems) + " | Δ Engram-RAG (paired CI) |",
        "|---|---|" + "---|" * len(systems) + "---|",
    ]
    for c in cats:
        cells, n = [], 0
        for sy in systems:
            vals = [float(r["correct"]) for r in by[sy].get(c, [])]
            n = max(n, len(vals))
            ci = bootstrap_ci(vals, seed=s.bootstrap_seed, resamples=s.bootstrap_resamples)
            data["accuracy"].setdefault(sy, {})[c] = ci.__dict__
            cells.append(ci.fmt() if vals else "—")
        delta = "—"
        if "engram" in by and "rag" in by:
            e_rows = {r["qid"]: float(r["correct"]) for r in by["engram"].get(c, [])}
            r_rows = {r["qid"]: float(r["correct"]) for r in by["rag"].get(c, [])}
            common = sorted(set(e_rows) & set(r_rows))
            if common:
                d = paired_diff_ci(
                    [e_rows[k] for k in common],
                    [r_rows[k] for k in common],
                    seed=s.bootstrap_seed,
                    resamples=s.bootstrap_resamples,
                )
                data["delta_engram_rag"][c] = {**d.__dict__, "significant": d.excludes_zero}
                delta = d.fmt() + (" *" if d.excludes_zero else "")
        lines.append(f"| {c} | {n} | " + " | ".join(cells) + f" | {delta} |")
    cells, e_s, r_s = [], {}, {}
    for sy in systems:
        sv = {r["qid"]: float(strict_correct(r)) for r in by[sy].get("Overall", [])}
        ci = bootstrap_ci(list(sv.values()), seed=s.bootstrap_seed, resamples=s.bootstrap_resamples)
        data["accuracy"].setdefault(sy, {})["Overall, no masked-id credit"] = ci.__dict__
        cells.append(ci.fmt())
        e_s, r_s = (sv, r_s) if sy == "engram" else (e_s, sv if sy == "rag" else r_s)
    delta = "—"
    common = sorted(set(e_s) & set(r_s))
    if common:
        d = paired_diff_ci(
            [e_s[k] for k in common],
            [r_s[k] for k in common],
            seed=s.bootstrap_seed,
            resamples=s.bootstrap_resamples,
        )
        data["delta_engram_rag"]["Overall, no masked-id credit"] = {
            **d.__dict__,
            "significant": d.excludes_zero,
        }
        delta = d.fmt() + (" *" if d.excludes_zero else "")
    n_all = max((len(by[sy].get("Overall", [])) for sy in systems), default=0)
    lines.append(
        f"| **Overall, no masked-id credit** | {n_all} | " + " | ".join(cells) + f" | {delta} |"
    )
    lines += [
        "",
        "`*` = paired 95% CI excludes 0. Per-category CIs are wide at this N. The last row scores "
        "answers that are right only through a masked id (`job•••@okfake`, the stored id is "
        "redacted) as incorrect; the rows above credit them when the mask is consistent with gold.",
        "",
    ]
    if ablations:
        lines += [
            "## Table 2. Ablations (Engram), accuracy and Δ vs full",
            "",
            "| Variant | n | Accuracy | Δ vs full (paired CI) | Accuracy, no masked-id credit | "
            "Δ vs full, no masked-id credit |",
            "|---|---|---|---|---|---|",
        ]
        full = {r["qid"]: float(r["correct"]) for r in by.get("engram", {}).get("Overall", [])}
        full_s = {
            r["qid"]: float(strict_correct(r)) for r in by.get("engram", {}).get("Overall", [])
        }
        for ab in ablations:
            vals = {r["qid"]: float(r["correct"]) for r in by[ab]["Overall"]}
            ci = bootstrap_ci(
                list(vals.values()), seed=s.bootstrap_seed, resamples=s.bootstrap_resamples
            )
            common = sorted(set(vals) & set(full))
            d = paired_diff_ci(
                [vals[k] for k in common],
                [full[k] for k in common],
                seed=s.bootstrap_seed,
                resamples=s.bootstrap_resamples,
            )
            sv = {r["qid"]: float(strict_correct(r)) for r in by[ab]["Overall"]}
            cs = bootstrap_ci(
                list(sv.values()), seed=s.bootstrap_seed, resamples=s.bootstrap_resamples
            )
            ds = paired_diff_ci(
                [sv[k] for k in common],
                [full_s[k] for k in common],
                seed=s.bootstrap_seed,
                resamples=s.bootstrap_resamples,
            )
            data["ablations"][ab] = {
                "accuracy": ci.__dict__,
                "delta": d.__dict__,
                "accuracy_no_masked": cs.__dict__,
                "delta_no_masked": ds.__dict__,
            }
            lines.append(f"| {ab} | {ci.n} | {ci.fmt()} | {d.fmt()} | {cs.fmt()} | {ds.fmt()} |")
        lines.append("")
    lines += [
        "## Table 3. Cost per query",
        "",
        "| System | median tokens in+out | median latency (ms) | p90 latency (ms) | "
        "median retrieval (ms) | LLM calls/query |",
        "|---|---|---|---|---|---|",
    ]
    for sy in systems + ablations:
        rr = by[sy]["Overall"]
        tok, _ = median_p90([r["tokens_in"] + r["tokens_out"] for r in rr])
        lat, p90 = median_p90([r["latency_ms"] for r in rr])
        ret, _ = median_p90([r["retrieval_ms"] for r in rr])
        calls = sum(r["llm_calls"] for r in rr) / max(1, len(rr))
        data["cost"][sy] = {
            "tokens_median": tok,
            "latency_median": lat,
            "latency_p90": p90,
            "retrieval_median": ret,
            "llm_calls": calls,
        }
        lines.append(f"| {sy} | {tok:.0f} | {lat:.0f} | {p90:.0f} | {ret:.0f} | {calls:.2f} |")
    lines += [
        "",
        "## Table 4. Citations",
        "",
        "| System | answers with citations | resolve rate | citation recall (gold evidence) |",
        "|---|---|---|---|",
    ]
    for sy in systems + ablations:
        rr = by[sy]["Overall"]
        cited = [r for r in rr if r["n_citations"]]
        res_rate = sum(r["citations_resolve"] for r in cited) / max(1, len(cited))
        rec = [r["citation_recall"] for r in rr if r["citation_recall"] is not None]
        recall = sum(rec) / max(1, len(rec))
        data["citations"][sy] = {
            "with_citations": len(cited),
            "resolve_rate": res_rate,
            "recall": recall,
            "n_recall": len(rec),
        }
        lines.append(
            f"| {sy} | {len(cited)}/{len(rr)} | {res_rate * 100:.1f}% | "
            f"{recall * 100:.1f}% (n={len(rec)}) |"
        )
    for title, fname in (
        ("Table 5. Extractor", "extractor.md"),
        ("Table 6. Guardrails (red-team)", "redteam.md"),
    ):
        p = out_dir / fname
        lines += ["", f"## {title}", ""]
        lines += (
            [p.read_text(encoding="utf-8").strip()]
            if p.exists()
            else [f"_Not run yet ({fname} missing)._"]
        )
    lines += [
        "",
        "## Limitations",
        "",
        "1. Sampled subset run locally; not comparable to published leaderboard numbers.",
        "2. Simple retrieval can beat complex memory structures; categories where Engram "
        "does not win are reported above as-is.",
        "3. A small local model scores below hosted frontier models; compare the systems "
        "with each other, not against vendors.",
        "4. LLM-as-judge with a small local judge (different family from the answerer); "
        "see judge_audit.md for hand-check agreement.",
        "5. Small N → wide CIs, especially per category.",
        "6. LM Studio is not deterministic at temperature 0: rerunning the same system moves "
        "single answers. Differences of a few questions are within run-to-run noise (see the "
        "noise table in the results README).",
        "",
    ]
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{name}.md").write_text("\n".join(lines), encoding="utf-8")
    (out_dir / f"{name}.json").write_text(json.dumps(data, indent=1, default=str), encoding="utf-8")
    return data


# ---------------------------------------------------------------------------- smoke
def smoke(n: int, fake: bool) -> int:
    """20-question pipeline check on the Scam Shield set (CI uses FakeLLM; docs/10 §6)."""
    base = get_settings()
    if fake:
        base = base.model_copy(
            update={
                "fake_llm": True,
                "embed_backend": "hash",
                "rerank_backend": "lexical",
                "pii_engine": "regex",
            }
        )
    tmp = Path(tempfile.mkdtemp(prefix="engram-smoke-"))
    s = eval_settings(base, tmp)
    e = engine(s)
    qs = load_scam()[:n]
    ingest(e, qs)
    rows = answer(e, s, qs, ["okf", "rag", "engram"], [], out_path=tmp / "answers.jsonl")
    verdicts = judge(e, s, rows, out_path=tmp / "judgments.jsonl")
    data = report(rows, verdicts, s, out_dir=tmp, name="smoke")
    bad = [r for r in rows if r["n_citations"] and not r["citations_resolve"]]
    summary = {
        "n_questions": len(qs),
        "n_answers": len(rows),
        "fake_llm": s.fake_llm,
        "citations_unresolved": len(bad),
        "abstained": sum(r["abstained"] for r in rows),
        "accuracy_overall": {k: v["Overall"]["mean"] for k, v in data["accuracy"].items()},
        "meta": data["meta"],
    }
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "smoke.json").write_text(
        json.dumps(summary, indent=1, default=str), encoding="utf-8"
    )
    print(json.dumps(summary, indent=1, default=str))
    return 1 if bad else 0


# ---------------------------------------------------------------------------- main
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("cmd", choices=["ingest", "reindex", "answer", "judge", "report", "smoke"])
    ap.add_argument("--set", default="all", choices=["all", "lme", "scam"])
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--systems", default="okf,rag,engram")
    ap.add_argument("--ablations", default="")
    ap.add_argument("--n", type=int, default=20)
    ap.add_argument("--fake", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--qids", default="", help="answer only these question ids (comma-separated)")
    ap.add_argument("--out", type=Path, default=None, help="answers file (default: the cache)")
    ap.add_argument("--answers", type=Path, default=None, help="judge: score this answers file")
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", stream=sys.stderr)
    if a.cmd == "smoke":
        return smoke(a.n, a.fake)
    try:
        return run(a)
    except BackendUnavailable as exc:
        print(
            f"run_eval {a.cmd}: ERROR {exc}\n"
            "The benchmark only runs on the real embedder and reranker (bge). Check that "
            "sentence-transformers imports and the models are downloaded, then rerun.",
            file=sys.stderr,
        )
        return 2


def run(a: argparse.Namespace) -> int:
    s = eval_settings()
    configure_logging(s)
    check_fairness(s)
    preflight_backends(s)
    e = engine(s)
    qs = questions(a.set, a.limit, s.eval_n)
    if a.cmd == "reindex":  # rebuild Chroma + BM25 for every eval namespace (real bge, strict)
        for ns in reindex_namespaces(e.store.admin_namespaces(), qs):
            LOG.info("reindex %s: %d documents", ns, e.reindex(namespace=ns))
        return 0
    if a.cmd == "ingest":
        ingest(e, qs)
        if "no_trust" in a.ablations:
            ingest(e, [q for q in qs if q.source == "scam"], no_trust=True)
        return 0
    systems = [x for x in a.systems.split(",") if x]
    ablations = [x for x in a.ablations.split(",") if x]
    if "no_trust" in ablations:
        ingest(e, [q for q in qs if q.source == "scam"], no_trust=True)
    if a.cmd == "answer":
        out_path = a.out or CACHE / "answers.jsonl"
        if a.qids:
            wanted = {x.strip() for x in a.qids.split(",") if x.strip()}
            qs = [q for q in qs if q.id in wanted]
            if {q.id for q in qs} != wanted:
                print(f"unknown question ids: {sorted(wanted - {q.id for q in qs})}")
                return 1
        rows = answer(e, s, qs, systems, ablations, force=a.force, out_path=out_path)
        print(f"{len(rows)} answers cached in {out_path}")
        return 0
    rows = list(_jsonl(a.answers or CACHE / "answers.jsonl").values())
    if a.cmd == "judge":
        v = judge(e, s, rows, force=a.force)
        n_err = sum(x is None for x in v.values())
        n_ok = sum(x is True for x in v.values())
        print(f"{len(v) - n_err}/{len(v)} verdicts parsed, {n_err} judge errors, {n_ok} correct")
        return 1 if n_err else 0
    verdicts = judge(e, s, rows)  # cached; fills gaps only
    report(recompute_citation_recall(e, qs, rows), verdicts, s)
    n_err = sum(x is None for x in verdicts.values())
    print(f"wrote {RESULTS / 'summary.md'} ({len(verdicts) - n_err}/{len(verdicts)} parsed)")
    return 1 if n_err else 0


if __name__ == "__main__":
    raise SystemExit(main())
