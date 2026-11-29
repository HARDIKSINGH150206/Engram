#!/usr/bin/env bash
# Sequences long GPU jobs so only one heavy model uses the 6 GB GPU at a time (docs/07 §3).
# Each step is idempotent/cached, so rerunning after a failure resumes.
set -euo pipefail
mkdir -p data/logs
echo "[$(date)] eval-ingest"  && make eval-ingest  2>&1 | tee -a data/logs/eval_ingest.log
echo "[$(date)] eval-answer"  && make eval-answer  2>&1 | tee -a data/logs/eval_answer.log
echo "[$(date)] Load the JUDGE model in LM Studio now if JIT loading is off."
echo "[$(date)] eval-judge"   && make eval-judge   2>&1 | tee -a data/logs/eval_answer.log
echo "[$(date)] eval-report"  && make eval-report
