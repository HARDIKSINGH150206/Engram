# 14 · Folder structure

> Where everything lives. Extends the brief's suggested layout. Files marked *(stub)* exist in the initial zip with a docstring pointing to the doc that specifies them; files marked *(to create)* do not exist yet.

```
engram/                              # repo root
├── CLAUDE.md                        # instructions for Claude Code (read first)
├── README.md                        # public README (outline in docs/12 §2)
├── LICENSE                          # MIT
├── Makefile                         # every target is a python -m one-liner
├── pyproject.toml                   # project metadata, ruff/mypy/pytest config
├── requirements.in / .txt           # runtime deps (txt = pinned lock, uv-generated)
├── requirements-dev.in / .txt       # pytest, hypothesis, ruff, mypy, pre-commit, detect-secrets
├── requirements-train.in / .txt     # QLoRA stack (Colab / local GPU)
├── .python-version                  # 3.11
├── .env.example                     # every setting, safe placeholders
├── .gitignore
├── .pre-commit-config.yaml
├── .secrets.baseline                # (to create) detect-secrets baseline at H0
├── .github/workflows/ci.yml         # lint, tests, smoke eval (FakeLLM)
├── .claude/commands/                # project slash commands for Claude Code
│
├── docs/                            # ← foundation; see docs/README.md for the index
│   ├── README.md                    # index + reading order
│   ├── 01-problem-and-novelty.md … 19-mcp-server.md
│   ├── ARCHITECTURE.md  AUDIT.md  DECISIONS.md  DEVELOPMENT.md
│   ├── GLOSSARY.md  PHASES.md  PRD.md  STATUS.md
│   ├── adr/                         # one file per architecture decision record
│   └── images/                      # architecture.mmd (+ exported PNG), demo.gif
│
├── engram/                          # the library
│   ├── __init__.py
│   ├── __main__.py                  # Typer CLI (docs/04 §3)            (stub)
│   ├── config.py                    # pydantic-settings Settings         (stub)
│   ├── api.py                       # Engram class: add/ask/forget/...   (stub)
│   ├── http.py                      # FastAPI wrapper, 127.0.0.1 only    (stub)
│   ├── mcp_server.py                # MCP stdio server (docs/19)         (stub)
│   ├── audit.py                     # append-only audit writer/reader    (stub)
│   ├── models.py                    # API result types (AddResult, AskResult, …)
│   ├── errors.py                    # EngramError hierarchy (docs/04 §1)
│   ├── extract/
│   │   ├── lmstudio.py              # OpenAI-compatible client, retries  (stub)
│   │   ├── extractor.py             # prompt-only + fine-tuned modes     (stub)
│   │   ├── prompts.py               # extractor / answer / router prompts(stub)
│   │   └── fake.py                  # FakeLLM for tests/CI               (stub)
│   ├── graph/
│   │   ├── schema.py                # pydantic models (docs/03 §5)       (stub)
│   │   ├── predicates.py            # cardinality table (docs/03 §4)     (stub)
│   │   ├── ids.py                   # deterministic ids (docs/03 §2)     (stub)
│   │   ├── store.py                 # SQLite DDL + CRUD + NetworkX view  (stub)
│   │   ├── supersede.py             # supersession (docs/17)             (stub)
│   │   ├── trust.py                 # trust gate                          (stub)
│   │   ├── resolve.py               # entity resolution                   (stub)
│   │   └── topics.py                # community detection                 (stub)
│   ├── okf/
│   │   ├── writer.py                # OKF bundle writer (docs/15)         (stub)
│   │   └── reader.py                # OKF bundle reader                   (stub)
│   ├── retrieve/
│   │   ├── bm25.py  dense.py  rerank.py  fusion.py                       (stubs)
│   │   ├── graph_walk.py            # entity link + PPR + time filter     (stub)
│   │   └── router.py                # QueryPlan                           (stub)
│   ├── agent/
│   │   ├── state.py                 # LangGraph state TypedDicts          (stub)
│   │   ├── write_graph.py           # write pipeline (docs/17)            (stub)
│   │   └── read_graph.py            # read pipeline (docs/16)             (stub)
│   └── guardrails/
│       ├── pii.py                   # Presidio + Indian regexes + secrets (stub)
│       ├── injection.py             # instruction-span detection/strip    (stub)
│       ├── poisoning.py             # trust/poisoning rules               (stub)
│       └── rails.py                 # Guardrails AI Guard wiring          (stub)
│
├── app/
│   ├── streamlit_app.py             # UI entry (docs/06)                  (stub)
│   └── components/                  # (to create) one file per panel
│
├── training/
│   ├── README.md                    # how to run labelling + QLoRA        
│   ├── gen_inputs.py  make_labels.py  train.py  merge.py               (stubs)
│   ├── qlora_extractor.ipynb        # (to create) Colab notebook wrapping train.py
│   ├── predicate_map.yaml           # predicate synonyms → core vocabulary
│   └── data/                        # gold_test.jsonl (+ small sample) only
│
├── eval/
│   ├── README.md
│   ├── run_eval.py                  # orchestrates ingest/answer/judge/report (stub)
│   ├── sample_questions.py          # stratified LongMemEval-S sample     (stub)
│   ├── check_disjoint.py            # training vs eval overlap check      (stub)
│   ├── stats.py                     # bootstrap CIs                       (stub)
│   ├── judge_prompts.py             # (to create, copied from LongMemEval with source link)
│   ├── systems/                     # okf_only.py, rag_only.py, engram_sys.py (stubs)
│   ├── datasets/                    # lme_s_100.json (ids), scam_30.json
│   ├── redteam/                     # adversarial.jsonl, benign.jsonl (25 + 25)
│   ├── cache/                       # gitignored
│   └── results/                     # summary.md, *.json (committed)
│
├── data/
│   ├── scam_chats/                  # synthetic day1–3, poison.txt, variants/
│   ├── seed/                        # seeded demo snapshot + cached answers
│   ├── engram.db  chroma/  logs/    # gitignored runtime state
│
├── okf_bundle/                      # OKF export; only scamshield/ sample committed
├── scripts/
│   ├── bench_lmstudio.py            # throughput gate (docs/07 H0.8)      (stub)
│   ├── gen_scam_chats.py            # (to create)
│   └── overnight.sh                 # sequences background jobs           (stub)
└── tests/                           # see docs/10 §1
```

## Module dependency rule

```
app/, engram/mcp_server.py, engram/http.py, eval/  ──►  engram/api.py  ──►  agent/  ──►  extract/ graph/ okf/ retrieve/ guardrails/
                                                                              graph/store.py is the only module that opens SQLite
```

No upward imports (e.g. `graph/` must not import `agent/`). `eval/systems/rag_only.py` and `okf_only.py` may import `retrieve/` and `okf/reader.py` directly because they are baselines, not Engram.
