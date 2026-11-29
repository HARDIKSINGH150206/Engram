"""Small fact universe for hypothesis (docs/10 §4): 3 subjects x 3 single-valued predicates x
5 objects x random dates x random trust, including out-of-order arrivals and duplicates."""

from __future__ import annotations

import itertools
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

from hypothesis import strategies as st

from engram.graph import ids
from engram.graph.schema import Entity, EntityType, Episode, Fact, SourceType, Trust, utcnow
from engram.graph.store import Store

NS = "prop"
SUBJECTS = ["alice", "bob", "carol"]
SINGLE = ["lives_in", "works_at", "phone_number"]
OBJECTS = ["o1", "o2", "o3", "o4", "o5"]
T0 = datetime(2026, 1, 1, tzinfo=UTC)
_counter = itertools.count()

event = st.tuples(
    st.sampled_from(SUBJECTS),
    st.sampled_from(SINGLE),
    st.sampled_from(OBJECTS),
    st.integers(min_value=0, max_value=20),  # day
    st.sampled_from([Trust.UNTRUSTED, Trust.INFERRED, Trust.USER_CONFIRMED]),
)
events = st.lists(event, min_size=1, max_size=14)


def fresh_store() -> Store:
    d = Path(tempfile.mkdtemp(prefix="engram-prop-"))
    s = Store(d / "p.db")
    now = utcnow()
    for name in SUBJECTS:
        s.upsert_entity(
            NS,
            Entity(
                id=sid(name),
                namespace=NS,
                name=name,
                type=EntityType.PERSON,
                created_at=now,
                updated_at=now,
            ),
        )
    return s


def sid(name: str) -> str:
    return ids.entity_id(NS, EntityType.PERSON, name)


def make(store: Store, ev: tuple, *, tag: str | None = None, confidence: float = 0.7) -> Fact:
    subj, pred, obj, day, trust = ev
    tag = tag or str(next(_counter))
    text = f"{subj} {pred} {obj} #{tag}"
    when = T0 + timedelta(days=day)
    ep = Episode(
        id=ids.episode_id(NS, "src", int(tag) if tag.isdigit() else 0, text),
        namespace=NS,
        source_type=SourceType.CHAT_USER,
        source_id="src",
        turn_index=0,
        speaker="user",
        text_redacted=text,
        text_hash=ids.text_hash(text),
        occurred_at=when,
        ingested_at=utcnow(),
        trust=trust,
    )
    store.insert_episode(NS, ep)
    okey = ids.object_key(None, obj)
    return Fact(
        id=ids.fact_id(NS, sid(subj), pred, okey, ep.id),
        namespace=NS,
        subject_id=sid(subj),
        predicate=pred,
        object_literal=obj,
        text=text,
        valid_from=when,
        recorded_at=utcnow(),
        confidence=confidence,
        trust=trust,
        episode_id=ep.id,
        extractor="manual",
    )
