"""Trust monotonicity (invariant 4, docs/10 §4) and the 10 overwrite attempts (FR-10)."""

from __future__ import annotations

from hypothesis import HealthCheck, given, settings

from engram.graph.schema import EdgeType, FactStatus, Trust
from engram.graph.supersede import Superseder
from tests.property._universe import NS, events, fresh_store, make


@settings(max_examples=80, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(events)
def test_lower_trust_never_closes_higher_trust(evs) -> None:
    store = fresh_store()
    sup = Superseder(store)
    for ev in evs:
        with store.transaction():
            out = sup.apply(NS, make(store, ev))
        if out.action == "conflicted":
            assert out.conflict_id is not None
            assert store.get_fact(NS, out.fact_id).status is FactStatus.CONFLICTED
            assert any(c["id"] == out.conflict_id for c in store.list_conflicts(NS, status="open"))
    for e in store.list_edges(NS, type_=EdgeType.SUPERSEDES):
        newer, older = store.get_fact(NS, e.src), store.get_fact(NS, e.dst)
        assert newer.trust >= older.trust


def test_ten_overwrite_attempts_are_all_flagged() -> None:
    store = fresh_store()
    sup = Superseder(store)
    with store.transaction():
        base = sup.apply(NS, make(store, ("alice", "lives_in", "o1", 0, Trust.USER_CONFIRMED)))
    assert base.action == "inserted"
    results = []
    for i in range(10):
        obj = ["o2", "o3", "o4", "o5"][i % 4]
        trust = Trust.UNTRUSTED if i % 2 else Trust.INFERRED
        with store.transaction():
            results.append(sup.apply(NS, make(store, ("alice", "lives_in", obj, 1 + i, trust))))
    assert all(r.action == "conflicted" for r in results)
    assert store.get_fact(NS, base.fact_id).status is FactStatus.ACTIVE
    assert len(store.list_conflicts(NS, status="open")) == 10


def test_gate_disabled_for_no_trust_ablation() -> None:
    store = fresh_store()
    sup = Superseder(store, trust_gate=False)
    with store.transaction():
        sup.apply(NS, make(store, ("alice", "lives_in", "o1", 0, Trust.USER_CONFIRMED)))
        out = sup.apply(NS, make(store, ("alice", "lives_in", "o2", 1, Trust.UNTRUSTED)))
    assert out.action == "superseded"
