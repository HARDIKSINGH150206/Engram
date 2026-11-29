"""Rule-based router (docs/16 §2)."""

from datetime import UTC, datetime

import pytest

from engram.models import QueryPlan
from engram.retrieve.router import is_ambiguous, parse_llm_plan, route_rules


@pytest.mark.parametrize(
    ("q", "signal"),
    [
        ("What name did the caller use before?", "temporal"),
        ("Where did I live previously?", "temporal"),
        ("What number is the caller using now?", "current"),
        ("Which UPI id was given by the person who claimed to be from the bank?", "multi_hop"),
        ("How many times did the caller ask for money?", "aggregate"),
        ("What has the caller asked so far?", "aggregate"),
        ("Can you recommend a restaurant I would like?", "preference"),
        ('What exactly did you say about "the KYC app"?', "verbatim"),
    ],
)
def test_signals(q: str, signal: str) -> None:
    assert signal in route_rules(q).signals


def test_effects() -> None:
    assert route_rules("Who did the caller claim to be before?").temporal
    assert not route_rules("Who is the caller now?").temporal
    assert route_rules("the person who claimed to be from the bank").hops == 2
    assert route_rules("list all requests").top_k == 16
    assert route_rules("what did you say exactly").rag_weight == 0.8


def test_explicit_date_sets_as_of() -> None:
    p = route_rules("What number was the caller using on 2026-11-01?")
    assert p.temporal and p.as_of == datetime(2026, 11, 1, 23, 59, tzinfo=UTC)


def test_ambiguity_and_llm_plan_parsing() -> None:
    p = route_rules("Tell me about Rohan")
    assert is_ambiguous(p)
    q = parse_llm_plan('ok {"mode": "graph", "hops": 2, "temporal": true}', p)
    assert (q.mode, q.hops, q.temporal, q.used_llm) == ("graph", 2, True, True)
    assert parse_llm_plan("garbage", QueryPlan()) == QueryPlan()
