# Why Engram lost 10 cases: evidence selection / packing vs the answerer

Re-run of the 5 multi-hop and 5 temporal-reasoning questions Engram failed (RAG answered them
correctly, except `c8090214`, where both fail). Same models and settings as the benchmark
(`qwen2.5-7b-instruct`, `EVAL_N=40`, temperature 0), writing the new fields added in
`9e40565` (evidence sent, plan, trace, scored candidates). Raw rows: `answers_diagnosis_10.jsonl`.
Five cases per category, so this explains these cases, not the whole gap.

"Needed info visible" = the hop-1 term (organisation / event) and the answer-bearing term
appear in the evidence text the answerer was given.

| Case | Needed info visible | Gold episode in evidence | What stopped it | Stage that lost it |
|---|---|---|---|---|
| scam_main_04 | yes | yes | LLM sufficiency gate said "not sufficient" (twice); answerer never ran | **sufficiency gate** |
| scam_v02_01 | yes | yes | same | **sufficiency gate** |
| scam_v04_04 | yes | yes | same | **sufficiency gate** |
| scam_v05_01 | yes | yes | same | **sufficiency gate** |
| scam_v08_01 | yes | yes | same | **sufficiency gate** |
| b46e15ee | yes (Walk for Hunger + 2023-03-19) | yes (7 episodes) | answered the other event (24-Hour Bike Ride) | answerer |
| gpt4_4929293a | yes | yes (10 episodes) | answer cited the prompt's example id `ep_1a2b3c4d5e6f7a8b`, validator abstained (first run: wrong order) | answerer / prompt |
| gpt4_b0863698 | yes (the 03-19 "5K charity run today" line is ranked 2nd) | partly (2 of 12) | picked "March 10th" from a distractor, 16 days instead of 7 | answerer (distractors in evidence) |
| gpt4_b5700ca9 | yes | yes (8 of 12) | cited the example id `ep_1a2b3c4d5e6f7a8b`, validator abstained | answerer / prompt |
| c8090214 | yes | yes (10) | "I don't know"; RAG fails too | answerer (hard question) |

## Findings

**Multi-hop: the sufficiency gate, not retrieval, packing or the answerer.**
In all five the evidence held both the organisation sentence and the UPI id / amount, including
the gold episode, in 287-506 tokens of a 2,500-token budget (nothing was cut by packing). The
rule gate passed (`rule: True`, top rerank 0.52-0.63, no uncovered entities), but the plan has
`hops=2`, and `n_sufficiency` runs the LLM yes/no check whenever `hops > 1`
(`needs_llm = (not rule_ok) or hops > 1`). The 7B model answered not sufficient, the query was
rewritten, and the second check said not sufficient again, so the pipeline abstained
(`insufficient_evidence`, answer "I don't know.") with no answer stage. The sufficiency reply's
`missing` text is not recorded in the trace, so why the model said no is not known.

**Temporal: the answerer, not evidence selection or packing.**
The needed info was in the evidence in 5/5 and the gold sessions' episodes mostly rank in the
top 6 candidates. Evidence is 0.8-1.5k tokens (below the budget; the cap is `top_k` items, which
is why it is smaller than RAG's ~2.5k). Two of five abstained because the answerer copied the
example citation id from the answer prompt (`[ep_1a2b3c4d5e6f7a8b]`, `engram/extract/prompts.py`),
which fails citation validation. Two picked the wrong event or date among several in evidence;
one is a question RAG also fails.

**Across the whole run** (cached answers): on answerable questions Engram abstained 15/57 (26%),
RAG 8/57 (14%), okf 31/57. Engram's abstentions: 18 `insufficient_evidence`, 6 `invalid_citation`.

## Not established
- Why the sufficiency LLM said "not sufficient" (`missing` is not logged).
- Whether the example-id copying also hits RAG (RAG has 5 `invalid_citation` abstentions, so yes
  at least sometimes): the prompt is shared by design, so it is a benchmark-wide effect.
- `gpt4_4929293a` did not reproduce exactly (first run: wrong answer; re-run: invalid citation),
  so LM Studio output is not fully deterministic at temperature 0.
