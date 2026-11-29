"""Entity resolution (docs/17 §3): exact, fuzzy, embedding with co-mention guard, specials."""

from engram.graph import ids
from engram.graph.resolve import EntityResolver, match_key
from engram.graph.schema import Edge, EdgeType, EntityType, ExtractedEntity, utcnow
from engram.retrieve.dense import HashEmbedder


def _e(name: str, t: str = "person", aliases: list[str] | None = None) -> ExtractedEntity:
    return ExtractedEntity(name=name, type=t, aliases=aliases or [])


def test_match_key_strips_honorifics_but_keeps_titles() -> None:
    assert match_key("Mr. Rahul  Verma") == "rahul verma"
    assert match_key("Inspector Vikram Singh") == "inspector vikram singh"


def test_specials_and_pronouns(store, ns) -> None:
    r = EntityResolver(store, user_aliases=["Asha"])
    sp = r.ensure_specials(ns)
    assert set(sp) == {"User", "Caller", "Assistant"}
    assert r.resolve(ns, _e("I")).entity_id == sp["User"]
    assert r.resolve(ns, _e("Asha")).entity_id == sp["User"]
    assert r.resolve(ns, _e("caller")).entity_id == sp["Caller"]


def test_exact_alias_and_new(store, ns) -> None:
    r = EntityResolver(store)
    a = r.resolve(ns, _e("Kaveri National Bank", "org"))
    assert a.created and a.method == "new"
    b = r.resolve(ns, _e("kaveri national bank", "org"))
    assert b.entity_id == a.entity_id and b.method == "exact"
    other_type = r.resolve(ns, _e("Kaveri National Bank", "place"))
    assert other_type.entity_id != a.entity_id


def test_fuzzy_threshold(store, ns) -> None:
    r = EntityResolver(store)
    a = r.resolve(ns, _e("Kaveri National Bank", "org"))
    assert r.resolve(ns, _e("Kaveri Natonal Bank", "org")).method == "fuzzy"
    assert r.resolve(ns, _e("Kaveri Cooperative Society", "org")).entity_id != a.entity_id
    ent = store.get_entity(ns, a.entity_id)
    assert "Kaveri Natonal Bank" in ent.aliases


def test_two_rahuls_not_merged_without_shared_context(store, ns) -> None:
    r = EntityResolver(store, embedder=HashEmbedder(), embed_min=0.5)
    a = r.resolve(ns, _e("Rahul Verma"))
    b = r.resolve(ns, _e("Rahul Varma Sharma"), co_mentions={"en_nobodyknows0000"})
    assert a.entity_id != b.entity_id


def test_embedding_merge_requires_co_mention(store, ns, t0) -> None:
    r = EntityResolver(store, embedder=HashEmbedder(), embed_min=0.3, fuzzy_min=99)
    a = r.resolve(ns, _e("Cyber Crime Cell", "org"))
    bank = r.resolve(ns, _e("Kaveri National Bank", "org"))
    ep = "ep_00000000000000aa"
    for dst in (a.entity_id, bank.entity_id):
        store.add_edge(
            ns,
            Edge(
                id=ids.edge_id("MENTIONS", ep, dst),
                namespace=ns,
                type=EdgeType.MENTIONS,
                src=ep,
                dst=dst,
                created_at=utcnow(),
            ),
        )
    m = r.resolve(ns, _e("Cyber Cell", "org"), co_mentions={bank.entity_id})
    assert m.entity_id == a.entity_id and m.method == "embedding"


def test_identifier_hash_alias_matches_masked_forms(store, ns) -> None:
    r = EntityResolver(store)
    a = r.resolve(ns, _e("+91 00000 ••222", "identifier"), extra_aliases=["idh_aaaaaaaaaaaaaaaa"])
    b = r.resolve(ns, _e("+91 00000 ••222", "identifier"), extra_aliases=["idh_aaaaaaaaaaaaaaaa"])
    c = r.resolve(ns, _e("+91 00000 ••222", "identifier"), extra_aliases=["idh_bbbbbbbbbbbbbbbb"])
    assert a.entity_id == b.entity_id
    assert store.get_entity(ns, a.entity_id).type is EntityType.IDENTIFIER
    assert c.entity_id != a.entity_id  # same masked display, different number
