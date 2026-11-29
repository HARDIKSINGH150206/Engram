"""Deterministic hashing and idempotency (docs/03 §2)."""

from engram.graph import ids
from engram.graph.schema import EntityType


def test_episode_id_deterministic_and_whitespace_normalized() -> None:
    a = ids.episode_id("ns", "s1", 0, "Hello   world")
    b = ids.episode_id("ns", "s1", 0, "Hello world\n")
    assert a == b and a.startswith("ep_") and len(a) == 19


def test_episode_id_depends_on_every_field() -> None:
    base = ids.episode_id("ns", "s1", 0, "hi")
    assert base != ids.episode_id("ns2", "s1", 0, "hi")
    assert base != ids.episode_id("ns", "s2", 0, "hi")
    assert base != ids.episode_id("ns", "s1", 1, "hi")
    assert base != ids.episode_id("ns", "s1", 0, "hello")


def test_separator_prevents_field_boundary_forgery() -> None:
    assert ids.episode_id("ab", "c", 0, "x") != ids.episode_id("a", "bc", 0, "x")


def test_entity_id_casefolds_name() -> None:
    assert ids.entity_id("ns", EntityType.PERSON, "Rahul Verma") == ids.entity_id(
        "ns", "person", "rahul  verma"
    )
    assert ids.entity_id("ns", "person", "X") != ids.entity_id("ns", "org", "X")


def test_object_key() -> None:
    assert ids.object_key("en_0123456789abcdef", None) == "en_0123456789abcdef"
    assert ids.object_key(None, "  OTP ") == "lit:otp"


def test_fact_id_corroboration_is_a_new_node() -> None:
    a = ids.fact_id("ns", "en_1", "lives_in", "en_2", "ep_a")
    b = ids.fact_id("ns", "en_1", "lives_in", "en_2", "ep_b")
    assert a != b and a.startswith("fa_")
    assert ids.fact_id("ns", "en_1", "has_relationship", "en_2", "ep_a", "sister") != ids.fact_id(
        "ns", "en_1", "has_relationship", "en_2", "ep_a", "brother"
    )


def test_topic_id_order_independent() -> None:
    assert ids.topic_id("ns", ["b", "a"]) == ids.topic_id("ns", ["a", "b"])


def test_keyed_identifier_hash_ignores_formatting() -> None:
    k = "test-key"
    a = ids.keyed_identifier_hash(k, "+91 00000 11111")
    assert a == ids.keyed_identifier_hash(k, "+91-00000-11111")
    assert a != ids.keyed_identifier_hash("other", "+91 00000 11111")
    assert a.startswith("idh_")
