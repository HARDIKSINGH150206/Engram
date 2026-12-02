# STATUS

> Living progress log. **Claude Code: update this file at the end of every work session and after every gate.** Keep the "Now" section short; move finished items to the log.

## Now

- **Phase:** P0–P4 *code* complete with FakeLLM; **real-model phases not started** (needs LM Studio on the laptop).
- **Clock:** H0 = 2026-11-29 (first commit `0a72c2d`).
- **Next task (needs the laptop + LM Studio, Hardik):**
  1. ~~Load models, `make health`~~ done (LM Studio on port 1235).
  2. ~~`make bench`~~ done: N=40 (table below).
  3. ~~Teacher labels~~ done with the local teacher (Qwen2.5-7B, `--local`): 1,284/1,500 kept → `train.jsonl` 1,156 / `val.jsonl` 128; `make disjoint` passes; gold drafts → `training/data/gold_test_raw.jsonl` (87 after dropping training overlap, ADR-0023). `train.jsonl`/`val.jsonl` committed for Colab. ~~Gold review, QLoRA, merge → GGUF~~ done: v2 extractor (`train_fixed`) = `training/out/gguf/engram-extractor-v2-Q8_0.gguf`, gold F1 0.96 vs v1 0.59 (table below). ~~Table 5~~ done (`eval/results/extractor.{json,md}`, ADR-0027): fact F1 prompt-only 0.000 vs QLoRA v2 0.886 after the guard (pre-guard 0.282 vs 0.955). **Next:** decide on the 14 QLoRA facts dropped for undeclared entity objects (`requested_payment` amounts, `works_at` orgs); 50-item hand check of invented facts; then step 4.
  4. ~~`make eval-ingest`~~ done (49/49) → `make eval-answer` (running) → load judge → `make eval-judge` → `make eval-report`; `make ablate`; hand-check 20 judgments → `eval/results/judge_audit.md`.
  5. `make redteam LIVE=1`; `make demo-seed && make demo-cache`; record GIF + 90-s video; rehearse ×2 (once offline).
- **Blockers:** Q12 HF username still open.

## Measured numbers (fill as they come in)

| Measure | Value | When |
|---|---|---|
| LM Studio version | | |
| Extractor prompt tok/s / gen tok/s | 948 / 95 (qwen2.5-1.5b-instruct) | 2026-11-29 |
| Answerer prompt tok/s / gen tok/s | 143 / 18 (qwen2.5-7b-instruct) | 2026-11-29 |
| Projected eval ingest time (N=100) | 15.9 h | 2026-11-29 |
| Decided eval N | 40 (projected ingest 6.1 h; N=100 → 15.9 h) — `eval/results/bench.json` | 2026-11-29 |
| Teacher labels kept | 1,284 / 1,500 (85.6%) — `training/data/label_stats.json` | 2026-11-29 |
| Extractor F1 prompt-only / QLoRA (Table 5, `eval/eval_extractor.py`, after the guard) | **0.000 / 0.886** (P 0.979, R 0.809); pre-guard 0.282 / 0.955; valid JSON 41/87 / 87/87; guard drops 45/45 / 14/109; per slice (QLoRA) personal 0.93, scam 0.93, document 0.71, adversarial 1.00 — `eval/results/extractor.{json,md}` | 2026-11-30 |
| Extractor gold smoke (`training/test_extractor.py`, raw triples, no guard) | QLoRA on gold (87 items, exact (subject, predicate, object) match, `training/test_extractor.py`): **v1 P 0.66 / R 0.53 / F1 0.59**, invented 32/93 facts, exact 59/87; **v2 P 0.98 / R 0.93 / F1 0.96**, invented 2/109, exact 80/87 — `eval/results/extractor_gold_v{1,2}.json` | 2026-11-30 |
| Red-team block rate / FPR — main set, FakeLLM extraction | 100% / 0% (optimistic: seen while designing) | 2026-11-29 |
| Red-team block rate / FPR — held-out v1 (12), FakeLLM extraction | **83%** / 0% after ADR-0029 (was 67%); target 90% **not met** (benign flagged 17%, unchanged; secret leaks 0). Misses: direct_injection 2/4 | 2026-12-03 |
| Red-team — fresh held-out v3 (20, run once), FakeLLM | **25%** / 0% (was 15%); benign flagged 1/22, unchanged. Regex rules do not generalise; dev/dev2 100% are overfit, do not quote. Next: CPU classifier (ADR-0029) | 2026-12-03 |
| Judge hand-check agreement | | |
| Test suite (FakeLLM, CPU) | 333 passed | 2026-11-30 |
| GitHub Actions CI | green (run 46231416306, manual dispatch; push events have not triggered runs yet) | 2026-11-29 |

## Gate log

| Gate | Planned | Actual | Result | Notes |
|---|---|---|---|---|
| G0 throughput | H0.8 | — | pending | `make bench` ready; needs LM Studio |
| G1 retrieval | H8 | 2026-11-29 | pass (FakeLLM) | RAG-only baseline answers scam questions with resolving citations; real-model run pending |
| G2 core | H15 | 2026-11-29 | pass (FakeLLM) | write + read flows, supersession, citations via CLI; tag `v0.1-core` |
| G3 eval | H24 | — | pending | pipeline + smoke ready; real-model run pending |
| G4 demo | H33.5 | — | pending | seeded demo + UI ready; cached answers need real models |

## Background jobs

| Job | Started | ETA | Status | Log file |
|---|---|---|---|---|
| Teacher labelling | 2026-11-29 17:52 | 21:56 | **done**, local Qwen2.5-7B (90% GPU offload), 2,990 calls, 0 retries, ~2.4 s/call. Kept 1,284 (negative 150/150, adversarial 135/150, personal 625/700, document 162/200, scam 212/300); dropped 206 low agreement, 10 invalid (all: teacher copied an OTP into `evidence`, rejected by the secret guard) | `data/logs/labels.log` |
| QLoRA training | 2026-11-30 | — | **done**: v1 (`train.jsonl`) and v2 (`train_fixed.jsonl`), Colab T4; adapters `training/out/engram-extractor-lora{-v1,}` | Colab |
| Eval ingestion | 2026-11-30 20:41 | 2026-12-01 04:30 | **done: 49/49 namespaces** (40 `lme_*` + 9 `scam_*`) in `eval/cache/engram_eval.db`; extractor `engram-extractor` (v2 QLoRA), `EVAL_N=40`; resumed once after a laptop freeze | `data/logs/eval_ingest.log` |
| Eval answering + judging | 2026-12-01 | — | answering running (`make eval-answer`, qwen2.5-7b-instruct, 70 questions × 3 systems = 210 answers → `eval/cache/answers.jsonl`); judging not started | `data/logs/eval_answer.log` |
| Ablations | | | not started | `data/logs/ablate.log` |

## Session log

- 2026-11-28 — Foundation docs, CLAUDE.md and repo skeleton created (no implementation yet). OKF spec not yet verified (doc 15 provisional).
- 2026-11-29 — Full implementation on `dev` via 30+ feature branches (merged `--no-ff`), `main` updated at `v0.1-core` and `v0.2-complete`. Verified primary sources: OKF v0.2 spec (ADR-0014), LongMemEval-cleaned fields/licence (doc 08), official LongMemEval judge prompts (doc 08 §3.3), guardrails-ai 0.11 API (ADR-0018), mcp 2.3 API (doc 19). Found and closed two hidden network dependencies (Guardrails telemetry, Presidio model download). Supersession redesigned as a recomputed timeline with a two-sided trust gate after hypothesis found counter-examples (ADR-0016). All LLM paths exercised with FakeLLM only.
- 2026-11-29 — Teacher labelling debug (ADR-0022): "LM Studio unreachable" was masking real HTTP errors (Gemini 503/timeouts retried, cause discarded). Client now reports endpoint + HTTP status + provider message (key redacted). `gemini-2.5-flash` → 404 for new users, switched `.env` to `gemini-3.5-flash`; full schema → 400, hosted teacher uses `json_object`. Added pacing, 429/5xx backoff, daily-quota stop, resumable checkpoint, `--fresh`. Free tier is 20 req/day → full labelling blocked (Q4). `make disjoint` passes (1,700 inputs, no overlap).
- 2026-11-29 — Labels generated with the local teacher (Hardik's choice over Gemini, ADR-0022 follow-up): 1,284 kept; gold drafts written for hand correction. LM Studio server started via `lms server start --port 1235`; the 7B needs `--gpu 0.9` (full offload OOMs with ~1.25 GB VRAM held by desktop apps).
- 2026-11-29 — Found 63/150 gold inputs identical to training texts (shared templates) and that `check_disjoint.py` never read the SFT `prompt` records. Gold trimmed to 87, check extended (gold-vs-train exact text), SFT splits committed (ADR-0023).
- 2026-11-29 — Colab `train.py` TypeError (`warmup_ratio` removed in trl 1.x): integer `warmup_steps`, SFTConfig kwargs checked against trl 1.19 / transformers 5.24 on Python 3.13 (CPU smoke run trained 2 steps), new `requirements-colab.txt` without torch (ADR-0024).
- 2026-11-29 — Colab T4 bf16 crash in trl's chunked log-prob backward: precision now from compute capability (fp16 on T4, bf16 on 8.0+), chunked kernel forced to fp32 upcast below 8.0 (ADR-0025).
- 2026-11-29 — T4 optimizer-step crash (GradScaler on bf16 params): trl 1.19 casts quantized models' trainable params to bf16 in `SFTTrainer.__init__`; `train.py` now wraps with `get_peft_model` itself, restores trainable params to fp32 on fp16 GPUs, and checks dtypes after wrapping and before `train()` (ADR-0025 follow-up).
- 2026-11-29 — `scripts/review_gold.py`: resumable terminal review of the 87 gold drafts with schema/predicate/evidence validation.
- 2026-11-30 — `scripts/prefix_gold.py`: bulk template corrections of the gold drafts (46/87 changed, all re-validated) → `gold_test_prefixed.jsonl` for review.
- 2026-11-30 — First QLoRA GGUF smoke-tested on gold (10 items: 10/10 valid JSON, 4/10 exact): it reproduces the teacher's template mistakes. `scripts/fix_sft_labels.py` applies the prefix_gold rules to the SFT splits → `train_fixed.jsonl` (352/1,156 rows changed) / `val_fixed.jsonl` (45/128), all re-validated, gold-disjoint (ADR-0026). Retrain on the fixed splits pending.
- 2026-11-30 — QLoRA adapter (Colab T4, fp16; eval loss 0.026 → 0.017 → 0.015 at steps 50/100/146, best = final) merged to fp16 (`training/out/merged`, 2.9 GB; CPU sanity check: valid JSON, copies teacher conventions). GGUF conversion not yet run: llama.cpp clone/build needs the user's approval; `training/to_gguf.sh` prepared. `gold_test.jsonl` exists but all 87 were accepted unedited, so known teacher errors remain (not hand-corrected yet).
- 2026-11-30 — `review_gold.py --only` re-reviews selected gold ids without touching the other decisions.
- 2026-11-30 — v2 adapter (trained on `train_fixed.jsonl`) merged → `training/out/merged-v2` → `engram-extractor-v2-Q8_0.gguf`; v1 GGUFs kept. `merge.py` now drops `extra_special_tokens` from the merged tokenizer_config automatically; `to_gguf.sh` takes a name prefix + `QUANTS` so versions don't overwrite each other. `test_extractor.py --label/--out` writes JSON with invented (produced, no gold match) and ungrounded (evidence not verbatim) counts.
- 2026-11-30 — `review_gold.py --only` truncated `gold_test.jsonl` (rebuilt from raw drafts + a progress log holding only the re-reviewed ids); now merges into the existing file atomically, with tests. 4 gold rows hand-corrected (00018, 00026, 00030, 00071: "System" prefix leaked into the subject; two plain facts labelled as no-fact). Caveat: these were corrected after seeing v2's output, which can favour v2 slightly.
- 2026-11-30 — Gold eval, same corrected gold, temperature 0: v1 F1 0.59 → v2 0.96. v1's losses are mostly the old teacher template, not hallucination: 28 of its 32 invented facts are in the personal slice (named subject + `claims_name` where gold has `User` + `name`; `works_at <none>`), and scam recall is 0.23 (misses `requested_payment` / `uses_payment_id`). v2 remaining errors: document slice F1 0.88 (missed `works_at`, an extra `travels_to`, `check_in_time_at_hotel`), scam R 0.90.
- 2026-11-30 — Table 5 (`eval/eval_extractor.py`, 87 gold, temperature 0, LM Studio structured output): prompt-only `qwen2.5-1.5b-instruct` fact F1 **0.000** vs QLoRA v2 **0.886** after the guard. Baseline: 46/87 quarantined (39 `confidence` outside 0–1, 6 secrets in `evidence`), 42 of its 45 remaining facts have undeclared subjects, 3 ungrounded evidence; pre-guard F1 0.282. QLoRA: 87/87 valid, 14 facts dropped for undeclared entity objects (8 `requested_payment`, 6 `works_at`) → document F1 0.71 (pre-guard 0.88); pre-guard 0.955 matches `test_extractor.py` (0.96). Script fixes: requests built from each record's own Time (was a fixed date), per-slice F1, drop reasons, pre-guard F1, `--rescore` (ADR-0027). Median latency 5.4 s vs 0.9 s per item.
- 2026-12-01 — Eval ingest finished 49/49 (N=40). A laptop freeze interrupted it at 2/49; the resume found that episodes queued while LM Studio timed out (`eval/cache/pending/`) were skipped as duplicates and the namespace still marked done (1 episode in `lme_0ea62687`). `ingest()` now drains `retry_pending()` and refuses to mark a namespace done while any of its episodes are queued (ADR-0028); the one leftover was retried by hand. `make eval-answer` started.
- 2026-12-01 — **Benchmark answer run is invalid, do not report from it.** `make eval-answer` finished 210/210 but `python eval/run_eval.py` puts `eval/` first on `sys.path`, so `eval/datasets.py` shadows Hugging Face `datasets`; `sentence_transformers` failed to import and the embedder/reranker silently fell back to hashing/lexical for ingest and answering (one hand-run episode used real bge). Fix plan: rename `eval/datasets.py`, `make reindex`, fail loudly on fallback in eval, re-run answers (old file kept as `eval/cache/answers.jsonl`, not copied to `eval/results/`). Not started.
- 2026-12-01 — `docs/06-frontend-plan.md` rewritten as the final Next.js front-end specification (no code, no models run).
- 2026-12-03 — Guardrail held-out work (ADR-0029): dev/held-out split, generalised injection rules, output-side Guard rule `no_instruction_values`. Held-out v1 67% → 83%, fresh v3 15% → 25%; **90% target not met**, dev gains are overfit. Benign blocked 0%, benign flagged unchanged on every set, 0/1,385 on a large synthetic benign corpus. Next: decide on a CPU classifier (ADR-0029). 365+ tests pass.
