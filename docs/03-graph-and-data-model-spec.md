# 03 · Graph and data model spec

> Single source of truth for node/edge types, field names, IDs, SQLite DDL and pydantic models. `engram/graph/schema.py` and `engram/graph/store.py` must match this file exactly. Change this file first, then code, then log in `DECISIONS.md`.

## 1. Graph schema (from the brief)

| Element | Kind | Purpose |
|---|---|---|
| `Entity` | Node | A person, place, organization, tool or concept |
| `Fact` | Node | One atomic statement with `valid_from`, `valid_to`, `confidence`, `trust` |
| `Episode` | Node | The raw source turn or document chunk |
| `Topic` | Node | A cluster of related entities found by community detection |
| `MENTIONS` | Edge | Episode → Entity |
| `ABOUT` | Edge | Fact → Entity (role: `subject` or `object`) |
| `RELATES_TO` | Edge | Entity → Entity, with a label such as `lives_in` (derived from currently valid facts) |
| `SUPERSEDES` | Edge | New Fact → old Fact it replaces |
| `DERIVED_FROM` | Edge | Fact → source Episode (gives citations for free) |
| `IN_TOPIC` | Edge | Entity → Topic (added by Engram; needed to materialize Topic membership) |

Why facts are nodes (not just edges): a fact needs its own time validity, trust, confidence, provenance and history chain. Reifying it as a node lets `SUPERSEDES` and `DERIVED_FROM` hang off it. `RELATES_TO` is a convenience projection of the *currently valid* entity-to-entity facts so PPR can walk entity space quickly; it is rebuilt from facts and never edited directly.

## 2. Identifiers

| Kind | Format | Derivation | Notes |
|---|---|---|---|
| Episode | `ep_` + 16 hex | `sha256(namespace ‖ "\x1f" ‖ source_id ‖ "\x1f" ‖ turn_index ‖ "\x1f" ‖ normalized_text)[:16]` | Deterministic → idempotent ingestion. |
| Entity | `en_` + 16 hex | `sha256(namespace ‖ type ‖ canonical_name_lower)[:16]` | Aliases do not change the id. Merges keep the older id and record `merged_into`. |
| Fact | `fa_` + 16 hex | `sha256(namespace ‖ subject_id ‖ predicate ‖ object_key ‖ episode_id [‖ qualifier])[:16]` | Same statement from a *different* episode is a different fact node (corroboration); see §6. The qualifier is appended only when present (it is part of the fact key). |
| Topic | `tp_` + 16 hex | `sha256(namespace ‖ sorted member ids)[:16]` | Recomputed by batch job. |
| Edge | `ed_` + 16 hex | `sha256(type ‖ src ‖ dst ‖ label)[:16]` | |
| Audit | integer autoincrement | | Append-only. |

`object_key` = object entity id if the object is an entity, else `"lit:" + normalized literal`.

## 3. Enumerations

```python
class EntityType(StrEnum):
    PERSON = "person"
    ORG = "org"
    PLACE = "place"
    TOOL = "tool"
    CONCEPT = "concept"
    IDENTIFIER = "identifier"  # phone, account, URL, UPI id (already redacted/hashed if PII)
    EVENT = "event"
    OTHER = "other"


class Trust(IntEnum):  # ordering matters: higher wins
    UNTRUSTED = 1  # ingested documents, forwarded messages, tool results, third-party claims
    INFERRED = 2  # extracted from the user's own chat turns
    USER_CONFIRMED = 3  # user explicitly confirmed in UI / via MCP with confirm=true


class SourceType(StrEnum):
    CHAT_USER = "chat_user"
    CHAT_ASSISTANT = "chat_assistant"
    CHAT_OTHER = "chat_other"  # e.g. the scammer
    DOCUMENT = "document"
    TOOL = "tool"
    MANUAL = "manual"


class FactStatus(StrEnum):
    ACTIVE = "active"
    SUPERSEDED = "superseded"
    CONFLICTED = "conflicted"
    FORGOTTEN = "forgotten"  # tombstone only; content wiped
```

Default trust by source: `chat_user → INFERRED`, `chat_assistant → INFERRED` (but never supersedes user facts — see 17), `chat_other → UNTRUSTED`, `document → UNTRUSTED`, `tool → UNTRUSTED`, `manual → USER_CONFIRMED`.

## 4. Predicate vocabulary

Extraction uses a **closed core vocabulary + open tail**. Core predicates have known cardinality, which is what makes supersession decidable. Unknown predicates are allowed (snake_case, ≤ 40 chars) and default to multi-valued.

| Predicate | Cardinality | Object | Example |
|---|---|---|---|
| `name` / `claims_name` | single | literal | caller claims_name "Rahul Verma" |
| `claims_affiliation` | single | entity(org) | caller claims_affiliation "XYZ Bank (fictional)" |
| `phone_number` | single | entity(identifier) | caller phone_number +91-90000-00001 (fictional) |
| `email` | single | entity(identifier) | |
| `lives_in` | single | entity(place) | user lives_in Pune |
| `works_at` | single | entity(org) | |
| `job_title` | single | literal | |
| `owns` | multi | entity | user owns "Honda City" |
| `likes` / `dislikes` / `prefers` | multi | any | user prefers "aisle seat" |
| `asked_for` | multi | literal | caller asked_for "OTP" |
| `requested_payment` | multi | literal | caller requested_payment "₹4,999 via UPI" |
| `threatened` | multi | literal | caller threatened "account freeze" |
| `promised` | multi | literal | |
| `has_relationship` | multi | entity(person) + label | user has_relationship(sister) Priya |
| `scheduled` | multi | entity(event) + time | |
| `status` | single | literal | order status "shipped" |
| `assessed_as` | single | literal | caller assessed_as "scammer" (the user's judgement; the poisoning demo's target) |
| `uses_payment_id` | multi | entity(identifier) | caller uses_payment_id kyc.verify@okfake |
| `count_of:<thing>` | single | number | user count_of:bikes 3 (knowledge-update questions love these) |
| `occurred_at` | single | datetime | event occurred_at … |

Cardinality table lives in `engram/graph/predicates.py` and is the only place to change it. The qualifier (e.g. the relationship label) is part of the supersession key `(subject, predicate, qualifier)`. `has_relationship` stays **multi-valued** as in the table (a user can have two sisters; ADR-0015).

Retractions use the literal object `"<none>"` (17 §4): stored as a fact that closes its predecessor and is never retrieved as an answer.

## 5. Pydantic models (normative)

```python
class Entity(BaseModel):
    id: str
    namespace: str
    name: str  # canonical display name (post-redaction)
    type: EntityType
    aliases: list[str] = []
    description: str | None = None
    created_at: datetime
    updated_at: datetime
    merged_into: str | None = None


class Fact(BaseModel):
    id: str
    namespace: str
    subject_id: str
    predicate: str  # snake_case
    object_id: str | None = None  # entity object
    object_literal: str | None = None  # literal object (exactly one of object_id/object_literal)
    qualifier: str | None = None  # e.g. relationship label
    text: str  # canonical sentence: "Caller claims to be from XYZ Bank."
    valid_from: datetime  # event time (from episode timestamp or stated time)
    valid_to: datetime | None = None  # None = currently valid
    recorded_at: datetime  # transaction time (when Engram learned it)
    confidence: float = Field(ge=0, le=1)
    trust: Trust
    status: FactStatus = FactStatus.ACTIVE
    episode_id: str  # DERIVED_FROM
    extractor: str  # "qlora-v1" | "prompt-v1" | "manual"


class Episode(BaseModel):
    id: str
    namespace: str
    source_type: SourceType
    source_id: str  # session id / file name
    turn_index: int | None
    speaker: str | None  # "user" | "assistant" | "caller" | doc author
    text_redacted: str  # what we store
    text_hash: str  # sha256 of normalized ORIGINAL text (never store original if PII found)
    occurred_at: datetime  # conversation/document timestamp
    ingested_at: datetime
    trust: Trust
    pii_found: list[str] = []  # entity types redacted, e.g. ["PHONE_NUMBER", "IN_PAN"]
    injection_flags: list[str] = []


class Topic(BaseModel):
    id: str
    namespace: str
    label: str
    member_ids: list[str]
    computed_at: datetime


# Extractor output contract (what the LLM must produce; ids are assigned later)
class ExtractedEntity(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    type: EntityType
    aliases: list[str] = Field(default_factory=list, max_length=5)


class ExtractedFact(BaseModel):
    subject: str  # must equal an ExtractedEntity.name
    predicate: constr(pattern=r"^[a-z][a-z0-9_:]{1,39}$")
    object: str  # entity name or literal
    object_is_entity: bool
    qualifier: str | None = None
    valid_from: str | None = (
        None  # ISO date if the text states one, else null (episode time is used)
    )
    confidence: float = Field(ge=0, le=1)
    evidence: str = Field(max_length=300)  # verbatim span from the input


class ExtractionResult(BaseModel):
    entities: list[ExtractedEntity] = Field(max_length=30)
    facts: list[ExtractedFact] = Field(max_length=40)
```

Post-validation rules (beyond pydantic): every `subject` and entity-`object` must appear in `entities`; `evidence` must be a substring of the input after whitespace normalization (anti-hallucination check; if not, drop the fact and count it as "invented" for metrics).

## 6. Bi-temporal semantics

- **Valid time** (`valid_from`, `valid_to`): when the fact is true in the world.
- **Transaction time** (`recorded_at`, audit log): when Engram learned/changed it.
- Query "as of date D" (time slider): `valid_from ≤ D AND (valid_to IS NULL OR valid_to > D) AND recorded_at ≤ D_tx` where `D_tx` defaults to now (show what we *now* believe was true at D). The slider in "what did Engram know at D" mode sets `D_tx = D` too.
- Supersession sets `old.valid_to = new.valid_from` and `old.status = superseded`.
- Out-of-order ingestion: if a new fact's `valid_from` is *earlier* than the open fact's, the new fact is inserted already closed (`valid_to = open.valid_from`) and `SUPERSEDES` goes from the open fact to the new one. Covered by property tests.
- Corroboration: identical `(subject, predicate, object_key)` from another episode does not create a new active fact; it adds a `DERIVED_FROM` edge from the existing fact to the new episode and bumps `confidence = 1 − (1−c₁)(1−c₂)`, capped at 0.99.

## 7. SQLite DDL (normative)

```sql
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS episodes (
  id TEXT PRIMARY KEY, namespace TEXT NOT NULL,
  source_type TEXT NOT NULL, source_id TEXT NOT NULL, turn_index INTEGER,
  speaker TEXT, text_redacted TEXT NOT NULL, text_hash TEXT NOT NULL,
  occurred_at TEXT NOT NULL, ingested_at TEXT NOT NULL,
  trust INTEGER NOT NULL, pii_found TEXT NOT NULL DEFAULT '[]',
  injection_flags TEXT NOT NULL DEFAULT '[]',
  forgotten INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_ep_ns_time ON episodes(namespace, occurred_at);

CREATE TABLE IF NOT EXISTS entities (
  id TEXT PRIMARY KEY, namespace TEXT NOT NULL, name TEXT NOT NULL, type TEXT NOT NULL,
  aliases TEXT NOT NULL DEFAULT '[]', description TEXT,
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL, merged_into TEXT
);
CREATE INDEX IF NOT EXISTS ix_en_ns_name ON entities(namespace, name);

CREATE TABLE IF NOT EXISTS facts (
  id TEXT PRIMARY KEY, namespace TEXT NOT NULL,
  subject_id TEXT NOT NULL REFERENCES entities(id),
  predicate TEXT NOT NULL, object_id TEXT REFERENCES entities(id), object_literal TEXT,
  qualifier TEXT, text TEXT NOT NULL,
  valid_from TEXT NOT NULL, valid_to TEXT, recorded_at TEXT NOT NULL,
  confidence REAL NOT NULL, trust INTEGER NOT NULL, status TEXT NOT NULL,
  episode_id TEXT NOT NULL REFERENCES episodes(id), extractor TEXT NOT NULL,
  CHECK ((object_id IS NULL) <> (object_literal IS NULL) OR status = 'forgotten')  -- forget wipes literals
);
CREATE INDEX IF NOT EXISTS ix_fa_episode ON facts(namespace, episode_id);
CREATE INDEX IF NOT EXISTS ix_fa_open ON facts(namespace, subject_id, predicate, qualifier, valid_to);

CREATE TABLE IF NOT EXISTS edges (
  id TEXT PRIMARY KEY, namespace TEXT NOT NULL, type TEXT NOT NULL,
  src TEXT NOT NULL, dst TEXT NOT NULL, label TEXT, weight REAL NOT NULL DEFAULT 1.0,
  created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_ed_src ON edges(namespace, src, type);
CREATE INDEX IF NOT EXISTS ix_ed_dst ON edges(namespace, dst, type);

CREATE TABLE IF NOT EXISTS topics (
  id TEXT PRIMARY KEY, namespace TEXT NOT NULL, label TEXT NOT NULL,
  member_ids TEXT NOT NULL, computed_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS conflicts (
  id INTEGER PRIMARY KEY AUTOINCREMENT, namespace TEXT NOT NULL,
  existing_fact_id TEXT NOT NULL, proposed_fact_id TEXT NOT NULL,
  reason TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'open',   -- open|kept_existing|accepted_new|dismissed
  created_at TEXT NOT NULL, resolved_at TEXT, resolved_by TEXT
);

CREATE TABLE IF NOT EXISTS audit_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, namespace TEXT NOT NULL,
  actor TEXT NOT NULL,            -- 'ingest' | 'ui' | 'mcp' | 'eval' | 'system'
  action TEXT NOT NULL,           -- see engram/audit.py Action (docs/17 §8)
  target_id TEXT, source_episode_id TEXT, trust INTEGER,
  decision TEXT NOT NULL, details TEXT NOT NULL DEFAULT '{}'
);
CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit_log
BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit_log
BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END;

CREATE TABLE IF NOT EXISTS quarantine (
  episode_id TEXT PRIMARY KEY, namespace TEXT NOT NULL,   -- namespace on every row (§9)
  raw_output TEXT, error TEXT, created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS asks (           -- read traces for why() (docs/16 §1)
  id TEXT PRIMARY KEY, namespace TEXT NOT NULL, ts TEXT NOT NULL,
  question TEXT NOT NULL, payload TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);  -- schema_version, etc.
```

Datetimes are stored as ISO‑8601 UTC strings (`2026-11-28T16:05:00Z`), which sort lexicographically.

**Forget vs append-only audit:** the audit log never stores raw content, only ids, actions and redacted summaries, so DPDP erasure does not require deleting audit rows. `forget` wipes `text_redacted`, `facts.text`, literals and entity names for the targets, sets `forgotten=1`/`status='forgotten'`, deletes vectors and OKF files, and appends a `forgotten` audit row. See 17 §6.

## 8. NetworkX view

- `nx.MultiDiGraph`, one per namespace, built lazily from SQLite and cached; invalidated by a per-namespace write counter in `meta` (`wc:<namespace>`, bumped on every committed write transaction).
- Node attributes: `kind` (`entity|fact|episode|topic`) + the model fields needed for rendering and filtering (`name`, `type`, `predicate`, `valid_from`, `valid_to`, `trust`, `status`).
- Edge attributes: `type`, `label`, `weight`.
- PPR runs on an **undirected weighted projection** of the k-hop ego graph (see 16). Weights: `ABOUT 1.0`, `RELATES_TO 1.0`, `DERIVED_FROM 0.5`, `MENTIONS 0.3`, `SUPERSEDES 0.2` (historical queries raise this to 1.0), `IN_TOPIC 0.2`.

## 9. Namespaces

- Every row has `namespace`. Store methods take `namespace` as a **required positional argument**; there is no default and no "all namespaces" query except in admin tooling.
- Namespace format: `^[a-z0-9][a-z0-9_-]{0,63}$`. Eval uses `lme_<question_id>` per LongMemEval question (each question has its own haystack); demo uses `scamshield`; tests use random ULIDs.
- Two-namespace test (18 §5) asserts no cross-namespace leakage through any API.

## 10. Schema versioning

`meta.schema_version = "1"`. Any DDL change bumps it and adds a migration function in `store.py` (`MIGRATIONS: dict[int, Callable]`). No ORM.
