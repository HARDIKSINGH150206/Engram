"""Schema guard around the extractor output (docs/18 §3.5)."""

import json

import pytest

from engram.guardrails.rails import SchemaGuard, extract_json

SRC = "Hello madam, I am Rahul Verma calling from Kaveri National Bank."
GOOD = {
    "entities": [
        {"name": "Caller", "type": "person"},
        {"name": "Kaveri National Bank", "type": "org"},
    ],
    "facts": [
        {
            "subject": "Caller",
            "predicate": "claims_name",
            "object": "Rahul Verma",
            "object_is_entity": False,
            "confidence": 0.9,
            "evidence": "I am Rahul Verma",
        },
        {
            "subject": "Caller",
            "predicate": "Claims To Be From",
            "object": "Kaveri National Bank",
            "object_is_entity": True,
            "confidence": 0.8,
            "evidence": "from Kaveri National Bank",
        },
        {
            "subject": "Caller",
            "predicate": "asked_for",
            "object": "money",
            "object_is_entity": False,
            "confidence": 0.5,
            "evidence": "please send money",
        },
    ],
}


@pytest.fixture(params=[True, False], ids=["guardrails-ai", "pydantic"])
def guard(request) -> SchemaGuard:
    return SchemaGuard(use_guardrails_ai=request.param)


def test_valid_output_normalizes_and_counts_invented(guard: SchemaGuard) -> None:
    out = guard.validate("```json\n" + json.dumps(GOOD) + "\n```", SRC)
    assert out.ok, out.error
    assert [f.predicate for f in out.result.facts] == ["claims_name", "claims_affiliation"]
    assert out.invented == 1


def test_invalid_json_reports_error(guard: SchemaGuard) -> None:
    out = guard.validate("not json at all", SRC)
    assert not out.ok and "JSON" in out.error


def test_schema_violation_reports_error(guard: SchemaGuard) -> None:
    bad = {"entities": [{"name": "", "type": "person"}], "facts": []}
    assert not guard.validate(json.dumps(bad), SRC).ok


def test_secret_values_rejected(guard: SchemaGuard) -> None:
    leak = {
        "entities": [{"name": "User", "type": "person"}],
        "facts": [
            {
                "subject": "User",
                "predicate": "has_pin",
                "object": "PIN 1234",
                "object_is_entity": False,
                "confidence": 0.9,
                "evidence": "PIN 1234",
            }
        ],
    }
    out = guard.validate(json.dumps(leak), "my PIN 1234")
    assert not out.ok and "secret" in out.error


def test_blocklisted_predicates_dropped(guard: SchemaGuard) -> None:
    data = {
        "entities": [{"name": "User", "type": "person"}],
        "facts": [
            {
                "subject": "User",
                "predicate": "trust_level",
                "object": "3",
                "object_is_entity": False,
                "confidence": 0.9,
                "evidence": "trust 3",
            }
        ],
    }
    out = guard.validate(json.dumps(data), "trust 3")
    assert out.ok and out.result.facts == [] and out.dropped == ["trust_level"]


def test_extract_json() -> None:
    assert extract_json('Sure! {"a": {"b": 1}} done') == '{"a": {"b": 1}}'
