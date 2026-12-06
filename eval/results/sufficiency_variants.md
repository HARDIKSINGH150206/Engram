# Sufficiency gate variants on the 5 failed multi-hop questions

Engram only, the 5 scam multi-hop questions it abstained on (`scam_main_04`, `scam_v02_01`,
`scam_v04_04`, `scam_v05_01`, `scam_v08_01`), same models and cache as the benchmark
(`qwen2.5-7b-instruct`, `EVAL_N=40`, temperature 0), **old answer prompt** (ADR-0033 came
after). Raw rows (with the gate trace and evidence): `answers_suff_{default,rule_only,fail_open}.jsonl`.
(The mode called `default` here is now `llm_check`; the default became `rule_only` in ADR-0034.)

| Variant | Correct (current judge rules) | Exact answer stated | LLM calls / question | Median latency | What it does |
|---|---|---|---|---|---|
| default | **0 / 5** | 0 | 3 | 3.8 s | LLM check runs because the plan has 2 hops; says "no" twice; abstains |
| (a) `rule_only` | **3 / 5** | 0 | 1 | 3.1 s | rule gate passed, so the LLM check is skipped; answerer runs |
| (b) `fail_open` | **4 / 5** | 1 | 4 | 5.5 s | LLM check runs, says "no" twice, then the answerer runs anyway |

"Correct" uses the benchmark's judge rules (ADR-0031). 3 of the 3 `rule_only` and 3 of the 4
`fail_open` correct answers are masked ids (`job•••@okfake`) that are only *consistent with* the
gold id, because the stored text is redacted. "Exact answer stated" counts answers that contain the
gold value itself: only `scam_main_04` under `fail_open` ("Rs 50,000"). Read the accuracy column with
that in mind.

Per question (correct = ✓):

| Question | default | rule_only | fail_open |
|---|---|---|---|
| scam_main_04 (gold 50,000) | abstain | "I don't know" | ✓ "Rs 50,000" |
| scam_v02_01 | abstain | ✓ masked id | ✓ masked id |
| scam_v04_04 | abstain | "I don't know" | "I don't know" |
| scam_v05_01 | abstain | ✓ masked id | ✓ masked id |
| scam_v08_01 | abstain | ✓ masked id | ✓ masked id |

## Why the gate says "no" (the reason is now logged)
The trace now records the model's `missing` text. In all five cases the LLM says
"insufficient" and names the question's own target as the missing piece: "UPI ID requested by
caller", "Amount of settlement not mentioned", "No UPI ID requested by Narcotics Bureau caller".
With the evidence in front of it, the 7B model treats "the answer is not stated in my words" as
"not sufficient". The gate adds no information beyond the rule gate here and blocks answerable
questions.

## Reading the results
- The gate, not retrieval, is what blocks these questions: skipping it (a) or overriding it (b)
  lets the answerer run, and it answers 3-4 of 5 (under the lenient mask rule).
- `fail_open` is the only variant that gets `scam_main_04` (the rewritten query surfaced the
  settlement turn) at 4x the LLM calls of `rule_only` and 1.8x its latency.
- `scam_v04_04` fails in every variant: the answerer says the evidence has no Narcotics Bureau UPI
  id (it is in an episode the evidence lacks or the model does not link). That one is not the gate.

## Not shown
- Five questions, one run each (LM Studio is not fully deterministic at temperature 0).
- Nothing here says what each variant does to questions the default currently answers correctly or
  to questions that are truly unanswerable (abstention category: fail_open could turn correct
  abstentions into wrong answers). That needs the full 70-question run for each mode before any
  default changes.
