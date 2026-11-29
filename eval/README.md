# eval/

Benchmark: OKF-only vs RAG-only vs Engram on a LongMemEval-S subset + ~30 Scam Shield questions, with ablations and 95% bootstrap CIs. Full spec: [docs/08-evaluation-and-scoring.md](../docs/08-evaluation-and-scoring.md).

- `make data` — download LongMemEval-S (not committed) and write `datasets/lme_s_100.json` (ids only).
- `make eval` — ingest → answer → judge → report → `results/summary.md`.
- `make ablate`, `make redteam`, `make eval-smoke`.
- `cache/` is gitignored; `results/` is committed and is the only source for numbers in README/slides/resume.
