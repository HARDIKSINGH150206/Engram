"""Store CRUD, namespace required, append-only audit trigger, NetworkX view (docs/03 §7-§10)."""

import sqlite3
from datetime import timedelta

import pytest

from engram import audit
from engram.errors import NamespaceError, NotFound
from engram.graph import ids
from engram.graph.schema import Edge, EdgeType, FactStatus, utcnow
from engram.graph.store import Store
from tests.helpers import make_entity, make_episode, make_fact


def test_wal_and_schema_version(store: Store, ns: str) -> None:
    assert store._q("PRAGMA journal_mode")[0][0] == "wal"
    rows = store.admin_raw_sql("SELECT value FROM meta WHERE key='schema_version'")
    assert rows[0][0] == "1"


def test_duplicate_episode_is_noop(store: Store, ns: str, t0) -> None:
    ep = make_episode(ns, "I moved to Pune.", t0)
    assert store.insert_episode(ns, ep) is True
    assert store.insert_episode(ns, ep) is False
    assert store.counts(ns)["episodes"] == 1
    assert store.get_episode(ns, ep.id).text_redacted == "I moved to Pune."


@pytest.mark.parametrize("bad", ["", "Has Upper", "x" * 65, None])
def test_namespace_required_and_validated(store: Store, bad) -> None:
    with pytest.raises(NamespaceError):
        store.list_facts(bad)


def test_namespace_mismatch_rejected(store: Store, ns: str, t0) -> None:
    with pytest.raises(NamespaceError):
        store.insert_episode("other", make_episode(ns, "hi", t0))


def test_namespaces_are_isolated(store: Store, t0) -> None:
    a, b = "nsa", "nsb"
    ep = make_episode(a, "hello", t0)
    store.insert_episode(a, ep)
    assert store.list_episodes(b) == []
    with pytest.raises(NotFound):
        store.get_episode(b, ep.id)


def test_fact_roundtrip_and_update(store: Store, ns: str, t0) -> None:
    ep = make_episode(ns, "I live in Pune", t0)
    store.insert_episode(ns, ep)
    user = make_entity(ns, "User")
    store.upsert_entity(ns, user)
    f = make_fact(ns, user.id, "lives_in", "Pune", ep.id, t0)
    assert store.insert_fact(ns, f)
    got = store.get_fact(ns, f.id)
    assert got.object_literal == "Pune" and got.valid_to is None
    store.update_fact(ns, f.id, valid_to=t0 + timedelta(days=1), status=FactStatus.SUPERSEDED)
    got = store.get_fact(ns, f.id)
    assert got.status is FactStatus.SUPERSEDED and got.valid_to == t0 + timedelta(days=1)
    with pytest.raises(ValueError):
        store.update_fact(ns, f.id, predicate="evil")


def test_fact_requires_exactly_one_object(store: Store, ns: str, t0) -> None:
    ep = make_episode(ns, "x", t0)
    store.insert_episode(ns, ep)
    user = make_entity(ns, "User")
    store.upsert_entity(ns, user)
    f = make_fact(ns, user.id, "likes", "tea", ep.id, t0).model_copy(
        update={"object_literal": None}
    )
    with pytest.raises(sqlite3.IntegrityError):
        store.insert_fact(ns, f)


def test_audit_is_append_only(store: Store, ns: str) -> None:
    rid = audit.record(
        store,
        ns,
        actor="ingest",
        action=audit.Action.INSERTED,
        decision="allow",
        target_id="fa_0123456789abcdef",
    )
    with pytest.raises(sqlite3.DatabaseError, match="append-only"):
        store._conn.execute("UPDATE audit_log SET decision='x' WHERE id=?", (rid,))
    with pytest.raises(sqlite3.DatabaseError, match="append-only"):
        store._conn.execute("DELETE FROM audit_log WHERE id=?", (rid,))
    assert audit.rows(store, ns)[0].decision == "allow"


def test_audit_rejects_content(store: Store, ns: str) -> None:
    with pytest.raises(ValueError):
        audit.record(
            store,
            ns,
            actor="ingest",
            action="inserted",
            decision="allow",
            details={"text": "my secret story"},
        )
    with pytest.raises(ValueError):
        audit.record(store, ns, actor="hacker", action="inserted", decision="allow")


def test_transaction_rollback(store: Store, ns: str, t0) -> None:
    ep = make_episode(ns, "rollback me", t0)
    with pytest.raises(RuntimeError), store.transaction():
        store.insert_episode(ns, ep)
        raise RuntimeError("boom")
    assert not store.has_episode(ns, ep.id)


def test_graph_view_cached_and_invalidated(store: Store, ns: str, t0) -> None:
    ep = make_episode(ns, "I live in Pune", t0)
    store.insert_episode(ns, ep)
    user = make_entity(ns, "User")
    store.upsert_entity(ns, user)
    f = make_fact(ns, user.id, "lives_in", "Pune", ep.id, t0)
    store.insert_fact(ns, f)
    g1 = store.graph(ns)
    assert store.graph(ns) is g1
    store.add_edge(
        ns,
        Edge(
            id=ids.edge_id("DERIVED_FROM", f.id, ep.id),
            namespace=ns,
            type=EdgeType.DERIVED_FROM,
            src=f.id,
            dst=ep.id,
            weight=0.5,
            created_at=utcnow(),
        ),
    )
    g2 = store.graph(ns)
    assert g2 is not g1
    assert g2.nodes[f.id]["kind"] == "fact" and g2.has_edge(f.id, ep.id)


def test_conflicts_lifecycle(store: Store, ns: str) -> None:
    cid = store.open_conflict(ns, "fa_0000000000000001", "fa_0000000000000002", "trust")
    assert [c["id"] for c in store.list_conflicts(ns)] == [cid]
    store.resolve_conflict(ns, cid, "kept_existing", "ui")
    assert store.list_conflicts(ns) == []
    assert store.get_conflict(ns, cid)["status"] == "kept_existing"


def test_admin_raw_sql_is_read_only(store: Store) -> None:
    with pytest.raises(ValueError):
        store.admin_raw_sql("DELETE FROM facts")


def test_reopen_existing_db(settings, ns: str, t0) -> None:
    s1 = Store(settings.engram_db_path)
    s1.insert_episode(ns, make_episode(ns, "persist", t0))
    s1.close()
    s2 = Store(settings.engram_db_path)
    assert s2.counts(ns)["episodes"] == 1
    s2.close()
