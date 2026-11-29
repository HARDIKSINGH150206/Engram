# ARCHITECTURE (one page)

> Summary for quick orientation. Deep version: [02-architecture-and-dataflow.md](02-architecture-and-dataflow.md).

**Engram = write path + shared store + read path, all local.**

```
             ┌──────────────── WRITE (LangGraph) ────────────────┐
 text ──► normalize/hash ──► guardrails ──► extractor (QLoRA 1.5B) ──► resolve ──► supersede+trust ──► writer
                                                                                                   │
            ┌──────────────────────── SHARED STORE (namespace on every row) ───────────────────────┤
            │ SQLite (truth) · NetworkX view · OKF Markdown bundle · Chroma (bge-small) · BM25 · audit log │
            └──────────────────────────────────────────────────────────────────────────────────────┘
                                                                                                   │
 question ──► guard ──► router ──► seeds (entity link + BM25 + dense, RRF) ──► PPR 1–2 hops (time-valid)
             ──► rerank (bge-reranker) ──► sufficient? ─no→ rewrite & retry once ─no→ abstain
                                                   └yes→ answer (7B, LM Studio) ──► citations resolve? ──► answer + citations + subgraph + meter
             └──────────────── READ (LangGraph) ────────────────┘
```

## Key properties

| Property | Mechanism | Doc |
|---|---|---|
| Changing facts don't contradict | Single-valued predicates; `valid_from/valid_to`; `SUPERSEDES` edge; history kept | 03, 17 |
| Poisoning resistant | Trust levels by channel; low trust can't supersede high; conflicts to human; secrets never stored | 17, 18 |
| Explainable | `DERIVED_FROM` → citations that must resolve; subgraph lit in UI; audit log → "why" panel | 16, 06 |
| Portable | OKF Markdown + YAML bundle per namespace | 15 |
| Local | LM Studio on `localhost:1234`; embeddings/reranker on CPU | 09 |
| Measurable | 3-way benchmark + ablations + bootstrap CIs, one command | 08 |
| Pluggable | MCP server (stdio) + FastAPI (127.0.0.1) over one Python API | 04, 19 |

## Tech stack (each item has a job)

| Layer | Tool | Job |
|---|---|---|
| Orchestration | LangGraph | Write/read pipelines, retry loop, human-approval interrupt (forget, conflicts) |
| Orchestration | LangChain | Document loaders, text splitters, LM Studio chat client (`langchain-openai`) |
| Local LLM | LM Studio | Serves extractor/answerer/judge GGUFs via OpenAI-compatible API on :1234 |
| Training | transformers, datasets, peft, trl, bitsandbytes | QLoRA fine-tune of Qwen2.5-1.5B-Instruct |
| Retrieval | rank-bm25, bge-small (sentence-transformers), Chroma, bge-reranker | Hybrid search + RRF + rerank |
| Graph | NetworkX over SQLite | Nodes/edges, PPR, community detection |
| Knowledge files | Markdown + YAML (OKF) | Human-readable, git-trackable memory |
| Guardrails | Guardrails AI + Presidio + custom rules | PII, secrets, injection, poisoning, schema |
| Evaluation | custom LongMemEval-S runner, Ragas (optional) | Accuracy, citations, tokens, latency |
| Interface | Streamlit, pyvis | Chat, lit graph, time slider, meter |
| Integration | MCP Python SDK, FastAPI, pydantic | Agent tools and typed API |

## Hard rules

1. SQLite is the only source of truth; everything else is rebuildable from it.
2. Only `engram/graph/store.py` opens the database; only `engram/api.py` is called from outside `engram/`.
3. `namespace` is a required argument on every store and API call.
4. Temperature 0 for extraction, eval answering and judging.
5. No content in the audit log; ids and decisions only.
