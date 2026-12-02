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
```

No LM Studio? `FAKE_LLM=1 make demo` runs the whole pipeline with a deterministic offline extractor/answerer (good for exploring the UI; answers are not model quality). CLI examples:

```bash
python -m engram ingest --ns scamshield --file data/scam_chats/day3.jsonl
python -m engram ask "Who is the caller and what number is he using?" --ns scamshield
python -m engram facts --ns scamshield --entity Caller --history
python -m engram export-okf --ns scamshield
```

## Results

The benchmark (OKF-only vs RAG-only vs Engram on a stratified 100-question LongMemEval-S sample + 30 Scam Shield questions, same answerer/prompt/evidence budget, different-family judge, 95% bootstrap CIs, ablations) is **implemented and runs end to end** (`make eval`; CI runs a FakeLLM pipeline smoke on every push). **The real-model run has not been done yet**, so there is no results table here — numbers will appear only from [`eval/results/summary.md`](eval/results/), never typed by hand. Local sampled results are not comparable to published leaderboards; categories where Engram loses will be reported.

**Guardrails (red-team, write path, FakeLLM extraction)** — from [`eval/results/redteam.md`](eval/results/redteam.md):

| Set | Block-or-flag rate | False-positive rate (blocked) | Benign flagged | Secret leaks |
|---|---|---|---|---|
| Main 25 + 25 (visible while the heuristics were written — optimistic) | 100% | 0% | 0% | 0 |
| Held-out v1, 12 + 12 (written after the original heuristics were frozen; 67% before ADR-0029) | 83% | 0% | 17% | 0 |
| Held-out v3, 20 + 22 (fresh, run once, hard styles; 15% before ADR-0029) | 25% | 0% | 5% | 0 |

The 90% block-rate target is **not met** on held-out data. The dev numbers (100%) are tuned and must not be quoted; per-category before/after is in ADR-0029. Remaining held-out misses are left as-is on purpose; tuning to them would make the held-out number meaningless. Untrusted text that slips past the heuristics still can't overwrite trusted facts (trust gate) and is shown with ⚠.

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
