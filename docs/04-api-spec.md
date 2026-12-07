# 04 · API spec

> Contracts for the three surfaces: the Python API (`engram/api.py`, the only real entry point), the HTTP API (`engram/http.py`, thin FastAPI wrapper), and the CLI (`python -m engram`). The MCP surface is specified in [19-mcp-server.md](19-mcp-server.md) and maps 1:1 onto this API.

## 1. Python API (`engram/api.py`)

```python
class Engram:
    def __init__(self, settings: Settings | None = None) -> None: ...

    # ---------- write ----------
    def add(
        self,
        text: str,
        *,
        namespace: str,
        source_type: SourceType = SourceType.CHAT_USER,
        source_id: str = "manual",
        turn_index: int | None = None,
        speaker: str | None = None,
        occurred_at: datetime | None = None,  # default: now (UTC)
        trust: Trust | None = None,  # default: from source_type (03 §3)
        actor: str = "api",
    ) -> AddResult: ...

    def add_conversation(
        self,
        turns: Sequence[Turn],
        *,
        namespace: str,
        source_id: str,
        source_type_by_speaker: Mapping[str, SourceType] | None = None,
        actor: str = "api",
    ) -> list[AddResult]: ...

    def add_document(
        self,
        path_or_text: str | Path,
        *,
        namespace: str,
        source_id: str | None = None,
        chunk_tokens: int = 400,
        overlap_tokens: int = 60,
        actor: str = "api",
    ) -> list[AddResult]: ...  # documents always start UNTRUSTED

    # ---------- read ----------
    def ask(
        self,
        question: str,
        *,
        namespace: str,
        as_of: datetime | None = None,  # None = now
        mode: Literal["auto", "graph", "rag", "both", "okf"] = "auto",
        ablate: AblationFlags | None = None,  # eval only
        max_evidence_tokens: int = 2500,
    ) -> AskResult: ...

    def list_facts(
        self,
        *,
        namespace: str,
        entity: str | None = None,
        predicate: str | None = None,
        as_of: datetime | None = None,
        include_history: bool = False,
        limit: int = 100,
    ) -> list[FactView]: ...

    def history(self, fact_or_entity_id: str, *, namespace: str) -> list[FactView]: ...
    def why(
        self, ask_id: str, *, namespace: str
    ) -> WhyReport: ...  # audit + evidence for an answer

    # ---------- governance ----------
    def forget(
        self,
        target_id: str,
        *,
        namespace: str,
        confirm_token: str | None = None,
        actor: str = "api",
    ) -> ForgetPreview | ForgetResult:
        ...
        # first call (no token) → ForgetPreview{token, cascade: ids that will be removed}
        # second call with token (valid 5 min, single use) → ForgetResult

    def conflicts(self, *, namespace: str, status: str = "open") -> list[ConflictView]: ...
    def resolve_conflict(
        self,
        conflict_id: int,
        *,
        namespace: str,
        decision: Literal["kept_existing", "accepted_new", "dismissed"],
        actor: str = "ui",
    ) -> ConflictView: ...
    def confirm_fact(self, fact_id: str, *, namespace: str, actor: str = "ui") -> FactView:
        ...
        # raises trust to USER_CONFIRMED (UI button / MCP with explicit confirm)

    # ---------- ops ----------
    def stats(self, *, namespace: str) -> StatsView: ...
    def export_okf(self, *, namespace: str, out_dir: Path | None = None) -> Path: ...
    def health(self) -> HealthView: ...  # LM Studio reachable? models loaded? db ok?
```

### Result types

```python
class AddResult(BaseModel):
    episode_id: str
    status: Literal["inserted", "duplicate", "blocked", "quarantined", "queued"]
    facts_inserted: list[str] = []
    facts_superseded: list[tuple[str, str]] = []  # (new_id, old_id)
    conflicts_opened: list[int] = []
    redactions: list[str] = []  # PII types redacted
    blocked_reason: str | None = None  # guardrail message, human readable
    audit_ids: list[int] = []
    latency_ms: int


class Citation(BaseModel):
    episode_id: str
    fact_ids: list[str]
    snippet: str  # ≤ 240 chars from episode.text_redacted
    occurred_at: datetime


class Meter(BaseModel):
    tokens_in: int
    tokens_out: int
    latency_ms: int
    stages: dict[str, int]  # route, seed, expand, rerank, sufficiency, answer (ms)
    retries: int
    degraded: bool


class AskResult(BaseModel):
    ask_id: str
    answer: str
    abstained: bool
    abstain_reason: str | None = None  # "insufficient_evidence" | "invalid_citation" | "guardrail"
    citations: list[Citation]
    subgraph: SubgraphView  # node_ids, edge_ids, seed_ids — UI lights these
    plan: QueryPlan  # what the router decided
    meter: Meter
```

### Errors

All raise subclasses of `EngramError`: `NamespaceError`, `ValidationError` (input too long / bad id), `GuardrailBlocked` (only raised by strict mode; default returns `status="blocked"`), `LMUnavailable` (only when fallback also fails), `ConfirmationRequired`, `NotFound`.

### Input limits (enforced in `api.py`, shared by HTTP and MCP)

| Field | Limit |
|---|---|
| `text` (add) | 1–16,000 chars |
| `question` | 1–2,000 chars |
| `namespace` | `^[a-z0-9][a-z0-9_-]{0,63}$` |
| ids | `^(ep|en|fa|tp)_[0-9a-f]{16}$` |
| document file | ≤ 2 MB, `.txt .md .pdf` (pdf via langchain loader) |
| `limit` | 1–500 |

## 2. HTTP API (`engram/http.py`)

FastAPI, bound to `127.0.0.1:8000` only (`python -m engram.http` refuses non-loopback hosts; `source_type=manual` is rejected so trust can't be raised over HTTP) (`ENGRAM_HTTP_HOST` cannot be `0.0.0.0` unless `ENGRAM_ALLOW_REMOTE=1`, which is never set in this project). No auth (single-user, local; auth is cut).

| Method | Path | Body / query | Returns |
|---|---|---|---|
| GET | `/health` | — | `HealthView` |
| POST | `/v1/{ns}/add` | `{text, source_type?, source_id?, speaker?, occurred_at?}` | `AddResult` |
| POST | `/v1/{ns}/documents` | `{text, source_id?}` (JSON; multipart would need `python-multipart`, not pinned) | `list[AddResult]` |
| POST | `/v1/{ns}/ask` | `{question, as_of?, mode?}` | `AskResult` |
| GET | `/v1/{ns}/facts` | `entity?, predicate?, as_of?, include_history?, limit?` | `list[FactView]` |
| GET | `/v1/{ns}/history/{id}` | — | `list[FactView]` |
| GET | `/v1/{ns}/why/{ask_id}` | — | `WhyReport` |
| POST | `/v1/{ns}/forget` | `{target_id, confirm_token?}` | `ForgetPreview` or `ForgetResult` |
| GET | `/v1/{ns}/conflicts` | `status?` | `list[ConflictView]` |
| POST | `/v1/{ns}/conflicts/{id}` | `{decision}` | `ConflictView` |
| GET | `/v1/{ns}/stats` | — | `StatsView` |

**Web UI read endpoints** (`engram/webapi.py`, ADR-0035). `make api` serves `engram.webapi:app`, which is the app above plus these read-only routes and a CORS rule for the Vite dev/preview servers (`localhost`/`127.0.0.1` on ports 5173 and 4173 only). Everything goes through `engram.api.Engram`.

| Method | Path | Body / query | Returns |
|---|---|---|---|
| GET | `/v1/meta` | — | `{mode: "live" \| "offline", answer_model, cached_answers}` (`offline` = `FAKE_LLM=1`) |
| GET | `/v1/{ns}/graph` | — | `{nodes, links}` from `graph_snapshot` (node attributes as in the NetworkX view; datetimes ISO-8601) |
| GET | `/v1/{ns}/entities` | — | `list[Entity]` (JSON) |
| GET | `/v1/{ns}/episodes/{id}` | — | `Episode` (JSON, redacted text only) |
| GET | `/v1/{ns}/audit` | `limit?` (1–500) | `list[AuditRow]` |
| GET | `/v1/{ns}/notes` | — | `list[{path, text}]`: the namespace's OKF Markdown files, paths relative to the bundle (404 if not exported) |
| GET | `/v1/{ns}/cached` | — | cached real-model answers for the namespace from `data/seed/cached_answers.json` |

Error mapping: `ValidationError → 422`, `NotFound → 404`, `ConfirmationRequired → 409`, `LMUnavailable → 503`, `NamespaceError → 400`. Request body size capped at 64 KB (except documents, 2 MB).

## 3. CLI (`python -m engram …`, implemented with Typer)

```
python -m engram health
python -m engram ingest  --ns scamshield --file data/scam_chats/day1.jsonl [--source-type chat_other]
python -m engram ask     --ns scamshield "What has the caller asked so far?" [--as-of 2026-11-02] [--mode both]
python -m engram facts   --ns scamshield [--entity Caller] [--history]
python -m engram forget  --ns scamshield fa_0123456789abcdef [--yes]
python -m engram export-okf --ns scamshield --out okf_bundle/scamshield
python -m engram reindex --ns scamshield        # rebuild Chroma + BM25 from SQLite
python -m engram topics  --ns scamshield        # recompute community detection
python -m engram seed-demo                      # load data/seed into the scamshield namespace
```

Every Makefile target is a one-liner over these commands (see [DEVELOPMENT.md](DEVELOPMENT.md)), so Windows users without `make` can run them directly.

## 4. Conversation input format (JSONL)

Used by `data/scam_chats/*.jsonl`, eval loaders and `ingest --file`:

```json
{"session_id": "scam_d1", "turn_index": 0, "speaker": "caller", "occurred_at": "2026-11-01T10:02:00+05:30", "text": "Hello sir, I am calling from XYZ Bank fraud department..."}
{"session_id": "scam_d1", "turn_index": 1, "speaker": "user",   "occurred_at": "2026-11-01T10:02:40+05:30", "text": "Which branch?"}
```

Speaker → source type mapping for Scam Shield: `user → chat_user`, `caller → chat_other` (UNTRUSTED), `assistant → chat_assistant`.

## 5. Versioning

The HTTP API is prefixed `/v1`. The MCP tool names are stable; argument additions must be optional. Breaking changes require an ADR.
