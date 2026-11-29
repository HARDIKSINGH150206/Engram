# GLOSSARY

| Term | Meaning in Engram |
|---|---|
| **Ablation** | Running Engram with one component disabled (`no_graph`, `no_rerank`, `no_supersession`, `no_trust`, `prompt_extractor`) to measure its contribution. |
| **Abstain** | Answering "I don't know" because evidence is insufficient or citations don't resolve. A correct abstention counts as correct on abstention questions. |
| **as_of** | The date a question is asked "at". Facts valid at that date are used. Drives the time slider. |
| **Audit log** | Append-only SQLite table recording every write decision (ids, action, trust, source); no content. |
| **Bi-temporal** | Tracking both *valid time* (when a fact is true in the world) and *transaction time* (when Engram learned it). |
| **Bootstrap CI** | Confidence interval from resampling questions with replacement (10,000×); 95% percentile interval. |
| **Citation** | An `ep_…` id in an answer that must resolve to a stored episode present in the evidence. |
| **Conflict** | A proposed fact that contradicts a higher-trust fact; stored as `conflicted` and queued for human review. |
| **Corroboration** | The same fact seen again from another episode; raises confidence, adds a `DERIVED_FROM` link, no new active fact. |
| **DPDP Act** | India's Digital Personal Data Protection Act, 2023. Engram supports erasure via `forget`. |
| **Degraded mode** | RAG-only fallback when LM Studio fails, shown with a banner. |
| **Entity** | Node for a person, place, organization, tool, identifier or concept. |
| **Entity linking** | Mapping mentions in a question to entity nodes (alias, fuzzy, embedding match). |
| **Episode** | Node for one raw source unit: a chat turn or document chunk. Id is a content hash. |
| **Evidence** | The ordered, token-budgeted list of facts/episode snippets given to the answerer. |
| **Extractor** | The model that turns text into `ExtractionResult` JSON (entities + atomic facts). Prompt-only or QLoRA. |
| **Fact** | Node for one atomic statement `(subject, predicate, object)` with validity, confidence, trust, status. |
| **FakeLLM** | Deterministic stand-in for LM Studio used in tests and CI. |
| **GGUF** | Model file format used by llama.cpp / LM Studio. |
| **Golden path** | The exact 5-minute demo sequence (doc 05). |
| **Hybrid RAG** | BM25 + dense retrieval fused with RRF, then reranked. |
| **Judge** | The model that grades answers as correct/incorrect; must differ from the answerer. |
| **LongMemEval-S** | Long-term chat memory benchmark; each question has ~115k tokens of history across ~30–40 sessions. |
| **LM Studio** | Desktop app serving local models via an OpenAI-compatible API (localhost:1234). |
| **MCP** | Model Context Protocol; Engram exposes tools to Claude Desktop over stdio. |
| **Namespace** | Isolation key on every row; one user/source/eval-question per namespace. |
| **OKF** | Google's Open Knowledge Format: Markdown + YAML knowledge bundles. Engram writes and reads it. |
| **OKF-only** | Baseline that answers by following links between OKF files, no vector search. |
| **PPR** | Personalized PageRank: random walk with restart to seed nodes; ranks graph neighbours by relevance. |
| **Predicate cardinality** | Whether a predicate holds one value at a time (single → supersedable) or many (multi). |
| **QLoRA** | Fine-tuning low-rank adapters on a 4-bit quantized base model. |
| **QueryPlan** | Router output: mode, hops, temporal flag, as_of, top_k. |
| **RAG-only** | Baseline: hybrid RAG over raw chunks, no graph, no supersession. |
| **Red-team set** | 25 adversarial + 25 benign inputs to measure guardrail block rate and false positives. |
| **Reranker** | Cross-encoder (bge-reranker) scoring question–evidence pairs. |
| **RRF** | Reciprocal Rank Fusion: `Σ 1/(k + rank)`, k = 60. |
| **Scam Shield** | The demo scenario: a synthetic 3-day scam conversation. |
| **Seed** | Starting node for graph expansion (from entity linking or RRF hits). |
| **Subgraph** | Nodes/edges used to answer; lit up in the UI. |
| **Sufficiency check** | Rule + LLM test of whether evidence answers the question; one retry if not. |
| **Supersession** | Closing an old fact's `valid_to` when a new conflicting fact arrives, linking them with `SUPERSEDES`. |
| **Teacher** | Larger model that labels synthetic training data for the extractor. |
| **Topic** | Node for a community of related entities (Louvain). |
| **Trust level** | `untrusted (1) < inferred (2) < user_confirmed (3)`; assigned by channel, never by text content. |
