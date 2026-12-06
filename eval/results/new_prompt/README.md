# New-prompt benchmark (ADR-0033) with the three sufficiency modes (ADR-0032)

Produced by `scripts/eval_newprompt.sh` (git `8de2f5e`, 2026-12-06, 17:58 to 18:58 after the 40 min
answering). Answerer `qwen2.5-7b-instruct`, judge `meta-llama-3.1-8b-instruct`, prompt hash
`4f03ac2147ea`, N=40 LongMemEval-S + 30 Scam Shield = 70 questions, same questions for every system.
Tables: `modes_comparison.md` / `.json`. Raw rows (with evidence, plan, trace): `answers.jsonl`
(okf, rag, engram default), `answers.rule_only.jsonl`, `answers.fail_open.jsonl`; verdict cache:
`judgments.jsonl`. The old-prompt run is in `../archive_old_prompt/`. **No default was changed.**
`../summary.md` is still the old-prompt report; the ablations were not re-run.

## How to read Table E: there is a noise floor
In 55 of 70 questions the default run's rule gate passed with no LLM sufficiency check, so all
three Engram modes run the identical pipeline there. Any difference on those 55 is LM Studio
nondeterminism at temperature 0, not the mode:

| Comparison on those 55 questions | Identical answer text | Verdict flips |
|---|---|---|
| default vs rule_only | 42 / 55 | 2 (both gains: 28dc39ac, 5025383b) |
| default vs fail_open | 39 / 55 | 5 (gains 28dc39ac, 5025383b, 50635ada, f685340e; loss gpt4_c27434e8) |

So of the headline gains, rule_only's +5 is about +3 real (the three scam multi-hop questions,
all masked-id answers) and +2 noise; fail_open's net +8/-1 is +4 real (scam_main_04, an exact
"Rs 50,000", plus three masked ids) and +4/-1 noise. Rerunning the same mode would move totals by
a few questions in either direction. Treat single-question differences as noise.

## Caveats
- Masked-id credit (ADR-0031) is lenient, because the stored text is redacted. Without it:
  rag 54.3, engram 52.9, rule_only 55.7, fail_open 58.6 (Table A last column).
- The judge is an 8B model; `judge_audit.md` (untracked) has not been hand-checked.
- Multi-hop is 10 questions and temporal 11; per-type differences of one or two questions are noise.
