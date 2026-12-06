# Ablations and run-to-run noise (rule_only, new prompt)

Answerer and judge as in `../new_prompt/README.md`; Engram runs use `SUFFICIENCY_MODE=rule_only` (ADR-0034). 70 questions; `no_trust` exists only for the 30 Scam Shield questions, so every comparison for it uses those questions and its noise row is restricted to them too. `(+g/-l)` = questions gained / lost relative to the second system in the pair. Judge rules ADR-0031; the second number in each cell is the accuracy difference without masked-id credit.

## Table 1. Run-to-run noise (same system, run 2 minus run 1)

| System | Questions | Run 1 correct | Run 2 correct | Δ accuracy pts [paired 95% CI] | Δ without masked-id credit | Identical answer text |
|---|---|---|---|---|---|---|
| engram (all) | 70 | 48 | 46 | -2.9 [-7.1, 0.0] (+0/-2) | -2.9 [-7.1, 0.0] (+0/-2) | 54/70 |
| engram (scam only) | 30 | 23 | 23 | +0.0 [0.0, 0.0] (+0/-0) | +0.0 [0.0, 0.0] (+0/-0) | 23/30 |
| rag (all) | 70 | 51 | 51 | +0.0 [0.0, 0.0] (+0/-0) | +0.0 [0.0, 0.0] (+0/-0) | 69/70 |
| rag (scam only) | 30 | 28 | 28 | +0.0 [0.0, 0.0] (+0/-0) | +0.0 [0.0, 0.0] (+0/-0) | 30/30 |

## Table 2. Ablation vs full Engram (run 1), with the noise on the same questions beside it

| Ablation | Questions | Accuracy | Δ vs full [paired 95% CI] (+g/-l) | Δ without masked-id credit | Noise: Engram run 2 vs run 1 (+g/-l) | Reading |
|---|---|---|---|---|---|---|
| no_graph | 70 | 71.4% | +2.9 [-10.0, 15.7] (+11/-9) | -1.4 [-12.9, 10.0] (+8/-9) | -2.9 [-7.1, 0.0] (+0/-2) | within noise |
| no_rerank | 70 | 51.4% | -17.1 [-27.1, -7.1] (+2/-14) | -12.9 [-21.4, -4.3] (+1/-10) | -2.9 [-7.1, 0.0] (+0/-2) | beyond noise |
| no_supersession | 70 | 70.0% | +1.4 [-4.3, 8.6] (+3/-2) | +1.4 [-4.3, 8.6] (+3/-2) | -2.9 [-7.1, 0.0] (+0/-2) | within noise |
| no_trust | 30 | 86.7% | +10.0 [0.0, 23.3] (+3/-0) | +3.3 [0.0, 10.0] (+1/-0) | +0.0 [0.0, 0.0] (+0/-0) | beyond noise (CI spans 0) |

Reading rule: an ablation is called *beyond noise* only if its net change in questions (gained minus lost) is larger than the number of questions that flipped between the two full runs on the same questions. This is a coarse screen, not a significance test: the noise estimate is one rerun.
