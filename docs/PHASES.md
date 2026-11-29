# PHASES

> Phase definitions and **exit criteria**. A phase is done only when every exit box is ticked. Hours refer to [07-build-plan-36h.md](07-build-plan-36h.md). Track live progress in [STATUS.md](STATUS.md).

## P0 · Setup and gates (H0–H2)
**Goal:** a working environment and the numbers that size the eval.
Exit criteria:
- [x] Repo on GitHub, `make setup` and `make test` pass.
- [x] OKF v0.2 spec read; doc 15 corrected; ADR-0004 updated.
- [ ] LM Studio serves answerer + extractor base; `python -m engram health` green.
- [ ] Throughput measured (`scripts/bench_lmstudio.py`); eval N decided (ADR-0008 updated).
- [x] Schema, predicates and config implemented per doc 03.
- [x] LongMemEval-S downloaded; 100-question stratified sample file written.

## P1 · Storage, retrieval, baseline (H2–H8)
**Goal:** facts can be stored, exported and retrieved; the RAG-only baseline answers.
Exit criteria:
- [x] Store with namespaces, idempotent episodes, append-only audit.
- [x] Supersession + trust property tests 100% green.
- [x] OKF writer/reader round-trip test green.
- [ ] BM25 + dense + RRF + rerank working; RAG-only baseline answers 5 LongMemEval questions.
- [x] Synthetic scam chats (day1–3, poison, variants) and scam_30 questions committed.
- [ ] Teacher labelling running or done.

## P2 · Agent and training (H8–H16) — **core gate**
**Goal:** the brief's core flow works end to end.
Exit criteria:
- [x] Extractor (prompt-only) with validation, repair retry, evidence check.
- [x] LangGraph write flow: ingest day1–3 → identity change superseded.
- [x] LangGraph read flow: route → seed → PPR → rerank → sufficiency/retry → cited answer / abstain.
- [x] `api.py`, CLI, FastAPI wrapper.
- [ ] QLoRA trained, merged, GGUF served in LM Studio; extractor F1 table written (or fallback decided).
- [x] OKF-only and Engram eval systems run a 5-question smoke. *(FakeLLM)*
- [ ] Overnight eval ingestion launched. Tag `v0.1-core`.

## P3 · Safety and integration (H22–H28)
Exit criteria:
- [x] PII redaction, secret blocking, injection stripping, poisoning rules wired into both flows.
- [x] Trust gate → conflicts table → resolution API.
- [x] Forget cascade with preview/confirm; no-trace test green.
- [ ] MCP server works in Claude Desktop; abuse tests green. *(abuse tests + stdio probe ✅; Claude Desktop check pending)*
- [x] Red-team report: block rate and FPR.
- [ ] Main three-system benchmark answered and judged for the decided N.

## P4 · UI and proof (H28–H34)
Exit criteria:
- [x] Streamlit: ingest, chat with citation chips, lit graph, time slider, meter + naive compare, why, facts, conflicts, audit tabs.
- [ ] Ablations + bootstrap CIs; `eval/results/summary.md` generated. *(code ✅, real run pending)*
- [ ] 20 judgments hand-checked; agreement reported.
- [x] CI green (lint, tests, FakeLLM smoke eval). *(GitHub Actions run 46231416306, 2026-11-29; started via workflow_dispatch because push events did not trigger runs on this repo — check repo Actions settings)*
- [ ] README complete (GIF, results, threat model, DPDP, limitations); HF adapter + model card published.
- [ ] Seeded demo + cached answers.

## P5 · Rehearse and submit (H34–H36)
Exit criteria:
- [ ] Two rehearsals (one with Wi‑Fi off) under 5:00.
- [ ] 90-second backup video recorded.
- [ ] Submission and hardening checklists in 12 §4–§5 all ticked.
- [ ] Resume bullets filled with measured numbers only. Tag `v1.0`.
