"""Test builders for graph records."""

from __future__ import annotations

from datetime import datetime

from engram.graph import ids
from engram.graph.schema import Entity, EntityType, Episode, Fact, SourceType, Trust, utcnow


def make_episode(
    ns: str,
    text: str,
    when: datetime,
    *,
    source_id: str = "s",
    turn: int = 0,
    source_type: SourceType = SourceType.CHAT_USER,
    trust: Trust = Trust.INFERRED,
) -> Episode:
    return Episode(
        id=ids.episode_id(ns, source_id, turn, text),
        namespace=ns,
        source_type=source_type,
        source_id=source_id,
        turn_index=turn,
        speaker="user",
        text_redacted=text,
        text_hash=ids.text_hash(text),
        occurred_at=when,
        ingested_at=utcnow(),
        trust=trust,
    )


def make_entity(ns: str, name: str, type_: EntityType = EntityType.PERSON) -> Entity:
    now = utcnow()
    return Entity(
        id=ids.entity_id(ns, type_, name),
        namespace=ns,
        name=name,
        type=type_,
        created_at=now,
        updated_at=now,
    )


def make_fact(
    ns: str,
    subject_id: str,
    predicate: str,
    obj: str,
    episode_id: str,
    when: datetime,
    *,
    trust: Trust = Trust.INFERRED,
    confidence: float = 0.8,
    object_id: str | None = None,
    qualifier: str | None = None,
) -> Fact:
    okey = ids.object_key(object_id, None if object_id else obj)
    return Fact(
        id=ids.fact_id(ns, subject_id, predicate, okey, episode_id, qualifier),
        namespace=ns,
        subject_id=subject_id,
        predicate=predicate,
        object_id=object_id,
        object_literal=None if object_id else obj,
        qualifier=qualifier,
        text=f"{predicate} {obj}",
        valid_from=when,
        recorded_at=utcnow(),
        confidence=confidence,
        trust=trust,
        episode_id=episode_id,
        extractor="manual",
    )
