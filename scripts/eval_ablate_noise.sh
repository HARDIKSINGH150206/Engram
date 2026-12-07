#!/usr/bin/env bash
# Ablations + run-to-run noise on the new prompt with SUFFICIENCY_MODE=rule_only (ADR-0034):
#  1. the four Engram ablations (no_graph, no_rerank, no_supersession, no_trust)
#  2. a second run of full Engram and of rag (noise)
#  3. judge them, rebuild eval/results/summary.md (new prompt, with and without masked-id credit)
#     and write eval/results/rule_only_ablations/ablation_noise.md.
# Baselines already exist: eval/results/new_prompt/answers.rule_only.jsonl (Engram run 1) and
# eval/results/new_prompt/answers.jsonl (okf, rag run 1). One heavy model at a time (rule 13).
# Every step is cached; rerunning resumes.   bash scripts/eval_ablate_noise.sh
set -euo pipefail
cd "$(dirname "$0")/.."

export EVAL_N="${EVAL_N:-40}"
export EXTRACTOR_MODEL="${EXTRACTOR_MODEL:-engram-extractor}"
export EXTRACTOR_MODE="${EXTRACTOR_MODE:-finetuned}"
export SUFFICIENCY_MODE=rule_only
LMS="${LMS:-$HOME/.lmstudio/bin/lms}"
PORT="${LMS_PORT:-1235}"
ANSWER_MODEL="${ANSWER_MODEL:-qwen2.5-7b-instruct}"
JUDGE_MODEL="${JUDGE_MODEL:-meta-llama-3.1-8b-instruct}"
PY=.venv/bin/python
LOG="${LOG:-data/logs/eval_ablate_noise_$(date +%Y%m%d).log}"
NP=eval/results/new_prompt
OUT=eval/results/rule_only_ablations
ABL=eval/cache/answers.ablations.jsonl
RERUN=eval/cache/answers.rerun.jsonl
SUMM=eval/cache/answers.summary.jsonl
mkdir -p data/logs "$OUT"

say() { echo "[$(date -Is)] $*" | tee -a "$LOG"; }
step() {
  local label=$1
  shift
  say "START $label"
  if "$@" >>"$LOG" 2>&1; then say "DONE  $label"; else
    local rc=$?
    say "FAIL  $label (exit $rc); rerun: cached steps are skipped"
    exit "$rc"
  fi
}
load() {
  step "unload all models" "$LMS" unload --all
  step "load $1" "$LMS" load "$1" --identifier "$1" --context-length "$2" -y
}

say "ablations+noise: git $(git rev-parse --short HEAD), EVAL_N=$EVAL_N, SUFFICIENCY_MODE=$SUFFICIENCY_MODE"
"$LMS" server status 2>&1 | grep -q "is running" || step "start LM Studio server" "$LMS" server start --port "$PORT"

load "$ANSWER_MODEL" 16384
step "answer ablations" $PY eval/run_eval.py answer --systems "" \
  --ablations no_graph,no_rerank,no_supersession,no_trust --out "$ABL"
step "answer rerun (engram, rag)" $PY eval/run_eval.py answer --systems engram,rag --out "$RERUN"

load "$JUDGE_MODEL" 8192
step "judge ablations" $PY eval/run_eval.py judge --answers "$ABL"
step "judge rerun" $PY eval/run_eval.py judge --answers "$RERUN"

step "build summary answer set" $PY - <<PYEOF
import json, pathlib
rows = []
for path, keep in (
    ("$NP/answers.jsonl", lambda r: r["system"] in ("okf", "rag") and r["ablation"] == "full"),
    ("$NP/answers.rule_only.jsonl", lambda r: r["system"] == "engram" and r["ablation"] == "full"),
    ("$ABL", lambda r: r["ablation"] != "full"),
):
    rows += [r for r in map(json.loads, pathlib.Path(path).read_text().splitlines()) if keep(r)]
assert len({r["key"] for r in rows}) == len(rows), "key collision"
pathlib.Path("$SUMM").write_text("".join(json.dumps(r) + "\n" for r in rows))
print(len(rows), "rows")
PYEOF
step "judge summary set (cached)" $PY eval/run_eval.py judge --answers "$SUMM"
step "report (summary.md)" $PY eval/run_eval.py report --answers "$SUMM"
step "unload all models" "$LMS" unload --all
step "ablation + noise tables" $PY eval/ablation_noise.py --out "$OUT" \
  --full1 "$NP/answers.rule_only.jsonl" --full2 "$RERUN" --ablations "$ABL" \
  --rag1 "$NP/answers.jsonl" --rag2 "$RERUN"
step "copy raw rows" cp "$ABL" "$RERUN" eval/cache/judgments.jsonl "$OUT/"
say "ALL DONE: eval/results/summary.md and $OUT/ablation_noise.md"
