# CLAUDE.md — Engram

Engram is a **local, auditable memory engine for AI agents**: a temporal knowledge graph (SQLite + NetworkX) plus Google OKF Markdown files, a LangGraph read/write pipeline, a QLoRA-fine-tuned extractor served by LM Studio, guardrails against memory poisoning, a Scam Shield demo, and a three-way benchmark (OKF-only vs RAG-only vs Engram) on LongMemEval-S. Solo project, **36-hour build**, laptop: RTX 4050 6 GB VRAM, 24 GB RAM.

## Start of every session

1. Read `docs/STATUS.md` (where we are, next task) and `docs/07-build-plan-36h.md` (the plan).
2. Read the numbered spec in `docs/` for the task (index: `docs/README.md`).
3. Check `docs/OPEN-QUESTIONS.md` for anything that blocks the task.
4. At the end: update `docs/STATUS.md`, tick rows in `docs/AUDIT.md`, add ADRs to `docs/DECISIONS.md` for any non-obvious decision.

## The docs are the spec

- `docs/` is the foundation. **If code and docs disagree, fix the doc first** (or log why in DECISIONS), then the code.
- Normative contracts: data model `docs/03`, API `docs/04`, OKF `docs/15`, read path `docs/16`, write path `docs/17`, guardrails `docs/18`, MCP `docs/19`. Field names, ids and enums must match these exactly.
- Items marked **UNVERIFIED** / **[PROVISIONAL]** were not checked against a primary source. Verify before relying on them, then remove the marker.
- **Before writing `engram/okf/`, read the OKF v0.2 spec in `GoogleCloudPlatform/knowledge-catalog`** and correct `docs/15-okf-format-spec.md`. Don't guess field names or link syntax.
- Original brief: `docs/reference/engram-project-brief.pdf` (text: `.txt` next to it).

## Hard rules (don't break these)

1. **SQLite is the only source of truth.** NetworkX, Chroma, BM25 and OKF files are derived and rebuildable.
2. **Only `engram/graph/store.py` opens the database. Only `engram/api.py` is called from outside `engram/`** (UI, MCP, HTTP, eval).
3. **`namespace` is a required argument** on every store/API function. No defaults, no cross-namespace queries outside admin tooling.
4. **Audit log is append-only** and stores ids/decisions only, never content.
5. **Temperature 0** for extraction, eval answering and judging. Seeds fixed (`EVAL_SEED=13`, `BOOTSTRAP_SEED=7`, training 42).
6. **Trust comes from the channel, never from text.** Low trust never supersedes high trust; conflicts go to the conflicts table.
7. **Secrets (PIN, OTP, CVV, passwords, full card/account numbers) are never stored.** User PII is redacted before storage.
8. **Every answer cites `ep_…` ids that resolve and were in the evidence; otherwise abstain.**
9. **Same answerer, same prompt template, same evidence budget for all benchmark systems.** Judge model ≠ answerer (different family).
10. **Fine-tune data and eval data stay disjoint** (`eval/check_disjoint.py`).
11. **Synthetic data only.** Fake numbers use `+91 00000 …`; fictional orgs (e.g. "Kaveri National Bank"). Never real banks, numbers or people.
12. **No secrets in git.** `.env` is ignored; add new settings to `.env.example` with a placeholder.
13. **One heavy model on the GPU at a time.** Embeddings and reranker run on CPU.
14. Never write to stdout in `engram/mcp_server.py` (stdout is the MCP channel).

## Commands

```bash
make setup          # venv + pinned deps + spaCy model + pre-commit
make test           # pytest -q -m "not lmstudio"   (FakeLLM; no LM Studio needed)
make test-live      # tests that need LM Studio running
make lint           # ruff check, ruff format --check, mypy engram
make fmt            # auto-format
make health         # python -m engram health (LM Studio reachable? models?)
make bench          # throughput gate (tokens/sec) — decides eval size
make demo-seed && make demo   # Streamlit UI on :8501
make mcp            # MCP stdio server
make eval-smoke     # 20-question smoke eval
make eval           # full benchmark: ingest → answer → judge → report
make ablate         # ablation runs
make redteam        # guardrail block rate / false-positive rate
make lock           # re-pin requirements*.txt from requirements*.in (uv, Python 3.11)
```

No `make` (plain Windows)? Every target is a one-line `python -m …` command; see `docs/DEVELOPMENT.md` §4.

While fixing failures, re-run only the failing tests (`pytest --lf`), not the whole suite.

## Code conventions

- Python **3.11**, type hints everywhere, pydantic v2 models for all data crossing module boundaries.
- `ruff` (line length 100) for lint + format; `mypy` on `engram/`.
- Modules stay small and single-purpose; LangGraph nodes are thin wrappers over plain functions (testable without LangGraph).
- No `print` in library code; use `logging` (`engram.*` loggers). No bare `except:`.
- Ids: `ep_`/`en_`/`fa_`/`tp_` + 16 hex from sha256 (docs/03 §2). Datetimes: timezone-aware, stored as ISO-8601 UTC.
- Config only through `engram/config.py` (`Settings`, pydantic-settings, reads `.env`). No hard-coded model names, paths or thresholds elsewhere.
- LLM calls only through `engram/extract/lmstudio.py` (timeouts, retries, token counting, FakeLLM switch via `FAKE_LLM=1`).
- Tests next to the behaviour they protect: `tests/unit`, `tests/property` (hypothesis), `tests/integration`, `tests/redteam`. Mark LM Studio tests `@pytest.mark.lmstudio`.
- Conventional commits: `feat:`, `fix:`, `test:`, `docs:`, `eval:`, `chore:`. Code + tests + doc updates in the same commit.

## Layout (details: docs/14-folder-structure.md)

```
engram/        library: extract/ graph/ okf/ retrieve/ agent/ guardrails/, api.py, http.py, mcp_server.py
app/           Streamlit UI
training/      teacher labelling + QLoRA + merge/GGUF
eval/          systems/, datasets/, redteam/, run_eval.py, stats.py, results/
data/          synthetic scam chats, seed snapshot (db/chroma/logs are gitignored)
okf_bundle/    OKF export (only the scamshield sample is committed)
docs/          the foundation — start here
```

Most `engram/` files are **stubs** with a docstring pointing at the spec section to implement. Replace `NotImplementedError` bodies; keep public names as specified.

## Priorities when time is short

Core first (extractor, graph + OKF writer, router, supersession, citations, guardrails, benchmark), then add-ons. Cut order: time-travel slider, then MCP server, then topics, Ragas, conflict panel UI. **Never cut the graph visual, the poisoning demo or the benchmark table.** If the fine-tune slips, ship prompt-based extraction and report the fine-tune as an ablation.

## Honesty rules for results

Numbers in README, slides and resume come **only** from `eval/results/`. Report categories where Engram loses. Never compare our local numbers with published leaderboard numbers as if comparable.
