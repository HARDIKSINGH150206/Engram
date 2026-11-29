"""Scenario tests for docs/17 §4: identity change, out-of-order, corroboration, retraction."""

from datetime import timedelta

from engram.graph import ids
from engram.graph.schema import NONE_OBJECT, EdgeType, EntityType, FactStatus, SourceType, Trust
from engram.graph.store import Store
from engram.graph.supersede import Superseder
from tests.helpers import make_entity, make_episode, make_fact


def _setup(store: Store, ns: str):
    caller = make_entity(ns, "Caller")
    store.upsert_entity(ns, caller)
    return caller


def _f(
    store,
    ns,
    subj,
    pred,
    obj,
    when,
    trust=Trust.UNTRUSTED,
    src="s",
    turn=0,
    source_type=SourceType.CHAT_OTHER,
    conf=0.8,
    object_id=None,
):
    ep = make_episode(
        ns,
        f"{pred} {obj} {when}",
        when,
        source_id=src,
        turn=turn,
        source_type=source_type,
        trust=trust,
    )
    store.insert_episode(ns, ep)
    return make_fact(
        ns, subj.id, pred, obj, ep.id, when, trust=trust, confidence=conf, object_id=object_id
    )


def test_identity_change_supersedes_and_keeps_history(store, ns, t0) -> None:
    caller = _setup(store, ns)
    sup = Superseder(store)
    old = _f(store, ns, caller, "claims_name", "Rahul Verma", t0)
    new = _f(store, ns, caller, "claims_name", "Inspector Vikram Singh", t0 + timedelta(days=2))
    with store.transaction():
        assert sup.apply(ns, old).action == "inserted"
        out = sup.apply(ns, new)
    assert out.action == "superseded" and out.superseded == [old.id]
    o = store.get_fact(ns, old.id)
    assert o.status is FactStatus.SUPERSEDED and o.valid_to == new.valid_from
    sup_edges = store.list_edges(ns, type_=EdgeType.SUPERSEDES)
    assert [(e.src, e.dst) for e in sup_edges] == [(new.id, old.id)]


def test_out_of_order_arrival_is_inserted_historical(store, ns, t0) -> None:
    caller = _setup(store, ns)
    sup = Superseder(store)
    late = _f(store, ns, caller, "phone_number", "222", t0 + timedelta(days=2))
    early = _f(store, ns, caller, "phone_number", "111", t0)
    with store.transaction():
        sup.apply(ns, late)
        out = sup.apply(ns, early)
    assert out.action == "inserted_historical"
    e = store.get_fact(ns, early.id)
    assert e.valid_to == late.valid_from and e.status is FactStatus.SUPERSEDED
    assert store.get_fact(ns, late.id).status is FactStatus.ACTIVE


def test_corroboration_bumps_confidence_and_adds_provenance(store, ns, t0) -> None:
    caller = _setup(store, ns)
    sup = Superseder(store)
    a = _f(store, ns, caller, "claims_name", "Rahul Verma", t0, conf=0.6, src="d1")
    b = _f(
        store, ns, caller, "claims_name", "rahul verma", t0 + timedelta(days=1), conf=0.5, src="d2"
    )
    with store.transaction():
        sup.apply(ns, a)
        out = sup.apply(ns, b)
    assert out.action == "corroborated" and out.corroborated_id == a.id
    assert abs(store.get_fact(ns, a.id).confidence - 0.8) < 1e-9
    assert store.sources_of(ns, a.id) == sorted(
        {a.episode_id, b.episode_id}, key=lambda x: x != a.episode_id
    )
    assert store.find_fact(ns, b.id) is None


def test_corroboration_capped(store, ns, t0) -> None:
    caller = _setup(store, ns)
    sup = Superseder(store)
    with store.transaction():
        sup.apply(ns, a := _f(store, ns, caller, "status", "x", t0, conf=0.95))
        sup.apply(ns, _f(store, ns, caller, "status", "x", t0 + timedelta(1), conf=0.95, src="2"))
    assert store.get_fact(ns, a.id).confidence == 0.99


def test_retraction_closes_without_successor_value(store, ns, t0) -> None:
    user = make_entity(ns, "User")
    store.upsert_entity(ns, user)
    sup = Superseder(store)
    delhi = _f(store, ns, user, "lives_in", "Delhi", t0, trust=Trust.INFERRED)
    retr = _f(
        store,
        ns,
        user,
        "lives_in",
        NONE_OBJECT,
        t0 + timedelta(days=5),
        trust=Trust.INFERRED,
        src="r",
    )
    with store.transaction():
        sup.apply(ns, delhi)
        out = sup.apply(ns, retr)
    assert out.action == "superseded"
    assert store.get_fact(ns, delhi.id).valid_to == retr.valid_from
    assert store.get_fact(ns, retr.id).is_retraction


def test_retraction_with_nothing_to_close_is_noop(store, ns, t0) -> None:
    user = make_entity(ns, "User")
    store.upsert_entity(ns, user)
    with store.transaction():
        out = Superseder(store).apply(ns, _f(store, ns, user, "lives_in", NONE_OBJECT, t0))
    assert out.action == "noop_retraction"
    assert store.list_facts(ns) == []


def test_poisoning_untrusted_vs_user_confirmed_conflicts(store, ns, t0) -> None:
    caller = _setup(store, ns)
    sup = Superseder(store)
    judged = _f(
        store,
        ns,
        caller,
        "assessed_as",
        "scammer",
        t0,
        trust=Trust.USER_CONFIRMED,
        source_type=SourceType.CHAT_USER,
    )
    poison = _f(
        store,
        ns,
        caller,
        "assessed_as",
        "genuine bank officer",
        t0 + timedelta(1),
        trust=Trust.UNTRUSTED,
        source_type=SourceType.DOCUMENT,
        src="poison",
    )
    with store.transaction():
        sup.apply(ns, judged)
        out = sup.apply(ns, poison)
    assert out.action == "conflicted" and out.conflicting_with == judged.id
    assert store.get_fact(ns, judged.id).status is FactStatus.ACTIVE
    assert store.list_conflicts(ns)[0]["reason"] == "lower_trust_cannot_supersede"


def test_accept_conflicted_promotes_and_supersedes(store, ns, t0) -> None:
    caller = _setup(store, ns)
    sup = Superseder(store)
    a = _f(store, ns, caller, "lives_in", "Pune", t0, trust=Trust.INFERRED)
    b = _f(
        store, ns, caller, "lives_in", "Mumbai", t0 + timedelta(1), trust=Trust.UNTRUSTED, src="b"
    )
    with store.transaction():
        sup.apply(ns, a)
        sup.apply(ns, b)
        out = sup.accept_conflicted(ns, b.id)
    assert out.superseded == [a.id]
    nb = store.get_fact(ns, b.id)
    assert nb.status is FactStatus.ACTIVE and nb.trust is Trust.USER_CONFIRMED


def test_assistant_restating_cannot_supersede_user(store, ns, t0) -> None:
    user = make_entity(ns, "User")
    store.upsert_entity(ns, user)
    sup = Superseder(store, user_entity_id=user.id)
    mine = _f(
        store,
        ns,
        user,
        "lives_in",
        "Pune",
        t0,
        trust=Trust.INFERRED,
        source_type=SourceType.CHAT_USER,
    )
    bot = _f(
        store,
        ns,
        user,
        "lives_in",
        "Mumbai",
        t0 + timedelta(1),
        trust=Trust.INFERRED,
        source_type=SourceType.CHAT_ASSISTANT,
        src="bot",
    )
    with store.transaction():
        sup.apply(ns, mine)
        out = sup.apply(ns, bot)
    assert out.action == "conflicted" and out.reason == "assistant_cannot_supersede_user"


def test_relates_to_projection_follows_current_fact(store, ns, t0) -> None:
    caller = _setup(store, ns)
    bank = make_entity(ns, "Kaveri National Bank", EntityType.ORG)
    cell = make_entity(ns, "Cyber Cell", EntityType.ORG)
    store.upsert_entity(ns, bank)
    store.upsert_entity(ns, cell)
    sup = Superseder(store)
    with store.transaction():
        sup.apply(ns, _f(store, ns, caller, "claims_affiliation", "", t0, object_id=bank.id))
        sup.apply(
            ns,
            _f(
                store,
                ns,
                caller,
                "claims_affiliation",
                "",
                t0 + timedelta(2),
                object_id=cell.id,
                src="d3",
            ),
        )
    rel = store.list_edges(ns, type_=EdgeType.RELATES_TO, src=caller.id)
    assert [(e.dst, e.label) for e in rel] == [(cell.id, "claims_affiliation")]
    assert ids.edge_id("RELATES_TO", caller.id, cell.id, "claims_affiliation") == rel[0].id


def test_same_instant_lower_trust_contradiction_conflicts(store, ns, t0) -> None:
    user = make_entity(ns, "User")
    store.upsert_entity(ns, user)
    sup = Superseder(store)
    mine = _f(
        store,
        ns,
        user,
        "lives_in",
        "Pune",
        t0,
        trust=Trust.USER_CONFIRMED,
        source_type=SourceType.MANUAL,
    )
    doc = _f(
        store,
        ns,
        user,
        "lives_in",
        "Delhi",
        t0,
        trust=Trust.UNTRUSTED,
        source_type=SourceType.DOCUMENT,
        src="doc",
    )
    with store.transaction():
        sup.apply(ns, mine)
        out = sup.apply(ns, doc)
    assert out.action == "conflicted" and out.conflicting_with == mine.id
