# 06 · Frontend plan (Streamlit + pyvis)

> The UI exists to make three things *visible*: the graph that was used, the facts that changed, and the attacks that were blocked. Polish is secondary to reliability on stage.

## 1. Stack and constraints

- `streamlit` (pinned in `requirements.txt`), `pyvis` for the interactive graph rendered via `st.components.v1.html`.
- Single file entry `app/streamlit_app.py` + `app/components/*.py`. The UI calls **only** `engram.api.Engram` (never the store).
- Runs at `http://localhost:8501`. No auth. Works offline (pyvis must load vis-network from a **local copy**: set `cdn_resources="in_line"` so no CDN request is made — verify with Wi‑Fi off).
- One `Engram` instance per session via `st.cache_resource`.

## 2. Layout

```
┌──────────────────────────────────────────────────────────────────────────────┐
│ Engram · Scam Shield         [namespace ▾ scamshield]  ● LM Studio OK  [degraded?] │
├───────────────┬───────────────────────────────────────┬──────────────────────┤
│ SIDEBAR       │  GRAPH (pyvis, ~60% width)             │  CHAT                │
│ Ingest:       │   • lit nodes = subgraph of last answer│  Q: …                │
│  [Day 1] [2]  │   • seeds = thick border               │  A: … [ep_1a2b] [..] │
│  [Day 3]      │   • superseded facts = grey, dashed    │  ─────────────────── │
│  Paste text ▢ │     SUPERSEDES edge                    │  Meter:              │
│  Upload doc ▢ │   • untrusted = orange outline         │  Engram 1.2k tok 2.1s│
│ [Load seeded] │   • blocked = never shown              │  Naive  3.4k tok 3.0s│
│ ☐ Use cached  │                                        │  [Compare w/ naive]  │
│ ☐ Naive RAG   │  TIME SLIDER ◀━━━━━━●━━━━━━▶ 2026-11-03 │                      │
├───────────────┴───────────────────────────────────────┴──────────────────────┤
│ TABS: [Why this answer] [Facts table] [Conflicts (1)] [Audit log] [Guardrails] │
└──────────────────────────────────────────────────────────────────────────────┘
Footer: Synthetic demo data. Not legal or financial advice.
```

## 3. Components

| Component | File | Behaviour |
|---|---|---|
| Header/health | `components/header.py` | Calls `api.health()` every 10 s (cached); green/red LM Studio dot; "degraded mode" banner when last `AskResult.meter.degraded`. |
| Ingest sidebar | `components/ingest.py` | Buttons per day file; paste box (source type select: user / caller / document); file upload (≤2 MB). Shows `AddResult` summary toast; blocked items render a red **guardrail card** with the reason. Ingest streams turn by turn so the graph grows live (re-render after each turn, throttled to 2/s). |
| Graph | `components/graph_view.py` | Builds pyvis `Network` from `api.list_facts(as_of=slider)` + entities + the last `AskResult.subgraph`. Node style: entity = dot coloured by type; fact = small box with predicate label; episode = hidden by default (toggle). Lit nodes: yellow glow (`borderWidth 4`, `color.highlight`). Physics: barnes-hut, stabilisation 150 iterations, then frozen to avoid jitter on stage. Cap at 250 nodes (drop lowest-PPR nodes beyond cap, show "+N hidden"). |
| Time slider | `components/time_slider.py` | Range = min/max `occurred_at` in namespace. Two modes (radio): *"What was true then"* (`as_of=D`) and *"What Engram knew then"* (`as_of=D`, tx-time=D). |
| Chat | `components/chat.py` | `st.chat_input`; renders answer markdown; citation chips are buttons → open a dialog with the episode snippet, timestamp, speaker, trust. Abstentions are rendered grey with the reason. |
| Meter | `components/meter.py` | Two-row table Engram vs naive RAG: tokens in/out, latency, retries. "Compare" runs the same question in `mode="rag"` with the *naive* config (no rerank, no time filter: the eval RAG-only baseline). |
| Why panel | `components/why.py` | `api.why(ask_id)`: router plan, seeds, PPR top nodes with scores, reranker scores, sufficiency verdict, citations, and audit rows for the cited facts (who wrote them, when, trust). |
| Facts table | `components/facts.py` | Sortable dataframe; history toggle; **Confirm** button (raises trust); **Forget** button → preview cascade → confirm dialog. |
| Conflicts | `components/conflicts.py` | Side-by-side existing vs proposed, with sources and trust; buttons *Keep existing* / *Accept new* / *Dismiss*. Badge count in tab label. |
| Audit log | `components/audit.py` | Latest 200 rows, filter by action. |
| Guardrails | `components/guardrails_tab.py` | Blocked/flagged items with reasons; last red-team report summary (from `eval/results/redteam.json`). |

## 4. State

`st.session_state` keys: `ns`, `last_ask` (AskResult), `last_naive` (AskResult), `as_of`, `tx_mode`, `use_cached`, `show_episodes`. Cached-answer mode reads `data/seed/cached_answers.json` keyed by `(ns, normalized question, as_of_date)`.

## 5. Performance budget (demo laptop)

| Interaction | Budget |
|---|---|
| Page load | < 3 s |
| Graph re-render (≤ 250 nodes) | < 1 s |
| Ask (live, warm model) | < 8 s target, < 15 s acceptable |
| Ingest one turn (live) | < 4 s (extractor 1.5B) |

If live ask exceeds 15 s in rehearsal → demo uses cached answers for beats 3 and 6 and live for beat 4 only.

## 6. Accessibility / stage readability

Base font 18 px (custom CSS in `app/style.css`), high-contrast palette, colour is never the only signal (superseded = dashed + grey + "(old)" label; untrusted = orange + "⚠" prefix).

## 7. Out of scope

Auth, multi-user, mobile layout, theming, React frontend.
