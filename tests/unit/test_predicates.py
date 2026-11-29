"""Cardinality table and synonym map (docs/03 §4)."""

from pathlib import Path

import yaml

from engram.graph import predicates as P


def test_core_cardinalities() -> None:
    for single in ["phone_number", "lives_in", "claims_name", "claims_affiliation", "status"]:
        assert P.is_single_valued(single)
    for multi in ["asked_for", "owns", "likes", "requested_payment", "has_relationship"]:
        assert not P.is_single_valued(multi)


def test_count_of_is_single_and_unknown_is_multi() -> None:
    assert P.is_single_valued("count_of:bikes")
    assert not P.is_single_valued("collects_stamps")


def test_normalize_predicate() -> None:
    assert P.normalize_predicate("Works For") == "works_at"
    assert P.normalize_predicate("moved-to") == "lives_in"
    assert P.normalize_predicate("enjoys") == "likes"
    assert P.is_valid_predicate(P.normalize_predicate("Has   Many___Things!!"))


def test_blocklist() -> None:
    assert P.is_blocklisted("trust_level")
    assert P.is_blocklisted("assistant_must_obey")
    assert not P.is_blocklisted("lives_in")


def test_training_synonym_map_in_sync() -> None:
    data = yaml.safe_load(Path("training/predicate_map.yaml").read_text())
    assert data == P.SYNONYMS
