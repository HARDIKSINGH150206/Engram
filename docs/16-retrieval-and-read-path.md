# 16 · Retrieval and read path

> How a question becomes a cited answer. Implemented by `engram/retrieve/*` and `engram/agent/read_graph.py`. All numeric defaults are in `config.py` and tunable; values here are starting points to tune on the scam set (never on the LongMemEval eval questions).

## 1. LangGraph read flow

```mermaid
stateDiagram-v2
  [*] --> guard_in
  guard_in --> route
  route --> seed
  seed --> expand
  expand --> rerank
  rerank --> sufficiency
  sufficiency --> answer: sufficient
  sufficiency --> rewrite: insufficient & retries == 0
  rewrite --> seed
  sufficiency --> abstain: insufficient & retries == 1
  answer --> validate_citations
  validate_citations --> finish: all resolve
  validate_citations --> abstain: missing / invalid
  abstain --> finish
  finish --> [*]
```

State (`agent/state.py`):

```python
class ReadState(TypedDict, total=False):
    ns: str
    question: str
    as_of: datetime
    mode: str
    ablate: AblationFlags
    plan: QueryPlan
    seeds: list[Seed]  # (node_id, score, source: "entity_link"|"bm25"|"dense")
    candidates: list[Candidate]  # facts/episodes with ppr, rrf, rerank scores
    evidence: list[EvidenceItem]  # final ordered evidence within token budget
    sufficient: bool
    retries: int
    answer: str
    citations: list[Citation]
    abstained: bool
    abstain_reason: str | None
    meter: Meter
    trace: list[TraceEvent]  # feeds the "why" panel
```

Every node appends a `TraceEvent{stage, ms, details}`; `ask_id` + trace are stored in a small `asks` table (or JSONL in `data/logs/asks.jsonl`) for `why()`.

## 2. Router (`retrieve/router.py`)

Rules first (fast, deterministic), LLM only when ambiguous.

| Signal | Rule examples | Plan effect |
|---|---|---|
| Temporal/historical | "used to", "before", "previously", "originally", "first", "on <date>", "in <month>", "how long ago", "when did" | `temporal=True`: include superseded facts; raise SUPERSEDES weight; keep dates in evidence |
| Current-state | "now", "currently", "latest", "still", "these days" | `as_of=now`, active facts only |
| Multi-hop | ≥ 2 linked entities, or relational phrasing ("the person who…", "which X did the Y…") | `hops=2` |
| Aggregation/count | "how many", "total", "list all" | larger `top_k` (16), include multi-valued facts |
| Preference | "recommend", "what would I like", "suggest" | include `prefers/likes/dislikes` facts, `hops=1` |
| Verbatim detail | quotes, "exactly", "what did you (assistant) say" | `mode=both` with RAG weight up (episodes matter) |

`QueryPlan{mode: graph|rag|both, hops: 1|2, temporal: bool, as_of: datetime, top_k: int, rag_weight: float}`. Default `mode=both`. Ambiguous → one cheap LLM call returning the plan JSON (counted in meter).

## 3. Seeding

1. **Entity linking:** run a light extraction on the question (rules + the extractor model in "query mode": entities only, ≤ 64 output tokens). Link each mention to entities by alias exact match → `rapidfuzz.token_set_ratio ≥ 88` → embedding cosine of name ≥ 0.85. Also link pronouns "I/me/my" → the user entity of the namespace.
2. **Lexical + dense over facts and episodes:** BM25 (`rank_bm25.BM25Okapi`, tokenized lowercase, stopwords kept for short queries) and Chroma dense (bge-small, query prefix `"Represent this sentence for searching relevant passages: "` per bge-v1.5 convention) each return top 30 over a combined collection of fact sentences + episode chunks.
3. **Fusion:** Reciprocal Rank Fusion, `score = Σ 1/(k + rank)`, `k=60`. Facts hit by RRF contribute their subject/object entities as seeds; episodes hit contribute themselves.
4. Seed weights for PPR: entity-link 1.0, RRF-derived `rrf_score / max_rrf`.

## 4. Graph expansion (`retrieve/graph_walk.py`)

1. Build the ego graph of radius `hops` around seeds in the namespace's NetworkX view, **after** the valid-time filter: drop fact nodes not valid at `as_of` unless `plan.temporal` (then keep, but tag `historical=True`).
2. Cap the subgraph at 2,000 nodes (keep nodes nearest seeds first).
3. **Personalized PageRank**: `networkx.pagerank(G_undirected_weighted, alpha=0.85, personalization=seed_weights, max_iter=100, tol=1e-6)`. Edge weights from 03 §8.
4. Candidates = top 40 fact nodes by PPR + top 10 episode nodes by PPR + all RRF hits (dedup).
5. Each fact candidate is rendered as an evidence sentence: `"[ep_…] (2026-11-03, caller, untrusted) Caller claims to be Inspector Vikram Singh. (current)"` or `(historical: valid 2026-11-01 → 2026-11-03)`.

## 5. Rerank (`retrieve/rerank.py`)

- Cross-encoder `bge-reranker-base` on `(question, evidence_text)` for ≤ 40 candidates, CPU, batch 16.
- Final score = `0.7 * rerank_norm + 0.2 * ppr_norm + 0.1 * rrf_norm` (graph mode) — tune on scam set; for `rag` mode rerank only.
- Pack evidence in score order until `max_evidence_tokens` (2,500, tiktoken `cl100k_base` as an approximation; record that it is approximate). For each fact, include its source episode snippet once if budget allows.
- Ablation `no_rerank`: use `0.6 ppr + 0.4 rrf`.

## 6. Sufficiency check and retry

1. **Rule gate:** sufficient if top rerank score ≥ `SUFF_MIN_SCORE` (start 0.35 after sigmoid) **and** every linked question entity appears in at least one evidence item.
2. If the rule says insufficient, ask the answerer (in `SUFFICIENCY_MODE=llm_check`/`fail_open` also when the router flagged multi-hop): *"Given the evidence, can the question be answered fully? Reply JSON {\"sufficient\": bool, \"missing\": str}"* (≤ 40 tokens out).
3. **Retry once:** rewrite the query using `missing` (LLM, ≤ 60 tokens) + widen plan (`hops+1` up to 2, `top_k×1.5`, `mode=both`). Second insufficiency → abstain with `insufficient_evidence`.
4. **Logged reason:** the trace's `sufficiency` event records `rule`, `llm`, `mode`, the model's `missing` text and its raw reply (≤ 200 chars) and `fail_open`; eval answer rows carry the whole trace.
5. **`SUFFICIENCY_MODE`** (default `rule_only`, ADR-0034): `rule_only` skips the LLM check when the rule gate passes (multi-hop included), so steps 2-3 run only when the rule gate fails; `llm_check` is the original flow (steps 1-3, LLM check also on multi-hop plans); `fail_open` is `llm_check` but answers anyway when the check still says "insufficient" after the one rewrite and there is evidence (a warning is added). Measured in `eval/results/sufficiency_variants.md` and `eval/results/new_prompt/`.

## 7. Answer and citations

- Prompt = shared answer prompt (08 §3.2) — identical template across systems for fairness.
- Parse citation ids with regex `\[(ep_[0-9a-f]{16})\]`. Also accept fact ids `fa_…` and map to their episodes.
- **Validate:** every cited id must exist in the namespace *and* be in the evidence set given to the model (prevents citing a real but unseen id). Answer with zero valid citations and not "I don't know" → abstain `invalid_citation`. Partially invalid → strip invalid ids; if a sentence loses all citations, abstain (strict mode, default for eval) or flag (UI shows warning).
- Subgraph returned = seeds ∪ cited facts ∪ their entities ∪ their episodes ∪ SUPERSEDES neighbours of cited facts. That is what lights up in the UI.

## 8. Degraded mode

If any LLM call fails after retries: skip router LLM, skip sufficiency LLM, answer with RAG-only evidence and a template answer listing top evidence sentences with citations ("LM unavailable — showing the most relevant memories"), `meter.degraded=True`.

## 9. Mode semantics (for eval and UI)

| `mode` | Seeds | Expansion | Time filter | Rerank |
|---|---|---|---|---|
| `auto` | router decides | router decides | yes | yes |
| `graph` | entity link only | PPR | yes | yes |
| `rag` | BM25+dense over facts+episodes | none | yes | yes |
| `both` | all | PPR | yes | yes |
| `okf` | delegated to OKF-only system (eval) | link following | from file content | no |

The **RAG-only baseline** in eval is *not* `mode=rag` (which still uses extracted facts and time filtering); it is `eval/systems/rag_only.py` over raw chunks. The UI "Naive RAG" toggle calls the baseline.

## 10. Latency budget (warm, 7B Q4 answerer)

| Stage | Target |
|---|---|
| Route (rules) | < 5 ms (LLM path < 1.5 s) |
| Seed (BM25 + dense + link) | < 150 ms |
| Expand + PPR | < 200 ms |
| Rerank 40 pairs (CPU) | < 1.2 s |
| Sufficiency (rules / LLM) | < 5 ms / < 1.5 s |
| Answer (≈3k in, ≤ 300 out) | 3–8 s |
