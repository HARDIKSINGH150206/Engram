# Engram

**Memory you can see, audit and take with you.**

Engram is a local, auditable memory engine for AI agents. It stores what it learns as a temporal knowledge graph plus Google Open Knowledge Format (OKF) Markdown files, answers with citations, and replaces facts that change instead of contradicting itself. Everything runs on your laptop through LM Studio.

> 🚧 **Status:** foundation stage. The design is fully specified in [`docs/`](docs/README.md); implementation is in progress. See [docs/STATUS.md](docs/STATUS.md).

<!-- Demo GIF goes here: docs/images/demo.gif -->

## Why

Assistants forget, contradict themselves after a fact changes, and can't show where an answer came from. Plain vector RAG retrieves similar text, but it can't follow relationships or tell an old fact from the current one.

| | What it is | Engram |
|---|---|---|
| Google OKF | A format, not a runtime | A runtime that writes and reads OKF bundles |
| Gemini File Search | Managed cloud RAG | Fully local on LM Studio |
| Memory layers (e.g. Mem0) | Hosted memory with self-reported benchmark scores | Doesn't claim to beat them; focuses on a visible retrieval graph, fact supersession with history, poisoning guardrails and a reproducible head-to-head on one local model |

## How it works

![architecture](docs/images/architecture.png)

- **Write path:** guardrails redact PII and score source trust → a QLoRA-fine-tuned extractor emits atomic facts → supersession closes older conflicting facts (history kept) → the writer updates SQLite, the graph and the OKF files together.
- **Read path:** link question entities to graph nodes, add BM25 + dense hits as seeds, expand 1–2 hops with Personalized PageRank (only currently valid facts unless the question is about the past), rerank, check that the evidence is sufficient (retry once), then answer with citations and return the subgraph used.

## Quickstart

Prerequisites: Python 3.11, [LM Studio](https://lmstudio.ai) with its local server on port 1234 and the models listed in [docs/09-ml-plan.md](docs/09-ml-plan.md).

```bash
cp .env.example .env        # fill in model identifiers from LM Studio
make setup
make health
make demo-seed && make demo # Streamlit UI at http://localhost:8501
```

Reproduce the benchmark: `make data && make eval` (see [docs/08-evaluation-and-scoring.md](docs/08-evaluation-and-scoring.md)).

## Results

*To be filled from `eval/results/summary.md` once the benchmark runs. Numbers come from a sampled LongMemEval-S subset run locally and are not comparable to published leaderboards.*

## Use it from Claude Desktop (MCP)

Engram exposes `add_memory`, `ask_memory`, `list_facts` and `forget` over stdio. Configuration: [docs/19-mcp-server.md](docs/19-mcp-server.md).

## Threat model

Engram stores user-influenced text that later steers an LLM. Defenses: instruction-span stripping and schema-only extraction (prompt injection), trust levels where low trust can't overwrite high trust (memory poisoning), redaction before storage and erasure via `forget` (PII), a namespace on every node and query (mixing), citations that must resolve (spoofing), stdio-only MCP with confirmation on forget (tool abuse), and a RAG-only fallback when the model is down. Full table and tests: [docs/18-guardrails-and-threat-model.md](docs/18-guardrails-and-threat-model.md).

## Privacy and data (DPDP)

Engram processes everything locally. Personal data is redacted before storage and secrets such as PINs and OTPs are never stored. `forget` erases a fact, entity or episode across the database, vector index and OKF files, supporting the right to erasure under India's Digital Personal Data Protection Act, 2023. The audit log keeps ids and actions only. **All demo data is synthetic** (fictional people, organizations and `+91 00000` numbers). The Scam Shield demo is **not legal or financial advice**.

## Docs

The full design lives in [`docs/`](docs/README.md): problem and claim, architecture, data model, API, demo script, UI, 36-hour build plan, evaluation, ML plan, testing/CI, hygiene, OKF format, retrieval, write path, guardrails, MCP, decisions and status.

## License

[MIT](LICENSE). Third-party models keep their own licences (see [docs/11-repo-scan-hygiene.md](docs/11-repo-scan-hygiene.md)).
