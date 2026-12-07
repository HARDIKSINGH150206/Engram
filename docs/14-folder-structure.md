# 14 · Folder structure

> Where everything lives. Extends the brief's suggested layout. Files marked ** exist in the initial zip with a docstring pointing to the doc that specifies them; files marked ** do not exist yet.

```
engram/                              # repo root
├── CLAUDE.md                        # instructions for Claude Code (read first)
├── README.md                        # public README (outline in docs/12 §2)
├── LICENSE                          # MIT
├── Makefile                         # every target is a python -m one-liner
├── pyproject.toml                   # project metadata, ruff/mypy/pytest config
├── requirements.in / .txt           # runtime deps (txt = pinned lock, uv-generated)
├── requirements-dev.in / .txt       # pytest, hypothesis, ruff, mypy, pre-commit, detect-secrets
├── requirements-train.in / .txt     # QLoRA stack (local GPU, full lock)
├── requirements-colab.txt           # same pins minus torch (Colab)
├── .python-version                  # 3.11
├── .env.example                     # every setting, safe placeholders
├── .gitignore
├── .pre-commit-config.yaml
├── .secrets.baseline                #  detect-secrets baseline at H0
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
│   ├── __main__.py                  # Typer CLI (docs/04 §3)            
│   ├── config.py                    # pydantic-settings Settings         
│   ├── api.py                       # Engram class: add/ask/forget/...   
│   ├── http.py                      # FastAPI wrapper, 127.0.0.1 only    
│   ├── mcp_server.py                # MCP stdio server (docs/19)         
│   ├── audit.py                     # append-only audit writer/reader    
│   ├── models.py                    # API result types (AddResult, AskResult, …)
│   ├── errors.py                    # EngramError hierarchy (docs/04 §1)
│   ├── extract/
│   │   ├── lmstudio.py              # OpenAI-compatible client, retries  
│   │   ├── extractor.py             # prompt-only + fine-tuned modes     
│   │   ├── prompts.py               # extractor / answer / router prompts
│   │   ├── fake.py                  # FakeLLM for tests/CI
│   │   └── rules.py                 # deterministic rule extractor (FakeLLM / offline)
│   ├── graph/
│   │   ├── schema.py                # pydantic models (docs/03 §5)       
│   │   ├── predicates.py            # cardinality table (docs/03 §4)     
│   │   ├── ids.py                   # deterministic ids (docs/03 §2)     
│   │   ├── store.py                 # SQLite DDL + CRUD + NetworkX view  
│   │   ├── supersede.py             # supersession (docs/17)             
│   │   ├── trust.py                 # trust gate                          
│   │   ├── resolve.py               # entity resolution                   
│   │   └── topics.py                # community detection                 
│   ├── okf/
│   │   ├── format.py                # front matter, slugs, links (OKF v0.2)
│   │   ├── writer.py                # OKF bundle writer (docs/15)
│   │   └── reader.py                # OKF bundle reader                   
│   ├── retrieve/
│   │   ├── bm25.py  dense.py  rerank.py  fusion.py  corpus.py  indexes.py
│   │   ├── graph_walk.py            # entity link + PPR + time filter     
│   │   └── router.py                # QueryPlan                           
│   ├── agent/
│   │   ├── state.py                 # LangGraph state TypedDicts
│   │   ├── write_graph.py           # write pipeline (docs/17)
│   │   ├── read_graph.py            # read pipeline (docs/16)
│   │   └── citations.py             # shared citation validator (all systems)
│   ├── baselines/                   # rag_only.py, okf_only.py (ADR-0020)
│   └── guardrails/
│       ├── pii.py                   # Presidio + Indian regexes + secrets 
│       ├── injection.py             # instruction-span detection/strip    
│       ├── poisoning.py             # trust/poisoning rules               
│       └── rails.py                 # Guardrails AI Guard wiring          
│
├── app/
│   ├── streamlit_app.py             # Streamlit fallback demo UI          
│   └── components/                  #  one file per panel
│
├── web/                             # web UI: Vite + React + TS + Tailwind (ADR-0035)
│   ├── src/styles/theme.css         # design tokens (the only place colours/radii/motion live)
│   ├── src/landing/                 # marketing landing page (/)
│   ├── src/app/                     # Obsidian-style app (/app): shell, views/, store
│   ├── src/lib/                     # data layer (API → snapshot fallback), pure helpers + tests
│   ├── public/demo/snapshot.json    # offline snapshot (make web-snapshot), committed
│   └── scripts/screenshots.mjs      # README screenshots → docs/screenshots/
│
├── training/
│   ├── README.md                    # how to run labelling + QLoRA        
│   ├── gen_inputs.py  make_labels.py  train.py  merge.py               
│   ├── qlora_extractor.ipynb        #  Colab notebook wrapping train.py
│   ├── predicate_map.yaml           # predicate synonyms → core vocabulary
│   └── data/                        # gold_test.jsonl (+ small sample) only
│
├── eval/
│   ├── README.md
│   ├── run_eval.py                  # orchestrates ingest/answer/judge/report 
│   ├── sample_questions.py          # stratified LongMemEval-S sample     
│   ├── check_disjoint.py            # training vs eval overlap check      
│   ├── stats.py                     # bootstrap CIs                       
│   ├── judge_prompts.py             # (to create, copied from LongMemEval with source link)
│   ├── systems/                     # okf_only.py, rag_only.py, engram_sys.py 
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
│   ├── bench_lmstudio.py            # throughput gate (docs/07 H0.8)      
│   ├── gen_scam_chats.py            # 
│   └── overnight.sh                 # sequences background jobs           
└── tests/                           # see docs/10 §1
```

## Module dependency rule

```
app/, engram/mcp_server.py, engram/http.py, engram/webapi.py, eval/  ──►  engram/api.py  ──►  agent/  ──►  extract/ graph/ okf/ retrieve/ guardrails/
                                                                              graph/store.py is the only module that opens SQLite
```

No upward imports (e.g. `graph/` must not import `agent/`). `eval/systems/rag_only.py` and `okf_only.py` may import `retrieve/` and `okf/reader.py` directly because they are baselines, not Engram.
