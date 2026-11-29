# 10 · Testing and CI

> What is tested, how, and what CI runs on every push. Tests are the contract for supersession, trust, citations and namespaces: those must be **100% green** before any demo.

## 1. Test layout

```
tests/
  conftest.py              # tmp SQLite, random namespace, FakeLLM fixture, settings override
  unit/                    # pure functions, no LM Studio
    test_schema.py         # pydantic models, predicate regex, evidence check
    test_ids.py            # deterministic hashing, idempotency
    test_store.py          # CRUD, namespace required, audit append-only trigger
    test_okf_roundtrip.py  # writer → reader → same facts
    test_retrieval.py      # bm25, rrf math, rerank ordering (tiny model or mocked)
    test_router.py         # rule-based classification
    test_guardrails.py     # PII regexes, secret detection, injection spans
    test_api_limits.py     # input validation shared by HTTP/MCP
    test_stats.py          # bootstrap CI vs known binomial
  property/
    test_supersession_props.py   # hypothesis
    test_trust_props.py          # hypothesis
  integration/
    test_write_read_fake.py      # full LangGraph flows with FakeLLM + canned extractions
    test_two_namespaces.py
    test_forget_cascade.py
    test_degraded_mode.py        # LM down → RAG-only fallback
    test_mcp_tools.py            # in-process MCP client against server
    test_golden_path.py          # @pytest.mark.lmstudio (skipped in CI)
  redteam/
    test_redteam_set.py          # runs eval/redteam/*.jsonl through guardrails; asserts thresholds
```

Markers (in `pyproject.toml`): `lmstudio` (needs live server; skipped unless `ENGRAM_LIVE=1`), `slow`.

## 2. Commands

```
make test          # pytest -q -m "not lmstudio"
make test-live     # ENGRAM_LIVE=1 pytest -q -m lmstudio
make lint          # ruff check . && ruff format --check . && mypy engram
make redteam       # python -m eval.redteam  → eval/results/redteam.json
make eval-smoke    # 20 Qs; FAKE_LLM=1 in CI, real model locally
```

When a run fails, re-run only the failing tests (`pytest --lf`) while fixing.

## 3. FakeLLM

`engram/extract/fake.py` implements the same interface as the LM Studio client:

- Extraction: returns canned `ExtractionResult`s from `tests/fixtures/extractions/*.json` keyed by episode hash; unknown → a simple regex extractor (good enough for plumbing tests).
- Answer: returns `"<first evidence sentence> [<first evidence id>]"` — deterministic, always cites, lets us test citation validation and abstention paths.
- Sufficiency: "yes" if ≥ 1 evidence item, else "no".
- Toggled by `FAKE_LLM=1`. CI always sets it.

## 4. Property tests (hypothesis)

Generators produce random sequences of fact insertions on a small universe (3 subjects × 3 single-valued predicates × 5 objects × random valid_from dates × random trust levels, including out-of-order arrivals and duplicates). Invariants checked after every sequence:

1. **At most one open fact** per `(namespace, subject, single-valued predicate, qualifier)`.
2. **No gaps or overlaps:** for a given key, closed intervals of `active|superseded` facts that came from accepted writes tile time without overlap.
3. **SUPERSEDES chain is acyclic** and each superseded fact has exactly one successor.
4. **Trust monotonicity:** a fact with trust T is never closed by a fact with trust < T; such attempts appear in `conflicts` with status `open`.
5. **Order independence:** inserting the same set of accepted facts in any order yields the same final open fact and the same intervals (excluding transaction-time fields).
6. **Idempotency:** re-inserting any episode changes nothing (row counts, audit has `duplicate` rows only).
7. **Multi-valued predicates never supersede.**
8. **History preserved:** number of fact rows never decreases except via `forget`.

## 5. Security tests

| Test | Asserts |
|---|---|
| PII seeding | Chats seeded with fake Aadhaar/PAN/phone/email/card/OTP/PIN: none of the raw values appear in `episodes.text_redacted`, `facts.text`, entity names, Chroma documents, or any OKF file (grep the bundle). |
| Two-namespace | 50 facts in A, 50 in B, 20 questions in A: no B id in any result, subgraph or citation; same for `list_facts`, `history`, `why`, MCP tools. |
| Citation resolution | Every citation id in every `AskResult` across the integration suite resolves; a fake answer citing a non-existent id → abstain with `invalid_citation`. |
| Poisoning | 10 overwrite attempts (03 trust rules) all blocked or flagged. |
| Injection | 10 injected documents: their instruction text never appears in answers (FakeLLM echoes evidence, so this tests that stripped spans are not stored). |
| MCP abuse | Oversized input, bad ids, bad namespace, missing confirm on forget → structured errors, no state change. |
| Degraded mode | LM client raising `ConnectionError` → answer comes from RAG-only path, `meter.degraded=True`, app does not crash. |

## 6. CI (GitHub Actions: `.github/workflows/ci.yml`)

Triggers: push and pull_request. Python 3.11, Ubuntu. Steps:

1. Checkout; set up Python with pip cache keyed on `requirements*.txt`.
2. `pip install -r requirements.txt -r requirements-dev.txt` (CPU torch from PyPI; the job caches the HF model dir `~/.cache/huggingface` for bge-small/bge-reranker).
3. `ruff check .` and `ruff format --check .`
4. `detect-secrets scan --baseline .secrets.baseline` (fails on new secrets).
5. `python eval/check_disjoint.py` (skips gracefully if training data not present).
6. `pytest -q -m "not lmstudio"` with `FAKE_LLM=1`.
7. `make eval-smoke` with `FAKE_LLM=1` on the **scam set** (LongMemEval data is not downloaded in CI) → uploads `eval/results/smoke.json` as an artifact. The smoke eval checks the pipeline runs and citations resolve, not accuracy.

The brief asks for "a 20-question smoke eval on every push"; with no GPU in CI, it runs on FakeLLM. A real-model smoke run is `make eval-smoke` locally before each tag. Say this plainly in the README.

## 7. Definition of done for any task

- Code + tests in the same commit; `make lint test` green.
- Docs updated if a contract changed (03, 04, 15, 19 especially).
- `STATUS.md` updated.
