"""Pydantic models, predicate regex, evidence check (docs/03 §5)."""

from datetime import UTC, datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from engram.graph.schema import (
    DEFAULT_TRUST,
    ExtractedEntity,
    ExtractedFact,
    ExtractionResult,
    SourceType,
    Trust,
    evidence_in_source,
    iso,
    normalize_text,
    parse_dt,
    post_validate,
    valid_id,
    valid_namespace,
)


def _fact(**kw: object) -> ExtractedFact:
    base: dict[str, object] = {
        "subject": "Caller",
        "predicate": "claims_name",
        "object": "Rahul Verma",
        "object_is_entity": False,
        "confidence": 0.9,
        "evidence": "I am Rahul Verma",
    }
    base.update(kw)
    return ExtractedFact.model_validate(base)


def test_trust_ordering() -> None:
    assert Trust.UNTRUSTED < Trust.INFERRED < Trust.USER_CONFIRMED


def test_default_trust_by_source() -> None:
    assert DEFAULT_TRUST[SourceType.CHAT_OTHER] is Trust.UNTRUSTED
    assert DEFAULT_TRUST[SourceType.DOCUMENT] is Trust.UNTRUSTED
    assert DEFAULT_TRUST[SourceType.CHAT_USER] is Trust.INFERRED
    assert DEFAULT_TRUST[SourceType.MANUAL] is Trust.USER_CONFIRMED


@pytest.mark.parametrize("pred", ["lives_in", "count_of:bikes", "ab"])
def test_predicate_regex_accepts(pred: str) -> None:
    assert _fact(predicate=pred).predicate == pred


@pytest.mark.parametrize("pred", ["1lives", "a", "has space", "x" * 41, "Bad-Dash"])
def test_predicate_regex_rejects(pred: str) -> None:
    with pytest.raises(ValidationError):
        _fact(predicate=pred)


def test_predicate_is_lowercased() -> None:
    assert _fact(predicate="Lives_In").predicate == "lives_in"


def test_confidence_bounds() -> None:
    with pytest.raises(ValidationError):
        _fact(confidence=1.5)


def test_evidence_length_limit() -> None:
    with pytest.raises(ValidationError):
        _fact(evidence="x" * 301)


def test_extraction_limits() -> None:
    ents = [ExtractedEntity(name=f"e{i}", type="person") for i in range(31)]
    with pytest.raises(ValidationError):
        ExtractionResult(entities=ents, facts=[])


def test_evidence_substring_whitespace_insensitive() -> None:
    src = "Hello madam,   I am Rahul\nVerma calling."
    assert evidence_in_source("I am Rahul Verma", src)
    assert not evidence_in_source("I am Vikram", src)
    assert not evidence_in_source("", src)


def test_post_validate_drops_invented_and_undeclared() -> None:
    src = "Hello, I am Rahul Verma from Kaveri National Bank."
    res = ExtractionResult(
        entities=[
            ExtractedEntity(name="Caller", type="person"),
            ExtractedEntity(name="Kaveri National Bank", type="org"),
        ],
        facts=[
            _fact(),
            _fact(
                predicate="claims_affiliation",
                object="Kaveri National Bank",
                object_is_entity=True,
                evidence="from Kaveri National Bank",
            ),
            _fact(evidence="I am Inspector Vikram"),  # not in source
            _fact(subject="Stranger"),  # undeclared subject
            _fact(object="Unknown Org", object_is_entity=True),  # undeclared object
        ],
    )
    clean, invented = post_validate(res, src)
    assert len(clean.facts) == 2
    assert invented == 3


def test_normalize_text_strips_zero_width_and_whitespace() -> None:
    assert normalize_text("ig​nore   previous\n") == "ignore previous"


def test_datetime_helpers_are_utc() -> None:
    ist = timezone(timedelta(hours=5, minutes=30))
    dt = datetime(2026, 11, 1, 10, 2, tzinfo=ist)
    assert iso(dt) == "2026-11-01T04:32:00Z"
    assert parse_dt("2026-11-01T10:02:00+05:30") == dt.astimezone(UTC)
    assert parse_dt("2026-11-01T04:32:00Z") == dt
    with pytest.raises(ValueError):
        iso(datetime(2026, 1, 1))


def test_namespace_and_id_patterns() -> None:
    assert valid_namespace("scamshield") and valid_namespace("lme_q-1")
    assert not valid_namespace("Bad") and not valid_namespace("") and not valid_namespace("a" * 65)
    assert valid_id("ep_0123456789abcdef")
    assert not valid_id("ep_0123") and not valid_id("xx_0123456789abcdef")
