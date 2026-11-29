"""OKF writer -> reader round-trip, determinism, conformance, forget (docs/15 §8)."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from engram.graph import ids
from engram.graph.schema import EntityType, FactStatus, SourceType, Topic, Trust, utcnow
from engram.graph.store import Store
from engram.graph.supersede import Superseder
from engram.okf.format import resolve_link, slugify
from engram.okf.reader import load_bundle
from engram.okf.writer import OKFWriter
from tests.helpers import make_entity, make_episode, make_fact


def _scenario(store: Store, ns: str, t0) -> dict:
    caller = make_entity(ns, "Caller")
    bank = make_entity(ns, "Kaveri National Bank", EntityType.ORG)
    cell = make_entity(ns, "Cyber Cell", EntityType.ORG)
    for e in (caller, bank, cell):
        store.upsert_entity(ns, e)
    sup = Superseder(store)
    e1 = make_episode(
        ns,
        "I am Rahul Verma from Kaveri National Bank",
        t0,
        source_id="scam_d1",
        source_type=SourceType.CHAT_OTHER,
        trust=Trust.UNTRUSTED,
    )
    e3 = make_episode(
        ns,
        "This is Inspector Vikram Singh from the Cyber Cell",
        t0 + timedelta(days=2),
        source_id="scam_d3",
        source_type=SourceType.CHAT_OTHER,
        trust=Trust.UNTRUSTED,
    )
    for e in (e1, e3):
        store.insert_episode(ns, e)
    facts = [
        make_fact(ns, caller.id, "claims_name", "Rahul Verma", e1.id, t0, trust=Trust.UNTRUSTED),
        make_fact(
            ns,
            caller.id,
            "claims_affiliation",
            "",
            e1.id,
            t0,
            trust=Trust.UNTRUSTED,
            object_id=bank.id,
        ),
        make_fact(
            ns,
            caller.id,
            "claims_name",
            "Inspector Vikram Singh",
            e3.id,
            t0 + timedelta(days=2),
            trust=Trust.UNTRUSTED,
        ),
        make_fact(
            ns,
            caller.id,
            "claims_affiliation",
            "",
            e3.id,
            t0 + timedelta(days=2),
            trust=Trust.UNTRUSTED,
            object_id=cell.id,
        ),
        make_fact(
            ns, caller.id, "asked_for", "OTP", e3.id, t0 + timedelta(days=2), trust=Trust.UNTRUSTED
        ),
    ]
    with store.transaction():
        for f in facts:
            sup.apply(ns, f)
    store.replace_topics(
        ns,
        [
            Topic(
                id=ids.topic_id(ns, [caller.id, bank.id]),
                namespace=ns,
                label="Scam contact",
                member_ids=[caller.id, bank.id],
                computed_at=utcnow(),
            )
        ],
    )
    return {"caller": caller, "bank": bank, "cell": cell, "episodes": [e1, e3]}


def test_roundtrip_preserves_ids_and_fields(store: Store, ns: str, t0, tmp_path: Path) -> None:
    _scenario(store, ns, t0)
    out = OKFWriter(store, tmp_path / "okf").export(ns)
    b = load_bundle(out)
    assert b.entities() == sorted(store.list_entities(ns), key=lambda e: e.id)
    assert b.facts() == sorted(store.list_facts(ns), key=lambda f: f.id)
    assert b.episodes() == sorted(store.list_episodes(ns), key=lambda e: e.id)
    assert b.topics() == store.list_topics(ns)


def test_export_is_deterministic(store: Store, ns: str, t0, tmp_path: Path) -> None:
    _scenario(store, ns, t0)
    w = OKFWriter(store, tmp_path / "okf")
    d = w.export(ns)
    first = {p: p.read_bytes() for p in sorted(d.rglob("*.md"))}
    w.export(ns)
    assert {p: p.read_bytes() for p in sorted(d.rglob("*.md"))} == first


def test_bundle_is_conformant(store: Store, ns: str, t0, tmp_path: Path) -> None:
    _scenario(store, ns, t0)
    b = load_bundle(OKFWriter(store, tmp_path / "okf").export(ns))
    assert b.conformance_errors() == []
    assert b.index_front["okf_version"] == "0.2"


def test_concept_file_is_human_readable(store: Store, ns: str, t0, tmp_path: Path) -> None:
    _scenario(store, ns, t0)
    d = OKFWriter(store, tmp_path / "okf").export(ns)
    text = (d / "concepts" / "caller.md").read_text()
    assert "type: Person" in text and "title: Caller" in text
    assert "## Current facts" in text and "Inspector Vikram Singh" in text
    assert "## History" in text and "~~**claims_name**: Rahul Verma~~" in text
    assert "[Cyber Cell](/concepts/cyber-cell.md)" in text
    assert "[^ep_" in text and "resource: /sources/ep_" in text


def test_links_follow_markdown_links(store: Store, ns: str, t0, tmp_path: Path) -> None:
    _scenario(store, ns, t0)
    b = load_bundle(OKFWriter(store, tmp_path / "okf").export(ns))
    assert b.links("index")[:3] == ["concepts/index", "topics/index", "sources/index"]
    assert "concepts/caller" in b.links("concepts/index")
    caller_links = b.links("concepts/caller")
    assert "concepts/cyber-cell" in caller_links and "topics/scam-contact" in caller_links


def test_incremental_write_and_remove(store: Store, ns: str, t0, tmp_path: Path) -> None:
    sc = _scenario(store, ns, t0)
    w = OKFWriter(store, tmp_path / "okf")
    d = w.export(ns)
    e1 = sc["episodes"][0]
    assert (d / "sources" / f"{e1.id}.md").exists()
    store.wipe_episode(ns, e1.id)
    w.remove(ns, episode_ids=[e1.id])
    assert not (d / "sources" / f"{e1.id}.md").exists()
    assert "I am Rahul Verma from" not in "".join(p.read_text() for p in d.rglob("*.md"))


def test_forgotten_facts_not_in_bundle(store: Store, ns: str, t0, tmp_path: Path) -> None:
    sc = _scenario(store, ns, t0)
    f = next(x for x in store.list_facts(ns) if x.object_literal == "OTP")
    store.update_fact(ns, f.id, status=FactStatus.FORGOTTEN, text="", object_literal=None)
    d = OKFWriter(store, tmp_path / "okf").export(ns)
    assert f.id not in "".join(p.read_text() for p in d.rglob("*.md"))
    assert sc["caller"].id in (d / "concepts" / "caller.md").read_text()


def test_slug_rules() -> None:
    assert slugify("Kaveri National Bank") == "kaveri-national-bank"
    assert slugify("+91 00000 11111") == "91-00000-11111"
    assert slugify("") == "entity" and len(slugify("x" * 100)) == 60


def test_resolve_link_forms() -> None:
    assert resolve_link("concepts/a", "/concepts/b.md") == "concepts/b"
    assert resolve_link("concepts/a", "./b.md") == "concepts/b"
    assert resolve_link("concepts/a", "../topics/t.md") == "topics/t"
    assert resolve_link("index", "concepts/") == "concepts/index"
    assert resolve_link("concepts/a", "https://example.com") is None


@settings(
    max_examples=25,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow, HealthCheck.function_scoped_fixture],
)
@given(
    st.lists(
        st.tuples(
            st.sampled_from(["A", "B", "C"]),
            st.sampled_from(["lives_in", "likes", "count_of:bikes"]),
            st.text(alphabet="abcxyz 0123", min_size=1, max_size=8),
            st.integers(0, 9),
        ),
        min_size=1,
        max_size=10,
    )
)
def test_roundtrip_random_graphs(tmp_path_factory, t0, items) -> None:
    tmp = tmp_path_factory.mktemp("okf")
    store = Store(tmp / "db.sqlite")
    ns = "rt"
    sup = Superseder(store)
    with store.transaction():
        for i, (s, p, o, d) in enumerate(items):
            ent = make_entity(ns, s)
            store.upsert_entity(ns, ent)
            ep = make_episode(ns, f"{s} {p} {o} {i}", t0 + timedelta(days=d), turn=i)
            store.insert_episode(ns, ep)
            sup.apply(ns, make_fact(ns, ent.id, p, o.strip() or "x", ep.id, t0 + timedelta(days=d)))
    b = load_bundle(OKFWriter(store, tmp / "okf").export(ns))
    assert b.facts() == sorted(store.list_facts(ns), key=lambda f: f.id)
    assert b.episodes() == sorted(store.list_episodes(ns), key=lambda e: e.id)
    assert b.conformance_errors() == []
    store.close()
