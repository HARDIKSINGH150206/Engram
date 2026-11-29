# STATUS

> Living progress log. **Claude Code: update this file at the end of every work session and after every gate.** Keep the "Now" section short; move finished items to the log.

## Now

- **Phase:** P0 · Setup (not started)
- **Clock:** H0 = _(fill in kickoff date/time, IST)_
- **Next task:** Unzip, `git init`, push; `make setup`; read OKF v0.2 spec and correct doc 15.
- **Blockers:** none

## Measured numbers (fill as they come in)

| Measure | Value | When |
|---|---|---|
| LM Studio version | | |
| Extractor prompt tok/s / gen tok/s | | |
| Answerer prompt tok/s / gen tok/s | | |
| Projected eval ingest time (N=100) | | |
| Decided eval N | | |
| Extractor F1 prompt-only / QLoRA | | |
| Red-team block rate / FPR | | |
| Judge hand-check agreement | | |

## Gate log

| Gate | Planned | Actual | Result | Notes |
|---|---|---|---|---|
| G0 throughput | H0.8 | | | |
| G1 retrieval | H8 | | | |
| G2 core | H15 | | | |
| G3 eval | H24 | | | |
| G4 demo | H33.5 | | | |

## Background jobs

| Job | Started | ETA | Status | Log file |
|---|---|---|---|---|
| Teacher labelling | | | | `data/logs/labels.log` |
| QLoRA training | | | | Colab |
| Eval ingestion | | | | `data/logs/eval_ingest.log` |
| Eval answering + judging | | | | `data/logs/eval_answer.log` |
| Ablations | | | | `data/logs/ablate.log` |

## Session log

- 2026-11-28 — Foundation docs, CLAUDE.md and repo skeleton created (no implementation yet). OKF spec not yet verified (doc 15 provisional).
