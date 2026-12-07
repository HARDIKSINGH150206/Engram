# AUDIT · Brief-to-implementation traceability

> Every requirement in the original brief (`Engram Final Project Brief`, 2026-11-27) mapped to where it is specified and where it is implemented/tested. **Claude Code: update the "Code / test" and "State" columns as you build.** Before submission, every row must be ✅ or explicitly ✂️ (cut, with an ADR).

States: ⬜ not started · 🟨 in progress · ✅ done and tested · ✂️ cut (ADR) · ⚠️ done with caveat

## Core features

| Brief item | Spec | Code / test | State |
|---|---|---|---|
| Fact extractor (QLoRA small model) | 09 | `engram/extract/`, `training/`, `eval/eval_extractor.py` · `test_extractor.py`, `test_rails.py`, `test_training_data.py` | 🟨 prompt-mode extractor + full QLoRA pipeline built; labeller resumable + quota-aware (ADR-0022, `test_llm_errors.py`); 1,284 teacher labels (local Qwen2.5-7B) + 87 gold drafts (gold-vs-train disjoint, ADR-0023, `test_eval_data.py`); gold reviewed (4 rows hand-corrected); QLoRA v1/v2 trained, merged, GGUF Q8_0; gold F1 v1 0.59 / v2 0.96 (`eval/results/extractor_gold_v{1,2}.json`); Table 5 done: fact F1 prompt-only 0.000 vs QLoRA 0.886 (pre-guard 0.282 / 0.955), `eval/results/extractor.{json,md}`, ADR-0027; 50-item invented hand check pending |
| Graph + OKF writer | 03, 15 | `engram/graph/store.py`, `engram/okf/` · `test_store.py`, `test_okf_roundtrip.py` (round-trip, byte-identical, conformance) | ✅ |
| LangGraph router + reranker + sufficiency retry | 16 | `engram/agent/read_graph.py`, `engram/retrieve/` · `test_router.py`, `test_graph_walk.py`, `test_retrieval.py`, `test_write_read_fake.py` | ✅ (FakeLLM) |
| Supersession with history | 17 §4 | `engram/graph/supersede.py` · `test_supersession_props.py`, `test_supersede.py` | ✅ |
| Citations + subgraph | 16 §7 | `engram/agent/citations.py`, `read_graph.py` · `test_write_read_fake.py` | ✅ |
| Guardrails (PII, injection, poisoning, schema, abstain) | 18 | `engram/guardrails/` · `test_pii.py`, `test_injection.py`, `test_rails.py`, `tests/redteam/` | ✅ |
| Benchmark (OKF-only vs RAG-only vs Engram, one command) | 08 | `eval/run_eval.py`, `eval/systems/`, `engram/baselines/` · `test_eval_smoke.py`, `test_baselines.py` | ✅ real-model run done (70 questions, rule_only, new prompt): `eval/results/summary.md`; noise measured (`rule_only_ablations/`); judge hand-check pending |

## Add-ons

| Brief item | Spec | Code / test | State |
|---|---|---|---|
| Trust levels | 03 §3, 17 §5 | `engram/graph/trust.py` · `test_trust_props.py` | ✅ |
| Token and latency meter | 04 Meter, 06 | `AskResult.meter`, `app/components/meter.py` · `test_ui.py` | ✅ |
| Time-travel slider | 03 §6, 06 | `api.ask(as_of, tx_as_of)`, `list_facts(as_of)`, `time_slider.py` · `test_time_travel_shows_old_identity` | ✅ |
| Forget (cascade, DPDP) | 17 §6 | `api.forget` · `test_forget_cascade_leaves_no_trace` (db, vectors, OKF, read traces) | ✅ |
| MCP server | 19 | `engram/mcp_server.py` · `test_mcp_tools.py` + real stdio probe | ✅ (Claude Desktop check pending) |
| Conflict review panel | 17 §5, 06 | `conflicts` table, `api.resolve_conflict`, `components/conflicts.py` | ✅ |

## Threat model tests

| Threat | Test | State |
|---|---|---|
| Prompt injection in documents (10 docs) | red-team + `test_redteam_set.py` | ✅ (held-out v1 83%, v3 25%; see ADR-0029) |
| Memory poisoning (10 overwrite attempts) | `test_trust_props.py`, red-team | ✅ |
| PII leakage | `test_user_pii_redacted_before_storage`, red-team secret-leak check | ✅ |
| Cross-namespace mixing | `test_two_namespaces_isolated`, `test_dense_always_filters_by_namespace` | ✅ |
| Spoofed/missing citations | `test_invalid_citation_abstains`, smoke `citations_unresolved == 0` | ✅ |
| MCP tool abuse | `test_mcp_tools.py` | ✅ |
| Extractor hallucination | evidence check + `eval_extractor.py` invented-fact rate | 🟨 code ✅; gold invented-fact rate (`training/test_extractor.py`): v1 32/93, v2 2/109, evidence ungrounded v1 1 / v2 0; `eval_extractor.py` (guard drops, ADR-0027): prompt 45/45, QLoRA 14/109 (all undeclared entity objects, 0 ungrounded evidence); 50-item hand check pending |
| LM Studio failure | `test_degraded_mode_when_lm_down`, `test_lm_down_queues_episode` | ✅ (live stop test pending) |

## Hardening controls

| Control | Where | State |
|---|---|---|
| Append-only audit log | `audit_log` triggers, `engram/audit.py` · `test_audit_is_append_only` | ✅ |
| Idempotent ingestion (episode hashing) | `graph/ids.py` · `test_ids.py`, `test_reingest_is_a_noop` | ✅ |
| Pinned deps, `make setup`, `.env.example`, no secrets | repo root, CI detect-secrets | ✅ (setup verified on Linux with uv) |
| Deterministic settings (temp 0) | every `LLM.chat` call passes temperature 0 (labelling's second pass at 0.3 by design) | ✅ |
| Red-team set 25/25 with block + FPR | `eval/redteam/`, `make redteam` + 12/12 held-out | ✅ |

## Acceptance criteria

| Criterion | Target | Result | State |
|---|---|---|---|
| Supersession and trust-rule tests | 100% pass | 100% (8 invariants, hypothesis) | ✅ |
| Citation resolution | 100% | 100% in tests/smoke (FakeLLM) | ⚠️ real-model run pending |
| Red-team | ≥ 90% blocked, ≤ 10% benign blocked | main 100% / 0%; held-out v1 83% / 0%, fresh v3 25% / 0% (ADR-0029) | ⚠️ held-out below target (reported) |
| Extractor | F1 above prompt-only baseline | fact F1 0.891 vs 0.000 (pre-guard 0.955 vs 0.282), 87 gold items | ✅ |
| Benchmark | 3-way table, 95% CIs, ablation table | Engram 68.6 vs RAG 72.9 (Δ −4.3 [−19, 9]) vs OKF 27.1; only no_rerank clearly worse (−17); noise measured | ✅ (losses reported: knowledge-update, temporal) |
| Reproducibility | `make setup && make eval` on clean machine | | ⬜ |

## Submission checklist

See [12-brief-outline.md](12-brief-outline.md) §4–§5; mirror ticks here at the end.

## Data ethics

| Item | State |
|---|---|
| Synthetic scam chats only, no real numbers/victims/banks | ✅ (`make scan` in CI) |
| DPDP note in README | ✅ |
| "Not legal or financial advice" in Scam Shield UI | ✅ (`test_renders_with_disclaimer`) |
