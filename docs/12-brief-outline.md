# 12 · Brief outline (slides, README, resume, submission)

> The outward-facing story: slide deck outline, README outline, resume entry and the submission checklist. Fill numbers **only** from `eval/results/`.

## 1. Slide deck (8 slides, matches the 5-minute demo in 05)

1. **Title** — "Engram: memory you can see, audit and take with you." Name, date, one-line: local graph-memory engine for AI agents.
2. **Problem** — forget / contradict / can't explain; one screenshot of naive RAG giving a stale answer.
3. **Architecture** — one diagram (`docs/images/architecture.png`): write path, shared store (SQLite + graph + OKF + vectors), read path with router and retry.
4. **What's different** — supersession with history, trust-gated writes, citations that must resolve, OKF export, fully local.
5. *(live demo beats 2–6; no slide)*
6. **Proof** — Table 1 (three-way, 95% CIs) + one line on ablations + extractor F1.
7. **Limitations** — the five bullets in 08 §9, including where Engram does **not** win.
8. **Plug-in + close** — MCP into Claude Desktop screenshot; "Local, auditable, OKF-native." Repo + HF links.

Backup slides: threat model table, red-team block/FPR, cost/latency table, judge agreement.

## 2. README outline (`README.md`)

1. Title, tagline, badges (CI, licence, HF model).
2. Demo GIF.
3. What it is (3 sentences) and how it differs (table from 01 §4).
4. Architecture diagram + 6-line explanation.
5. **Quickstart**: prerequisites (Python 3.11, LM Studio with the three models), `make setup`, `make demo-seed`, `make demo`.
6. Results table (generated) + limitations.
7. Reproduce the benchmark: `make data && make eval`.
8. MCP: Claude Desktop config snippet.
9. Threat model table (copied from 18) + red-team numbers.
10. Privacy / DPDP note (11 §6). Synthetic data statement. "Not legal or financial advice."
11. Third-party models and licences.
12. Project docs index (link to `docs/`).
13. Licence.

## 3. Resume entry (fill brackets from measured results; delete any bullet you did not measure)

**Engram: Local Graph Memory Engine for AI Agents (OKF-native)**

- Built a local-first memory engine for LLM agents with LangGraph and LangChain that stores knowledge as a temporal knowledge graph and Google Open Knowledge Format (OKF) Markdown bundles, with cited answers and a visual retrieval trace.
- Designed hybrid retrieval (BM25 + dense + cross-encoder reranking) with graph traversal and a sufficient-context retry loop; raised judged accuracy from [X]% to [Y]% over a RAG-only baseline on a [N]-question LongMemEval-S subset.
- Fine-tuned a [model name] fact extractor with QLoRA (Hugging Face PEFT and TRL) and served it locally through LM Studio; improved extraction F1 from [A] to [B].
- Implemented guardrails including PII redaction, trust-level-based memory-poisoning defense, schema validation and abstention, and exposed the engine as an MCP server for Claude Desktop.
- *(Optional, after hardening)* Evaluated guardrails on a 50-prompt red-team set (adversarial and benign), blocking [P]% of attacks at [Q]% false positives, and published the fine-tuned LoRA adapter with a model card on Hugging Face.

Skills line: Python, LangChain, LangGraph, Hugging Face (Transformers, PEFT, TRL), LM Studio, RAG, knowledge graphs, Guardrails AI, MCP, Ragas, Streamlit.

One-liner: *Engram, a local graph-memory engine for AI agents that cites its sources, handles changing facts and blocks memory poisoning (LangGraph, Hugging Face, LM Studio).*

## 4. Submission checklist

- [ ] Architecture diagram on one slide
- [ ] README with setup steps, demo GIF and results table
- [ ] One-command `make eval` reproduces the benchmark table
- [ ] Limitations slide
- [ ] 90-second backup demo video
- [ ] Model and demo data pre-loaded for offline use
- [ ] Resume bullets filled with measured numbers only
- [ ] Public GitHub repo with a licence

## 5. Hardening checklist

- [ ] Threat model table copied into the README
- [ ] Red-team set (25 adversarial, 25 benign) with block and false-positive rates
- [ ] Ablation table and 95% confidence intervals
- [ ] Audit log, namespaces and idempotent ingestion working
- [ ] Pinned dependencies, `make setup`, `.env.example`, no secrets committed
- [ ] MCP server limited to stdio or localhost, with confirmation on forget
- [ ] Hugging Face model card for the LoRA adapter
- [ ] Synthetic-data and DPDP note in the README
- [ ] GitHub Actions running tests and the smoke eval

## 6. Sources to open before quoting any figure (from the brief)

- Google Open Knowledge Format explainer (Analytics Vidhya)
- OKF launch coverage and repository reference (SEO-Day)
- Introducing the File Search Tool in Gemini API (Google)
- Agentic RAG (Google Research)
- AI memory benchmarks 2026 (Mem0) — source of the 92.5% LoCoMo / 94.4% LongMemEval self-reported figures
- Simple retrieval vs complex memory hierarchies (arXiv, 2026)
- LongMemEval paper and repository (for dataset, categories and judge prompts)

The brief lists these by title only; add URLs to this section once opened.
