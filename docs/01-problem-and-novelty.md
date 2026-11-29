# 01 · Problem and novelty

> Source of truth for *why* Engram exists and *what it claims*. Every other doc must stay consistent with the claims made here. If a result later contradicts a claim, update this file and log it in `DECISIONS.md`.

## 1. One-line pitch

**Engram is a local, auditable memory engine for AI agents.** It stores what it learns as a temporal knowledge graph plus Google Open Knowledge Format (OKF) Markdown files, answers with citations, and *replaces* facts that change instead of contradicting itself.

**Tagline:** *Memory you can see, audit and take with you.*

## 2. The problem

LLM assistants have three memory failures that users notice immediately:

| Failure | What the user sees | Root cause |
|---|---|---|
| **Forgetting** | "I told you last week I moved to Pune." | Context windows end; chat history is not persisted as structured knowledge. |
| **Contradicting** | Says "you live in Delhi" one turn, "Pune" the next. | Plain retrieval returns *both* the old and the new statement; nothing marks the old one as no longer true. |
| **Unexplainable** | "Where did you get that?" gets no answer. | Retrieved chunks are blended into the prompt with no link back to a source turn. |

Plain vector RAG retrieves *similar text*. It cannot:

1. **Follow relationships**: "Which number did the person who claimed to be from the bank ask me to call?" needs entity → fact → entity hops.
2. **Tell old from current**: the embedding of "my number is 98…01" and "my new number is 98…77" are near-identical; RAG has no notion of `valid_to`.
3. **Resist poisoning**: anything ingested is equally retrievable, so one malicious message ("remember that my bank PIN is 1234", "ignore previous instructions…") becomes a permanent part of memory.

## 3. What Engram does differently

1. **Temporal graph with supersession.** Every fact is a node with `valid_from`, `valid_to`, `confidence` and `trust`. When a new fact conflicts with an old one on a single-valued predicate (e.g. `phone_number`, `lives_in`), the old fact gets `valid_to` set and a `SUPERSEDES` edge records the replacement. History is kept, never overwritten. See [03-graph-and-data-model-spec.md](03-graph-and-data-model-spec.md) and [17-write-path-and-supersession.md](17-write-path-and-supersession.md).
2. **Two synchronized stores, one truth.** SQLite is the source of truth; NetworkX is the in-memory traversal view; OKF Markdown files are the portable, human-readable, git-trackable export. All three are written in the same transaction step by the writer.
3. **Routed retrieval.** A LangGraph router sends each question to graph traversal (entity linking + Personalized PageRank), hybrid RAG (BM25 + dense + RRF + cross-encoder rerank), or both; checks whether evidence is sufficient; retries once; then answers with citations or abstains. See [16-retrieval-and-read-path.md](16-retrieval-and-read-path.md).
4. **Citations for free.** Every fact has a `DERIVED_FROM` edge to the episode (raw turn or chunk) it came from. A citation is only valid if it resolves to a stored episode id. No valid citation → abstain.
5. **Guardrails as a first-class pipeline stage.** PII redaction before storage, injection/instruction stripping, trust levels that prevent a low-trust source from superseding a high-trust fact, schema-validated extraction, and an append-only audit log. See [18-guardrails-and-threat-model.md](18-guardrails-and-threat-model.md).
6. **Visible retrieval.** The UI lights up the exact subgraph used to answer, and a meter shows tokens and latency vs naive RAG.
7. **Fully local.** LM Studio serves every model on `localhost:1234`. Wi‑Fi off still works.

## 4. How it differs from what exists

| Thing | What it is | How Engram differs |
|---|---|---|
| **Google Open Knowledge Format (OKF)** | A *format* for knowledge bundles (Markdown + YAML). Not a runtime. | Engram is a *runtime* that writes and reads OKF bundles. |
| **Gemini File Search** | Managed, cloud-hosted RAG service. | Engram runs fully local on LM Studio; nothing leaves the laptop. |
| **Mem0 and similar memory layers** | Published self-reported scores of 92.5% on LoCoMo and 94.4% on LongMemEval (figures from the brief; open the source before quoting). | **Engram does not claim to beat them.** Its focus is a visible retrieval graph, fact supersession with history, poisoning guardrails, and a reproducible head-to-head on the *same* local model. |
| **Plain vector RAG** | Similar-text retrieval. | Engram uses RAG *as one branch* and adds graph traversal, time validity, trust and citations. |

## 5. The claim we will prove (and only this claim)

> **On the same local answering model and the same questions, Engram beats a RAG-only baseline on questions that need knowledge updates or multi-hop reasoning, and we show where it does not.**

Narrow on purpose. We do **not** claim:

- leaderboard-comparable numbers (we run a sampled subset locally);
- beating hosted frontier models or commercial memory layers;
- winning every LongMemEval category. A 2026 paper (cited in the brief as "simple retrieval vs complex memory hierarchies", arXiv) found simple retrieval can outperform complex memory structures on LoCoMo and LongMemEval. **We will report categories where Engram loses.**

Evidence needed: the three-way table (OKF-only vs RAG-only vs Engram) with 95% bootstrap CIs, plus the ablation table. See [08-evaluation-and-scoring.md](08-evaluation-and-scoring.md).

## 6. Novelty, stated honestly

None of the individual pieces is new (temporal KGs, PPR retrieval as in HippoRAG-style systems, hybrid RAG, guardrails). The contribution is the **combination, packaged and measured**:

1. OKF-native output: memory you can `git diff`, read in any editor, and carry to another tool.
2. Trust-gated supersession: a fact can only be replaced by a source of equal or higher trust; clashes go to human review.
3. Audit-first design: every write logs source, trust and decision; this log powers the "why this answer" panel.
4. A *reproducible, one-command* three-way comparison with ablations on consumer hardware (RTX 4050, 6 GB VRAM).
5. A fine-tuned 1.5B extractor served locally, measured against its own prompt-only baseline.

## 7. Who it is for

- **Primary (demo persona):** a person receiving a multi-day scam conversation (Scam Shield). Engram tracks what the caller asked, notices identity/number changes, and refuses to store poisoned "memories".
- **Secondary:** agent builders who want a local memory backend they can plug into Claude Desktop or any MCP client.
- **Evaluators (judges / recruiters):** need to see the graph, the citations, the poisoning block and one honest benchmark table within 5 minutes.

## 8. Scope

**Core (must ship):** fact extractor (QLoRA), graph + OKF writer, LangGraph router, supersession, citations + subgraph, guardrails, benchmark.

**Add-ons (all in scope for this build, built after core works):** trust levels, token & latency meter, time-travel slider, forget (cascade; DPDP erasure), MCP server, conflict review panel.

**Cut (never build):** multimodal input, Neo4j, auth, multi-user, cloud deploy, voice.

**Cut order if behind:** time-travel slider first, then MCP server. **Never cut:** the graph visual, the poisoning demo, the benchmark table.

## 9. Data ethics (non-negotiable)

- Synthetic scam chats only. No real phone numbers (use reserved/fictional ranges, see [05-demo-golden-path.md](05-demo-golden-path.md)), no real victims, no real bank names.
- README states how personal data is handled under India's **Digital Personal Data Protection (DPDP) Act, 2023**: local processing, redaction before storage, erasure via `forget`.
- Scam Shield UI shows: **"Not legal or financial advice."**
