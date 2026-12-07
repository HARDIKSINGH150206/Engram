# Answer-prompt fix (ADR-0033) on the 5 failed temporal questions

Engram, default settings, `qwen2.5-7b-instruct`, `EVAL_N=40`, temperature 0. "Before" is the
re-run in `failure_diagnosis_10.md` (old prompt, `answers_diagnosis_10.jsonl`); "after" is
`answers_prompt_fix_temporal5.jsonl` with the new prompt. Scored with the current judge rules.

| Question | Before (old prompt) | After (new prompt) |
|---|---|---|
| gpt4_4929293a | abstained, `invalid_citation` (copied the example id) | **correct**: Michael's engagement party first, 3 valid citations |
| gpt4_b5700ca9 | abstained, `invalid_citation` (copied the example id) | **correct**: 2023-04-06 service, today 2023-04-10, 4 days |
| b46e15ee | wrong event (24-Hour Bike Ride) | wrong, same event |
| gpt4_b0863698 | wrong (16 days, picked March 10) | wrong: "I don't know" (no date found) |
| c8090214 | "I don't know" | "I don't know" |

**Result: 2 / 5 correct (before 0 / 5).** Both `invalid_citation` abstentions are gone, and neither
answer cites an id outside the evidence (`validate_citations`: 3 and 1 valid, 0 invalid). The other
three are answerer errors the prompt change does not touch (wrong event among several; no date
found; hard two-event arithmetic).

## Caveats
- Five questions, one run each. `gpt4_b0863698` changed from a wrong date to "I don't know"; at
  temperature 0 LM Studio is not fully deterministic and the prompt text changed, so single-case
  changes are not attributable.
- The prompt hash changed, so the cached benchmark answers (all systems) belong to the old prompt.
  Reporting any new-prompt number needs all 450 questions re-answered for okf, rag and every
  Engram variant (about 4 hours); until then this is a diagnostic, not a benchmark result.
