# Engram Makefile — every target is a thin wrapper over a python -m / CLI command
# (see docs/DEVELOPMENT.md §4 for the raw commands, e.g. on Windows without make).

ifeq ($(OS),Windows_NT)
  BIN := .venv/Scripts
  PYBOOT ?= py -3.11
else
  BIN := .venv/bin
  PYBOOT ?= python3.11
endif
PY := $(BIN)/python
NS ?= scamshield

.PHONY: review-gold help setup lock test test-live lint fmt health bench data demo-seed demo api mcp \
        web web-install web-check web-snapshot api-offline \
        eval eval-ingest eval-reindex eval-answer eval-judge eval-report eval-smoke ablate redteam \
        export-okf reindex clean-state demo-cache demo-offline scan disjoint

help:  ## list targets
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-14s %s\n", $$1, $$2}'

# CPU-only torch wheels on Linux (the app never needs CUDA torch; see docs/11 §3).
TORCH_INDEX ?= --extra-index-url https://download.pytorch.org/whl/cpu --index-strategy unsafe-best-match

setup:  ## create venv, install pinned deps, spaCy model, pre-commit
	@if command -v uv >/dev/null 2>&1; then uv venv --python 3.11 .venv; else $(PYBOOT) -m venv .venv; fi
	$(PY) -m ensurepip --upgrade >/dev/null 2>&1 || true
	$(PY) -m pip install -U pip uv
	$(BIN)/uv pip install --python $(PY) -r requirements.txt -r requirements-dev.txt $(TORCH_INDEX)
	$(BIN)/uv pip install --python $(PY) -e . --no-deps
	$(PY) -m spacy download en_core_web_sm
	$(BIN)/pre-commit install
	@test -f .env || cp .env.example .env
	@test -f .secrets.baseline || $(BIN)/detect-secrets scan > .secrets.baseline

lock:  ## re-pin requirements*.txt from requirements*.in (Python 3.11, all platforms)
	uv pip compile requirements.in --python-version 3.11 --universal -o requirements.txt
	uv pip compile requirements-dev.in --python-version 3.11 --universal -o requirements-dev.txt
	uv pip compile requirements-train.in --python-version 3.11 --universal -o requirements-train.txt

test:  ## unit + property + integration (FakeLLM; no LM Studio needed)
	FAKE_LLM=1 $(PY) -m pytest -q -m "not lmstudio"

test-live:  ## tests that need LM Studio running
	ENGRAM_LIVE=1 $(PY) -m pytest -q -m lmstudio

lint:  ## ruff + mypy
	$(BIN)/ruff check .
	$(BIN)/ruff format --check .
	$(BIN)/mypy engram

fmt:  ## auto-format
	$(BIN)/ruff format .
	$(BIN)/ruff check --fix .

health:  ## check LM Studio + db
	$(PY) -m engram health

bench:  ## throughput gate (docs/07 H0.8)
	$(PY) scripts/bench_lmstudio.py

data:  ## download LongMemEval-S and write the stratified sample
	$(PY) -m eval.download
	$(PY) eval/sample_questions.py

demo-seed:  ## load the seeded Scam Shield namespace
	$(PY) -m engram seed-demo

demo-offline:  ## ONE command: seed + cache + UI with no LM Studio and no network (FakeLLM)
	FAKE_LLM=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 ENGRAM_DB_PATH=data/demo/engram.db \
	  CHROMA_DIR=data/demo/chroma OKF_DIR=data/demo/okf LOG_DIR=data/demo/logs \
	  sh -c 'rm -rf data/demo && $(PY) -m engram seed-demo && \
	  $(PY) scripts/cache_demo_answers.py && $(BIN)/streamlit run app/streamlit_app.py --server.headless true --browser.gatherUsageStats false'

demo:  ## Streamlit UI on :8501
	$(BIN)/streamlit run app/streamlit_app.py

api:  ## FastAPI on 127.0.0.1:8000 (engram.http + web UI read endpoints, CORS for :5173)
	$(BIN)/uvicorn engram.webapi:app --host 127.0.0.1 --port 8000

DEMO_ENV := FAKE_LLM=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 ENGRAM_DB_PATH=data/demo/engram.db \
  CHROMA_DIR=data/demo/chroma OKF_DIR=data/demo/okf LOG_DIR=data/demo/logs

api-offline:  ## FastAPI on the seeded demo store, FakeLLM (run `make demo-offline` once first)
	$(DEMO_ENV) $(BIN)/uvicorn engram.webapi:app --host 127.0.0.1 --port 8000

web-snapshot:  ## rebuild web/public/demo/snapshot.json (fresh temp store, days 1-3, FakeLLM extractor)
	HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 $(PY) scripts/export_web_snapshot.py

web-install:  ## install web/ dependencies (npm ci)
	cd web && npm ci

web:  ## web UI dev server on http://localhost:5173 (falls back to the offline snapshot)
	cd web && (test -d node_modules || npm ci) && npm run dev

web-check:  ## web UI lint + typecheck + unit tests + production build
	cd web && npm run lint && npm run test && npm run build

mcp:  ## MCP stdio server
	$(PY) -m engram.mcp_server

eval-ingest:  ## ingest eval namespaces (cached by episode hash)
	$(PY) eval/run_eval.py ingest
eval-reindex:  ## rebuild Chroma + BM25 for the eval namespaces (fails if bge is unavailable)
	$(PY) eval/run_eval.py reindex
eval-answer:  ## answer with the three systems
	$(PY) eval/run_eval.py answer --systems okf,rag,engram
eval-judge:  ## judge cached answers (loads judge model)
	$(PY) eval/run_eval.py judge
eval-report:  ## tables + bootstrap CIs -> eval/results/summary.md
	$(PY) eval/run_eval.py report
eval: eval-ingest eval-reindex eval-answer eval-judge eval-report  ## full benchmark

eval-smoke:  ## 20-question smoke eval (add FAKE=1 for the offline FakeLLM pipeline check)
	$(PY) eval/run_eval.py smoke --n 20 $(if $(FAKE),--fake,)

ablate:  ## Engram ablations on the same questions
	$(PY) eval/run_eval.py answer --systems engram --ablations no_graph,no_rerank,no_supersession,no_trust
	$(PY) eval/run_eval.py judge
	$(PY) eval/run_eval.py report

redteam:  ## guardrail block rate / false-positive rate (LIVE=1 adds LM Studio extraction)
	$(PY) -m eval.redteam $(if $(LIVE),--live,)

demo-cache:  ## pre-compute cached demo answers (real models loaded)
	$(PY) scripts/cache_demo_answers.py --ns $(NS)

scan:  ## pre-push scan: synthetic numbers / no real bank names (docs/11 §7)
	bash scripts/scan_names.sh

review-gold:  ## review gold extractor labels in the terminal, resumable (ARGS="--only 003,018")
	$(PY) scripts/review_gold.py $(ARGS)

disjoint:  ## training vs eval overlap check
	$(PY) eval/check_disjoint.py

export-okf:  ## regenerate the OKF bundle for NS
	$(PY) -m engram export-okf --ns $(NS)

reindex:  ## rebuild Chroma + BM25 from SQLite for NS
	$(PY) -m engram reindex --ns $(NS)

clean-state:  ## DELETE local db + vectors (asks first)
	@read -p "Delete data/engram.db* and data/chroma/? [y/N] " a; [ "$$a" = "y" ] && rm -rf data/engram.db* data/chroma || echo aborted
