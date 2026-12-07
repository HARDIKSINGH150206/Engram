# eval/

Benchmark: OKF-only vs RAG-only vs Engram on a LongMemEval-S subset + ~30 Scam Shield questions, with ablations and 95% bootstrap CIs. Full spec: [docs/08-evaluation-and-scoring.md](../docs/08-evaluation-and-scoring.md).

- `make data` — download LongMemEval-S (not committed) and write `datasets/lme_s_100.json` (ids only).
- `make eval` — ingest → reindex (real bge) → answer → judge → report → `results/summary.md`.
- Live runs use `strict_backends`: if the bge embedder or reranker cannot load (or a dense query fails), `run_eval.py` and `make ablate` exit 2 with an error instead of falling back to hashing / lexical scoring. Cached answers are keyed by backends, so answers from other backends are never reused.
- `make ablate`, `make redteam`, `make eval-smoke`.
- `cache/` is gitignored; `results/` is committed and is the only source for numbers in README/slides/resume.
