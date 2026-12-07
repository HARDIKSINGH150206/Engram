#!/usr/bin/env bash
# Unattended benchmark re-run: the steps of `make eval` and then `make ablate`, with LM Studio
# model swaps between phases so only one heavy model is on the 6 GB GPU at a time (CLAUDE.md
# rule 13; the Makefile targets assume the right model is already loaded).
#
#   bash scripts/eval_rerun.sh            # log: data/logs/eval_rerun_<date>.log
#
# Every run_eval.py step is strict (real bge embedder + reranker or exit 2) and cached, so a
# rerun after a failure resumes. Settings pinned to match the existing eval ingest
# (eval/cache/engram_eval.db: 49 namespaces, facts extracted by qlora-v1 = engram-extractor):
# override with the environment, e.g. EVAL_N=100 bash scripts/eval_rerun.sh.
set -euo pipefail
cd "$(dirname "$0")/.."

export EVAL_N="${EVAL_N:-40}"
export EXTRACTOR_MODEL="${EXTRACTOR_MODEL:-engram-extractor}"
export EXTRACTOR_MODE="${EXTRACTOR_MODE:-finetuned}"
LMS="${LMS:-$HOME/.lmstudio/bin/lms}"
PORT="${LMS_PORT:-1235}"
EXTRACTOR_KEY="${EXTRACTOR_KEY:-engram/engram-extractor/engram-extractor-v2-q8_0.gguf}"
ANSWER_MODEL="${ANSWER_MODEL:-qwen2.5-7b-instruct}"
JUDGE_MODEL="${JUDGE_MODEL:-meta-llama-3.1-8b-instruct}"
PY=.venv/bin/python
LOG="${LOG:-data/logs/eval_rerun_$(date +%Y%m%d).log}"
mkdir -p data/logs

say() { echo "[$(date -Is)] $*" | tee -a "$LOG"; }
step() {  # step <label> <command...>: run, append output to the log, stop on failure
  local label=$1
  shift
  say "START $label: $*"
  if "$@" >>"$LOG" 2>&1; then
    say "DONE  $label"
  else
    local rc=$?
    say "FAIL  $label (exit $rc); fix and rerun: cached steps are skipped"
    exit "$rc"
  fi
}
load() {  # load <model key> <identifier> <context length>
  step "unload all models" "$LMS" unload --all
  step "load $2" "$LMS" load "$1" --identifier "$2" --context-length "$3" -y
}

say "eval re-run: git $(git rev-parse --short HEAD), EVAL_N=$EVAL_N, extractor=$EXTRACTOR_MODEL ($EXTRACTOR_MODE)"
"$LMS" server status 2>&1 | grep -q "is running" || step "start LM Studio server" "$LMS" server start --port "$PORT"

# ---- make eval: ingest -> reindex -> answer -> judge -> report
load "$EXTRACTOR_KEY" "$EXTRACTOR_MODEL" 4096
step "eval-ingest (cached)" $PY eval/run_eval.py ingest
step "eval-reindex (bge)" $PY eval/run_eval.py reindex
load "$ANSWER_MODEL" "$ANSWER_MODEL" 16384
step "eval-answer" $PY eval/run_eval.py answer --systems okf,rag,engram
load "$JUDGE_MODEL" "$JUDGE_MODEL" 8192
step "eval-judge" $PY eval/run_eval.py judge
step "eval-report" $PY eval/run_eval.py report

# ---- make ablate (no_trust needs its scam namespaces ingested by the extractor first)
load "$EXTRACTOR_KEY" "$EXTRACTOR_MODEL" 4096
step "ablate: no_trust ingest" $PY eval/run_eval.py ingest --set scam --ablations no_trust
step "ablate: reindex" $PY eval/run_eval.py reindex
load "$ANSWER_MODEL" "$ANSWER_MODEL" 16384
step "ablate: answer" $PY eval/run_eval.py answer --systems engram \
  --ablations no_graph,no_rerank,no_supersession,no_trust
load "$JUDGE_MODEL" "$JUDGE_MODEL" 8192
step "ablate: judge" $PY eval/run_eval.py judge
step "ablate: report" $PY eval/run_eval.py report
step "unload all models" "$LMS" unload --all
say "ALL DONE: results in eval/results/ (summary.md)"
