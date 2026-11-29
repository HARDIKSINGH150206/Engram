"""Entity linking, valid-time filter, ego graph and PPR (docs/16 §3-§4)."""

from datetime import timedelta

from engram.graph.schema import EntityType, Trust
from engram.graph.supersede import Superseder
from engram.retrieve import graph_walk as gw
from tests.helpers import make_entity, make_episode, make_fact


def _graph(store, ns, t0):
    caller = make_entity(ns, "Caller")
    bank = make_entity(ns, "Kaveri National Bank", EntityType.ORG)
    upi = make_entity(ns, "kyc.verify@okfake", EntityType.IDENTIFIER)
    user = make_entity(ns, "User")
    for e in (caller, bank, upi, user):
        store.upsert_entity(ns, e)
    sup = Superseder(store)
    e1 = make_episode(ns, "d1", t0, source_id="d1")
    e2 = make_episode(ns, "d2", t0 + timedelta(1), source_id="d2")
    e3 = make_episode(ns, "d3", t0 + timedelta(2), source_id="d3")
    for e in (e1, e2, e3):
        store.insert_episode(ns, e)
    f = {
        "name1": make_fact(
            ns, caller.id, "claims_name", "Rahul Verma", e1.id, t0, trust=Trust.UNTRUSTED
        ),
        "aff": make_fact(
            ns,
            caller.id,
            "claims_affiliation",
            "",
            e1.id,
            t0,
            trust=Trust.UNTRUSTED,
            object_id=bank.id,
        ),
        "upi": make_fact(
            ns,
            caller.id,
            "uses_payment_id",
            "",
            e2.id,
            t0 + timedelta(1),
            trust=Trust.UNTRUSTED,
            object_id=upi.id,
        ),
        "name3": make_fact(
            ns,
            caller.id,
            "claims_name",
            "Inspector Vikram Singh",
            e3.id,
            t0 + timedelta(2),
            trust=Trust.UNTRUSTED,
        ),
    }
    with store.transaction():
        for x in f.values():
            sup.apply(ns, x)
    return {"caller": caller, "bank": bank, "upi": upi, "user": user, **f}


def test_entity_linking_alias_fuzzy_and_pronouns(store, ns, t0) -> None:
    g = _graph(store, ns, t0)
    cfg = gw.LinkConfig()
    seeds = {
        s.node_id
        for s in gw.link_entities(store, ns, ["Kaveri Natl Bank"], "What did my bank say?", cfg)
    }
    assert g["bank"].id in seeds and g["user"].id in seeds
    seeds2 = {s.node_id for s in gw.link_entities(store, ns, [], "Who is the caller?", cfg)}
    assert g["caller"].id in seeds2


def test_valid_time_filter(store, ns, t0) -> None:
    g = _graph(store, ns, t0)
    G = store.graph(ns)
    now = t0 + timedelta(days=10)
    view, _hist = gw.filtered_view(G, now, temporal=False, ignore_validity=False)
    assert g["name3"].id in view and g["name1"].id not in view
    view_t, hist_t = gw.filtered_view(G, now, temporal=True, ignore_validity=False)
    assert g["name1"].id in view_t and g["name1"].id in hist_t
    day1 = t0 + timedelta(hours=1)
    v1, _ = gw.filtered_view(G, day1, temporal=False, ignore_validity=False)
    assert g["name1"].id in v1 and g["name3"].id not in v1 and g["upi"].id not in v1
    v_all, _ = gw.filtered_view(G, now, temporal=False, ignore_validity=True)
    assert g["name1"].id in v_all


def test_multi_hop_ppr_reaches_upi_through_caller(store, ns, t0) -> None:
    g = _graph(store, ns, t0)
    G, _ = gw.filtered_view(
        store.graph(ns), t0 + timedelta(10), temporal=False, ignore_validity=False
    )
    nodes = gw.ego_nodes(G, [g["bank"].id], radius=5, cap=2000)
    assert g["upi"].id in nodes  # bank -> aff fact -> caller -> upi fact -> upi
    scores = gw.ppr(
        G, nodes, {g["bank"].id: 1.0}, alpha=0.85, max_iter=100, tol=1e-6, temporal=False
    )
    assert scores[g["upi"].id] > 0
    assert scores[g["aff"].id] > scores[g["upi"].id]


def test_ego_cap(store, ns, t0) -> None:
    g = _graph(store, ns, t0)
    assert len(gw.ego_nodes(store.graph(ns), [g["caller"].id], radius=5, cap=3)) == 3
