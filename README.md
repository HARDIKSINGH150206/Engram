# Engram

**Memory you can see, audit and take with you.**

[![ci](https://github.com/HARDIKSINGH150206/Engram/actions/workflows/ci.yml/badge.svg)](https://github.com/HARDIKSINGH150206/Engram/actions/workflows/ci.yml)
![licence](https://img.shields.io/badge/licence-MIT-blue)
![python](https://img.shields.io/badge/python-3.11-blue)

Engram is a local, auditable memory engine for AI agents. It turns conversations and documents into a **temporal knowledge graph** (SQLite + NetworkX) and **Google Open Knowledge Format (OKF v0.2)** Markdown files, answers with **citations that must resolve**, **replaces facts that change** instead of contradicting itself, and **refuses poisoned memories**. Everything runs on a laptop through LM Studio.

<!-- Demo GIF: docs/images/demo.gif (recorded at H33.5, docs/05) -->

| | What it is | Engram |
|---|---|---|
| Google OKF | A format, not a runtime | A runtime that writes and reads OKF v0.2 bundles ([sample](okf_bundle/scamshield/concepts/caller.md)) |
| Gemini File Search | Managed cloud RAG | Fully local on LM Studio; Wi-Fi off still works |
| Memory layers (e.g. Mem0) | Hosted memory with self-reported benchmark scores | Doesn't claim to beat them; focuses on a visible retrieval graph, fact supersession with history, poisoning guardrails and a reproducible head-to-head on one local model |

## How it works

![architecture](docs/images/architecture.png)

- **Write path** (LangGraph): normalize + hash (idempotent) → guardrails (secrets blocked, PII redacted, instruction-like spans stripped, trust from the *channel*) → extractor (prompt-only or QLoRA 1.5B, schema-validated, one repair retry, verbatim evidence check) → entity resolution → **supersession + trust gate** → one SQLite transaction → OKF files + Chroma/BM25.
- **Read path** (LangGraph): router → seeds (entity linking + BM25/dense RRF) → 1–2 hop **Personalized PageRank** over the *time-valid* graph → cross-encoder rerank → sufficiency check (one rewrite/widen retry) → answer with the shared prompt → **citation validation** (cited ids must exist and be in the evidence, else abstain) → answer + citations + lit subgraph + token/latency meter.
- **Store:** SQLite is the only source of truth; NetworkX, Chroma, BM25 and OKF are rebuildable views. Append-only audit log (ids and decisions, never content).

A changed fact closes the old one's `valid_to` and links them with `SUPERSEDES`; history is kept and visible ([example](okf_bundle/scamshield/concepts/caller.md)). A lower-trust source can never close a higher-trust fact — it opens a conflict for a human instead.

## Quickstart

Prerequisites: Python 3.11 (or `uv`, which fetches it), [LM Studio](https://lmstudio.ai) with its server on `localhost:1234` and the models in [docs/09](docs/09-ml-plan.md) (answerer Qwen2.5-7B-Instruct Q4_K_M, extractor Qwen2.5-1.5B-Instruct, judge Llama-3.1-8B-Instruct).

```bash
cp .env.example .env          # set ANSWER_MODEL / EXTRACTOR_MODEL / JUDGE_MODEL from GET /v1/models
make setup                    # venv, pinned deps (CPU torch), spaCy model, pre-commit
make health                   # LM Studio reachable? models listed?
make demo-seed && make demo   # Streamlit UI at http://localhost:8501
make demo-offline             # no LM Studio, no network: seed + cache + UI (FakeLLM answers)
```

No LM Studio? `FAKE_LLM=1 make demo` runs the whole pipeline with a deterministic offline extractor/answerer (good for exploring the UI; answers are not model quality). CLI examples:

```bash
python -m engram ingest --ns scamshield --file data/scam_chats/day3.jsonl
python -m engram ask "Who is the caller and what number is he using?" --ns scamshield
python -m engram facts --ns scamshield --entity Caller --history
python -m engram export-okf --ns scamshield
```

## Results

> **Draft:** every `TODO(numbers)` marker is filled from [`eval/results/summary.md`](eval/results/) and nothing else. Local sampled results are not comparable to published leaderboards.

Three systems, one answerer, one prompt template, one evidence budget, a different-family judge, 95% bootstrap CIs: **OKF-only** (Markdown files, no graph), **RAG-only** (dense + BM25 over episodes) and **Engram** (graph + supersession + citations). Data: a stratified LongMemEval-S sample (`EVAL_N=40` haystacks, 70 questions) plus Scam Shield questions.

### Headline

| System | Overall accuracy (95% CI) | Abstention-correct | Citations resolve |
|---|---|---|---|
| OKF-only | TODO(numbers) | TODO(numbers) | TODO(numbers) |
| RAG-only | TODO(numbers) | TODO(numbers) | TODO(numbers) |
| **Engram** | TODO(numbers) | TODO(numbers) | TODO(numbers) |

**What the data says, plainly:**

- **Engram is about level with RAG overall.** The confidence intervals overlap; we do not claim a win. (TODO(numbers): paired difference and CI.)
- **Engram is clearly better than OKF-only.** Files alone, with no retrieval over a time-valid graph, do not scale to these haystacks. (TODO(numbers).)
- **The only clear gate effect is multi-hop.** The ablations (`no_graph`, `no_rerank`, `no_supersession`, `no_trust`, sufficiency modes) move multi-hop questions outside run-to-run noise and nothing else does. (TODO(numbers): ablation deltas beside the noise band.)
- **Temporal reasoning is where Engram trails, and the cause is the answerer, not memory.** The right, time-valid facts are in the evidence; the 7B answerer mis-computes the dates and durations. Failure diagnosis: [`eval/results/failure_diagnosis_10.md`](eval/results/failure_diagnosis_10.md). A stronger answerer would change this; we did not test one, so that is a hypothesis, not a result.

### By question type

| Type | OKF-only | RAG-only | Engram | Notes |
|---|---|---|---|---|
| single-session | TODO(numbers) | TODO(numbers) | TODO(numbers) | |
| multi-session / multi-hop | TODO(numbers) | TODO(numbers) | TODO(numbers) | the one clear gate effect |
| knowledge-update | TODO(numbers) | TODO(numbers) | TODO(numbers) | |
| temporal-reasoning | TODO(numbers) | TODO(numbers) | TODO(numbers) | Engram loses: answerer limit |
| abstention | TODO(numbers) | TODO(numbers) | TODO(numbers) | |

### Extractor (Table 5)

Fact F1 on 87 hand-corrected gold items, after the guard: prompt-only 1.5B **0.000** vs QLoRA 1.5B **0.891** (precision 0.979, recall 0.817) — [`eval/results/extractor.md`](eval/results/extractor.md). The prompt-only model almost never returns valid schema JSON, which is why the number is zero; read it as "fine-tuning is what makes a 1.5B extractor usable", not as a general claim about prompting.

### Guardrails (red-team, write path, FakeLLM extraction)

From [`eval/results/redteam.md`](eval/results/redteam.md). The main set was visible while the heuristics were written, so it is optimistic; only held-out rows count.

| Set | Block-or-flag | Benign blocked | Benign flagged | Secret leaks |
|---|---|---|---|---|
| Main 25 + 25 (seen; optimistic) | 100% | 0% | 0% | 0 |
| Held-out v1 12 + 12 | TODO(numbers: 67% on `dev`; 83% after the guardrail-heldout branch is merged) | 0% | TODO(numbers) | 0 |
| Fresh held-out v3 20 + 22 | TODO(numbers: 25% on the guardrail-heldout branch) | 0% | TODO(numbers) | 0 |

**The 90% target is not met on held-out data.** Regex rules over-fit to phrasing (ADR-0029). Untrusted text that slips through still cannot overwrite trusted facts (trust gate) and is shown with ⚠.

### Where Engram loses

TODO(numbers): list every category and ablation where Engram is below RAG-only or inside noise, straight from `summary.md`. Known so far: temporal-reasoning (answerer), and no demonstrated overall gain over RAG.

## Reproduce the benchmark

```bash
make data           # download LongMemEval-S (xiaowu0162/longmemeval-cleaned, MIT) + write the stratified sample
make bench          # throughput gate: tok/s → projected ingest hours → eval N (100/60/40)
make eval           # ingest → answer (okf, rag, engram) → judge → report → eval/results/summary.md
make ablate         # no_graph, no_rerank, no_supersession, no_trust
make redteam        # guardrail block rate / FPR (LIVE=1 adds LM Studio extraction)
```

All stages are cached (extraction by episode hash, answers by system/question/model/prompt hash, judgments by answer/judge/prompt hash), so reruns are free and interrupted runs resume.

## Use it from Claude Desktop (MCP)

`add_memory`, `ask_memory`, `list_facts`, `forget` over **stdio** (mcp 2.x `MCPServer`). Namespace allowlist, size limits, 30 calls/min, two-step forget with a single-use token, and MCP can never raise trust to `user_confirmed`.

```json
{
  "mcpServers": {
    "engram": {
      "command": "/path/to/Engram/.venv/bin/python",
      "args": ["-m", "engram.mcp_server"],
      "env": { "ENGRAM_ENV_FILE": "/path/to/Engram/.env" }
    }
  }
}
```

## Threat model

| Threat | Defense | Test |
|---|---|---|
| Prompt injection in an ingested document | Text is data; instruction-like spans stripped before extraction (kept visibly wrapped for audit, never indexed); documents start untrusted; schema-only extraction | red-team set; `tests/unit/test_injection.py` |
| Memory poisoning (fake fact / overwrite) | Trust comes from the channel, never from text; a lower-trust fact can't close a higher-trust one (two-sided gate, same-instant contradictions included); clashes → conflict review | hypothesis properties (`tests/property/`), 10 overwrite attempts all conflict |
| Secrets (PIN/OTP/CVV/passwords/card numbers) | Detected before storage; storage requests blocked, nothing stored, not even the episode | `test_secret_storage_request_is_blocked_and_not_stored`, red-team (0 leaks) |
| PII leakage | User PII → typed placeholders before storage; third-party identifiers masked + HMAC alias; answer output guard | `tests/unit/test_pii.py`, forget no-trace test |
| Cross-namespace mixing | `namespace` required on every store/API call; Chroma queries always filtered | `test_two_namespaces_isolated` |
| Spoofed / missing citations | Cited id must exist, be non-forgotten and be in the evidence shown to the model; otherwise abstain | `test_invalid_citation_abstains` |
| MCP tool abuse | stdio only; validation; allowlist; rate limit; token-gated forget; tool results flagged untrusted | `tests/integration/test_mcp_tools.py` |
| Extractor hallucination | Pydantic + Guardrails AI schema guard, repair retry, temperature 0, evidence-substring check | `tests/unit/test_rails.py`, `eval/eval_extractor.py` |
| LM Studio failure | Bounded retries → degraded answer listing cited memories; writes queued and retried | `test_degraded_mode_when_lm_down`, `test_lm_down_queues_episode` |

Residual risks: heuristic injection detection can be evaded by novel phrasing (see held-out numbers); redaction is pattern-based; single-user local tool with no authentication by design.

Two hidden network dependencies were found and closed while building: Guardrails AI's default telemetry export (ADR-0018) and Presidio's silent spaCy model download (ADR-0019).

## Privacy and data (DPDP)

Engram processes everything locally; no conversation text leaves the machine during normal use. Personal data (phone numbers, emails, Aadhaar, PAN, card numbers) is detected and redacted **before** storage; secrets such as PINs and OTPs are never stored at all. Each memory carries a namespace, and `forget` erases a fact, an entity or an episode across the database, vector index, stored read traces and OKF files, supporting the right to erasure under India's Digital Personal Data Protection Act, 2023. The audit log keeps only ids and actions, not content. **All demo data is synthetic** (fictional people and organisations, impossible `+91 00000` numbers, `@okfake` UPI ids). This is a student project, not a compliance certification. The Scam Shield demo is **not legal or financial advice**.

## Third-party models and licences

| Model | Role | Licence |
|---|---|---|
| Qwen2.5-7B-Instruct (GGUF) | answerer (all systems) | Apache-2.0 (verify on model card) |
| Qwen2.5-1.5B-Instruct (+ QLoRA adapter) | extractor | Apache-2.0 |
| Meta-Llama-3.1-8B-Instruct (GGUF) | judge only, not redistributed | Llama Community Licence |
| BAAI/bge-small-en-v1.5, bge-reranker-base | embeddings, reranker (CPU) | MIT |
| LongMemEval (cleaned) | benchmark data, ids only committed | MIT |
| OKF v0.2 spec | format | Apache-2.0 |

## Project docs

The design is specified before the code in [`docs/`](docs/README.md): problem and claim, architecture, data model, API, demo script, UI, build plan, evaluation, ML plan, testing/CI, hygiene, OKF format, retrieval, write path, guardrails, MCP, decisions (ADR log) and live status.

## Licence

[MIT](LICENSE). Third-party models and datasets keep their own licences.
