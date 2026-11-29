"""Pydantic models and enums: Entity, Fact, Episode, Topic, Edge, ExtractedEntity, ExtractedFact,
ExtractionResult, EntityType, Trust, SourceType, FactStatus, EdgeType.

Spec (normative): docs/03-graph-and-data-model-spec.md §1, §3 and §5. Field names must match the
spec exactly.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import UTC, datetime
from enum import IntEnum, StrEnum
from typing import Annotated, Any, overload

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator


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


class EdgeType(StrEnum):
    MENTIONS = "MENTIONS"  # Episode -> Entity
    ABOUT = "ABOUT"  # Fact -> Entity (label: subject | object)
    RELATES_TO = "RELATES_TO"  # Entity -> Entity (label: predicate), derived projection
    SUPERSEDES = "SUPERSEDES"  # new Fact -> old Fact
    DERIVED_FROM = "DERIVED_FROM"  # Fact -> Episode
    IN_TOPIC = "IN_TOPIC"  # Entity -> Topic


# Default trust by source (docs/03 §3).
DEFAULT_TRUST: dict[SourceType, Trust] = {
    SourceType.CHAT_USER: Trust.INFERRED,
    SourceType.CHAT_ASSISTANT: Trust.INFERRED,
    SourceType.CHAT_OTHER: Trust.UNTRUSTED,
    SourceType.DOCUMENT: Trust.UNTRUSTED,
    SourceType.TOOL: Trust.UNTRUSTED,
    SourceType.MANUAL: Trust.USER_CONFIRMED,
}

# Closing marker for retractions ("I don't live in Delhi anymore"), docs/17 §4.
NONE_OBJECT = "<none>"

PREDICATE_PATTERN = r"^[a-z][a-z0-9_:]{1,39}$"
NAMESPACE_PATTERN = r"^[a-z0-9][a-z0-9_-]{0,63}$"
ID_PATTERN = r"^(ep|en|fa|tp)_[0-9a-f]{16}$"
_NAMESPACE_RE = re.compile(NAMESPACE_PATTERN)
_ID_RE = re.compile(ID_PATTERN)


def utcnow() -> datetime:
    return datetime.now(UTC).replace(microsecond=0)


def to_utc(dt: datetime) -> datetime:
    """Timezone-aware UTC. Naive datetimes are rejected rather than guessed."""
    if dt.tzinfo is None:
        raise ValueError("datetime must be timezone-aware")
    return dt.astimezone(UTC)


@overload
def iso(dt: datetime) -> str: ...
@overload
def iso(dt: None) -> None: ...
@overload
def iso(dt: datetime | None) -> str | None: ...


def iso(dt: datetime | None) -> str | None:
    """ISO-8601 UTC with a ``Z`` suffix (sorts lexicographically), docs/03 §7."""
    if dt is None:
        return None
    return to_utc(dt).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_dt(value: str | datetime | None) -> datetime | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return to_utc(value) if value.tzinfo else value.replace(tzinfo=UTC)
    v = value.strip()
    if v.endswith("Z"):
        v = v[:-1] + "+00:00"
    dt = datetime.fromisoformat(v)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def valid_namespace(ns: str) -> bool:
    return bool(_NAMESPACE_RE.match(ns))


def valid_id(value: str) -> bool:
    return bool(_ID_RE.match(value))


_WS_RE = re.compile(r"\s+")
_ZERO_WIDTH = dict.fromkeys(map(ord, "​‌‍⁠﻿­"))


def normalize_text(text: str) -> str:
    """NFC, strip zero-width chars, collapse whitespace (docs/02 §4 step 1)."""
    t = unicodedata.normalize("NFC", text).translate(_ZERO_WIDTH)
    return _WS_RE.sub(" ", t).strip()


class _Model(BaseModel):
    model_config = ConfigDict(use_enum_values=False, validate_assignment=False)


class Entity(_Model):
    id: str
    namespace: str
    name: str  # canonical display name (post-redaction)
    type: EntityType
    aliases: list[str] = []
    description: str | None = None
    created_at: datetime
    updated_at: datetime
    merged_into: str | None = None


class Fact(_Model):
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

    @property
    def object_key(self) -> str:
        from engram.graph.ids import object_key

        return object_key(self.object_id, self.object_literal)

    @property
    def is_retraction(self) -> bool:
        return self.object_id is None and self.object_literal == NONE_OBJECT

    def valid_at(self, when: datetime) -> bool:
        return self.valid_from <= when and (self.valid_to is None or self.valid_to > when)


class Episode(_Model):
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
    forgotten: bool = False


class Topic(_Model):
    id: str
    namespace: str
    label: str
    member_ids: list[str]
    computed_at: datetime


class Edge(_Model):
    id: str
    namespace: str
    type: EdgeType
    src: str
    dst: str
    label: str | None = None
    weight: float = 1.0
    created_at: datetime


# ---------------- Extractor output contract (ids are assigned later) ----------------

Predicate = Annotated[str, StringConstraints(pattern=PREDICATE_PATTERN)]


class ExtractedEntity(_Model):
    name: str = Field(min_length=1, max_length=120)
    type: EntityType
    aliases: list[str] = Field(default_factory=list, max_length=5)


class ExtractedFact(_Model):
    subject: str  # must equal an ExtractedEntity.name
    predicate: Predicate
    object: str  # entity name or literal
    object_is_entity: bool
    qualifier: str | None = None
    valid_from: str | None = None  # ISO date if the text states one, else null (episode time)
    confidence: float = Field(ge=0, le=1)
    evidence: str = Field(max_length=300)  # verbatim span from the input

    @field_validator("predicate", mode="before")
    @classmethod
    def _lower(cls, v: Any) -> Any:
        return v.strip().lower() if isinstance(v, str) else v


class ExtractionResult(_Model):
    entities: list[ExtractedEntity] = Field(default_factory=list, max_length=30)
    facts: list[ExtractedFact] = Field(default_factory=list, max_length=40)


def evidence_in_source(evidence: str, source: str) -> bool:
    """Evidence must be a verbatim substring after whitespace normalization (docs/03 §5)."""
    ev = normalize_text(evidence).casefold()
    return bool(ev) and ev in normalize_text(source).casefold()


def post_validate(result: ExtractionResult, source_text: str) -> tuple[ExtractionResult, int]:
    """Apply the post-pydantic rules of docs/03 §5.

    Drops facts whose subject / entity-object is not a declared entity, and facts whose evidence
    is not a substring of the input. Returns ``(clean_result, invented_count)``.
    """
    names = {e.name.casefold() for e in result.entities}
    for e in result.entities:
        names.update(a.casefold() for a in e.aliases)
    kept: list[ExtractedFact] = []
    invented = 0
    for f in result.facts:
        if f.subject.casefold() not in names:
            invented += 1
            continue
        if f.object_is_entity and f.object.casefold() not in names:
            invented += 1
            continue
        if not evidence_in_source(f.evidence, source_text):
            invented += 1
            continue
        kept.append(f)
    return ExtractionResult(entities=result.entities, facts=kept), invented
