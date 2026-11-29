# 02 · Architecture and dataflow

> Detailed component view. `ARCHITECTURE.md` is the one-page summary; this file is the deep version. Details of each stage live in: write path → [17](17-write-path-and-supersession.md), read path → [16](16-retrieval-and-read-path.md), storage → [03](03-graph-and-data-model-spec.md), OKF → [15](15-okf-format-spec.md), guardrails → [18](18-guardrails-and-threat-model.md).

## 1. Big picture

Two pipelines over one shared store.

```mermaid
flowchart LR
  subgraph WRITE["Write path (LangGraph: write_graph)"]
    I[Raw input\nchat turn / document] --> N[Normalize + hash\nepisode_id]
    N --> D{Seen hash?}
    D -- yes --> SKIP[No-op\n(idempotent)]
    D -- no --> G1[Guardrails in\nPII redact · injection strip · trust score]
    G1 --> X[Extractor\nQLoRA 1.5B via LM Studio\n→ pydantic facts]
    X --> V{Schema valid?}
    V -- no --> R1[Repair retry ×1] --> V2{Valid?}
    V2 -- no --> Q[Quarantine + audit]
    V -- yes --> L[Entity resolution]
    V2 -- yes --> L
    L --> S[Supersede + trust gate]
    S --> W[Writer\nSQLite txn → NetworkX → OKF files → Chroma/BM25]
    W --> A[(Audit log)]
  end

  subgraph STORE["Shared store (namespace on every row)"]
    SQL[(SQLite\nsource of truth)]
    NX[[NetworkX view]]
    OKF[/OKF bundle\nMarkdown+YAML/]
    VEC[(Chroma\nbge-small)]
    BM[[BM25 index]]
  end

  W --> SQL & NX & OKF & VEC & BM

  subgraph READ["Read path (LangGraph: read_graph)"]
    Q0[Question + namespace + as_of?] --> GQ[Guardrails in\ninjection check]
    GQ --> RT[Router\nclassify: graph / rag / both · temporal?]
    RT --> EL[Entity link → seeds]
    RT --> HY[BM25 + dense → RRF → extra seeds]
    EL --> PPR[1–2 hop expansion\nPersonalized PageRank\nvalid-time filter]
    HY --> PPR
    PPR --> RR[bge-reranker]
    HY --> RR
    RR --> SUF{Sufficient\nevidence?}
    SUF -- no, first time --> RW[Rewrite / widen] --> EL
    SUF -- no, after retry --> ABS[Abstain]
    SUF -- yes --> ANS[Answer LLM\ncite episode ids]
    ANS --> CV{All citations\nresolve?}
    CV -- no --> ABS
    CV -- yes --> OUT[Answer + citations + subgraph + meter]
  end

  SQL --> READ
```

A rendered copy of this diagram should be exported to `docs/images/architecture.png` for the slide deck (see [images/README.md](images/README.md)).

## 2. Components and responsibilities

| Component | Module | Responsibility | Depends on |
|---|---|---|---|
| Config | `engram/config.py` | `pydantic-settings` object loaded from `.env`; all model names, URLs, paths, thresholds. | — |
| LM client | `engram/extract/lmstudio.py` | OpenAI-compatible client for `http://localhost:1234/v1`; timeouts, retries (tenacity), temperature 0, JSON mode; token counting. | `openai`, `langchain-openai` |
| Extractor | `engram/extract/extractor.py` | Text → `ExtractionResult` (entities, facts). Prompt-only and fine-tuned modes share one interface. | LM client, `graph/schema.py` |
| Schema | `engram/graph/schema.py` | Pydantic models for Entity, Fact, Episode, Topic, Edge, ExtractionResult. Single source for field names. | `pydantic` |
| Store | `engram/graph/store.py` | SQLite DDL, CRUD, transactions, namespace filter enforced in every query, load into NetworkX. | `sqlite3`, `networkx` |
| Supersede | `engram/graph/supersede.py` | Conflict detection for single-valued predicates; closes `valid_to`; writes `SUPERSEDES`. | Store, Trust |
| Trust | `engram/graph/trust.py` | Trust enum + ordering, gate function `can_supersede(new, old)`. | — |
| Topics | `engram/graph/topics.py` | Community detection (Louvain via NetworkX) over entity graph → Topic nodes. Batch job, not per write. | `networkx` |
| OKF writer/reader | `engram/okf/writer.py`, `reader.py` | Render entities/facts/topics into OKF files; parse them back (OKF-only baseline uses the reader). | Schema |
| Retrieval | `engram/retrieve/{bm25,dense,rerank,fusion,graph_walk}.py` | Indexes and scorers. | `rank-bm25`, `chromadb`, `sentence-transformers` |
| Router | `engram/retrieve/router.py` | Query classification + plan (which retrievers, hops, as_of). | LM client (optional), rules |
| Agent flows | `engram/agent/write_graph.py`, `read_graph.py` | LangGraph `StateGraph`s wiring the above; human-approval interrupt for `forget` and conflicts. | `langgraph` |
| Guardrails | `engram/guardrails/{pii,injection,poisoning,rails}.py` | Presidio + regex PII redaction; instruction-span stripping; poisoning rules; Guardrails AI validators wrapping the pydantic schema. | `presidio-*`, `guardrails-ai` |
| Audit | `engram/audit.py` | Append-only audit table writer + reader for the "why" panel. | Store |
| Public API | `engram/api.py` | `add`, `ask`, `forget`, `list_facts`, `history` — the only entry points UI/MCP/eval use. | everything |
| HTTP API | `engram/http.py` | FastAPI app exposing `api.py` on `127.0.0.1` only. | `fastapi` |
| MCP server | `engram/mcp_server.py` | `add_memory`, `ask_memory`, `list_facts`, `forget` over stdio. | `mcp` |
| UI | `app/streamlit_app.py` | Chat, pyvis graph with lit nodes, time slider, meter, conflict panel, why panel. | `streamlit`, `pyvis` |
| Eval | `eval/run_eval.py` + `eval/systems/*` | Three systems + ablations + judge + bootstrap CIs. | `api.py`, OKF reader, retrieval |

**Rule:** UI, MCP, HTTP and eval call **only** `engram/api.py`. Nothing outside `engram/` touches the store directly. This keeps the namespace filter and audit log impossible to bypass.

## 3. Process and runtime layout

```
┌─────────────── Laptop (Lenovo LOQ, RTX 4050 6 GB, 24 GB RAM) ───────────────┐
│                                                                              │
│  LM Studio server :1234  ── extractor GGUF (1.5B, Q8_0/Q4_K_M)               │
│                          ── answerer GGUF  (7B class, Q4_K_M)                │
│                          ── judge GGUF     (different family, eval only)     │
│                                                                              │
│  Python 3.11 venv                                                            │
│   ├─ streamlit app  :8501  (UI)                                              │
│   ├─ FastAPI        :8000  (127.0.0.1 only, optional)                        │
│   ├─ MCP server     stdio  (spawned by Claude Desktop)                       │
│   └─ eval runner    CLI                                                      │
│                                                                              │
│  data/engram.db (SQLite, WAL)  data/chroma/  okf_bundle/<namespace>/         │
└──────────────────────────────────────────────────────────────────────────────┘
```

- Embedding (bge-small) and reranker (bge-reranker-base) run on **CPU** inside Python so the 6 GB of VRAM is left for LM Studio. Measure; move to GPU only if CPU latency blows the budget and VRAM is free.
- SQLite runs in WAL mode so the Streamlit app, MCP server and eval can read concurrently while one writer writes. Concurrent writers serialize via a process-level lock file (`data/.write.lock`).

## 4. Write-path dataflow (summary)

1. **Normalize**: Unicode NFC, collapse whitespace, strip zero-width chars (they are an injection vector), keep the original in the episode row.
2. **Hash**: `episode_id = "ep_" + sha256(namespace ‖ source_id ‖ turn_index ‖ normalized_text)[:16]`. Existing id → return early (idempotent ingestion).
3. **Guardrails in**: PII redaction (stored text is the redacted text), instruction-span stripping for documents, trust assignment from source type.
4. **Extract**: LM Studio call at temperature 0 with JSON schema; pydantic validation; one repair retry with the validation error in the prompt; quarantine on second failure.
5. **Resolve entities**: exact alias match → fuzzy (`rapidfuzz` ≥ 92) → embedding cosine ≥ 0.88 within the same type → else new entity.
6. **Supersede**: for single-valued predicates, find the open fact on the same `(subject, predicate)`; trust gate; close or flag.
7. **Write**: one SQLite transaction (episode, entities, facts, edges, audit). On commit: update NetworkX, rewrite affected OKF files, upsert Chroma, mark BM25 dirty.
8. **Audit**: every decision (`inserted`, `duplicate`, `superseded`, `blocked`, `flagged_conflict`, `quarantined`, `redacted`) is one row.

## 5. Read-path dataflow (summary)

1. Input guard (injection heuristics on the question; questions are never stored as facts).
2. Router → `QueryPlan{mode, hops, as_of, temporal, top_k}`.
3. Seeds: linked entities + top BM25/dense hits over facts and episodes, fused by RRF.
4. Expansion: k-hop ego graph around seeds (k = 1, or 2 for multi-hop), PPR personalized on seeds; **valid-time filter**: keep facts where `valid_from ≤ as_of < valid_to` (or open) unless the plan is temporal/historical.
5. Rerank top-N candidates (facts rendered as sentences + episode snippets) with bge-reranker.
6. Sufficiency check (rules first, LLM yes/no second); retry once with a rewritten query and widened plan.
7. Answer with a strict prompt: use only evidence, cite `[ep_…]` ids, or say "I don't know".
8. Citation validator; abstain if any cited id does not resolve or no citation present.
9. Return `AskResult{answer, citations, subgraph(node_ids, edge_ids), abstained, meter{tokens_in, tokens_out, latency_ms, stages}}`.

## 6. Failure and degradation

| Failure | Behaviour |
|---|---|
| LM Studio unreachable / timeout | 2 retries with backoff (tenacity), then **fallback to RAG-only** answer path with a visible "degraded mode" notice. Writes queue to `data/pending/` and are retried. |
| Extractor JSON invalid twice | Episode stored, extraction quarantined, audit row, still retrievable by RAG. |
| Chroma corrupt / missing | Rebuild from SQLite (`make reindex`). SQLite is the truth. |
| OKF write fails | SQLite transaction already committed; OKF marked dirty; `make export-okf` regenerates from SQLite. |
| Reranker too slow | Config flag `RERANK_TOP_N` lowered, or rerank disabled (ablation path already exists). |

## 7. Determinism

Temperature 0 for extraction, answering in eval, and judging. Fixed seeds for sampling eval questions (`EVAL_SEED=13`), bootstrap (`BOOTSTRAP_SEED=7`), and data generation. Record model file names + quant + LM Studio version in every results JSON.
