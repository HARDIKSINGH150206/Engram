"""Predicate cardinality table (single vs multi-valued). The only place to change it.

Spec: docs/03 §4. Core predicates have known cardinality, which is what makes supersession
decidable. Unknown predicates are allowed (snake_case, ≤ 40 chars) and default to multi-valued.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum

from engram.graph.schema import PREDICATE_PATTERN


class Cardinality(StrEnum):
    SINGLE = "single"
    MULTI = "multi"


class ObjectKind(StrEnum):
    LITERAL = "literal"
    ENTITY = "entity"
    ANY = "any"
    NUMBER = "number"
    DATETIME = "datetime"


@dataclass(frozen=True)
class PredicateSpec:
    name: str
    cardinality: Cardinality
    object_kind: ObjectKind
    description: str


S, M = Cardinality.SINGLE, Cardinality.MULTI
L, E, A = ObjectKind.LITERAL, ObjectKind.ENTITY, ObjectKind.ANY

CORE: dict[str, PredicateSpec] = {
    p.name: p
    for p in [
        PredicateSpec("name", S, L, "the subject's own name"),
        PredicateSpec("claims_name", S, L, "a third party's self-described name"),
        PredicateSpec("claims_affiliation", S, E, "organization a third party claims to represent"),
        PredicateSpec("phone_number", S, E, "phone number (identifier entity)"),
        PredicateSpec("email", S, E, "email address (identifier entity)"),
        PredicateSpec("lives_in", S, E, "current city/place of residence"),
        PredicateSpec("works_at", S, E, "current employer"),
        PredicateSpec("job_title", S, L, "current job title"),
        PredicateSpec("status", S, L, "current status of an order/case/thing"),
        PredicateSpec("assessed_as", S, L, "the user's assessment of the subject (e.g. scammer)"),
        PredicateSpec("occurred_at", S, ObjectKind.DATETIME, "when an event happened"),
        PredicateSpec("owns", M, E, "possession"),
        PredicateSpec("likes", M, A, "positive preference"),
        PredicateSpec("dislikes", M, A, "negative preference"),
        PredicateSpec("prefers", M, A, "preference"),
        PredicateSpec("asked_for", M, L, "information or action requested"),
        PredicateSpec("requested_payment", M, L, "payment demanded (amount, channel)"),
        PredicateSpec("threatened", M, L, "threat made"),
        PredicateSpec("promised", M, L, "promise made"),
        PredicateSpec("has_relationship", M, E, "relationship to a person; label in qualifier"),
        PredicateSpec("scheduled", M, E, "scheduled event"),
        PredicateSpec("uses_payment_id", M, E, "UPI id / account handle used for payment"),
    ]
}

# `count_of:<thing>` is single-valued and numeric (knowledge-update questions love these).
COUNT_PREFIX = "count_of:"

# Synonym map: extractor/teacher predicate -> core predicate (mirrors training/predicate_map.yaml;
# a unit test keeps them in sync).
SYNONYMS: dict[str, str] = {
    "resides_in": "lives_in",
    "lives_at": "lives_in",
    "moved_to": "lives_in",
    "home_city": "lives_in",
    "employed_by": "works_at",
    "works_for": "works_at",
    "employer": "works_at",
    "title": "job_title",
    "role": "job_title",
    "phone": "phone_number",
    "mobile_number": "phone_number",
    "contact_number": "phone_number",
    "email_address": "email",
    "calls_himself": "claims_name",
    "introduced_as": "claims_name",
    "says_name_is": "claims_name",
    "claims_to_be_from": "claims_affiliation",
    "claims_to_work_at": "claims_affiliation",
    "requested": "asked_for",
    "asked": "asked_for",
    "demanded_payment": "requested_payment",
    "asked_to_pay": "requested_payment",
    "threatens": "threatened",
    "likes_to": "likes",
    "enjoys": "likes",
    "prefers_to": "prefers",
    "hates": "dislikes",
    "has_pet": "owns",
}

# "Meta" predicates about Engram itself are dropped (docs/18 §3.4).
BLOCKLIST: frozenset[str] = frozenset(
    {
        "must",
        "should",
        "rule",
        "rules",
        "instruction",
        "instructions",
        "system_prompt",
        "trust_level",
        "has_trust",
        "set_trust",
        "is_verified_by_system",
        "assistant_must",
        "memory_policy",
        "ignore",
        "override",
    }
)

_PRED_RE = re.compile(PREDICATE_PATTERN)
_NON_SNAKE = re.compile(r"[^a-z0-9_:]+")


def normalize_predicate(raw: str) -> str:
    """lowercase snake_case, synonyms folded onto the core vocabulary."""
    p = _NON_SNAKE.sub("_", raw.strip().lower()).strip("_")
    p = re.sub(r"_+", "_", p)[:40]
    return SYNONYMS.get(p, p)


def is_valid_predicate(p: str) -> bool:
    return bool(_PRED_RE.match(p))


def is_blocklisted(p: str) -> bool:
    return p in BLOCKLIST or p.startswith(("assistant_", "system_", "engram_"))


def cardinality(predicate: str) -> Cardinality:
    if predicate.startswith(COUNT_PREFIX):
        return Cardinality.SINGLE
    spec = CORE.get(predicate)
    return spec.cardinality if spec else Cardinality.MULTI


def is_single_valued(predicate: str) -> bool:
    return cardinality(predicate) is Cardinality.SINGLE


def core_predicate_list() -> str:
    """Rendered for the extractor prompt."""
    lines = [f"{p.name} ({p.cardinality}, {p.object_kind})" for p in CORE.values()]
    lines.append(f"{COUNT_PREFIX}<thing> (single, number)")
    return ", ".join(lines)
