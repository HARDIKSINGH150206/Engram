"""Throughput gate: prompt-eval and generation tokens/sec for extractor and answerer;
projects eval ingest time. Spec: docs/07 H0.8, docs/08 §3.4.

    python scripts/bench_lmstudio.py [--n 100] [--json eval/results/bench.json]

Projection (docs/08 §3.4):
    ingest_hours ≈ Σ extracted_tokens / prompt_tps / 3600 + n_episodes × out_tokens / gen_tps / 3600
where extracted tokens = all user turns + assistant turns ≤ 300 tokens of the sampled haystacks.
Gate: ≤ 6 h for N=100, else try 60, then 40 (stratified).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from engram.config import get_settings
from engram.errors import LMUnavailable
from engram.extract.lmstudio import LMStudioClient, count_tokens

FILLER = (
    "Asha mentioned that she moved to Pune last month and started a new job at a design "
    "studio. She prefers aisle seats and green tea. "
) * 60
EXTRACT_OUT_TOKENS = 120  # typical extraction JSON per turn


def measure(client: LMStudioClient, model: str) -> dict[str, float]:
    long_prompt = [{"role": "user", "content": FILLER + "\nSummarize in one word."}]
    t0 = time.perf_counter()
    r = client.chat(long_prompt, task="bench", model=model, max_tokens=1)
    prompt_tps = r.tokens_in / max(1e-6, time.perf_counter() - t0)
    gen_prompt = [{"role": "user", "content": "Count from 1 to 200 separated by spaces."}]
    t0 = time.perf_counter()
    r = client.chat(gen_prompt, task="bench", model=model, max_tokens=200)
    dt = time.perf_counter() - t0
    gen_tps = r.tokens_out / max(1e-6, dt)
    return {"prompt_tps": round(prompt_tps, 1), "gen_tps": round(gen_tps, 1)}


def extracted_tokens(n: int) -> tuple[int, int]:
    """(extracted prompt tokens, extracted episodes) over the first n sampled questions."""
    from eval.eval_data import LME_SAMPLE, lme_items

    ids = [q["question_id"] for q in json.loads(LME_SAMPLE.read_text())["questions"]][:n]
    raw = lme_items()
    toks = eps = 0
    for qid in ids:
        for sess in raw[qid]["haystack_sessions"]:
            for turn in sess:
                t = count_tokens(turn["content"])
                if turn["role"] == "user" or t <= 300:
                    toks += t + 250  # + system prompt / context overhead per call
                    eps += 1
    return toks, eps


def project(tokens: int, episodes: int, prompt_tps: float, gen_tps: float) -> float:
    return tokens / prompt_tps / 3600 + episodes * EXTRACT_OUT_TOKENS / gen_tps / 3600


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=100)
    ap.add_argument("--json", type=Path, default=Path("eval/results/bench.json"))
    a = ap.parse_args()
    s = get_settings()
    client = LMStudioClient(s)
    out: dict[str, Any] = {}
    try:
        for role, model in (("extractor", s.extractor_model), ("answerer", s.answer_model)):
            out[role] = {"model": model, **measure(client, model)}
            print(
                f"{role:9s} {model}: {out[role]['prompt_tps']} prompt tok/s, "
                f"{out[role]['gen_tps']} gen tok/s"
            )
    except LMUnavailable as exc:
        print(f"LM Studio unavailable: {exc}", file=sys.stderr)
        return 1
    try:
        for n in (a.n, 60, 40):
            toks, eps = extracted_tokens(n)
            hours = project(toks, eps, out["extractor"]["prompt_tps"], out["extractor"]["gen_tps"])
            out.setdefault("projection", {})[str(n)] = {
                "tokens": toks,
                "episodes": eps,
                "hours": round(hours, 2),
            }
            print(f"N={n}: {toks:,} extracted tokens, {eps:,} episodes → ~{hours:.1f} h ingest")
        decided = next((n for n in (a.n, 60, 40) if out["projection"][str(n)]["hours"] <= 6), 40)
        out["decided_n"] = decided
        print(f"Gate G0: decided eval N = {decided}")
    except FileNotFoundError:
        print("LongMemEval not downloaded (make data); projection skipped", file=sys.stderr)
    a.json.parent.mkdir(parents=True, exist_ok=True)
    a.json.write_text(json.dumps(out, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
