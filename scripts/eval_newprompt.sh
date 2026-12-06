#!/usr/bin/env bash
# New-prompt benchmark (ADR-0033): re-answer and judge okf, rag and Engram in each
# SUFFICIENCY_MODE (default, rule_only, fail_open) on the same questions, then compare.
# Models are swapped so only one heavy model sits on the 6 GB GPU (CLAUDE.md rule 13); the
# extractor is not needed (ingest is cached; reading uses the answerer). Every step is cached
# and strict (real bge embedder + reranker or exit 2), so rerunning resumes.
#
#   bash scripts/eval_newprompt.sh          # log: data/logs/eval_newprompt_<date>.log
set -euo pipefail
cd "$(dirname "$0")/.."

export EVAL_N="${EVAL_N:-40}"
export EXTRACTOR_MODEL="${EXTRACTOR_MODEL:-engram-extractor}"
export EXTRACTOR_MODE="${EXTRACTOR_MODE:-finetuned}"
LMS="${LMS:-$HOME/.lmstudio/bin/lms}"
PORT="${LMS_PORT:-1235}"
ANSWER_MODEL="${ANSWER_MODEL:-qwen2.5-7b-instruct}"
JUDGE_MODEL="${JUDGE_MODEL:-meta-llama-3.1-8b-instruct}"
PY=.venv/bin/python
LOG="${LOG:-data/logs/eval_newprompt_$(date +%Y%m%d).log}"
OUT=eval/results/new_prompt
mkdir -p data/logs "$OUT"
MAIN=eval/cache/answers.jsonl
RULE=eval/cache/answers.rule_only.jsonl
OPEN=eval/cache/answers.fail_open.jsonl

say() { echo "[$(date -Is)] $*" | tee -a "$LOG"; }
step() {  # step <label> <command...>
  local label=$1
  shift
  say "START $label"
  if "$@" >>"$LOG" 2>&1; then say "DONE  $label"; else
    local rc=$?
    say "FAIL  $label (exit $rc); rerun: cached steps are skipped"
    exit "$rc"
  fi
}
load() { # load <model> <context>
  step "unload all models" "$LMS" unload --all
  step "load $1" "$LMS" load "$1" --identifier "$1" --context-length "$2" -y
}

say "new-prompt run: git $(git rev-parse --short HEAD), EVAL_N=$EVAL_N"
"$LMS" server status 2>&1 | grep -q "is running" || step "start LM Studio server" "$LMS" server start --port "$PORT"

load "$ANSWER_MODEL" 16384
step "answer okf, rag, engram (default)" $PY eval/run_eval.py answer --systems okf,rag,engram
SUFFICIENCY_MODE=rule_only step "answer engram (rule_only)" \
  $PY eval/run_eval.py answer --systems engram --out "$RULE"
SUFFICIENCY_MODE=fail_open step "answer engram (fail_open)" \
  $PY eval/run_eval.py answer --systems engram --out "$OPEN"

load "$JUDGE_MODEL" 8192
step "judge main" $PY eval/run_eval.py judge --answers "$MAIN"
step "judge rule_only" $PY eval/run_eval.py judge --answers "$RULE"
step "judge fail_open" $PY eval/run_eval.py judge --answers "$OPEN"
step "unload all models" "$LMS" unload --all

step "compare modes" $PY eval/compare_modes.py --out "$OUT" \
  "okf=$MAIN:okf" "rag=$MAIN:rag" "engram=$MAIN:engram" \
  "engram_rule_only=$RULE:engram" "engram_fail_open=$OPEN:engram"
say "ALL DONE: $OUT/modes_comparison.md"
