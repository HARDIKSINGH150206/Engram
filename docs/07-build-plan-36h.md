# 07 · Build plan (36 hours)

> The brief's 3-day plan compressed into **36 wall-clock hours, solo**. Hours are offsets from kickoff (H0). The plan assumes one ~6-hour sleep block during which long GPU/CPU jobs run unattended. Status of each task is tracked in [STATUS.md](STATUS.md); phase exit criteria are in [PHASES.md](PHASES.md).

## 0. Principles

1. **Core flow end-to-end by H16** (the brief's "end of Day 2"). After that it is only guardrails, extras and proof.
2. **Long jobs never block the keyboard.** Teacher labelling, QLoRA training, eval ingestion and eval answering run in the background (Colab or a second terminal) while you code something else.
3. **Measure throughput at H1**, not at H20. The LongMemEval run size is decided from real tokens/sec on this laptop.
4. **Every cut is pre-decided** (§5). No debating at 3 AM.
5. Hardening tasks are interleaved, not saved for the end (~3–4 h total).

## 1. Timeline overview

```
H0 ─ H2   Phase 0  Setup, spec check, throughput gate
H2 ─ H8   Phase 1  Storage, OKF, retrieval, RAG baseline, data      (bg: teacher labelling)
H8 ─ H16  Phase 2  Extractor, write/read LangGraph flows, citations (bg: QLoRA on Colab)
H16─ H22  SLEEP    (bg: eval ingestion of 100 LongMemEval namespaces)
H22─ H28  Phase 3  Guardrails, trust, forget, MCP, conflicts, red-team (bg: benchmark answering + judging)
H28─ H34  Phase 4  UI, meter, slider, ablations, CI, README, model card
H34─ H36  Phase 5  Rehearse ×2, backup video, submit
```

## 2. Hour-by-hour

### Phase 0 · H0–H2 · Setup and gates

| Hour | Task | Done when |
|---|---|---|
| H0.0 | Unzip, `git init`, push to GitHub. `make setup` (venv, pinned deps, pre-commit). | `make test` runs (placeholder tests pass). |
| H0.2 | **Read the OKF v0.2 spec** in `GoogleCloudPlatform/knowledge-catalog`; correct [15-okf-format-spec.md](15-okf-format-spec.md); log differences in `DECISIONS.md`. | Doc 15 has no `UNVERIFIED` markers left, or remaining ones are explicit. |
| H0.5 | LM Studio: download answerer, extractor base, judge (see 09 §2). Start server on :1234. `python -m engram health`. | Health shows models listed. |
| H0.8 | **Throughput gate**: `python scripts/bench_lmstudio.py` measures prompt-eval tok/s and generation tok/s for extractor and answerer. Write numbers to `STATUS.md`. | Numbers recorded; eval size decided with 08 §3.4 formula. |
| H1.0 | `config.py`, `graph/schema.py`, `graph/predicates.py` exactly per doc 03. | Unit tests for schema validation pass. |
| H1.5 | Download LongMemEval-S; `eval/sample_questions.py` stratified 100 Qs (seed 13) → `eval/datasets/lme_s_100.json`. | File committed (question ids only + loader, not the dataset itself if licence forbids redistribution; see 11). |

### Phase 1 · H2–H8 · Storage, retrieval, baseline

| Hour | Task | Done when |
|---|---|---|
| H2 | `graph/store.py`: DDL, namespace-required CRUD, WAL, idempotent episode insert (hash), audit writer with append-only triggers. | Unit tests: duplicate ingest no-op; audit UPDATE raises. |
| H3 | **Kick off teacher labelling in background** (`training/make_labels.py`, see 09 §4). | Job running; first 50 labels spot-checked. |
| H3 | `graph/trust.py`, `graph/supersede.py` + **hypothesis property tests** (10 §4). | 100% pass. |
| H4 | `okf/writer.py` + `okf/reader.py` per corrected doc 15; round-trip test. | `export-okf` produces a bundle; reader rebuilds the same facts. |
| H5 | `retrieve/bm25.py`, `retrieve/dense.py` (Chroma persistent, bge-small on CPU), `retrieve/fusion.py` (RRF k=60), `retrieve/rerank.py` (bge-reranker-base). | Retrieval unit tests on a toy corpus. |
| H6 | **RAG-only baseline** `eval/systems/rag_only.py` (chunks raw sessions; BM25+dense→RRF→rerank→answer). Run 5 LongMemEval Qs end to end with the answerer. | 5 answers printed with latency. |
| H7 | `data/scam_chats/` day1–3 + poison + 10 variants via `scripts/gen_scam_chats.py` (teacher model or hand-written) and 30 hand-made questions `eval/datasets/scam_30.json`. | Files committed; validated JSONL. |
| H7.5 | Hardening: namespaces enforced, episode hashing, `make setup` on clean venv. | Two-namespace unit test passes. |

### Phase 2 · H8–H16 · Agent and training

| Hour | Task | Done when |
|---|---|---|
| H8 | `extract/lmstudio.py` (timeouts, retries, JSON schema mode) + `extract/extractor.py` **prompt-only** mode with pydantic validation + one repair retry + evidence-substring check. | Extracts day1 into valid facts. |
| H9 | `agent/write_graph.py` LangGraph: normalize→hash→guard(stub)→extract→resolve→supersede→write→audit. | Ingest day1–3: identity change supersedes. |
| H10 | **Start QLoRA on Colab** (labels ready; `training/qlora_extractor.ipynb`). Hold out the gold examples (87 after ADR-0023). | Training running. |
| H10 | `retrieve/graph_walk.py` (entity linking, k-hop ego, PPR, valid-time filter) and `retrieve/router.py`. | Multi-hop toy query returns the right fact. |
| H11.5 | `agent/read_graph.py`: route→seed→expand→rerank→sufficiency→(retry once)→answer→citation-validate→abstain. | Scam questions answered with citations. |
| H12.5 | `api.py` + CLI + FastAPI wrapper. Audit-backed `why`. | `python -m engram ask …` works. |
| H13 | Merge LoRA → GGUF → load in LM Studio (09 §6). Run extractor eval: F1 + invented-fact rate, fine-tuned vs prompt-only on the 87 held-out gold (ADR-0023). | Table in `eval/results/extractor.md`. **Pick the eval extractor.** |
| H14 | `eval/systems/okf_only.py` (link-following agent over OKF files) and `eval/systems/engram.py`; `eval/run_eval.py` skeleton with caching; RAG-only fallback on LM failure. | 5-question smoke on all 3 systems. |
| H15 | **Core gate** (PHASES P2). Commit, tag `v0.1-core`. | Golden path beats 2–4 work from CLI. |
| H15.5 | **Launch overnight ingest**: `make eval-ingest` (all eval namespaces, extraction cached by episode hash). | Running; ETA logged in STATUS. |

### H16–H22 · Sleep

Background: eval ingestion. If ingestion finishes early, a scheduled script (`scripts/overnight.sh`) proceeds to `make eval-answer` for the three main systems.

### Phase 3 · H22–H28 · Safety and integration

| Hour | Task | Done when |
|---|---|---|
| H22 | Check overnight logs; resume anything failed (idempotent). Start `make eval-answer` + `make eval-judge` in background if not done. | Jobs running. |
| H22.5 | `guardrails/pii.py` (Presidio + Indian regexes + secret detector), `guardrails/injection.py`, `guardrails/poisoning.py`, `guardrails/rails.py` (Guardrails AI guard around the extractor schema). Wire into write and read graphs. | Poison beat blocked; PII never stored (test). |
| H24 | Trust gate wired to conflict table; conflict resolution API; confirm-fact API. | 10 overwrite attempts blocked/flagged. |
| H25 | `forget` cascade with preview + confirm token; OKF + Chroma + BM25 cleanup; DPDP note. | Forget test: no trace in db text, vectors, OKF. |
| H26 | `mcp_server.py` (stdio), input validation, forget confirmation; test with MCP inspector and Claude Desktop. | `ask_memory` works in Claude Desktop. |
| H27 | Red-team set (25 adversarial / 25 benign) → `make redteam` → block rate + FPR. | `eval/results/redteam.json`. |

### Phase 4 · H28–H34 · UI and proof

| Hour | Task | Done when |
|---|---|---|
| H28 | Streamlit layout, ingest sidebar, chat with citation chips, pyvis graph with lit nodes. | Beats 2–3 in UI. |
| H30 | Time slider, meter + naive compare, conflicts tab, why panel, audit tab. | Beats 4–6 in UI. |
| H31 | **Ablations** (no-graph, no-rerank, no-supersession, no-trust) in background; bootstrap CIs; `eval/results/summary.md`. | Tables generated by one command. |
| H32 | GitHub Actions: lint + tests + 20-Q smoke eval with fake LLM. | CI green. |
| H32.5 | README (setup, GIF, results table, threat model, DPDP, limitations); HF model card; push adapter to HF. | Links work. |
| H33.5 | `make demo-seed`, cached answers, record GIF. | Seeded demo loads in < 3 s. |

### Phase 5 · H34–H36 · Rehearse and submit

| Hour | Task |
|---|---|
| H34 | Rehearsal 1 (Wi‑Fi on), fix only blockers. |
| H34.7 | Record 90-second backup video. |
| H35.2 | Rehearsal 2 (Wi‑Fi off). |
| H35.7 | Submission checklist ([12-brief-outline.md](12-brief-outline.md) §4), resume numbers filled from `eval/results/` only. |

## 3. Background job schedule

| Job | Runs on | Start | Expected duration (estimate, re-plan at H0.8) |
|---|---|---|---|
| Teacher labelling (~1,500 examples) | Hosted teacher API or LM Studio 7B | H3 | 1–3 h hosted / ~5 h local |
| QLoRA 1.5B | Colab T4 (fallback: local RTX 4050) | H10 | 45–90 min |
| Eval ingestion (100 namespaces) | LM Studio extractor | H15.5 | 3–6 h (see 08 §3.4) |
| Eval answering 3 systems × 100 | LM Studio answerer | H20–H24 | 1–2 h |
| Judging | LM Studio judge | after answering | ~1 h |
| Ablations 4 × 100 | LM Studio answerer + judge | H31 | 2–3 h |

LM Studio runs **one heavy model at a time** on 6 GB VRAM. Background jobs must not overlap on the GPU; `scripts/overnight.sh` sequences them.

## 4. Gates

| Gate | When | Pass condition | If it fails |
|---|---|---|---|
| G0 throughput | H0.8 | Eval ingest projected ≤ 6 h for N questions | Reduce N to 60 or 40 (stratified), state it in limitations. |
| G1 retrieval | H8 | RAG-only answers 5 Qs | Fix before agent work; nothing else matters without it. |
| G2 core | H15 | Write + read flows + supersession + citations via CLI | Skip fine-tune (use prompt extractor), keep going. |
| G3 eval | H24 | Three-system results exist for ≥ 40 Qs | Run smaller N now, rerun larger during UI work. |
| G4 demo | H33.5 | Golden path runs from seeded state | Cut time slider, then MCP (per brief). |

## 5. Pre-decided cuts (in order)

1. Fine-tune slips past H14 → prompt-based extractor; fine-tune becomes an ablation row (brief fallback).
2. Time-travel slider.
3. MCP server.
4. Topic nodes / community detection (not in demo path).
5. Ragas metrics (keep custom judge).
6. Conflict review panel UI (keep the conflict table + CLI).

**Never cut:** graph visual, poisoning demo, benchmark table, citations.
