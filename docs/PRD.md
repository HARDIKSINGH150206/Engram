# PRD · Engram

> Product requirements in testable form. Each requirement has an id used in commits, tests and `AUDIT.md`.

## 1. Summary

Engram is a local, auditable memory engine for AI agents. It turns conversations and documents into a temporal knowledge graph and OKF Markdown files, answers with citations, replaces facts that change, and blocks memory poisoning. Demo: Scam Shield. Proof: a three-way benchmark on the same local model.

## 2. Users and jobs

| User | Job to be done |
|---|---|
| Person in a long conversation (Asha) | "Tell me what this caller has asked, what changed, and what's likely next — and show me where each claim came from." |
| Agent builder | "Give my agent a local memory over MCP that won't contradict itself and that I can inspect." |
| Evaluator | "Show me in 5 minutes that it works, where it fails, and that the numbers are honest." |

## 3. Functional requirements

### Core
| ID | Requirement | Acceptance |
|---|---|---|
| FR-1 | Ingest chat turns (JSONL) and documents (txt/md/pdf) into a namespace. | `ingest` CLI + API; re-ingest creates no duplicates. |
| FR-2 | Extract atomic entities and facts with a QLoRA-fine-tuned small model served by LM Studio; prompt-only mode available. | Schema-valid output; repair retry; F1 reported vs prompt-only. |
| FR-3 | Store nodes/edges in SQLite with NetworkX view; write OKF concept files in sync. | Round-trip test; OKF bundle opens in any editor. |
| FR-4 | Supersede conflicting single-valued facts by closing `valid_to`, keeping history. | Property tests 100% pass. |
| FR-5 | Route questions to graph traversal, hybrid RAG or both; rerank; sufficiency check with one retry. | Trace shows plan + retry; ablations run. |
| FR-6 | Answer with citations that resolve to stored episodes; abstain otherwise. | 100% citation resolution. |
| FR-7 | Return the subgraph used; UI lights it up. | Golden path beat 3. |
| FR-8 | Guardrails: PII redaction, secret blocking, injection stripping, poisoning rules, schema validation, abstain rule. | Red-team ≥ 90% block, ≤ 10% FPR. |
| FR-9 | Benchmark OKF-only vs RAG-only vs Engram with one command, with 95% bootstrap CIs and ablations. | `make eval` produces `eval/results/summary.md`. |

### Add-ons (all in scope)
| ID | Requirement | Acceptance |
|---|---|---|
| FR-10 | Trust levels user_confirmed / inferred / untrusted; low trust cannot overwrite high trust. | 10 overwrite attempts blocked/flagged. |
| FR-11 | Token and latency meter, Engram vs naive RAG. | Meter visible in UI and in `AskResult.meter`. |
| FR-12 | Time-travel slider: what was true on a date / what Engram knew on a date. | Golden path beat 4. |
| FR-13 | Forget with cascade across db, vectors and OKF files, with preview + confirmation. | Forget test: no trace remains. |
| FR-14 | MCP server with add_memory, ask_memory, list_facts, forget. | Works in Claude Desktop; abuse tests pass. |
| FR-15 | Conflict review panel. | Conflicts resolvable in UI; audit rows written. |

## 4. Non-functional requirements

| ID | Requirement |
|---|---|
| NFR-1 | Fully local at runtime: works with Wi‑Fi off. |
| NFR-2 | Runs on RTX 4050 6 GB VRAM / 24 GB RAM. |
| NFR-3 | Live ask ≤ 15 s (target ≤ 8 s) with a warm model. |
| NFR-4 | Deterministic settings (temperature 0) for extraction, eval answering and judging. |
| NFR-5 | Reproducible: `make setup && make eval` on a clean machine with LM Studio models present. |
| NFR-6 | Append-only audit log of every write. |
| NFR-7 | No secrets committed; pinned dependencies; `.env.example`. |
| NFR-8 | Degrade to RAG-only with a visible notice if LM Studio fails. |
| NFR-9 | Namespace isolation on every read and write. |
| NFR-10 | Synthetic data only; DPDP note; "not legal or financial advice" in the demo. |

## 5. Out of scope

Multimodal input, Neo4j, auth, multi-user, cloud deploy, voice.

## 6. Success metrics

- Engram − RAG-only judged accuracy on knowledge-update and multi-session categories: positive, paired 95% CI reported (significance not guaranteed at this N).
- Citation resolution 100%; supersession/trust tests 100%.
- Red-team block ≥ 90%, FPR ≤ 10%.
- Extractor QLoRA F1 > prompt-only F1 (or honestly reported otherwise).
- Demo runs end to end in 5 minutes, twice, once offline.
