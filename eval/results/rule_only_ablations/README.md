# Ablations and run-to-run noise: new prompt, `SUFFICIENCY_MODE=rule_only` (ADR-0034)

Produced by `scripts/eval_ablate_noise.sh` on `feature/judge-fix` (2026-12-06; the ablation answers
ran 19:07-19:28, the second run 19:41-20:13). Answerer `qwen2.5-7b-instruct`, judge
`meta-llama-3.1-8b-instruct`, prompt hash `4f03ac2147ea`, N=40 LongMemEval-S + 30 Scam Shield.
`ablation_noise.md` has the tables; `answers.ablations.jsonl` (240 rows), `answers.rerun.jsonl`
(second run of full Engram and rag, 140 rows) and `judgments.jsonl` are the raw data. Engram run 1
and rag run 1 are `../new_prompt/answers.rule_only.jsonl` and `../new_prompt/answers.jsonl`.
`../summary.md` is the benchmark report built from run 1 plus these ablations.

## Noise level
- **Engram:** two runs of the same system differ on 16 of 70 answer texts and by 2 questions in
  correctness (48 vs 46 correct, -2.9 points; both flips were losses). On the 30 scam questions the
  two runs are identical in correctness.
- **rag:** 69 of 70 identical answer texts, 0 verdict changes.
- So Engram drifts by about 2-3 points between runs and rag by about 0. The estimate comes from one
  rerun, which is thin.

## Ablation reading (vs full Engram run 1; Δ with paired 95% CI, no-masked-id in the second column of the table)
- **`no_rerank`: real.** -17.1 [-27.1, -7.1] (-12.9 without masked-id credit), 14 questions lost
  against 2 gained, far above the 2 flips of noise. The reranker matters.
- **`no_graph`: no net effect, but it changes many answers.** +2.9 [-10.0, 15.7]: 11 questions
  gained and 9 lost (20 flips against 2 for noise). The graph path changes which questions are
  answered right without raising the total; within noise on accuracy.
- **`no_supersession`: no measurable effect.** +1.4 [-4.3, 8.6]. The old-prompt run's +8.6 [2.9, 15.7]
  did not reproduce under the new prompt and `rule_only`.
- **`no_trust`: not worse, and the +10 is mostly masked-id credit.** On the 30 scam questions
  +10.0 [0.0, 23.3]; without masked-id credit +3.3 [0.0, 10.0] (+1 question). The accuracy
  benchmark uses benign questions; trust is about poisoning, which this does not test. Do not
  read this as evidence that trust handling hurts.
- No ablation shows the graph or supersession adding accuracy on this benchmark. That is the
  measured result and is reported as is.

## Caveats
- The "beyond noise" label is a coarse screen, not a significance test.
- The ablation answers and Engram run 1 were produced about 20-60 minutes apart in the same
  setup; the model stayed loaded between them only for the ablations and the rerun.
- 70 questions; per-type differences of one or two questions are noise. Masked-id credit is lenient
  (ADR-0031), which is why every table also gives the no-masked-id figure.
- Branch note: another session changed this checkout's branch at 19:23 while the first attempt was
  running. The 240 ablation answers were verified against the keys this branch computes (new prompt
  hash, `rule_only`, 70 questions), and the second run was done from a separate worktree.
