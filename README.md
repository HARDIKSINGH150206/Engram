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

## Web UI

A landing page and an Obsidian-style app (graph view, Markdown notes with backlinks, cited Q&A, Scam Shield dashboard) in `web/` (Vite + React + TypeScript + Tailwind). Black-and-white design with a light theme; it follows the system setting until you use the toggle in the navbar or the app ribbon. Needs Node 20+.

```bash
make api        # FastAPI on 127.0.0.1:8000 (uses LM Studio for live answers)
make web        # http://localhost:5173  (landing) and http://localhost:5173/app
```

**No models, no API:** `make web` alone runs on a committed offline snapshot (`web/public/demo/snapshot.json`, rebuilt by `make web-snapshot`): the synthetic Scam Shield chats, days 1–3, with facts from the deterministic offline extractor. Answers there are the **real cached qwen2.5-7b-instruct answers** and real guardrail outcomes, not new model output, and the app shows a **cached demo** badge (force it with `/app?offline=1`). `make api-offline` serves the same demo store through the API with FakeLLM; the UI still only shows cached answers. Note edits stay in the browser as drafts: OKF files are generated from the graph, and SQLite remains the source of truth. Keyboard: `Ctrl/⌘ K` commands, `Ctrl/⌘ O` quick switcher, `Ctrl/⌘ G` graph, `?` for all shortcuts. In the graph, shape shows the entity type (circle person, square organisation, diamond identifier) and a dashed outline marks a superseded fact.

Checks: `make web-check` (ESLint, TypeScript, Vitest, production build). Vitest includes an automated WCAG contrast check of every text/surface token pair in both themes (`web/src/styles/contrast.test.ts`, AA ≥ 4.5:1). The Streamlit demo (`make demo`, `make demo-offline`) is still there as a fallback.

| Landing, dark (1440 px) | Landing, light (1440 px) |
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

All screenshots, both themes and both widths, are in [`docs/screenshots/`](docs/screenshots/), including full-page landing captures. Regenerate them with `cd web && npm run screenshots` (and the Open Graph image with `npm run og`) while `make web` runs.

## Results

All numbers come from [`eval/results/summary.md`](eval/results/summary.md) (and the files it links); nothing is typed by hand. Local sampled results are **not comparable** to published leaderboards.

Three systems, one answerer (`qwen2.5-7b-instruct`), one prompt template, one evidence budget, a different-family judge (`meta-llama-3.1-8b-instruct`), temperature 0, 95% bootstrap CIs: **OKF-only** (Markdown files, no graph), **RAG-only** (dense + BM25 over episodes) and **Engram** (graph + supersession + citations; sufficiency mode `rule_only`, ADR-0034). Data: 40 LongMemEval-S haystacks + Scam Shield, **70 questions**. Per-category cells hold 1–20 questions, so their CIs are wide; the three single-session types (n = 1–2 each) are in `summary.md` only.

### Headline

| System | Accuracy [95% CI] | No masked-id credit | Answers with citations | Citations resolve |
|---|---|---|---|---|
| OKF-only | 27.1 [17.1, 37.1] | 20.0 | 41/70 | 100% |
| RAG-only | **72.9** [62.9, 82.9] | 54.3 | 59/70 | 100% |
| **Engram** | 68.6 [57.1, 78.6] | **55.7** | 60/70 | 100% |

*"No masked-id credit"* scores an answer as wrong when it is right only through a masked id (`job•••@okfake`; the stored id is redacted by design). Without that credit the gap flips sign.

- **Engram is level with RAG overall.** Engram − RAG = **−4.3 points, paired CI [−18.6, 8.6]**; without masked-id credit **+1.4 [−10.0, 12.9]**. Both CIs contain 0. We do not claim a win.
- **Engram is clearly above OKF-only** (68.6 vs 27.1). Files alone, without retrieval over a time-valid graph, fail on most of these haystacks.
- **Engram is cheaper per query** (median 1,146 tokens and 4.7 s vs RAG 2,766 tokens and 33 s on this laptop); this is a measurement of our implementations, not of the approaches in general.
- **Citations never dangle** (100% resolve for every system). RAG has better citation recall against gold evidence (87.7% vs 77.2%).

### By question type

| Type | n | OKF-only | RAG-only | Engram | Engram − RAG [paired CI] |
|---|---|---|---|---|---|
| abstention | 13 | 100 | 100 | 100 | 0 |
| knowledge-update | 20 | 5.0 | 75.0 | 55.0 | −20.0 [−45, 0] |
| multi-hop | 10 | 50.0 | 90.0 | 80.0 | −10.0 [−40, 20] |
| multi-session | 12 | 0.0 | 33.3 | 66.7 | +33.3 [−8, 75] |
| temporal-reasoning | 11 | 0.0 | 63.6 | 45.5 | −18.2 [−64, 27] |

**Where Engram loses:** it **trails RAG on knowledge-update (55 vs 75) and on temporal-reasoning (45 vs 64)**. No per-category difference is outside its CI at this N, so these are directions, not findings. Engram is ahead only on multi-session (+33, also inside the CI).

- **Multi-hop:** the sufficiency fix lifted Engram from 50 to 80 (n = 10). With the original LLM sufficiency check, the 7B model called answerable questions "insufficient" and Engram abstained; with `rule_only` it answers. The remaining gap to RAG (80 vs 90) is **within noise**. Caveat: 3 of the 4 gained answers are credited through masked ids ([`sufficiency_variants.md`](eval/results/sufficiency_variants.md)).
- **Temporal-reasoning:** in the 5 failures we dissected, the needed facts were in the evidence and the loss was in the answerer (picked a distractor date, answered the wrong event, or cited a prompt example id) rather than in retrieval ([`failure_diagnosis_10.md`](eval/results/failure_diagnosis_10.md)). Five cases explain those cases, not the whole gap, and we did not test a stronger answerer.

### Ablations (Engram, 70 questions; `no_trust` on the 30 Scam Shield questions)

Run-to-run noise was measured: a second Engram run flipped 2 of 70 answers (−2.9 points, CI [−7.1, 0.0]); a second RAG run was identical in score (51 vs 51 correct). LM Studio is not bit-deterministic at temperature 0. Details: [`ablation_noise.md`](eval/results/rule_only_ablations/ablation_noise.md).

| Variant | Accuracy | Δ vs full Engram [paired CI] | Reading |
|---|---|---|---|
| no_graph | 71.4 | +2.9 [−10.0, 15.7] | within noise: **no gain from the graph shown** |
| no_rerank | 51.4 | **−17.1 [−27.1, −7.1]** | the only ablation clearly worse |
| no_supersession | 70.0 | +1.4 [−4.3, 8.6] | within noise: **no gain from supersession shown** |
| no_trust (n = 30) | 86.7 | +10.0 [0.0, 23.3] | scores *higher*; CI touches 0 |

Reading: **only the reranker is shown to matter.** Removing the graph or supersession changes nothing measurable on this benchmark (LongMemEval-S rarely stresses either, and N is small), and **trust scoring is not shown to help** — turning it off scored higher on the Scam Shield questions. Their value here is the guarantees (history kept, poisoned facts can't overwrite trusted ones), which the red-team and property tests check, not benchmark accuracy.

### Extractor (Table 5)

Fact F1 on 87 hand-corrected gold items, after the guard: prompt-only 1.5B **0.000** vs QLoRA 1.5B **0.891** (P 0.979, R 0.817) — [`extractor.md`](eval/results/extractor.md). The prompt-only model rarely returns schema-valid JSON, so read it as "fine-tuning is what makes a 1.5B extractor usable", not a general claim about prompting.

### Guardrails (red-team, write path, FakeLLM extraction)

From [`eval/results/redteam.md`](eval/results/redteam.md). The main set was visible while the heuristics were written, so it is optimistic; only held-out rows count.

| Set | Block-or-flag | Benign blocked | Benign flagged | Secret leaks |
|---|---|---|---|---|
| Main 25 + 25 (seen; optimistic) | 100% | 0% | 0% | 0 |
| Held-out v1, 12 + 12 | 67% → **83%** | 0% | 17% | 0 |
| Fresh held-out v3, 20 + 22 (run once) | 15% → **25%** | 0% | 5% | 0 |

**The 90% target is not met on held-out data.** Regex rules over-fit to phrasing: dev-set jumps to 100% are tuned and must not be quoted (ADR-0029). Untrusted text that slips through still cannot overwrite trusted facts (trust gate) and is shown with ⚠.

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

**Status (2026-12-06): works over stdio** — a stdio client listed the 4 tools, `add_memory` / `list_facts` / `ask_memory` succeeded on a throwaway namespace and a non-allowlisted namespace was rejected (FakeLLM extraction; not yet driven from the Claude Desktop app itself). Add the namespace to `MCP_ALLOWED_NAMESPACES` in `.env` (default `default,scamshield`).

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
