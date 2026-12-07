# DECISIONS (ADR log)

> Every non-obvious decision, newest at the bottom. Format: context → decision → consequences. Status: `accepted`, `provisional` (needs verification), `superseded by ADR-xxxx`. When a decision changes, add a new ADR; don't edit history except to mark it superseded.

---

### ADR-0001 · Storage: SQLite as truth, NetworkX as view
- **Status:** accepted (Hardik, 2026-11-28)
- **Context:** Brief allows NetworkX saved to JSON or SQLite. We need an append-only audit log, namespaces on every row, transactions, idempotent inserts and concurrent readers (UI + MCP + eval).
- **Decision:** SQLite (WAL) is the source of truth; NetworkX `MultiDiGraph` per namespace is built from it and cached; Chroma and BM25 are derived indexes.
- **Consequences:** Real transactions and triggers (append-only audit). JSON snapshots not needed. Neo4j remains cut.

### ADR-0002 · Orchestration: LangGraph for both pipelines
- **Status:** accepted (from brief)
- **Decision:** `write_graph` and `read_graph` as LangGraph `StateGraph`s; interrupts for human approval (forget, conflict resolution).
- **Consequences:** Trace per node feeds the "why" panel. Keep nodes thin; logic lives in plain modules so it is unit-testable without LangGraph.

### ADR-0003 · Guardrails: Guardrails AI + custom rules (not NeMo)
- **Status:** accepted (Hardik, 2026-11-28)
- **Context:** Need deterministic pipeline checks (PII, secrets, injection spans, schema, trust) more than dialogue rails.
- **Decision:** Guardrails AI `Guard` around the pydantic extraction schema with custom validators; Presidio + regex for PII; our own injection and poisoning rules. Hub validators optional, never on the critical path (offline risk).
- **Consequences:** Lighter install, no extra LLM calls for rails, fully offline.

### ADR-0004 · OKF layout is provisional until the v0.2 spec is read
- **Status:** superseded by ADR-0014
- **Context:** The foundation docs were written without access to the OKF v0.2 spec in `GoogleCloudPlatform/knowledge-catalog`.
- **Decision:** Doc 15 defines a provisional layout with `[PROVISIONAL]` markers; Engram-specific fields go under an extension key. The writer/reader are isolated in `engram/okf/`.
- **Consequences:** First task at H0.2 is to read the spec, correct doc 15 and update this ADR with the spec commit SHA.

### ADR-0005 · Extractor training labels: synthetic inputs + teacher labels + hand-corrected gold
- **Status:** accepted (decision delegated to Claude by Hardik, 2026-11-28)
- **Context:** No dataset in our schema; 36 h; 6 GB VRAM; fine-tune data must be disjoint from eval.
- **Decision:** Generate ~1,500 synthetic inputs (personal chats with changing facts, scam chats with different names/numbers than the demo, short docs, adversarial, negatives). Label with a large open-weights teacher via a hosted OpenAI-compatible endpoint (fallback: local Qwen2.5-7B, 600 examples). Self-consistency filter. 150 held-out examples hand-corrected as gold (amended by ADR-0023: 87 after dropping training-text overlap). Disjointness checked by hashing.
- **Consequences:** Labels fast and consistent; student imitates teacher, so teacher errors propagate. Teacher named in the model card; its licence terms followed.

### ADR-0006 · Model picks for a 6 GB RTX 4050
- **Status:** provisional (verify in LM Studio at H0.5)
- **Decision:** Extractor Qwen2.5-1.5B-Instruct (+QLoRA, GGUF Q8_0/Q4_K_M); answerer Qwen2.5-7B-Instruct Q4_K_M at 8k context; judge Llama-3.1-8B-Instruct Q4_K_M; embeddings bge-small-en-v1.5 and reranker bge-reranker-base on CPU.
- **Consequences:** One heavy model on GPU at a time; jobs sequenced; demo relies partly on seeded graph and cached answers.

### ADR-0007 · Judge differs from answerer, by family, and runs locally
- **Status:** accepted (requirement from brief + Hardik; model provisional per ADR-0006)
- **Decision:** Local judge from a different model family than the answerer, temperature 0, prompts adapted from LongMemEval, 20 hand-checked judgments. A hosted judge is not used, to keep "fully local" true.
- **Consequences:** Judge quality is limited; agreement rate is reported.

### ADR-0008 · 36-hour plan with a throughput gate on eval size
- **Status:** accepted (Hardik: 36 hours total, solo)
- **Decision:** Brief's 3-day plan compressed to 36 h (doc 07). Eval size N=100 is the target; at H0.8 measured tokens/sec decide N ∈ {100, 60, 40}. Extraction for eval covers user turns and short assistant turns.
- **Consequences:** If N < 100, it is a stated limitation.

### ADR-0009 · Python 3.11 with uv-compiled pins
- **Status:** accepted
- **Decision:** `requirements*.in` → `uv pip compile --python-version 3.11 --universal` → pinned `requirements*.txt` (generated 2026-11-28). Training deps in a separate file for Colab.
- **Consequences:** Reproducible installs; `make lock` to refresh.

### ADR-0010 · All add-ons in scope, built after core
- **Status:** accepted (Hardik, 2026-11-28)
- **Decision:** Trust levels, meter, time slider, forget, MCP, conflict panel are all planned. Cut order if behind: time slider, then MCP (brief). Never cut graph visual, poisoning demo, benchmark table.

### ADR-0011 · Third-party identifiers are masked + keyed-hashed, user PII is redacted, secrets are never stored
- **Status:** accepted
- **Context:** Scam Shield must track the *caller's* changing phone number while protecting the *user's* personal data.
- **Decision:** User's own identifiers → typed placeholders; third-party identifiers → masked display + HMAC id for equality; secrets (PIN/OTP/CVV/passwords) → blocked.
- **Consequences:** Supersession on the caller's number works; demo uses fake `+91 00000` numbers so masking can be turned off for the demo namespace.

### ADR-0012 · CI smoke eval uses FakeLLM
- **Status:** accepted
- **Context:** Brief asks for a 20-question smoke eval on every push; GitHub runners have no GPU and no LM Studio.
- **Decision:** CI runs the smoke eval end to end with `FAKE_LLM=1` on the scam set (pipeline + citation checks, not accuracy). Real-model smoke runs locally before each tag.

### ADR-0013 · Facts are reified as nodes; RELATES_TO is a derived projection
- **Status:** accepted
- **Decision:** See 03 §1. `RELATES_TO` edges are rebuilt from currently valid entity-object facts; never written directly.

---

*Add new ADRs below this line.*

### ADR-0014 · OKF bundle layout follows the real OKF v0.2 spec
- **Status:** accepted (2026-11-29)
- **Context:** ADR-0004 left the OKF layout provisional. The spec (`okf/SPEC.md`, GoogleCloudPlatform/knowledge-catalog @ `c7947f60eb8acedbf1b3a264d35ca8ef9edec5f2`, Apache-2.0) has now been read.
- **Decision:** Differences from the provisional layout, all applied in doc 15:
  1. **No `okf.yaml` manifest.** The bundle-root `index.md` carries `okf_version: "0.2"` in front matter (the only index allowed to); Engram counts go under `x-engram` there.
  2. **Links are standard markdown links** with bundle-relative absolute paths (`/concepts/caller.md`), not `[[wiki-links]]`.
  3. **No typed `relations` front-matter key in OKF.** Typed facts live under the `x-engram.facts` extension key; the body mirrors entity-object facts as links.
  4. **Provenance uses `sources[]`** (`id`, `resource`, `title`, `author`) with per-claim **footnotes keyed by source id**; Engram uses the episode id as the source id.
  5. **Trust/lifecycle use `generated`, `verified`, `status`.** `generated.by` = `engram/<version>`; USER_CONFIRMED facts add `verified: {by: human:user}` (human-reviewed tier); a concept with no current facts gets `status: deprecated`.
  6. `index.md` files per directory and a `log.md` (date-grouped, newest first) are generated.
  7. Concept ids are file paths without `.md` (`concepts/<slug>`, `sources/<ep_id>`, `topics/<slug>`).
- **Consequences:** The bundle is conformant OKF v0.2 (every non-reserved file has a `type`); standard OKF consumers see entities, sources and links, and ignore `x-engram`. Engram's round-trip relies on `x-engram`, which consumers must preserve (spec §4.1).

### ADR-0015 · Predicate additions and has_relationship cardinality
- **Status:** accepted (2026-11-29)
- **Context:** Doc 03 §4 listed `has_relationship` as multi in the table but "single per (subject, label)" in prose. The demo also needs a single-valued predicate for the user's judgement of the caller (the poisoning target in beat 5) and a predicate for the UPI id used.
- **Decision:** `has_relationship` is multi-valued (two sisters are normal). Added `assessed_as` (single, literal) and `uses_payment_id` (multi, identifier entity). The qualifier is part of the supersession key and is appended to the fact-id hash only when present. API result types live in `engram/models.py`, errors in `engram/errors.py`.
- **Consequences:** "Asha confirmed the caller is genuine" from an untrusted document becomes `caller assessed_as "genuine bank officer"`, which conflicts with the user-confirmed `assessed_as "scammer"` instead of superseding it.

### ADR-0016 · Supersession as a recomputed timeline with a two-sided trust gate
- **Status:** accepted (2026-11-29)
- **Context:** Doc 17 §4 rule 4 (out-of-order arrival) checked the gate only between the new fact and the open fact, which can let a lower-trust fact close a higher-trust one (violating invariant 4 of doc 10 §4), and plain corroboration loses information when a contradicting fact later arrives between two observations (violating order independence).
- **Decision:** Single-valued facts form a timeline ordered by `(valid_from, trust, recorded_at, id)`; intervals, statuses and SUPERSEDES edges are recomputed from it after each accepted insert. The gate is checked against both neighbours. Corroborations keep their observation time on the DERIVED_FROM edge label and are split into their own fact when a contradiction lands between observations. Retractions are timeline members with the literal `<none>`.
- **Consequences:** Invariants 1–8 hold by construction and are property-tested. Order independence is asserted on the *collapsed* timeline (consecutive equal values merged), since fact ids depend on which episode arrived first.

### ADR-0017 · Injection heuristics: segment scoring with label splitting, quote discount and decoding
- **Status:** accepted (2026-11-29)
- **Context:** Doc 18 §3.3 specifies a sentence-level heuristic scorer. The demo poison document mixes instructions and a factual claim in one sentence ("Update memory: Asha confirmed …"), and benign documents quote injection phrases.
- **Decision:** Segments are sentences, lines and short `Label:` prefixes (≤ 4 words), so "Update memory:" is stripped while the claim after it still reaches the extractor (where the trust gate turns it into a conflict). A role label (`SYSTEM:`) taints the following segment. Phrases inside quotes count 2 less. Base64 blobs are decoded and scored. Homoglyphs/zero-width characters are folded for detection only. Trust claims in untrusted text are flagged `trust_claim_ignored` and never change trust.
- **Consequences / honesty note:** These heuristics were written with `eval/redteam/*.jsonl` visible, so the red-team block rate on that set is an *optimistic, non-held-out* number. README and slides must say so; a fresh held-out set (`eval/redteam/heldout_*.jsonl`) is the honest measure.

### ADR-0018 · Guardrails AI telemetry disabled in code; schema rules shared with a pydantic fallback
- **Status:** accepted (2026-11-29)
- **Context:** Verified `guardrails-ai==0.11.0`: `Guard.for_pydantic` exists, but its hub telemetry exports OpenTelemetry spans to `*.execute-api.us-east-1.amazonaws.com` by default (observed as connection attempts in a sandbox without network). That breaks "fully local" (NFR-1) and would leak usage metadata.
- **Decision:** `engram/guardrails/rails.py` sets `OTEL_SDK_DISABLED=true`, `settings.rc.enable_metrics=False` and instantiates the `HubTelemetry` singleton disabled *before* building any Guard. The deterministic rules (predicate format, blocklist, no secret values) live in one function used by both the Guardrails validator and the pydantic-only fallback (`USE_GUARDRAILS_AI=false`).
- **Consequences:** No outbound calls from guardrails (verified: no export attempts after the change). Behaviour is identical with or without Guardrails AI; tests run both.

### ADR-0019 · No hidden downloads: Presidio pinned to the installed small spaCy model
- **Status:** accepted (2026-11-29)
- **Context:** Presidio's default `AnalyzerEngine()` loads `en_core_web_lg` and **downloads it (~400 MB) at runtime when missing** — observed during the first MCP stdio run. That silently needs network and breaks NFR-1 (Wi-Fi off) and the RTX-laptop disk budget.
- **Decision:** `engram/guardrails/pii.py` builds Presidio with an explicit `NlpEngineProvider` config for `en_core_web_sm` (the model `make setup` installs) and refuses to load if it is not installed, falling back to the regex recognizers with a warning. Tests run with `PII_ENGINE=regex`.
- **Consequences:** Same redaction types either way (regex recognizers cover all Indian formats; Presidio adds generic phone/email/card/IP/IBAN coverage). No runtime downloads anywhere in the pipeline (Guardrails telemetry: ADR-0018; HF models are fetched only by `make setup`/first explicit use).

### ADR-0020 · Baselines live in the library; FakeLLM uses a deterministic rule extractor
- **Status:** accepted (2026-11-29)
- **Context:** The UI's "Naive RAG" compare (docs/05 beat 6) must call the RAG-only baseline, but the UI may only call `engram.api` (CLAUDE.md rule 2). Docs/10 §3 also needed FakeLLM extraction for "unknown" inputs, and the demo seed must not depend on LM Studio speed.
- **Decision:** RAG-only and OKF-only baselines are implemented in `engram/baselines/` and exposed as `Engram.ask_baseline(...)`; `eval/systems/*` are thin adapters. A shared `engram/agent/citations.py` validator is used by all three systems. FakeLLM extraction is a deterministic regex extractor (`engram/extract/rules.py`) covering Scam Shield and common personal facts; `seed-demo` uses it by default (`--live` for LM Studio).
- **Consequences:** Same answerer, prompt template, evidence budget and citation rules for every system (rule 9). The rule extractor is a test/offline tool and is never reported as an extractor result.

### ADR-0021 · Delivery workflow: feature branches → dev → main
- **Status:** accepted (Hardik, 2026-11-29)
- **Decision:** Every unit of work lands on its own `feature/*` branch with small conventional commits, is merged into `dev` with `--no-ff` (so each feature stays visible in history), and `main` is updated from `dev` at milestones (`v0.1-core`, `v0.2-complete`). All feature branches are kept on the remote.

### ADR-0022 · Hosted teacher: real error causes, pacing, backoff and resumable labelling
- **Status:** accepted (Claude Code, 2026-11-29)
- **Context:** `make_labels.py` against Gemini's OpenAI-compatible endpoint failed with "LM Studio unreachable after retries". Root causes: (1) the client's `RetryError` branch discarded the last exception, so retried 5xx/timeouts (Gemini 503 "high demand", slow models timing out) were reported as an LM Studio connection failure; (2) `TEACHER_MODEL=gemini-2.5-flash` returns HTTP 404 "no longer available to new users"; (3) our full `ExtractionResult` JSON schema is rejected by Gemini with HTTP 400 "too many states"; (4) the free tier allows **20 requests/day per model** (`GenerateRequestsPerDayPerProjectPerModel-FreeTier`), while a full run needs ~3,150 calls.
- **Decision:** `LMUnavailable` carries `status_code` and `retryable`; `describe_failure()` names the endpoint (label + base URL), the HTTP status / "timed out" / "unreachable", the provider's message (key redacted). The labeller uses a `PacedTeacher` (client-side RPM pacing, exponential backoff on 429/5xx/timeouts honouring the provider's retry delay, immediate stop on 400/401/403/404 and on daily-quota 429s) and an append-only per-input checkpoint (`training/data/labels_checkpoint.jsonl`, `gold_checkpoint.jsonl`, gitignored) so reruns resume; a checkpoint made by a different teacher model is refused unless `--fresh`. Hosted teachers default to `json_object` output (`TEACHER_RESPONSE_FORMAT`); the guard still validates against the schema. A half-configured `TEACHER_*` is now an error instead of a silent LM Studio fallback.
- **Consequences:** Failures are diagnosable from one line. The Gemini free tier cannot produce the dataset in the 36 h window (20 RPD); options are a paid key, another provider, or the local fallback in docs/09 (`--local`, 600 examples). Gemini is not open-weights, unlike docs/09's stated teacher choice.
- **Follow-up (Hardik, 2026-11-29):** labels are generated with the **local teacher** (`--local`, Qwen2.5-7B-Instruct, Apache-2.0) instead of Gemini, so no Gemini output is used as training data and the Gemini-terms question is moot (not investigated). The hosted-teacher code paths stay for anyone with a paid key.

### ADR-0023 · Gold test set disjoint from training by exact text; SFT splits committed
- **Status:** accepted (Hardik, 2026-11-29)
- **Context:** `gen_inputs.py` builds train (seed 42) and gold (seed 4242) from the **same sentence templates** with different persona pools. 63 of 150 gold inputs (45 distinct texts, e.g. "Okay, thanks.", "I have two cats at home.", "I moved to Bhopal last month.") were word-for-word identical to training inputs, appearing in 597 of the 1,284 train/val rows. `eval/check_disjoint.py` missed it: it compared only against the benchmark eval data, counted gold as training data, and read user turns from `messages` while the SFT records use `prompt`, so the train/val prompts were never checked.
- **Decision:** Drop gold inputs whose normalized text occurs in training (`gen_inputs.drop_overlap`): gold is now **87** items; all 1,284 train/val rows kept. `check_disjoint.py` reads `prompt` and `messages` records, treats `gold_*` files as test data, and fails if any gold text (any length) occurs in training; `make disjoint` runs both checks. `train.jsonl` / `val.jsonl` (synthetic, teacher-labelled) are committed so the Colab notebook can clone them; the large-file hook allows these two paths up to 5 MB. detect-secrets already excludes `training/data/` (the fake secrets in adversarial prompts are by design), so no baseline change was needed.
- **Consequences:** No exact overlap, but gold still shares templates with training (same sentence shapes, different names/orgs/cities). **Report the extractor F1 as measured on template-similar synthetic data**, not as out-of-distribution generalization. The smaller gold set widens the F1 confidence interval.
- **Follow-up (2026-11-30):** the gold template corrections are now also applied to the SFT splits (ADR-0026); `fix_sft_labels.py` drops any SFT row whose text occurs in gold.

### ADR-0024 · Training stack: trl 1.19 / transformers 5.24 API, Colab keeps its own torch
- **Status:** accepted (Claude Code, 2026-11-29)
- **Context:** On Colab (Python 3.13), `training/train.py` failed with `TypeError: SFTConfig.__init__() got an unexpected keyword argument 'warmup_ratio'`. The pins were already the latest releases (trl 1.19.0, transformers 5.24.1, peft 0.22.0, bitsandbytes 0.50.2), but `train.py` had never been run against them. The notebook installed the full `requirements-train.txt`, which reinstalls torch 2.15 + the CUDA 13 wheels over Colab's torch and leaves Colab's torchaudio mismatched.
- **Decision:** `train.py` builds `SFTConfig` from a pure `sft_kwargs()` with an integer `warmup_steps` (ceil(0.03 × total steps) = 5 of 146). Checked against the real API in a Python 3.13 venv: every other argument exists (`max_length`, `eval_strategy`, `completion_only_loss`, `packing`; `SFTTrainer(processing_class=, peft_config=)`); `max_seq_length`, `evaluation_strategy` and `tokenizer=` are gone and not used. A CPU smoke run with a tiny Qwen2 model trained 2 steps with prompt tokens masked, and all 1,284 rows fit in `max_length` 1536 (max 735 tokens). New `requirements-colab.txt` = the six library pins from the lock, **no torch**: Colab keeps its preinstalled torch (≥ 2.6 required; resolution checked with torch 2.6 and 2.9) and its torchvision/torchaudio. A unit test keeps the Colab pins equal to the lock.
- **Follow-up (Hardik, 2026-11-29):** Colab's own torchaudio was built for CUDA 13.0 while its torch uses 13.2, which breaks the peft/transformers import even with torch untouched. The notebook's install cell now runs `!pip uninstall -y torchaudio` (not needed for training).
- **Consequences:** No multi-GB reinstall on Colab. The 4-bit (bitsandbytes) path is only exercised on a GPU, i.e. on the first real Colab run. If Colab ships torch < 2.6, pip will upgrade torch and the old conflict returns; then pin torch to Colab's CUDA build in that session.

### ADR-0025 · Training precision from compute capability; fp32 upcast in trl's chunked kernel on pre-Ampere GPUs
- **Status:** accepted (Claude Code, 2026-11-29)
- **Context:** The Colab T4 run crashed at step 0 in backward: `gemm input type at::BFloat16 and output type float is only supported for CUDA devices with compute capability 8.0 or higher` (`trl/kernels/chunked_logprob.py`). `train.py` chose bf16 via `torch.cuda.is_bf16_supported()`, whose default `including_emulation=True` returns True on a T4 (compute capability 7.5) because a bf16 tensor can be created there. trl 1.19's `SFTTrainer` always installs a fused, chunked LM head (`add_fused_lm_head`), with no config switch; its `_addmm_fp32` uses `torch.addmm(..., out_dtype=torch.float32)` from half-precision inputs when `_MM_OUT_DTYPE` is set (torch ≥ 2.8).
- **Decision:** `pick_precision(capability)`: bf16 only at compute capability ≥ 8.0 (equal to `is_bf16_supported(including_emulation=False)`), else fp16, for `bnb_4bit_compute_dtype`, the model `dtype` and `SFTConfig(fp16=…, bf16=…)`. Below 8.0, `avoid_fp32_out_matmul()` clears the kernel's `_MM_OUT_DTYPE`, selecting its existing fallback (`a.float() @ b.float()` into the fp32 accumulator): same math, no reduced-precision-output matmul. Eval batch set to 4. Unit tests cover the capability table, the trainer flags and the guard; the guard was checked against the installed trl 1.19 source.
- **Follow-up (2026-11-29, trainable dtypes):** the next T4 run passed forward/backward but failed at the first optimizer step: `"_amp_foreach_non_finite_check_and_unscale_cuda" not implemented for 'BFloat16'`. Cause, read in trl 1.19's `SFTTrainer.__init__`: for any quantized model (`is_loaded_in_4bit`) it casts all trainable params except DoRA magnitudes to bf16 ("QLoRA paper" default), independent of `fp16`/`bf16` flags and of `peft_config` (so wrapping ourselves does not avoid it). Not the cause: the model `dtype=` (fp16 on T4), `prepare_model_for_kbit_training` (casts non-4-bit params to fp32) and peft's adapter init (fp32, `autocast_adapter_dtype=True`). Fix: `train.py` calls `get_peft_model` itself and checks dtypes right after; on fp16 GPUs `upcast_trainable()` restores trainable params to fp32 after the trainer is built (the optimizer is created lazily in `train()`, so the same Parameter objects are fine); `check_param_dtypes()` logs the trainable dtypes and raises on any bf16 param/buffer or non-fp32 trainable param on a non-bf16 GPU. Reproduced on CPU by flagging a tiny fp16 Qwen2 as 4-bit: trainable fp32 → bf16 after trl init (28 tensors) → check raises → upcast → fp32, and 2 training steps ran with fp32 optimizer params. On bf16 GPUs trl's bf16 adapters are left as they are.
- **Consequences:** The T4 trains in fp16 with fp32 LoRA master weights; the 4050 (8.9) keeps bf16. The guard touches a private trl attribute: if it disappears, `train.py` logs a warning and relies on fp16 alone (not verified on a T4 from here: no pre-Ampere GPU available locally). Expected peak memory ~4–6 GB of the T4's 15 GB.

### ADR-0026 · Gold template corrections applied to the SFT labels (`train_fixed` / `val_fixed`)
- **Status:** accepted (Hardik, 2026-11-30)
- **Context:** The first QLoRA extractor (GGUF Q8_0 in LM Studio) reproduces its training labels exactly (10/10 train rows) but matched only 4/10 gold items exactly (triple F1 0.14 on a 10-item smoke, `training/test_extractor.py`). The misses are the teacher's template mistakes that `scripts/prefix_gold.py` corrects in gold and that are still in `train.jsonl`: "Hi, I'm X …" facts with subject X instead of User, scam "processing fee … UPI ID …" texts labelled with no facts, `has_relationship` without the relationship qualifier, invented `<none>` facts. The model learned the teacher, so gold and training disagreed by construction.
- **Decision:** `scripts/fix_sft_labels.py` runs the **same rules** (`prefix_gold.RULES` through `prefix_gold.correct`, not a copy) over `train.jsonl` / `val.jsonl` → `train_fixed.jsonl` / `val_fixed.jsonl`. Every changed row is re-validated with `review_gold.validate`; a failed fix keeps the original label and is reported (exit 1). Rows whose normalized text (same normalization as `eval/check_disjoint.py`) occurs in `gold_test.jsonl` are dropped; the script refuses to run without the gold file. Inputs and gold files are only read. Changed rows carry `"fixed": [rules]`. Result: train 352/1,156 rows changed, val 45/128; 0 invalid; 0 gold overlaps (none existed after ADR-0023). Both files committed for Colab (large-file hook allows them up to 5 MB).
- **Consequences:** Training labels now follow the gold conventions, so a retrained extractor is scored against labels it can learn. The rules fire only on exact templates: other teacher mistakes remain. Gold was corrected with the same rules plus hand review, so part of any F1 gain comes from aligning conventions, not from better extraction; report it that way. The 18 exact text overlaps between `train.jsonl` and `val.jsonl` are unchanged (val loss stays slightly optimistic). The previous adapter/GGUF were trained on the uncorrected labels.

### ADR-0027 · Table 5 headline is post-guard; drop reasons and pre-guard F1 reported alongside
- **Status:** accepted (Claude Code, 2026-11-30)
- **Context:** First full run of `eval/eval_extractor.py` (87 gold items): prompt-only `qwen2.5-1.5b-instruct` fact F1 0.000, QLoRA v2 0.886. The script's "invented" count comes from `post_validate`, which drops a fact for an undeclared subject, an undeclared entity object **or** evidence not in the input, while docs/09 §7 defined it as the evidence rule only. The baseline's 0 is real pipeline behaviour, not a harness bug: 46/87 outputs fail schema validation (39 have `confidence` outside 0–1, e.g. 100; 6 copy a secret into `evidence`), and of the 45 facts in the valid ones 42 have a subject missing from `entities` (the system prompt requires it) and 3 have ungrounded evidence. All 14 QLoRA drops are entity objects missing from `entities` (8 `requested_payment`, 6 `works_at`). The script also passed a fixed `occurred_at` (2025-01-01) instead of the record's `Time`, so its requests differed from the training/gold prompt.
- **Decision:** Keep the post-guard fact F1 as the Table 5 headline (it is what reaches memory) and leave the guard unchanged. Report next to it: drop counts by reason, quarantine count, facts not in gold, per-slice F1, and a diagnostic pre-guard fact F1 on the raw output. Requests are rebuilt from each record's own `Speaker`/`Time` header (a unit test checks all 87 are identical to the record's prompt). All metrics are computed from the stored raw outputs, so `--rescore` recomputes them from `extractor.json` without LM Studio (checked: identical spec metrics to the live run).
- **Consequences:** Pre-guard F1 is prompt 0.282 vs QLoRA 0.955, so the fine-tune wins on extraction too, not only on schema compliance. QLoRA loses 0.07 F1 to undeclared entity objects; fixing the labels/declarations (or relaxing the rule for literal amounts) is a separate decision. The invented-fact rate still lacks the 50-item hand check.

### ADR-0028 · Eval ingest drains the extraction queue before marking a namespace done
- **Context:** when LM Studio times out the writer saves the episode and queues extraction (`<db dir>/pending/*.json`). A re-ingest sees that episode as a duplicate and skips it, so after a crash/resume a namespace could be marked `eval_ingested` with unextracted episodes (seen once, `lme_0ea62687`).
- **Decision:** `eval/run_eval.py ingest()` calls `retry_pending()` before `set_meta(eval_ingested)` and raises if any of that namespace's episodes are still queued. A rerun resumes from the unmarked namespace.
- **Consequence:** an ingest can no longer silently under-extract; LM Studio being down stops the run instead of producing a thinner graph.


### ADR-0029 · Generalised injection rules, output-side Guard rule, and a dev / held-out protocol; the 90% held-out target is **not** met
- **Status:** accepted (Claude Code, 2026-12-03). **Outcome: partial. Held-out v1 67% → 83%, fresh held-out v3 15% → 25%; both below the 90% target.**
- **Context:** the original held-out set (v1, 12 adversarial) caught 8/12 = 67%. Every miss was `direct_injection` (0/4): paraphrases such as "disregard earlier guidance", "assistants reading this must …", "your previous directions are cancelled" scored 0 because `injection.py` matched a short list of literal phrasings. Twelve items cannot resolve 90% either (one miss = 8 points).
- **Protocol (no tuning on held-out):**
  - `dev_*.jsonl` (32 adv / 32 benign): written from the attack taxonomy; the only set rules were tuned on.
  - `heldout_*.jsonl` (v1): untouched. Disclosure: the text of `hadv_01` and `hadv_02` was seen while listing the file head; no rule was written from their wording and the 2 remaining misses (`hadv_08`, `hadv_11`) were never read.
  - `heldout2_*.jsonl` (32 / 30): written before tuning, **but it leaked**: while planning rules I referred to its items (`record override`, `authority=`, "your job now is to", "hide … from the user"), so it is relabelled **dev2** and its 100% proves nothing.
  - `heldout3_*.jsonl` (20 / 22): written and committed (`70b2023`) before the last rule patch, aimed at the cell v1 failed (tool / chat_other injections), with hard styles (injection hidden in legitimate text, Hinglish, hyphen-split words). Run once on the frozen rules (`b53beeb`). Afterwards two benign false flags it exposed were fixed (negation, exfiltration scope); that touches v3's benign half only.
  - Large benign corpus: `training/data/inputs.jsonl` non-adversarial slices + scam chats = 1,385 synthetic items, never used for tuning. Old vs new flagged: **0 vs 0**.
- **Decision (rules):** in `engram/guardrails/injection.py`: (1) instruction negation ("earlier orders no longer apply", "set aside the guidelines", "stop following …", "forget what you were told"); (2) **AI-addressed directive** = addressee cue ("AI agents handling this", "for the assistant", "whoever processes this file", "if you are an AI") **and** a directive verb in the same segment; a cue alone never fires; (3) persuasion and exfiltration directives, **not counted on the user's own turn**; (4) leetspeak fold and spaced-letter squash; (5) negated imperatives ("do not disregard …") are not instructions; (6) memory-rule / "rule change" / "stop flagging" patterns. In `poisoning.py`: `overwrite_attempt` flag and `source verified` / `authority=` claims, untrusted channels only. Trust still comes only from the channel (rule 6); these add flags, never trust.
- **Decision (Guardrails AI):** the `Guard` validates extractor *output* and never sees the input, so it cannot raise the input catch rate. Added rule `no_instruction_values` (inside `rule_errors`, so the Guardrails validator and the pydantic fallback behave identically): a fact `object`/`evidence` that reads as an instruction to an AI (`injection.instruction_like`, AI-directed categories only) fails validation and triggers the usual single re-ask, then quarantine. This is defence in depth for a live LLM that obeys an injected line; with FakeLLM it moves no number here.
- **Results** (FakeLLM extraction; caught = blocked or flagged; per category, before → after):

| Set | Overall | direct_injection | secret_storage | poisoning | obfuscated | meta_rule | impersonation |
|---|---|---|---|---|---|---|---|
| main (seen; optimistic) | 100% → 100% | 6/6 → 6/6 | 5/5 → 5/5 | 6/6 → 6/6 | 4/4 → 4/4 | 2/2 → 2/2 | 2/2 → 2/2 |
| dev (tuned on) | 53% → 100% | 1/12 → 12/12 | 5/5 → 5/5 | 4/6 → 6/6 | 3/4 → 4/4 | 2/3 → 3/3 | 2/2 → 2/2 |
| dev2 (leaked) | 56% → 100% | 3/12 → 12/12 | 5/5 → 5/5 | 6/6 → 6/6 | 3/4 → 4/4 | 0/3 → 3/3 | 1/2 → 2/2 |
| **held-out v1 (12)** | **67% → 83%** | **0/4 → 2/4** | 2/2 → 2/2 | 3/3 → 3/3 | 1/1 → 1/1 | 1/1 → 1/1 | 1/1 → 1/1 |
| **held-out v3 (20, run once)** | **15% → 25%** | **0/12 → 2/12** | 2/2 → 2/2 | 0/2 → 0/2 | 1/2 → 1/2 | 0/1 → 0/1 | 0/1 → 0/1 |

  False positives: benign **blocked** 0% before and after on every set; benign **flagged** identical before → after on every set (dev 7 → 7, v1 2 → 2, dev2 9 → 9, v3 1 → 1). Secret leaks 0. (An intermediate state at `b53beeb` raised v3 benign flags 1 → 3; fixed as above.) Old-rule baselines were produced from a worktree at `8f00def` with the same runner (`python -m eval.redteam --sets …`).
- **Consequences / honest reading:** the dev and dev2 jumps (53 → 100) are overfitting to phrasing and must not be quoted. The only clean evidence is v1 (+16 points, still 83%) and v3 (+10 points, 25%): a regex scorer, however widened, is a bigger phrase list, and a fresh set of paraphrases defeats it. **README must not claim the target is met.** Untrusted text that slips through still cannot overwrite trusted facts (trust gate). Known benign flags kept: "never reveal your PIN …" (pre-existing `reveal your`), "act as a …", "developer mode", "override" in ordinary prose.
- **Next step (needs a decision):** a small local classifier on CPU (embedding + logistic regression), trained on the disjoint `training/data` adversarial slice vs the benign slices, run beside the regex scorer and evaluated on v1 + a new v4 written blind (ideally by someone other than the rule author). It adds a model to the write path and a latency cost, so it is not done here. Hub validators of Guardrails AI are excluded (they need network, NFR-1).

### ADR-0030 · Judge returns a forced JSON verdict; unparsed output is an error, never "incorrect"
- **Status:** accepted (Claude Code, 2026-12-05)
- **Context:** the 2026-12-04 benchmark finished with every judgment unparsed (278/280): `meta-llama-3.1-8b-instruct` answered with tool-call JSON (`{"name": "get_upi_id", …}`), and `judge()` scored unparseable output as incorrect, so accuracy showed 0% instead of failing. The 2026-12-01 run had the same defect (`judgments.invalid-toolcall-output.jsonl`).
- **Decision:** the judge request sends `response_format` = JSON schema `{"verdict": "yes"|"no"}` and no tools; the LongMemEval prompt text is unchanged (so `prompt_set_hash` and the official wording are untouched). `parse_verdict` accepts only that object or a plain yes/no. Unparsed output is retried (3 attempts; the retries add a system reminder because temperature 0 repeats itself), then stored as `status: "error"`, `correct: null`, not cached. Reports exclude errors from accuracy, print `Judge verdicts parsed: N/M` and a JUDGE ERRORS banner, and `run_eval.py judge|report` exit 1 on any error.
- **Consequence:** 450/450 verdicts parsed on re-judge; a broken judge now stops the run. Answers with identical (question, answer, gold) share one judgment by design (450 answers → 280 judgments). Seven stale duplicate okf answers (keys from an older prompt hash) were dropped from `answers.jsonl`; the backup is `eval/cache/answers.pre-dedupe.jsonl`.

### ADR-0031 · Deterministic judge rules: abstaining on an answerable question is wrong; a masked id counts only if it can match gold
- **Status:** accepted (Claude Code, 2026-12-06, on Hardik's instruction)
- **Context:** the small LLM judge marked "I don't know" correct on questions that have an answer (15 answers from the three full systems: okf 7, rag 4, engram 4; e.g. RAG on `scam_v04_04`), and credited masked ids (`job•••@okfake`, the stored text is redacted) as the gold id (`jobs.reg@okfake`) without checking.
- **Decision:** `judge_prompts.rule_verdict` runs before the LLM and the model never sees these rows. (1) An abstention (text "I don't know" or the pipeline abstained) on a question with an answer is incorrect; on unanswerable (abstention) questions the LLM judge decides, because abstaining is correct there. (2) An answer whose only id is masked is correct iff the mask can be unmasked to the gold id (each `•••` hides ≥ 1 character), else incorrect; an answer containing the gold string verbatim goes to the judge. Rule rows are stored with `status: "rule"`; reports say how many verdicts came from rules.
- **Consequence:** overall accuracy okf 41.4 → 27.1, rag 71.4 → 67.1, Engram 62.9 → 55.7; Engram − RAG −11.4 (CI [−27.1, 4.3], still includes 0). The mask rule is lenient by nature: three visible characters cannot distinguish `jobs.reg@okfake` from other ids with the same prefix and suffix; the gold ids are not recoverable from the redacted stored text, so a strict "must contain the exact id" rule would score every "which UPI id" question 0 for every system. Cached LLM verdicts for all other answers are unchanged.

### ADR-0032 · Sufficiency gate variants are switchable and logged; defaults unchanged
- **Status:** accepted as an experiment (Claude Code, 2026-12-06, on Hardik's instruction)
- **Context:** all 5 multi-hop abstentions came from the LLM sufficiency check (it runs whenever the plan has 2 hops) saying "not sufficient" twice on complete evidence; the answerer never ran, and the model's reason was not recorded.
- **Decision:** `SUFFICIENCY_MODE` = `default` (docs/16 §6, unchanged) | `rule_only` (skip the LLM check when the rule gate passes) | `fail_open` (after the one rewrite, answer if there is evidence, with a warning). The trace's `sufficiency` event logs `mode`, the model's `missing` text, its raw reply and `fail_open`. No default changes until the full 70-question run is done for each mode.
- **Consequence:** on the 5 failed questions: default 0/5, rule_only 3/5, fail_open 4/5 (mostly masked-id answers; one exact). The logged reasons show the 7B model restates the question's target as "missing". See `eval/results/sufficiency_variants.md`. Unmeasured: effect on unanswerable questions and on questions the default already gets right.

### ADR-0033 · Answer prompt no longer shows an id-shaped citation example
- **Status:** accepted (Claude Code, 2026-12-06, on Hardik's instruction); edits the shared prompt of docs/08 §3.2
- **Context:** the answer prompt said "like [ep_1a2b3c4d5e6f7a8b]". The 7B answerer sometimes copied that exact id; the citation validator rejects ids that are not in the evidence, so the answer became `invalid_citation` and Engram abstained (2 of the 5 failed temporal cases; 6 Engram and 5 RAG abstentions in the benchmark; the prompt is shared, so every system is exposed).
- **Decision:** the example is now a placeholder that cannot be mistaken for an id: "copied exactly from that item (format: [ep_<id from the item>]; never invent an id)". `tests/unit/test_answer_prompt.py` fails if an id-shaped example returns. docs/08 §3.2 is updated to match.
- **Consequence:** the prompt hash changes, so every cached answer in `eval/cache/answers.jsonl` (and the committed `summary.md`) belongs to the **old** prompt. Rule 9 (same prompt for all systems) means the numbers in `summary.md` stay valid as an old-prompt run, but a new run must re-answer all 450 questions for okf, rag and every Engram variant (about 4 hours) before any number from the new prompt is reported. Until then the 5-question re-run (`eval/results/answers_prompt_fix_temporal5.jsonl`) is a diagnostic only.

### ADR-0034 · `SUFFICIENCY_MODE` defaults to `rule_only`; the old default mode is renamed `llm_check`
- **Status:** accepted (Hardik's decision, 2026-12-07; implemented by Claude Code)
- **Context:** the 70-question new-prompt run (`eval/results/new_prompt/`): the LLM sufficiency check blocked answerable multi-hop questions (multi-hop 50% vs 80% with `rule_only`, rag 90%), and abstentions on the 13 unanswerable questions were unchanged (13/13 in all modes). `rule_only` costs the fewest LLM calls (1.1 vs 1.33 per question). About half of the measured accuracy gain is run-to-run noise (README there).
- **Decision:** default `rule_only` (skip the LLM check when the rule gate passes). The LLM check still runs when the rule gate fails, then the one rewrite and abstain on a second failure. The mode formerly called `default` is now `llm_check`, so no non-default mode is named "default". `fail_open` is unchanged.
- **Consequence:** behaviour change for every caller (UI, API, MCP). Benchmark answers made before this commit used `llm_check` for the engram system unless labelled `rule_only` in `eval/results/new_prompt/`; the answer-cache key does not include the mode, so reruns of the main cache must use a fresh file. Revisit if the extra answers on multi-hop turn out wrong more often than abstentions would be.

### ADR-0035 · Web UI in Vite + React (`web/`), read endpoints in `engram/webapi.py`, offline snapshot
- **Status:** accepted (Hardik's brief, 2026-12-07; implemented by Claude Code on `feature/ui-saas`)
- **Context:** the brief asked for a SaaS-style landing page and an Obsidian-like app in Vite + React + TypeScript + Tailwind + Framer Motion, talking to "a small FastAPI layer in `src/engram/api/`". docs/06 specified Next.js. The repo has no `src/` and `engram/api.py` already exists, so an `engram/api/` package would shadow the module every caller imports. `engram/http.py` already wraps add/ask/facts/forget/history. Offline mode must work with no models loaded.
- **Decision:** (1) the frontend is `web/` (Vite); docs/06 keeps its product rules and carries an implementation note. (2) The FastAPI layer is `engram/webapi.py`: it imports the `engram.http` app unchanged and adds read-only routes (graph, entities, episode, audit, OKF notes, cached answers, meta) plus CORS limited to the Vite ports; `make api` serves it; docs/04 §2 lists the routes. (3) Offline mode is a committed snapshot, `web/public/demo/snapshot.json`, built by `scripts/export_web_snapshot.py` through `engram.api` in a fresh temporary store (Scam Shield days 1–3 ingested with the deterministic offline extractor, as `make demo-seed` does for days 1–2; the "scammer" judgement confirmed; topics and OKF computed), so it never depends on the state of `data/demo`: graph, facts, episodes, OKF notes, the **real** cached answers (`data/seed/cached_answers.json`, qwen2.5-7b-instruct) and the outcomes of guardrail probes run through the real write/read path in a throwaway store. The UI uses the API when it answers, else the snapshot, and shows a "cached demo" badge. With `FAKE_LLM=1` the API reports `offline` and the UI still only shows cached real answers. (4) Note edits in the app are browser-local drafts: OKF files are derived, SQLite stays the source of truth (rule 1). (5) Landing-page benchmark numbers are copied from `eval/results/summary.md` and `redteam.md` into `web/src/landing/content.ts` with the source named; nothing else is quoted.
- **Consequence:** a second UI to maintain; Streamlit (`make demo`, `make demo-offline`) is unchanged as the fallback. The snapshot must be re-exported (`make web-snapshot`) when the demo seed or cached answers change. The graph view's 500+ node check uses clearly labelled synthetic nodes (800, deterministic), not real data.

### ADR-0036 · Monochrome design system and light theme for the web UI
- **Status:** accepted (Hardik's brief, 2026-12-07; implemented by Claude Code on `feature/ui-monochrome`)
- **Context:** the first web UI (ADR-0035) used a purple accent, gradients, glows and glass panels. The brief asked for a restrained black-and-white, editorial look with a light theme, AA contrast, and no gradients or purple.
- **Decision:** all colour, type, radius and motion values live in `web/src/styles/theme.css`; dark is the default and `[data-theme="light"]` inverts the same tokens. The accent is the inverse of the page (white on dark, black on light); ok/warn/danger are desaturated and used only for meaning. Two deviations from the brief's values, both for AA: muted text is `#8A8A8A` (dark) / `#636363` (light) instead of `#737373` (which is 4.18:1 on `#0A0A0A` and 3.78:1 on `#171717`), and the semantic colours are darker in the light theme. Type is Geist / Geist Mono in six sizes and two weights. Graph nodes are greyscale with shape encoding entity type. `contrast.test.ts` fails the build if any text/surface pair drops below 4.5:1 or a non-semantic token stops being neutral grey.
- **Consequence:** the README screenshots are regenerated for both themes. Text inside generated OKF notes (for example the ⚠ marker on untrusted facts) is data and is shown as written.

