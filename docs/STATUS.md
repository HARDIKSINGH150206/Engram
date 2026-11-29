# STATUS

> Living progress log. **Claude Code: update this file at the end of every work session and after every gate.** Keep the "Now" section short; move finished items to the log.

## Now

- **Phase:** P0–P4 *code* complete with FakeLLM; **real-model phases not started** (needs LM Studio on the laptop).
- **Clock:** H0 = 2026-11-29 (first commit `0a72c2d`).
- **Next task (needs the laptop + LM Studio, Hardik):**
  1. Load the three models in LM Studio, copy ids into `.env`, `make health`.
  2. `make bench` → record tok/s below and the decided N (gate G0, ADR-0008).
  3. Teacher labels: set `TEACHER_*` (or `--local`), `python training/make_labels.py`, then `--gold`, hand-correct 150 → `training/data/gold_test.jsonl`; QLoRA on Colab (`training/qlora_extractor.ipynb`); merge → GGUF; `python eval/eval_extractor.py --models prompt=…,qlora=engram-extractor` (Table 5). If it slips: prompt-only extractor, fine-tune as ablation.
  4. `make eval-ingest` overnight → `make eval-answer` → load judge → `make eval-judge` → `make eval-report`; `make ablate`; hand-check 20 judgments → `eval/results/judge_audit.md`.
  5. `make redteam LIVE=1`; `make demo-seed && make demo-cache`; record GIF + 90-s video; rehearse ×2 (once offline).
- **Blockers:** LM Studio models not available in the build environment (all LLM paths verified with FakeLLM only). Q4 teacher endpoint, Q12 HF username still open.

## Measured numbers (fill as they come in)

| Measure | Value | When |
|---|---|---|
| LM Studio version | | |
| Extractor prompt tok/s / gen tok/s | | |
| Answerer prompt tok/s / gen tok/s | | |
| Projected eval ingest time (N=100) | | |
| Decided eval N | | |
| Extractor F1 prompt-only / QLoRA | | |
| Red-team block rate / FPR — main set, FakeLLM extraction | 100% / 0% (optimistic: seen while designing) | 2026-11-29 |
| Red-team block rate / FPR — held-out set, FakeLLM extraction | 67% / 0% (benign flagged 17%, secret leaks 0) | 2026-11-29 |
| Judge hand-check agreement | | |
| Test suite (FakeLLM, CPU) | 252 passed, ~27 s | 2026-11-29 |
| GitHub Actions CI | green (run 46231416306, manual dispatch; push events have not triggered runs yet) | 2026-11-29 |

## Gate log

| Gate | Planned | Actual | Result | Notes |
|---|---|---|---|---|
| G0 throughput | H0.8 | — | pending | `make bench` ready; needs LM Studio |
| G1 retrieval | H8 | 2026-11-29 | pass (FakeLLM) | RAG-only baseline answers scam questions with resolving citations; real-model run pending |
| G2 core | H15 | 2026-11-29 | pass (FakeLLM) | write + read flows, supersession, citations via CLI; tag `v0.1-core` |
| G3 eval | H24 | — | pending | pipeline + smoke ready; real-model run pending |
| G4 demo | H33.5 | — | pending | seeded demo + UI ready; cached answers need real models |

## Background jobs

| Job | Started | ETA | Status | Log file |
|---|---|---|---|---|
| Teacher labelling | | | not started (needs teacher endpoint / LM Studio) | `data/logs/labels.log` |
| QLoRA training | | | not started | Colab |
| Eval ingestion | | | not started | `data/logs/eval_ingest.log` |
| Eval answering + judging | | | not started | `data/logs/eval_answer.log` |
| Ablations | | | not started | `data/logs/ablate.log` |

## Session log

- 2026-11-28 — Foundation docs, CLAUDE.md and repo skeleton created (no implementation yet). OKF spec not yet verified (doc 15 provisional).
- 2026-11-29 — Full implementation on `dev` via 30+ feature branches (merged `--no-ff`), `main` updated at `v0.1-core` and `v0.2-complete`. Verified primary sources: OKF v0.2 spec (ADR-0014), LongMemEval-cleaned fields/licence (doc 08), official LongMemEval judge prompts (doc 08 §3.3), guardrails-ai 0.11 API (ADR-0018), mcp 2.3 API (doc 19). Found and closed two hidden network dependencies (Guardrails telemetry, Presidio model download). Supersession redesigned as a recomputed timeline with a two-sided trust gate after hypothesis found counter-examples (ADR-0016). All LLM paths exercised with FakeLLM only.
