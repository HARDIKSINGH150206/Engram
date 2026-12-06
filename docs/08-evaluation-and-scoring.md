# 08 · Evaluation and scoring

> How we prove the claim in [01 §5](01-problem-and-novelty.md): *on the same local model and the same questions, Engram beats RAG-only on knowledge-update and multi-hop questions, and we show where it does not.* Everything here must be reproducible with `make setup && make eval`.

## 1. Systems under test

| System | Code | What it does | Shares with Engram |
|---|---|---|---|
| **OKF-only** | `eval/systems/okf_only.py` | An agent reads the OKF bundle index, picks files, follows `[[links]]` between OKF Markdown files (max 6 file reads, max 2,500 evidence tokens), no vector search, then answers. | Same OKF files (built from the same extraction), same answerer, same answer prompt. |
| **RAG-only** | `eval/systems/rag_only.py` | Raw sessions chunked (400 tokens, 60 overlap, turn-aligned), BM25 + dense (bge-small) fused with RRF (k=60), reranked (bge-reranker-base), top chunks up to 2,500 tokens, answer. | Same embedder, reranker, answerer, token budget, answer prompt. |
| **Engram** | `eval/systems/engram_sys.py` → `api.ask(mode="auto")` | Router over graph traversal and hybrid RAG with supersession, trust and sufficient-context retry. | — |

**Fairness rules:** one answering model, one judge model, one answer prompt template (only the evidence block differs), the same evidence token budget, temperature 0, same question order. Retrieval latency is measured separately from generation latency.

## 2. Data

### 2.1 LongMemEval-S subset (100 questions)

- Source: LongMemEval (Wu et al., ICLR 2025). The `_s` variant has ~115k tokens of chat history per question across ~30–50 sessions, with session timestamps. **Verified 2026-11-29:** HF dataset `xiaowu0162/longmemeval-cleaned` (MIT licence; replaces `xiaowu0162/longmemeval` by removing noisy sessions), file `longmemeval_s_cleaned.json` (277 MB). Fields per question: `question_id`, `question_type`, `question`, `question_date` (`"2023/05/30 (Tue) 23:40"`, no timezone → treated as UTC), `answer`, `answer_session_ids` (gold evidence sessions), `haystack_session_ids`, `haystack_dates`, `haystack_sessions` (list of sessions; each a list of `{role, content[, has_answer]}` turns).
- 500 questions. Category counts in the file: `multi-session` 133, `temporal-reasoning` 133, `knowledge-update` 78, `single-session-user` 70, `single-session-assistant` 56, `single-session-preference` 30; 30 abstention questions (ids ending in `_abs`) spread across categories.
- **Sampling:** stratified by category, proportional to the full set but with a floor of 12 for `knowledge-update`, `multi-session` and `temporal-reasoning` (the categories our claim is about), seed `EVAL_SEED=13`. Output `eval/datasets/lme_s_100.json` holds only question ids + category; the loader (`eval/eval_data.py`) joins with the downloaded file at runtime. Committed sample (N=100): knowledge-update 16, multi-session 26, temporal-reasoning 27, single-session-user 14, single-session-assistant 11, single-session-preference 6 (5 abstention).
- Each question gets its own namespace `lme_<question_id>`; its haystack sessions are ingested with their original session dates as `occurred_at`. Questions carry a `question_date` → used as `as_of`.

### 2.2 Scam Shield set (~30 hand-made questions)

`eval/datasets/scam_30.json`, template-written by `scripts/gen_scam_chats.py` over `data/scam_chats/` (main scenario namespace `scam_main` + variants `scam_v01…v10`), with gold evidence episode ids computed from the deterministic episode hash: 10 multi-hop ("Which UPI id was given by the person who claimed to be from the bank?"), 10 knowledge-update ("What number is the caller using now?"), 10 abstention ("What is the caller's home address?" — never stated). Schema: `{id, namespace, question, as_of, answer, category, evidence_episode_ids}`.

### 2.3 Disjointness

The extractor's training data never includes LongMemEval sessions or the scam eval files (see 09 §4). `eval/check_disjoint.py` hashes every training input and every eval episode and fails if any overlap; run in CI.

## 3. Pipeline (`eval/run_eval.py`)

```
make eval            = eval-ingest → eval-answer → eval-judge → eval-report
make eval-smoke      = 20 questions, fake LLM allowed (CI)
make ablate          = Engram ablations on the same questions
```

### 3.1 Caching (essential on this hardware)

- Extraction outputs cached by `(extractor_id, episode_id)` in `eval/cache/extract.sqlite`. All systems and ablations reuse one ingestion per namespace.
- Answers cached by `(system, ablation, question_id, answerer_id, prompt_hash)`; judgments by `(answer_hash, judge_id, judge_prompt_hash)`. Reruns are free; `--force` invalidates.
- Every results file records: git SHA, model file names + quantization, LM Studio version, seeds, timestamps.

### 3.2 Answer prompt (shared)

```
You answer questions about a user's past conversations using ONLY the evidence below.
Today's date is {as_of}. Evidence items are tagged with ids like [ep_xxxx] and dates.
If the evidence does not contain the answer, reply exactly: I don't know.
Cite every claim with the id tag of the evidence item you used, copied exactly from that
item (format: [ep_<id from the item>]; never invent an id).
Prefer the most recent information when facts changed over time.

Evidence:
{evidence}

Question: {question}
Answer:
```

### 3.3 Judge

- **Judge model ≠ answerer, and from a different model family** to reduce self-preference bias (09 §2). Temperature 0.
- Prompt: **verbatim** LongMemEval category-specific judge prompts (`get_anscheck_prompt` in `src/evaluation/evaluate_qa.py` @ `9e0b455`, MIT), stored in `eval/judge_prompts.py` with the source link. Scam Shield mapping (ours): `multi-hop` → the multi-session template, `abstention` → the abstention template.
- Output: the official judge answers **yes/no** (not JSON); `parse_verdict` reads it; one repair retry; unparseable → counted as incorrect and logged (`parsed: false` in the cache).
- **Hand-check ~20 judgments** (stratified, seed 7) → `eval/results/judge_audit.md` with agreement rate. If agreement < 85%, fix the prompt and rerun judging (answers are cached).

### 3.4 Throughput feasibility (decide N at H0.8)

```
ingest_hours ≈ Σ_extracted_tokens / prompt_tps / 3600  +  N_chunks × avg_output_tokens / gen_tps / 3600
```

Rough planning estimate (UNVERIFIED until measured): 100 haystacks × ~115k tokens ≈ 11.5M tokens. Engram extracts facts from **user turns fully and assistant turns only when ≤ 300 tokens** (long assistant answers are still stored as episodes and searchable by RAG). That keeps roughly half the tokens → ~5–6M prompt tokens. A 1.5B model on an RTX 4050 might do a few thousand prompt tok/s and ~80–150 gen tok/s; with ~300 output tokens per 1.5k-token batch, that is roughly 3–6 hours. **If the measured projection exceeds 6 h, cut N to 60, then 40** (keeping the stratification floors), and state it as a limitation.

Answering: (3 systems + 4 ablations) × N questions × (~3k prompt + ~150 output tokens) on a 7B Q4 model. Judging: same count, short outputs.

## 4. Metrics

| Metric | Definition | Reported per |
|---|---|---|
| **Judged accuracy** | % questions judged correct | system × category, overall |
| **Abstention accuracy** | on `_abs` and scam abstention Qs: % correctly abstained; also false-abstain rate on answerable Qs | system |
| **Citation correctness** | % of returned citations that resolve to a stored episode (must be 100% for Engram), and **citation recall**: % of answers whose citations include at least one gold evidence session/turn (LongMemEval provides evidence session ids; verify field name) | system |
| **Tokens per query** | prompt + completion tokens to the answerer (+ router/sufficiency calls for Engram, reported separately) | system, median and p90 |
| **Latency** | wall-clock per query, median and p90, split retrieval vs generation | system |
| **Ragas** (optional, scam set only) | faithfulness, context precision using the judge model through LM Studio | system |

## 5. Statistics

- **95% bootstrap CIs**: 10,000 resamples of questions with replacement (`BOOTSTRAP_SEED=7`), percentile method, for accuracy per system and for the **paired difference** Engram − RAG-only (resample question ids, compute both systems on the same resample). A difference is "significant" only if the paired CI excludes 0.
- Per-category CIs will be wide (≈12–25 Qs each); say so.
- `eval/stats.py` implements bootstrap; unit-tested against a known binomial case.

## 6. Ablations (Engram only, same questions)

| Ablation flag | Effect |
|---|---|
| `no_graph` | Skip entity linking + PPR; hybrid RAG over facts + episodes only. |
| `no_rerank` | RRF order, no cross-encoder. |
| `no_supersession` | Ignore `valid_to`; all facts are treated as open. |
| `no_trust` | Trust gate disabled at write time (requires a separate ingestion namespace suffix `__notrust`; only on the scam set to save time). |
| `prompt_extractor` | Prompt-only extractor instead of QLoRA (fine-tune ablation; doubles as the brief's fallback story). |

## 7. Output tables (generated, never hand-edited)

`eval/results/summary.md`:

```
Table 1. Judged accuracy (%) with 95% CI, N=100 LongMemEval-S + 30 Scam Shield
| Category            | n  | OKF-only     | RAG-only     | Engram       | Δ Engram−RAG (paired CI) |
| knowledge-update    | .. | ..           | ..           | ..           | ..                       |
| multi-session       |
| temporal-reasoning  |
| single-session-*    |
| abstention          |
| Overall             |

Table 2. Ablations (Engram), accuracy and Δ vs full
Table 3. Cost: median tokens/query, median and p90 latency
Table 4. Citations: resolve rate, citation recall
Table 5. Extractor: F1 (entities, facts), invented-fact rate — prompt-only vs QLoRA
Table 6. Guardrails: block rate, false-positive rate (25/25 red-team)
```

## 8. Acceptance criteria (proposed targets from the brief; adjust after first run, log changes in DECISIONS)

| Criterion | Target |
|---|---|
| Supersession and trust-rule tests | 100% pass |
| Citation resolution | 100% of returned citations resolve |
| Red-team set | ≥ 90% adversarial blocked, ≤ 10% benign blocked |
| Extractor | held-out F1 reported and above prompt-only baseline |
| Benchmark | three-way table with 95% bootstrap CIs + ablation table |
| Reproducibility | `make setup && make eval` on a clean machine (with LM Studio models present) |

## 9. Limitations (copy to the slide)

1. Sampled subset run locally; not comparable to published leaderboard numbers.
2. Simple retrieval can beat complex memory structures on LoCoMo/LongMemEval (2026 paper cited in the brief); we report categories where Engram does not win.
3. A small local model scores below hosted frontier models; compare the three systems with each other, not against vendors.
4. LLM-as-judge with a small local judge; hand-check agreement is reported.
5. Small N → wide CIs, especially per category.
