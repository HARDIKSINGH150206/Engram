# Engram docs — index

This folder is the **foundation of the project**. Code follows these documents; when code and docs disagree, fix the doc first (or log why in `DECISIONS.md`), then the code.

## Reading order for a fresh session

1. [PRD.md](PRD.md) — what we're building, requirement ids
2. [ARCHITECTURE.md](ARCHITECTURE.md) — one-page system view
3. [STATUS.md](STATUS.md) — where we are right now, next task
4. [07-build-plan-36h.md](07-build-plan-36h.md) + [PHASES.md](PHASES.md) — the plan and exit criteria
5. The numbered spec for whatever you're about to build

## Numbered specs

| # | Doc | Covers |
|---|---|---|
| 01 | [problem-and-novelty](01-problem-and-novelty.md) | Problem, claim, differentiation, scope, ethics |
| 02 | [architecture-and-dataflow](02-architecture-and-dataflow.md) | Components, modules, runtime layout, dataflow, failure modes |
| 03 | [graph-and-data-model-spec](03-graph-and-data-model-spec.md) | Nodes, edges, ids, predicates, pydantic models, SQLite DDL, bi-temporal rules |
| 04 | [api-spec](04-api-spec.md) | Python API, HTTP API, CLI, JSONL input format |
| 05 | [demo-golden-path](05-demo-golden-path.md) | Scam Shield 5-minute script, data rules, fallbacks |
| 06 | [frontend-plan](06-frontend-plan.md) | Front-end specification (written for Next.js; built with Vite + React in `web/`, ADR-0035; Streamlit `app/` stays as the fallback demo) |
| 07 | [build-plan-36h](07-build-plan-36h.md) | Hour-by-hour plan, background jobs, gates, cuts |
| 08 | [evaluation-and-scoring](08-evaluation-and-scoring.md) | Benchmark, judge, metrics, bootstrap CIs, ablations |
| 09 | [ml-plan](09-ml-plan.md) | Model roles, extractor, training labels, QLoRA, GGUF serving |
| 10 | [testing-and-ci](10-testing-and-ci.md) | Test layout, property tests, security tests, CI |
| 11 | [repo-scan-hygiene](11-repo-scan-hygiene.md) | Secrets, data policy, pins, licences, DPDP text |
| 12 | [brief-outline](12-brief-outline.md) | Slides, README outline, resume entry, submission checklist |
| 13 | [qa-prep-and-risks](13-qa-prep-and-risks.md) | Judge Q&A, risk register |
| 14 | [folder-structure](14-folder-structure.md) | Repo layout and module dependency rule |
| 15 | [okf-format-spec](15-okf-format-spec.md) | OKF bundle format (**provisional until spec is read**) |
| 16 | [retrieval-and-read-path](16-retrieval-and-read-path.md) | Router, seeding, PPR, rerank, sufficiency, citations |
| 17 | [write-path-and-supersession](17-write-path-and-supersession.md) | Write flow, entity resolution, supersession, trust gate, forget |
| 18 | [guardrails-and-threat-model](18-guardrails-and-threat-model.md) | Threat model, guardrail components, red-team set |
| 19 | [mcp-server](19-mcp-server.md) | MCP tools, hardening, Claude Desktop config |

## Living documents

| Doc | Purpose | Update when |
|---|---|---|
| [STATUS.md](STATUS.md) | Progress, measured numbers, background jobs | every session |
| [DECISIONS.md](DECISIONS.md) | ADR log | every non-obvious decision |
| [AUDIT.md](AUDIT.md) | Brief requirement → spec → code/test traceability | each feature lands |
| [OPEN-QUESTIONS.md](OPEN-QUESTIONS.md) | Unresolved items with defaults | answered → move to DECISIONS |
| [PHASES.md](PHASES.md) | Exit criteria per phase | ticking boxes |
| [DEVELOPMENT.md](DEVELOPMENT.md) | Setup and commands | tooling changes |
| [GLOSSARY.md](GLOSSARY.md) | Terms | new term |

## Reference

- [reference/engram-project-brief.pdf](reference/engram-project-brief.pdf) — the original brief (2026-11-27). [Text version](reference/engram-project-brief.txt) for grep.
- [images/](images/) — diagrams (Mermaid sources + exported PNGs) and demo media.

## Verification markers

Anything marked **UNVERIFIED** or **[PROVISIONAL]** was written without checking a primary source (OKF spec, LongMemEval file layout and judge prompts, exact LM Studio / SDK APIs, model availability). Verify before relying on it, then remove the marker and log the result.
