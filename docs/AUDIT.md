# AUDIT · Brief-to-implementation traceability

> Every requirement in the original brief (`Engram Final Project Brief`, 2026-11-27) mapped to where it is specified and where it is implemented/tested. **Claude Code: update the "Code / test" and "State" columns as you build.** Before submission, every row must be ✅ or explicitly ✂️ (cut, with an ADR).

States: ⬜ not started · 🟨 in progress · ✅ done and tested · ✂️ cut (ADR) · ⚠️ done with caveat

## Core features

| Brief item | Spec | Code / test | State |
|---|---|---|---|
| Fact extractor (QLoRA small model) | 09 | `engram/extract/`, `training/`, `eval/eval_extractor.py` | ⬜ |
| Graph + OKF writer | 03, 15 | `engram/graph/store.py`, `engram/okf/` · `test_okf_roundtrip.py` | ⬜ |
| LangGraph router + reranker + sufficiency retry | 16 | `engram/agent/read_graph.py`, `engram/retrieve/` | ⬜ |
| Supersession with history | 17 §4 | `engram/graph/supersede.py` · `test_supersession_props.py` | ⬜ |
| Citations + subgraph | 16 §7 | `read_graph.py` · `test_write_read_fake.py` | ⬜ |
| Guardrails (PII, injection, poisoning, schema, abstain) | 18 | `engram/guardrails/` · `test_guardrails.py`, red-team | ⬜ |
| Benchmark (OKF-only vs RAG-only vs Engram, one command) | 08 | `eval/run_eval.py`, `eval/systems/` | ⬜ |

## Add-ons

| Brief item | Spec | Code / test | State |
|---|---|---|---|
| Trust levels | 03 §3, 17 §5 | `engram/graph/trust.py` · `test_trust_props.py` | ⬜ |
| Token and latency meter | 04 Meter, 06 | `AskResult.meter`, `app/components/meter.py` | ⬜ |
| Time-travel slider | 03 §6, 06 | `api.ask(as_of)`, `time_slider.py` | ⬜ |
| Forget (cascade, DPDP) | 17 §6 | `api.forget` · `test_forget_cascade.py` | ⬜ |
| MCP server | 19 | `engram/mcp_server.py` · `test_mcp_tools.py` | ⬜ |
| Conflict review panel | 17 §5, 06 | `conflicts` table, `components/conflicts.py` | ⬜ |

## Threat model tests

| Threat | Test | State |
|---|---|---|
| Prompt injection in documents (10 docs) | red-team + `test_redteam_set.py` | ⬜ |
| Memory poisoning (10 overwrite attempts) | `test_trust_props.py`, red-team | ⬜ |
| PII leakage | PII seeding test (10 §5) | ⬜ |
| Cross-namespace mixing | `test_two_namespaces.py` | ⬜ |
| Spoofed/missing citations | citation resolution test | ⬜ |
| MCP tool abuse | `test_mcp_tools.py` | ⬜ |
| Extractor hallucination | `eval_extractor.py` invented-fact rate | ⬜ |
| LM Studio failure | `test_degraded_mode.py` + live stop test | ⬜ |

## Hardening controls

| Control | Where | State |
|---|---|---|
| Append-only audit log | `audit_log` triggers, `engram/audit.py` | ⬜ |
| Idempotent ingestion (episode hashing) | `graph/ids.py`, `test_ids.py` | ⬜ |
| Pinned deps, `make setup`, `.env.example`, no secrets | repo root, CI detect-secrets | 🟨 (files present; setup untested) |
| Deterministic settings (temp 0) | `config.py` | ⬜ |
| Red-team set 25/25 with block + FPR | `eval/redteam/`, `make redteam` | ⬜ |

## Acceptance criteria

| Criterion | Target | Result | State |
|---|---|---|---|
| Supersession and trust-rule tests | 100% pass | | ⬜ |
| Citation resolution | 100% | | ⬜ |
| Red-team | ≥ 90% blocked, ≤ 10% benign blocked | | ⬜ |
| Extractor | F1 above prompt-only baseline | | ⬜ |
| Benchmark | 3-way table, 95% CIs, ablation table | | ⬜ |
| Reproducibility | `make setup && make eval` on clean machine | | ⬜ |

## Submission checklist

See [12-brief-outline.md](12-brief-outline.md) §4–§5; mirror ticks here at the end.

## Data ethics

| Item | State |
|---|---|
| Synthetic scam chats only, no real numbers/victims/banks | ⬜ |
| DPDP note in README | ⬜ |
| "Not legal or financial advice" in Scam Shield UI | ⬜ |
