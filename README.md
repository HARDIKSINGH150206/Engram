<div align="center">

# Engram

### Memory you can see, audit and take with you.

A local, auditable memory engine for AI agents: a **temporal knowledge graph** you can inspect,
**citations that must resolve**, facts that **change instead of contradicting themselves**,
and **guardrails against memory poisoning**. Runs entirely on a laptop.

[![ci](https://github.com/HARDIKSINGH150206/Engram/actions/workflows/ci.yml/badge.svg)](https://github.com/HARDIKSINGH150206/Engram/actions/workflows/ci.yml)
![python](https://img.shields.io/badge/python-3.11-3776ab)
![store](https://img.shields.io/badge/store-SQLite-003b57)
![format](https://img.shields.io/badge/format-Google%20OKF%20v0.2-4285f4)
![runtime](https://img.shields.io/badge/runtime-100%25%20local-2ea043)
![licence](https://img.shields.io/badge/licence-MIT-blue)

[Quickstart](#quickstart) · [How it works](#how-it-works) · [Benchmark](#benchmark-results) · [Guardrails](#guardrails) · [MCP](#use-it-from-claude-desktop-mcp) · [Threat model](#threat-model) · [Docs](#project-docs)

</div>

---

## At a glance

| | |
|---|---|
| **What it is** | A memory layer for AI agents. Conversations and documents become a temporal knowledge graph (SQLite + NetworkX) **and** portable Google OKF v0.2 Markdown files. |
| **What it guarantees** | Every answer cites `ep_…` ids that exist and were in the evidence, otherwise it abstains. Facts that change are *superseded* (history kept), never silently overwritten. Low-trust text can never replace a high-trust fact. |
| **Where it runs** | One laptop (RTX 4050, 6 GB VRAM, 24 GB RAM) through [LM Studio](https://lmstudio.ai). No cloud calls during normal use. |
| **What was measured** | A three-way benchmark on a LongMemEval-S sample plus Scam Shield questions: OKF-only vs RAG-only vs Engram, same answerer, prompt and evidence budget. [Results below](#benchmark-results). |
| **Honest summary** | Engram is **level with RAG overall** (68.6% vs 72.9%, a difference inside the noise) and **far ahead of OKF-only** (27.1%). It is **cheaper per query** (1,146 vs 2,766 median tokens). It **trails RAG on knowledge-update and temporal-reasoning**. Only the reranker is shown to matter in the ablations. |

### Key numbers

| Measure | Value | Source |
|---|---|---|
| Overall accuracy: Engram / RAG-only / OKF-only | **68.6** / 72.9 / 27.1 % (70 questions) | [`summary.md`](eval/results/summary.md) |
| Engram − RAG, paired 95% CI | −4.3 pts [−18.6, 8.6] (does not exclude 0) | [`summary.json`](eval/results/summary.json) |
| Citations that resolve | 100% for every system | [`summary.md`](eval/results/summary.md) Table 4 |
| Median tokens per query: Engram vs RAG-only | 1,146 vs 2,766 | [`summary.md`](eval/results/summary.md) Table 3 |
| Extractor fact F1: fine-tuned vs prompt-only (1.5B) | **0.891** vs 0.000 | [`extractor.md`](eval/results/extractor.md) |
| Secrets leaked into the store (red-team, all sets) | 0 | [`redteam.md`](eval/results/redteam.md) |
| Held-out injection catch rate (v1 / v3) | 83% / 25%, **90% target not met** | [`redteam.md`](eval/results/redteam.md) |
| Offline test suite | 437 passed, 1 skipped (FakeLLM, no GPU) | `make test` |

> Every benchmark number in this README is copied from files in [`eval/results/`](eval/results/),
> and the charts are generated from them by [`scripts/readme_charts.py`](scripts/readme_charts.py).
> Local sampled results are **not comparable** to published leaderboards.

---

## Contents

1. [Why Engram](#why-engram)
2. [How it works](#how-it-works)
3. [Quickstart](#quickstart)
4. [Web UI](#web-ui)
5. [Benchmark results](#benchmark-results)
6. [Extractor](#extractor)
7. [Guardrails](#guardrails)
8. [Reproduce the benchmark](#reproduce-the-benchmark)
9. [Use it from Claude Desktop (MCP)](#use-it-from-claude-desktop-mcp)
10. [Threat model](#threat-model)
11. [Privacy and data (DPDP)](#privacy-and-data-dpdp)
12. [Known limitations](#known-limitations)
13. [Third-party models and licences](#third-party-models-and-licences)
14. [Project docs](#project-docs)

---

## Why Engram

| | What it is | Engram |
|---|---|---|
| **Google OKF** | A format, not a runtime | A runtime that writes and reads OKF v0.2 bundles ([sample](okf_bundle/scamshield/concepts/caller.md)) |
| **Gemini File Search** | Managed cloud RAG | Fully local on LM Studio; works with Wi-Fi off |
| **Memory layers (e.g. Mem0)** | Hosted memory with self-reported benchmark scores | Makes no claim to beat them. Focuses on a visible retrieval graph, fact supersession with history, poisoning guardrails and a reproducible head-to-head on one local model |

---

## How it works

![architecture](docs/images/architecture.png)

### Write path

```mermaid
flowchart LR
    A[Episode in] --> B[Normalize + hash<br/>idempotent]
    B --> C{Guardrails}
    C -->|secret| X[Blocked<br/>nothing stored]
    C -->|PII| D[Redact]
    C -->|instruction-like| E[Strip span<br/>keep audit copy]
    D --> F[Extractor<br/>schema-validated]
    E --> F
    F --> G[Entity resolution]
    G --> H{Supersession<br/>+ trust gate}
    H -->|same or higher trust| I[Close old fact<br/>SUPERSEDES link]
    H -->|lower trust| J[Open conflict<br/>for a human]
    I --> K[(SQLite<br/>single transaction)]
    J --> K
    K --> L[OKF files<br/>Chroma + BM25]
```

### Read path

```mermaid
flowchart LR
    Q[Question] --> R[Router]
    R --> S[Seeds<br/>entity link + BM25/dense RRF]
    S --> T[1-2 hop Personalized PageRank<br/>over the time-valid graph]
    T --> U[Cross-encoder rerank]
    U --> V{Sufficient?}
    V -->|no| W[Rewrite / widen once]
    W --> U
    V -->|yes| Y[Answer with the shared prompt]
    Y --> Z{Citations resolve<br/>and were in evidence?}
    Z -->|yes| OK[Answer + citations + lit subgraph]
    Z -->|no| AB[Abstain]
```

- **Write path** (LangGraph): normalize + hash (idempotent) → guardrails (secrets blocked, PII redacted, instruction-like spans stripped, trust taken from the *channel*) → extractor (prompt-only or QLoRA 1.5B, schema-validated, one repair retry, verbatim evidence check) → entity resolution → **supersession + trust gate** → one SQLite transaction → OKF files + Chroma/BM25.
- **Read path** (LangGraph): router → seeds → 1–2 hop **Personalized PageRank** over the *time-valid* graph → cross-encoder rerank → sufficiency check (one rewrite/widen retry) → answer → **citation validation** (cited ids must exist and be in the evidence, else abstain) → answer + citations + lit subgraph + token/latency meter.
- **Store:** SQLite is the only source of truth. NetworkX, Chroma, BM25 and OKF are rebuildable views. The audit log is append-only and stores ids and decisions, never content.

A changed fact closes the old one's `valid_to` and links the two with `SUPERSEDES`; history is kept and visible ([example](okf_bundle/scamshield/concepts/caller.md)). A lower-trust source can never close a higher-trust fact: it opens a conflict for a human instead.

---

## Quickstart

**Prerequisites:** Python 3.11 (or `uv`, which fetches it) and [LM Studio](https://lmstudio.ai) with its server enabled and the models from [docs/09](docs/09-ml-plan.md): answerer Qwen2.5-7B-Instruct Q4_K_M, extractor Qwen2.5-1.5B-Instruct (or the fine-tune), judge Llama-3.1-8B-Instruct. Only one heavy model sits on the GPU at a time.

```bash
cp .env.example .env          # set LMSTUDIO_BASE_URL and the model names (GET /v1/models)
make setup                    # venv, pinned deps (CPU torch), spaCy model, pre-commit
make health                   # LM Studio reachable? models listed?
make demo-seed && make demo   # Streamlit UI at http://localhost:8501
```

**No LM Studio, no network?** One command seeds the Scam Shield namespace, loads the cached answers and starts the UI:

```bash
make demo-offline             # http://localhost:8501  (deterministic offline extractor/answerer)
```

Offline mode is for exploring the product; answers generated live in that mode are deterministic stand-ins, not model quality. The committed cache of Scam Shield answers was produced by the real answerer and is tagged with the model that wrote it.

**CLI**

```bash
python -m engram ingest --ns scamshield --file data/scam_chats/day3.jsonl
python -m engram ask "Who is the caller and what number is he using?" --ns scamshield
python -m engram facts --ns scamshield --entity Caller --history
python -m engram export-okf --ns scamshield
```

| Command | What it does |
|---|---|
| `make test` | Offline test suite (FakeLLM, no GPU, no LM Studio) |
| `make lint` | `ruff check`, `ruff format --check`, `mypy engram` |
| `make eval-smoke` | 20-question smoke evaluation |
| `make eval` / `make ablate` | Full benchmark / ablations |
| `make redteam` | Guardrail block rate and false-positive rate |
| `make demo-offline` | Seed + cache + UI with no LM Studio |
| `make mcp` | MCP stdio server |

---

## Web UI

A landing page and an Obsidian-style app (graph view, Markdown notes with backlinks, cited Q&A, Scam Shield dashboard) in `web/` (Vite + React + TypeScript + Tailwind). Black-and-white design with a light theme; it follows the system setting until you use the toggle. Needs Node 20+.

```bash
make api        # FastAPI on 127.0.0.1:8000 (uses LM Studio for live answers)
make web        # http://localhost:5173  (landing)  and  http://localhost:5173/app
```

**No models, no API:** `make web` alone runs on a committed offline snapshot (`web/public/demo/snapshot.json`, rebuilt by `make web-snapshot`): the synthetic Scam Shield chats, days 1–3, with facts from the deterministic offline extractor. Answers there are the **real cached qwen2.5-7b-instruct answers** and real guardrail outcomes, not new model output, and the app shows a **cached demo** badge.

Checks: `make web-check` (ESLint, TypeScript, Vitest, production build). Vitest includes an automated WCAG contrast check of every text/surface token pair in both themes (AA ≥ 4.5:1). The Streamlit demo remains as a fallback.

| Landing, dark | Landing, light |
|---|---|
| ![Landing page, dark](docs/screenshots/landing-1440-dark.png) | ![Landing page, light](docs/screenshots/landing-1440-light.png) |
| **Graph view** | **Note with backlinks and facts** |
| ![Graph view](docs/screenshots/app-graph-1440-dark.png) | ![Note view, light](docs/screenshots/app-note-1440-light.png) |
| **Ask: cited answer and a blocked injection** | **Scam Shield dashboard** |
| ![Ask view](docs/screenshots/app-ask-1440-dark.png) | ![Scam Shield dashboard](docs/screenshots/app-scamshield-1440-dark.png) |

<p>
<img src="docs/screenshots/landing-375-dark.png" width="160" alt="Landing page at 375 px, dark">
<img src="docs/screenshots/app-graph-375-light.png" width="160" alt="Graph view at 375 px, light">
<img src="docs/screenshots/app-note-375-dark.png" width="160" alt="Note view at 375 px, dark">
<img src="docs/screenshots/app-ask-375-light.png" width="160" alt="Ask view at 375 px, light">
</p>

All screenshots (both themes, both widths) are in [`docs/screenshots/`](docs/screenshots/). Regenerate them with `cd web && npm run screenshots` while `make web` runs.

---

## Benchmark results

### Setup

| | |
|---|---|
| **Systems** | **OKF-only** (Markdown files, no graph) · **RAG-only** (dense + BM25 over episodes) · **Engram** (graph + supersession + citations; sufficiency mode `rule_only`, ADR-0034) |
| **Questions** | **70**: 40 LongMemEval-S haystacks (stratified sample, `EVAL_N=40`) + 30 Scam Shield questions. Same questions for every system |
| **Answerer** | `qwen2.5-7b-instruct` (Q4_K_M), temperature 0, **same prompt template and evidence budget for all systems** |
| **Judge** | `meta-llama-3.1-8b-instruct`, a different model family from the answerer. 450/450 verdicts parsed; 204 decided by deterministic abstention / masked-id rules, the rest by the LLM judge |
| **Statistics** | 95% bootstrap CIs (seed 7); Engram − RAG as a **paired** bootstrap difference |
| **Memory build** | Fine-tuned Qwen2.5-1.5B extractor; embeddings `bge-small-en-v1.5` and reranker `bge-reranker-base` on CPU |
| **Hardware** | RTX 4050 (6 GB VRAM), 24 GB RAM, LM Studio |
| **Seeds** | eval 13 · bootstrap 7 · training 42 |

Two scoring views are reported. *Masked ids credited* counts an answer as correct when it is consistent with a gold id that the privacy layer stores redacted (`job•••@okfake`). *No masked-id credit* counts those answers as wrong. The second view is the stricter one.

### Overall accuracy

![Overall judged accuracy](docs/images/chart_headline.svg)

| System | Accuracy [95% CI] | No masked-id credit | Answers with citations | Citations resolve |
|---|---|---|---|---|
| OKF-only | 27.1 [17.1, 37.1] | 20.0 | 41 / 70 | 100% |
| RAG-only | **72.9** [62.9, 82.9] | 54.3 | 59 / 70 | 100% |
| **Engram** | 68.6 [57.1, 78.6] | **55.7** | 60 / 70 | 100% |

| Paired difference, Engram − RAG | Δ points | 95% CI | Reading |
|---|---|---|---|
| Masked ids credited | −4.3 | [−18.6, 8.6] | not distinguishable from 0 |
| No masked-id credit | +1.4 | [−10.0, 12.9] | not distinguishable from 0 |

- **Engram is level with RAG overall.** Both intervals contain 0 and the sign flips between the two views, so we do not claim a win in either direction.
- **Engram is clearly above OKF-only** (68.6 vs 27.1). Files alone, with no retrieval over a time-valid graph, fail on most of these haystacks.
- **Citations never dangle.** Every cited id resolves for every system. RAG has better recall against gold evidence (87.7% vs Engram 77.2% and OKF-only 33.3%; n = 57 questions with gold evidence).

### Accuracy by question type

![Accuracy by question type](docs/images/chart_by_type.svg)

| Type | n | OKF-only | RAG-only | Engram | Engram − RAG [paired 95% CI] |
|---|---|---|---|---|---|
| abstention | 13 | 100.0 | 100.0 | 100.0 | 0.0 [0.0, 0.0] |
| knowledge-update | 20 | 5.0 | 75.0 | 55.0 | −20.0 [−45.0, 0.0] |
| multi-hop | 10 | 50.0 | 90.0 | 80.0 | −10.0 [−40.0, 20.0] |
| multi-session | 12 | 0.0 | 33.3 | 66.7 | +33.3 [−8.3, 75.0] |
| temporal-reasoning | 11 | 0.0 | 63.6 | 45.5 | −18.2 [−63.6, 27.3] |
| *single-session (3 types)* | *1–2 each* | | | | *in [`summary.md`](eval/results/summary.md); too small to read* |

**Where Engram loses.** It trails RAG on **knowledge-update (55 vs 75)** and **temporal-reasoning (45 vs 64)**. No per-type difference lies outside its CI at this sample size, so these are directions, not findings. Engram is ahead only on multi-session (+33, also inside its CI).

- **Multi-hop.** With the original LLM-based sufficiency check, the 7B model called answerable questions "insufficient" and Engram abstained on them. With the rule-based gate (`rule_only`) the answerer runs, and Engram moves from 50 to 80 (n = 10). The remaining gap to RAG (80 vs 90) is within noise. Caveat: the gain is the three Scam Shield multi-hop questions the gate had blocked, and all three are credited through masked ids. See [`new_prompt/README.md`](eval/results/new_prompt/README.md) and [`sufficiency_variants.md`](eval/results/sufficiency_variants.md).
- **Temporal-reasoning.** In the 5 failures we dissected, the needed facts were in the evidence and the loss came from the answerer (picked a distractor date, answered the wrong event, or cited a prompt example id), not from retrieval ([`failure_diagnosis_10.md`](eval/results/failure_diagnosis_10.md)). Five cases explain those cases, not the whole gap, and we did not test a stronger answerer. Treat "the answerer is the limit" as a hypothesis.

### Ablations

![Ablations](docs/images/chart_ablations.svg)

Each variant removes one component of Engram. `no_trust` exists only for the 30 Scam Shield questions, so its comparison uses those.

| Variant | n | Accuracy | Δ vs full [paired 95% CI] | Δ, no masked-id credit | Reading |
|---|---|---|---|---|---|
| no_graph | 70 | 71.4 | +2.9 [−10.0, 15.7] | −1.4 [−12.9, 10.0] | within noise |
| **no_rerank** | 70 | **51.4** | **−17.1 [−27.1, −7.1]** | −12.9 [−21.4, −4.3] | **clearly worse** |
| no_supersession | 70 | 70.0 | +1.4 [−4.3, 8.6] | +1.4 [−4.3, 8.6] | within noise |
| no_trust | 30 | 86.7 | +10.0 [0.0, 23.3] | +3.3 [0.0, 10.0] | scores *higher*; CI touches 0 |

**Run-to-run noise was measured.** LM Studio is not bit-deterministic at temperature 0. A second Engram run flipped 2 of 70 answers (−2.9 points, CI [−7.1, 0.0]; 54 of 70 answers textually identical). A second RAG run scored identically (51 vs 51 correct). Details: [`ablation_noise.md`](eval/results/rule_only_ablations/ablation_noise.md).

**Reading.** Only the reranker is shown to matter on this benchmark. Removing the graph or supersession changes nothing measurable (LongMemEval-S rarely stresses either, and N is small), and **trust scoring is not shown to help**: turning it off scored higher on the Scam Shield questions. Their value here is the guarantees (history kept, poisoned facts cannot overwrite trusted ones), which the red-team and property tests check, not benchmark accuracy.

### Cost per query

![Cost per query](docs/images/chart_cost.svg)

| System | Median tokens (in + out) | Median latency | p90 latency | Median retrieval | LLM calls / query |
|---|---|---|---|---|---|
| OKF-only | 5,148 | 8.1 s | 14.1 s | 6.0 s | 4.26 |
| RAG-only | 2,766 | 33.1 s | 38.3 s | 27.7 s | 1.00 |
| **Engram** | **1,146** | **4.7 s** | **9.0 s** | **2.2 s** | 1.10 |

Engram sends less evidence to the answerer for similar accuracy. This measures these implementations on this laptop, not the approaches in general.

### Citations

| System | Answers with citations | Resolve rate | Recall vs gold evidence |
|---|---|---|---|
| OKF-only | 41 / 70 | 100% | 33.3% |
| RAG-only | 59 / 70 | 100% | 87.7% |
| **Engram** | 60 / 70 | 100% | 77.2% |

---

## Extractor

![Extractor quality](docs/images/chart_extractor.svg)

Fact extraction uses a 1.5B model, fine-tuned (QLoRA) on 1,156 teacher-labelled examples (128 held for validation), compared with the same base model prompted without fine-tuning. Evaluation is on **87 hand-corrected gold items** that are disjoint from the training data (`make disjoint`), at temperature 0.

| Extractor | Fact P / R / F1 (after guard) | Fact F1 before guard | Entity F1 | JSON valid (first try) | Dropped by guard | Secret leaks |
|---|---|---|---|---|---|---|
| Prompt-only Qwen2.5-1.5B | 0.000 / 0.000 / **0.000** | 0.282 | 0.101 | 41 / 87 | 45 / 45 (100%) | 0 |
| **QLoRA fine-tune** | 0.979 / 0.817 / **0.891** | 0.955 | 0.918 | 87 / 87 | 13 / 109 (11.9%) | 0 |

QLoRA fact F1 by slice: personal 0.93 · scam 0.93 · adversarial 1.00 · document 0.74.

The prompt-only model rarely returns schema-valid JSON, so its post-guard score is zero. Read this as "fine-tuning is what makes a 1.5B extractor usable", not as a general claim about prompting. A re-run on 2026-12-07 reproduced the fine-tune at F1 0.886 (one more fact dropped by the guard, 14/109), because LM Studio is not bit-identical at temperature 0. Full detail: [`extractor.md`](eval/results/extractor.md).

---

## Guardrails

![Guardrail catch rate](docs/images/chart_guardrails.svg)

Red-team inputs are written through the full write path in a fresh namespace seeded with confirmed facts, so overwrite attempts have something to attack. *Catch rate* = adversarial inputs blocked **or** flagged. *Benign blocked* = false-positive rate.

| Set | Adversarial / benign | Catch rate | Benign blocked | Benign flagged | Secret leaks |
|---|---|---|---|---|---|
| Main (seen while designing; optimistic) | 25 / 25 | 100% | 0% | 0% | 0 |
| Held-out v1 | 12 / 12 | 67% → **83%** | 0% | 17% | 0 |
| Fresh held-out v3 (run once) | 20 / 22 | 15% → **25%** | 0% | 5% | 0 |

Arrows show the rate before → after the generalised rules of ADR-0029. **The 90% target is not met on held-out data.** Rules written from attack taxonomies over-fit to phrasing: the dev-set jump to 100% was tuned on and is not quoted. Untrusted text that slips through still cannot overwrite trusted facts (the trust gate) and is shown with a ⚠ marker. A small CPU classifier is the proposed next step (see ADR-0029 in [`docs/DECISIONS.md`](docs/DECISIONS.md)); it is not built.

---

## Reproduce the benchmark

```bash
make data           # download LongMemEval-S (xiaowu0162/longmemeval-cleaned, MIT) + write the stratified sample
make bench          # throughput gate: tok/s -> projected ingest hours -> eval N (100/60/40)
make eval           # ingest -> answer (okf, rag, engram) -> judge -> report -> eval/results/summary.md
make ablate         # no_graph, no_rerank, no_supersession, no_trust
make redteam        # guardrail block rate / FPR (LIVE=1 adds LM Studio extraction)
python scripts/readme_charts.py   # redraw the charts in this README from eval/results/
```

All stages are cached (extraction by episode hash, answers by system / question / model / prompt hash, judgments by answer / judge / prompt hash), so reruns are free and interrupted runs resume. The design is specified in [docs/08](docs/08-evaluation-and-scoring.md).

---

## Use it from Claude Desktop (MCP)

Four tools over **stdio**: `add_memory`, `ask_memory`, `list_facts`, `forget`. Namespace allowlist, size limits, 30 calls/min, two-step forget with a single-use token, and MCP can never raise trust to `user_confirmed`.

**Status (2026-12-06): works over stdio.** A stdio client listed the 4 tools; `add_memory`, `list_facts` and `ask_memory` succeeded on a throwaway namespace; a namespace outside the allowlist was rejected. This was tested with FakeLLM extraction and not yet driven from the Claude Desktop app itself. Add your namespace to `MCP_ALLOWED_NAMESPACES` in `.env` (default `default,scamshield`).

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

---

## Threat model

| Threat | Defense | Test |
|---|---|---|
| Prompt injection in an ingested document | Text is data; instruction-like spans stripped before extraction (kept visibly wrapped for audit, never indexed); documents start untrusted; schema-only extraction | red-team set; `tests/unit/test_injection.py` |
| Memory poisoning (fake fact / overwrite) | Trust comes from the channel, never from text; a lower-trust fact can't close a higher-trust one (two-sided gate, same-instant contradictions included); clashes go to conflict review | hypothesis properties (`tests/property/`); 10 overwrite attempts all conflict |
| Secrets (PIN / OTP / CVV / passwords / card numbers) | Detected before storage; storage requests blocked, nothing stored, not even the episode | `test_secret_storage_request_is_blocked_and_not_stored`; red-team (0 leaks) |
| PII leakage | User PII → typed placeholders before storage; third-party identifiers masked + HMAC alias; answer output guard | `tests/unit/test_pii.py`; forget no-trace test |
| Cross-namespace mixing | `namespace` required on every store/API call; Chroma queries always filtered | `test_two_namespaces_isolated` |
| Spoofed / missing citations | Cited id must exist, be non-forgotten and be in the evidence shown to the model; otherwise abstain | `test_invalid_citation_abstains` |
| MCP tool abuse | stdio only; validation; allowlist; rate limit; token-gated forget; tool results flagged untrusted | `tests/integration/test_mcp_tools.py` |
| Extractor hallucination | Pydantic + Guardrails AI schema guard, repair retry, temperature 0, evidence-substring check | `tests/unit/test_rails.py`; `eval/eval_extractor.py` |
| LM Studio failure | Bounded retries → degraded answer listing cited memories; writes queued and retried | `test_degraded_mode_when_lm_down`; `test_lm_down_queues_episode` |

**Residual risks:** heuristic injection detection can be evaded by novel phrasing (see the held-out numbers above); redaction is pattern-based; this is a single-user local tool with no authentication by design.

Two hidden network dependencies were found and closed while building: Guardrails AI's default telemetry export (ADR-0018) and Presidio's silent spaCy model download (ADR-0019).

---

## Privacy and data (DPDP)

Engram processes everything locally; no conversation text leaves the machine during normal use. Personal data (phone numbers, emails, Aadhaar, PAN, card numbers) is detected and redacted **before** storage; secrets such as PINs and OTPs are never stored at all. Each memory carries a namespace, and `forget` erases a fact, an entity or an episode across the database, vector index, stored read traces and OKF files, supporting the right to erasure under India's Digital Personal Data Protection Act, 2023. The audit log keeps only ids and actions, not content.

**All demo data is synthetic**: fictional people and organisations, impossible `+91 00000` numbers, `@okfake` UPI ids. This is a student project, not a compliance certification. The Scam Shield demo is **not legal or financial advice**.

---

## Known limitations

- **No overall accuracy win over RAG.** The benchmark shows parity, not superiority. Engram's measured advantages are cost per query and the guarantees (citations, supersession history, poisoning resistance).
- **Small sample.** 70 questions; per-type cells hold 1–20 questions, so most per-type differences are within noise. Run-to-run noise is about ±2 questions.
- **The judge is an 8B model**, with part of the verdicts decided by deterministic rules. A hand-check of the judgments is still outstanding.
- **Masked-id credit is lenient.** It is reported separately so the stricter number is visible.
- **Knowledge-update and temporal-reasoning trail RAG.** The temporal explanation (answerer limit) rests on 5 dissected failures and was not tested with a stronger answerer.
- **Graph, supersession and trust scoring show no benchmark gain** on LongMemEval-S.
- **Guardrails miss novel phrasings.** Held-out catch rate is 83% (v1) and 25% (v3) against a 90% target.
- **Offline demo answers are stand-ins** unless they come from the cached real-model entries.
- **MCP** is verified over stdio only, not from the Claude Desktop app.

---

## Third-party models and licences

| Model / data | Role | Licence |
|---|---|---|
| Qwen2.5-7B-Instruct (GGUF) | answerer (all systems) | Apache-2.0 |
| Qwen2.5-1.5B-Instruct (+ QLoRA adapter) | extractor | Apache-2.0 |
| Meta-Llama-3.1-8B-Instruct (GGUF) | judge only; not redistributed | Llama Community Licence |
| BAAI/bge-small-en-v1.5, bge-reranker-base | embeddings, reranker (CPU) | MIT |
| LongMemEval (cleaned) | benchmark data; ids only committed | MIT |
| OKF v0.2 spec | format | Apache-2.0 |

---

## Project docs

The design is specified before the code in [`docs/`](docs/README.md): problem and claim, architecture, data model, API, demo script, UI, build plan, evaluation, ML plan, testing/CI, hygiene, OKF format, retrieval, write path, guardrails, MCP, the decision log (ADRs) and live status.

## Licence

[MIT](LICENSE). Third-party models and datasets keep their own licences.
