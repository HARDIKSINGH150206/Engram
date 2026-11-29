"""Supersession invariants 1-3 and 5-8 of docs/10 §4 (hypothesis)."""

from __future__ import annotations

import itertools
from collections import defaultdict

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from engram.graph.schema import EdgeType, FactStatus, Trust
from engram.graph.store import Store
from engram.graph.supersede import Superseder
from tests.property._universe import NS, OBJECTS, SINGLE, SUBJECTS, events, fresh_store, make

PROFILE = settings(max_examples=60, deadline=None, suppress_health_check=[HealthCheck.too_slow])


def _keys(store: Store) -> dict[tuple[str, str], list]:
    out: dict[tuple[str, str], list] = defaultdict(list)
    for f in store.list_facts(NS):
        out[(f.subject_id, f.predicate)].append(f)
    return out


def check_invariants(store: Store) -> None:
    for facts in _keys(store).values():
        # 1. at most one open (active) fact per key
        active = [f for f in facts if f.status is FactStatus.ACTIVE]
        assert len(active) <= 1
        assert all(f.valid_to is None for f in active)
        # 2. accepted intervals tile time without gaps or overlaps
        acc = sorted(
            (f for f in facts if f.status in (FactStatus.ACTIVE, FactStatus.SUPERSEDED)),
            key=lambda f: (f.valid_from, int(f.trust), f.recorded_at, f.id),
        )
        for a, b in itertools.pairwise(acc):
            assert a.valid_to == b.valid_from
            assert a.status is FactStatus.SUPERSEDED
        if acc:
            assert acc[-1].valid_to is None
    # 3. SUPERSEDES is acyclic and every superseded fact has exactly one successor
    edges = store.list_edges(NS, type_=EdgeType.SUPERSEDES)
    incoming: dict[str, int] = defaultdict(int)
    for e in edges:
        incoming[e.dst] += 1
    for f in store.list_facts(NS, statuses=[FactStatus.SUPERSEDED]):
        assert incoming[f.id] == 1, f
    succ = {e.dst: e.src for e in edges}
    for start in succ:
        seen, cur = set(), start
        while cur in succ:
            assert cur not in seen, "cycle in SUPERSEDES"
            seen.add(cur)
            cur = succ[cur]


def collapsed(store: Store) -> dict[tuple[str, str], list[tuple]]:
    """Timeline with consecutive equal values merged (transaction-time fields excluded)."""
    out = {}
    for key, facts in _keys(store).items():
        acc = sorted(
            (f for f in facts if f.status in (FactStatus.ACTIVE, FactStatus.SUPERSEDED)),
            key=lambda f: f.valid_from,
        )
        merged: list[list] = []
        for f in acc:
            if merged and merged[-1][0] == f.object_key:
                merged[-1][2] = f.valid_to
            else:
                merged.append([f.object_key, f.valid_from, f.valid_to])
        out[key] = [tuple(m) for m in merged]
    return out


@PROFILE
@given(events)
def test_invariants_hold_for_any_sequence(evs) -> None:
    store = fresh_store()
    sup = Superseder(store)
    rows = 0
    for ev in evs:
        with store.transaction():
            sup.apply(NS, make(store, ev))
        check_invariants(store)
        # 8. history preserved: fact rows never decrease
        n = len(store.list_facts(NS))
        assert n >= rows
        rows = n


@PROFILE
@given(
    st.lists(
        st.tuples(st.sampled_from(SUBJECTS), st.sampled_from(SINGLE), st.sampled_from(OBJECTS)),
        min_size=1,
        max_size=8,
        unique=True,
    ),
    st.randoms(use_true_random=False),
)
def test_order_independence_uniform_trust(items, rnd) -> None:
    # distinct days per event so tie-breaking on recorded_at never matters
    evs = [(s, p, o, i, Trust.INFERRED) for i, (s, p, o) in enumerate(items)]
    stores = []
    for order in (evs, list(reversed(evs)), rnd.sample(evs, len(evs))):
        store = fresh_store()
        sup = Superseder(store)
        for ev in order:
            with store.transaction():
                sup.apply(NS, make(store, ev, tag=str(ev[3])))
        check_invariants(store)
        stores.append(collapsed(store))
    assert stores[0] == stores[1] == stores[2]


@PROFILE
@given(events)
def test_reapplying_a_fact_changes_nothing(evs) -> None:
    store = fresh_store()
    sup = Superseder(store)
    facts = [make(store, ev) for ev in evs]
    for f in facts:
        with store.transaction():
            sup.apply(NS, f)
    snapshot = [(f.id, f.status, f.valid_to) for f in store.list_facts(NS)]
    for f in facts:
        with store.transaction():
            assert sup.apply(NS, f).action in {"duplicate", "noop_retraction"}
    assert [(f.id, f.status, f.valid_to) for f in store.list_facts(NS)] == snapshot


@PROFILE
@given(
    st.lists(
        st.tuples(st.sampled_from(SUBJECTS), st.sampled_from(OBJECTS), st.integers(0, 20)),
        min_size=1,
        max_size=12,
    )
)
def test_multi_valued_never_supersede(items) -> None:
    store = fresh_store()
    sup = Superseder(store)
    for s, o, d in items:
        with store.transaction():
            f = make(store, (s, "lives_in", o, d, Trust.INFERRED))
            sup.apply(NS, f.model_copy(update={"predicate": "likes"}))
    assert all(f.status is FactStatus.ACTIVE and f.valid_to is None for f in store.list_facts(NS))
    assert store.list_edges(NS, type_=EdgeType.SUPERSEDES) == []
