"""Supersession: single-valued conflicts, out-of-order inserts, corroboration, retractions.

Spec: docs/17 §4-§5 and ADR-0016; invariants: docs/10 §4. All writes go through the Store and
must run inside the caller's transaction (the write path wraps one episode in one transaction).

Single-valued facts for a key ``K = (namespace, subject, predicate, qualifier)`` form a timeline
ordered by ``(valid_from, trust, recorded_at, id)``. After every accepted insert the
timeline is recomputed: intervals tile, the last fact is the open one, SUPERSEDES edges link
neighbours (newer → older).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from engram.graph import ids
from engram.graph.predicates import is_single_valued
from engram.graph.schema import (
    Edge,
    EdgeType,
    Fact,
    FactStatus,
    SourceType,
    Trust,
    iso,
    parse_dt,
    utcnow,
)
from engram.graph.store import EDGE_WEIGHTS, Store
from engram.graph.trust import can_close

LOG = logging.getLogger("engram.supersede")

OutcomeAction = Literal[
    "inserted",
    "inserted_historical",
    "superseded",
    "corroborated",
    "conflicted",
    "duplicate",
    "noop_retraction",
]

TIMELINE_STATUSES = (FactStatus.ACTIVE, FactStatus.SUPERSEDED, FactStatus.FORGOTTEN)


@dataclass
class Outcome:
    action: OutcomeAction
    fact_id: str
    superseded: list[str] = field(default_factory=list)  # ids closed by this write
    corroborated_id: str | None = None
    conflict_id: int | None = None
    conflicting_with: str | None = None
    reason: str | None = None


def _order(f: Fact) -> tuple[datetime, int, datetime, str]:
    # Confidence is deliberately not part of the key: corroboration mutates it, which would
    # silently reorder the timeline (ADR-0016).
    return (f.valid_from, int(f.trust), f.recorded_at, f.id)


def _edge(ns: str, type_: EdgeType, src: str, dst: str, label: str | None = None) -> Edge:
    return Edge(
        id=ids.edge_id(
            type_.value, src, dst, label if type_ is not EdgeType.DERIVED_FROM else None
        ),
        namespace=ns,
        type=type_,
        src=src,
        dst=dst,
        label=label,
        weight=EDGE_WEIGHTS[type_],
        created_at=utcnow(),
    )


class Superseder:
    """Applies one new fact to the store according to docs/17 §4-§5."""

    def __init__(
        self,
        store: Store,
        *,
        trust_gate: bool = True,
        corroboration_cap: float = 0.99,
        user_entity_id: str | None = None,
    ) -> None:
        self.store = store
        self.trust_gate = trust_gate
        self.cap = corroboration_cap
        self.user_entity_id = user_entity_id

    # ------------------------------------------------------------------ public
    def apply(self, ns: str, new: Fact) -> Outcome:
        if self.store.find_fact(ns, new.id) is not None:
            return Outcome("duplicate", new.id)
        seen = self._already_observed(ns, new)
        if seen is not None:
            return Outcome("duplicate", seen)
        out = self._single(ns, new) if is_single_valued(new.predicate) else self._multi(ns, new)
        if out.action not in ("duplicate", "conflicted"):
            rebuild_relates_to(self.store, ns, new.subject_id)
        return out

    def _already_observed(self, ns: str, new: Fact) -> str | None:
        """Idempotency for absorbed observations: the same statement from the same episode was
        already recorded as a corroboration of (or split from) some fact of this key."""
        for e in self.store.list_edges(ns, type_=EdgeType.DERIVED_FROM, dst=new.episode_id):
            f = self.store.find_fact(ns, e.src)
            if (
                f is not None
                and f.subject_id == new.subject_id
                and f.predicate == new.predicate
                and f.qualifier == new.qualifier
                and f.object_key == new.object_key
            ):
                return f.id
        return None

    def recompute_key(self, ns: str, fact_id: str) -> None:
        """Re-derive the timeline after a trust change (confirm_fact)."""
        f = self.store.get_fact(ns, fact_id)
        if is_single_valued(f.predicate):
            self._recompute(ns, f)
        rebuild_relates_to(self.store, ns, f.subject_id)

    def accept_conflicted(self, ns: str, fact_id: str) -> Outcome:
        """Conflict resolution "accept new": the human confirmed it (docs/17 §5)."""
        f = self.store.get_fact(ns, fact_id)
        self.store.update_fact(ns, fact_id, trust=Trust.USER_CONFIRMED, status=FactStatus.ACTIVE)
        if not is_single_valued(f.predicate):
            rebuild_relates_to(self.store, ns, f.subject_id)
            return Outcome("inserted", fact_id)
        before = {x.id for x in self._timeline(ns, f) if x.status is FactStatus.ACTIVE}
        self._recompute(ns, f)
        after = self.store.get_fact(ns, fact_id)
        closed = [
            i
            for i in before
            if i != fact_id and self.store.get_fact(ns, i).status is FactStatus.SUPERSEDED
        ]
        rebuild_relates_to(self.store, ns, f.subject_id)
        action: OutcomeAction = (
            "superseded"
            if closed
            else ("inserted" if after.status is FactStatus.ACTIVE else "inserted_historical")
        )
        return Outcome(action, fact_id, superseded=closed)

    # ------------------------------------------------------------------ multi-valued
    def _multi(self, ns: str, new: Fact) -> Outcome:
        for f in self.store.facts_for_key(
            ns, new.subject_id, new.predicate, new.qualifier, statuses=[FactStatus.ACTIVE]
        ):
            if f.object_key == new.object_key:
                self._corroborate(ns, f, new)
                return Outcome("corroborated", f.id, corroborated_id=f.id)
        self._insert(ns, new.model_copy(update={"status": FactStatus.ACTIVE, "valid_to": None}))
        return Outcome("inserted", new.id)

    # ------------------------------------------------------------------ single-valued
    def _timeline(self, ns: str, f: Fact) -> list[Fact]:
        tl = self.store.facts_for_key(
            ns, f.subject_id, f.predicate, f.qualifier, statuses=TIMELINE_STATUSES
        )
        return sorted(tl, key=_order)

    def _single(self, ns: str, new: Fact) -> Outcome:
        tl = self._timeline(ns, new)
        key = _order(new)
        before = [f for f in tl if _order(f) < key]
        after = [f for f in tl if _order(f) > key]
        p = next((f for f in reversed(before) if f.status is not FactStatus.FORGOTTEN), None)
        s = next((f for f in after if f.status is not FactStatus.FORGOTTEN), None)

        # A re-observation corroborates unless it comes from a *higher* trust channel, in which
        # case it is new, stronger evidence and becomes its own timeline entry.
        if p is not None and p.object_key == new.object_key and new.trust <= p.trust:
            self._corroborate(ns, p, new)
            return Outcome("corroborated", p.id, corroborated_id=p.id)
        # Same value at the same instant sorted after us (lower trust ties sort first).
        if s is not None and s.object_key == new.object_key and s.valid_from == new.valid_from:
            self._corroborate(ns, s, new)
            return Outcome("corroborated", s.id, corroborated_id=s.id)

        if new.is_retraction and p is None:
            return Outcome("noop_retraction", new.id, reason="nothing to retract")

        if self.trust_gate:
            conflict = self._gate(ns, new, p, s)
            if conflict is not None:
                return conflict

        if p is not None:
            self._split_late_observations(ns, p, new)

        was_active = {f.id for f in tl if f.status is FactStatus.ACTIVE}
        self._insert(ns, new.model_copy(update={"status": FactStatus.ACTIVE, "valid_to": None}))
        self._recompute(ns, new)

        closed = [
            i for i in was_active if self.store.get_fact(ns, i).status is FactStatus.SUPERSEDED
        ]
        now_new = self.store.get_fact(ns, new.id)
        if closed:
            return Outcome("superseded", new.id, superseded=closed)
        if now_new.status is FactStatus.SUPERSEDED:
            return Outcome("inserted_historical", new.id)
        return Outcome("inserted", new.id)

    def _gate(self, ns: str, new: Fact, p: Fact | None, s: Fact | None) -> Outcome | None:
        reason = None
        against: Fact | None = None
        if p is not None and not can_close(new.trust, p.trust):
            reason, against = "lower_trust_cannot_supersede", p
        elif s is not None and s.valid_from == new.valid_from and s.trust > new.trust:
            # Same instant, lower trust: a contradiction, not history (would otherwise be filed
            # silently as a zero-length historical fact because ties sort by trust).
            reason, against = "lower_trust_cannot_supersede", s
        elif s is not None and not can_close(s.trust, new.trust):
            reason, against = "higher_trust_would_be_closed_by_lower", s
        elif p is not None and self._assistant_restates_user(ns, new, p):
            reason, against = "assistant_cannot_supersede_user", p
        if against is None or reason is None:
            return None
        self._insert(ns, new.model_copy(update={"status": FactStatus.CONFLICTED, "valid_to": None}))
        cid = self.store.open_conflict(ns, against.id, new.id, reason)
        return Outcome(
            "conflicted", new.id, conflict_id=cid, conflicting_with=against.id, reason=reason
        )

    def _assistant_restates_user(self, ns: str, new: Fact, old: Fact) -> bool:
        if self.user_entity_id is None or new.subject_id != self.user_entity_id:
            return False
        new_ep = self.store.find_episode(ns, new.episode_id)
        old_ep = self.store.find_episode(ns, old.episode_id)
        return (
            new_ep is not None
            and old_ep is not None
            and new_ep.source_type is SourceType.CHAT_ASSISTANT
            and old_ep.source_type is SourceType.CHAT_USER
        )

    def _split_late_observations(self, ns: str, p: Fact, new: Fact) -> None:
        """If ``p`` was re-observed after ``new.valid_from``, split the earliest such observation
        into its own fact so the contradiction lands between the observations (ADR-0016)."""
        obs = []
        for e in self.store.list_edges(ns, type_=EdgeType.DERIVED_FROM, src=p.id):
            t, tr = parse_observation(e.label)
            if e.dst != p.episode_id and t is not None and t > new.valid_from:
                obs.append((t, tr if tr is not None else int(p.trust), e))
        if not obs:
            return
        obs.sort(key=lambda x: (x[0], x[2].dst))
        first_t, first_trust, first_e = obs[0]
        if not can_close(first_trust, new.trust):
            # In arrival order this observation would itself have been a conflict; it stays
            # attached to p as historical provenance.
            return
        split_id = ids.fact_id(
            ns, p.subject_id, p.predicate, p.object_key, first_e.dst, p.qualifier
        )
        if self.store.find_fact(ns, split_id) is not None:
            return
        split = p.model_copy(
            update={
                "id": split_id,
                "valid_from": first_t,
                "valid_to": None,
                "episode_id": first_e.dst,
                "status": FactStatus.ACTIVE,
                "trust": Trust(first_trust),
                "recorded_at": utcnow(),
            }
        )
        self._insert(ns, split)
        moved = [e for _, _, e in obs]
        self.store.delete_edges(ns, type_=EdgeType.DERIVED_FROM, ids=[e.id for e in moved])
        for t, tr, e in obs[1:]:
            self.store.add_edge(
                ns, _edge(ns, EdgeType.DERIVED_FROM, split_id, e.dst, observation(t, tr))
            )

    def _recompute(self, ns: str, ref: Fact) -> None:
        tl = self._timeline(ns, ref)
        key_ids = [f.id for f in tl]
        for fid in key_ids:
            self.store.delete_edges(ns, type_=EdgeType.SUPERSEDES, src=fid)
        for i, f in enumerate(tl):
            nxt = tl[i + 1] if i + 1 < len(tl) else None
            valid_to = nxt.valid_from if nxt is not None else None
            if f.status is FactStatus.FORGOTTEN:
                status = FactStatus.FORGOTTEN
            else:
                status = FactStatus.ACTIVE if nxt is None else FactStatus.SUPERSEDED
            if f.valid_to != valid_to or f.status is not status:
                self.store.update_fact(ns, f.id, valid_to=valid_to, status=status)
            if nxt is not None:
                self.store.add_edge(ns, _edge(ns, EdgeType.SUPERSEDES, nxt.id, f.id))

    # ------------------------------------------------------------------ shared
    def _insert(self, ns: str, f: Fact) -> None:
        self.store.insert_fact(ns, f)
        self.store.add_edge(
            ns,
            _edge(
                ns,
                EdgeType.DERIVED_FROM,
                f.id,
                f.episode_id,
                observation(f.valid_from, int(f.trust)),
            ),
        )
        self.store.add_edge(ns, _edge(ns, EdgeType.ABOUT, f.id, f.subject_id, "subject"))
        if f.object_id:
            self.store.add_edge(ns, _edge(ns, EdgeType.ABOUT, f.id, f.object_id, "object"))

    def _corroborate(self, ns: str, existing: Fact, new: Fact) -> None:
        conf = min(self.cap, 1 - (1 - existing.confidence) * (1 - new.confidence))
        if conf > existing.confidence:
            self.store.update_fact(ns, existing.id, confidence=round(conf, 6))
        if new.trust > existing.trust and not is_single_valued(existing.predicate):
            # Multi-valued facts never close anything, so a stronger channel may upgrade them.
            self.store.update_fact(ns, existing.id, trust=new.trust)
        if new.episode_id != existing.episode_id:
            self.store.add_edge(
                ns,
                _edge(
                    ns,
                    EdgeType.DERIVED_FROM,
                    existing.id,
                    new.episode_id,
                    observation(new.valid_from, int(new.trust)),
                ),
            )


def observation(when: datetime, trust: int) -> str:
    """DERIVED_FROM edge label: observation time and channel trust, e.g. ``2026-11-01T…Z|2``."""
    return f"{iso(when)}|{trust}"


def parse_observation(label: str | None) -> tuple[datetime | None, int | None]:
    if not label:
        return None, None
    t, _, tr = label.partition("|")
    return parse_dt(t), int(tr) if tr else None


def rebuild_relates_to(store: Store, ns: str, subject_id: str) -> None:
    """RELATES_TO = projection of currently valid entity-object facts (ADR-0013)."""
    store.delete_edges(ns, type_=EdgeType.RELATES_TO, src=subject_id)
    for f in store.list_facts(ns, subject_id=subject_id, statuses=[FactStatus.ACTIVE]):
        if f.object_id and f.valid_to is None:
            store.add_edge(ns, _edge(ns, EdgeType.RELATES_TO, subject_id, f.object_id, f.predicate))
