# DEVELOPMENT

> How to set up, run, test and work on Engram day to day.

## 1. Prerequisites

| Need | Version / note |
|---|---|
| OS | Windows 11 or Linux. On Windows, use **Git Bash** or **WSL2** for `make`; every target is also a plain `python -m …` command (§4). |
| Python | **3.11** (see `.python-version`) |
| uv | recommended (`pip install uv`); plain `pip` also works |
| LM Studio | recent version with the local server (OpenAI-compatible) enabled on port 1234 |
| GPU | RTX 4050 6 GB (LM Studio only; Python side runs on CPU) |
| Disk | ~15 GB (models ~11 GB, LongMemEval, indexes) |
| Optional | Node.js (MCP Inspector), Claude Desktop (MCP demo), a Google account (Colab) |

> WSL2 note: LM Studio runs on Windows; from WSL2, `localhost:1234` works with mirrored networking enabled, otherwise use the Windows host IP. Set `LMSTUDIO_BASE_URL` accordingly.

## 2. First-time setup

```bash
git clone <your-repo-url> engram && cd engram
cp .env.example .env              # then edit values
make setup                        # venv, pinned deps, spaCy model, pre-commit, detect-secrets baseline
make test                         # ~250 tests, FakeLLM, no LM Studio needed
```

`make setup` does:
```bash
python3.11 -m venv .venv
.venv/bin/pip install -U pip uv            # Windows: .venv\Scripts\...
.venv/bin/uv pip install -r requirements.txt -r requirements-dev.txt
.venv/bin/python -m spacy download en_core_web_sm   # Presidio NLP model (verify spacy is pulled in by presidio-analyzer)
.venv/bin/pre-commit install
```

## 3. LM Studio setup

1. Download models (09 §1): `Qwen2.5-7B-Instruct` GGUF Q4_K_M, `Qwen2.5-1.5B-Instruct` GGUF (Q8_0), `Meta-Llama-3.1-8B-Instruct` GGUF Q4_K_M.
2. Developer tab → start server on port 1234. Set context length (answerer 8192).
3. Copy the exact model identifiers shown by `curl http://localhost:1234/v1/models` into `.env` (`ANSWER_MODEL`, `EXTRACTOR_MODEL`, `JUDGE_MODEL`).
4. `python -m engram health`.

## 4. Command reference (Makefile ⇄ raw command)

| make | Raw command | What |
|---|---|---|
| `make setup` | see §2 | install |
| `make lock` | `uv pip compile requirements.in --python-version 3.11 --universal -o requirements.txt` (+ dev, train) | refresh pins |
| `make test` | `pytest -q -m "not lmstudio"` | unit + property + integration (FakeLLM) |
| `make test-live` | `ENGRAM_LIVE=1 pytest -q -m lmstudio` | tests needing LM Studio |
| `make lint` | `ruff check . && ruff format --check . && mypy engram` | |
| `make fmt` | `ruff format . && ruff check --fix .` | |
| `make health` | `python -m engram health` | |
| `make bench` | `python scripts/bench_lmstudio.py` | throughput gate |
| `make data` | `python -m eval.download && python eval/sample_questions.py` | LongMemEval-S + sample |
| `make demo-seed` | `python -m engram seed-demo` | load seeded Scam Shield namespace |
| `make demo` | `streamlit run app/streamlit_app.py` | UI on :8501 |
| `make api` | `uvicorn engram.webapi:app --host 127.0.0.1 --port 8000` | HTTP API + web UI read endpoints |
| `make api-offline` | same with `FAKE_LLM=1` and the `data/demo/` store | API on the seeded demo store, no models (run `make demo-offline` once first) |
| `make web` | `cd web && npm ci && npm run dev` | web UI on http://localhost:5173 (falls back to the offline snapshot without the API) |
| `make web-check` | `cd web && npm run lint && npm run test && npm run build` | frontend lint, typecheck, unit tests, build |
| `make web-snapshot` | `python scripts/export_web_snapshot.py` | rebuild `web/public/demo/snapshot.json` in a fresh temp store (days 1–3, FakeLLM extractor, real cached answers) |
| — | `cd web && npm run screenshots` (dev server running) | README screenshots → `docs/screenshots/` |
| `make mcp` | `python -m engram.mcp_server` | MCP stdio server (normally spawned by Claude Desktop) |
| `make eval-ingest` | `python eval/run_eval.py ingest` | ingest eval namespaces (cached) |
| `make eval-answer` | `python eval/run_eval.py answer --systems okf,rag,engram` | |
| `make eval-judge` | `python eval/run_eval.py judge` | loads judge model |
| `make eval-report` | `python eval/run_eval.py report` | tables + CIs → `eval/results/summary.md` |
| `make eval` | all four above | full benchmark |
| `make eval-smoke` | `python eval/run_eval.py smoke --n 20 [--fake]` | 20 Qs (`FAKE=1` → FakeLLM, as in CI) |
| `make ablate` | `python eval/run_eval.py answer --systems engram --ablations no_graph,no_rerank,no_supersession,no_trust && … judge && … report` | |
| `make redteam` | `python -m eval.redteam [--live]` | block rate + FPR (main + held-out) |
| `make demo-cache` | `python scripts/cache_demo_answers.py` | cached demo answers (real models) |
| `make scan` | `bash scripts/scan_names.sh` | synthetic-data scan |
| `make disjoint` | `python eval/check_disjoint.py` | train/eval overlap check |
| `make export-okf` | `python -m engram export-okf --ns scamshield` | |
| `make clean-state` | delete `data/engram.db*`, `data/chroma/` | ⚠ destroys local memory |

## 5. Environment variables

See `.env.example` (every variable documented inline). Key ones: `LMSTUDIO_BASE_URL`, `ANSWER_MODEL`, `EXTRACTOR_MODEL`, `JUDGE_MODEL`, `ENGRAM_DB_PATH`, `CHROMA_DIR`, `OKF_DIR`, `FAKE_LLM`, `TEACHER_*`, `HF_TOKEN`, `ENGRAM_ID_HMAC_KEY`.

## 6. Workflow

1. Pick the next task from `STATUS.md` / `07-build-plan-36h.md`.
2. Read the spec section for it. If the spec is wrong or missing something, fix the doc first.
3. Write the test, then the code. Small commits (conventional commit messages).
4. `make lint test` (re-run only failing tests while iterating: `pytest --lf`).
5. Update `STATUS.md`, `AUDIT.md` rows, and `DECISIONS.md` if a decision was made.

## 7. Debugging tips

- LangGraph: set `ENGRAM_TRACE=1` to print node transitions to stderr; every ask writes a trace to `data/logs/asks.jsonl`.
- Inspect the db: `sqlite3 data/engram.db ".tables"`; quick views in `scripts/sql/` (to create).
- Look at memory as a human: open `okf_bundle/<ns>/index.md`.
- LM Studio logs: Developer tab → server logs (check for context overflow).
- Reset one namespace: `python -m engram forget-namespace <ns> --yes` (admin, to create) or `make clean-state` for everything.

## 8. Running on Colab (training)

Open `training/qlora_extractor.ipynb` → runtime T4 → run all (it clones the repo, which includes `train.jsonl`/`val.jsonl`, and installs `requirements-colab.txt`, keeping Colab's torch; it uninstalls Colab's mismatched torchaudio first, ADR-0024). Details in `training/README.md` and doc 09.

## 9. Offline / no-GPU development

Everything except real-model quality runs without LM Studio: `FAKE_LLM=1 EMBED_BACKEND=hash RERANK_BACKEND=lexical PII_ENGINE=regex` (the test suite sets these automatically). FakeLLM uses the deterministic rule extractor (`engram/extract/rules.py`), so answers are plumbing checks, not quality.
