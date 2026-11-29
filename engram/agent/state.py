"""LangGraph state TypedDicts: WriteState, ReadState.

Spec: docs/16 §1, docs/17 §1. States carry plain data (pydantic models / dataclasses) between
thin LangGraph nodes; all logic lives in the functions the nodes call.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, TypedDict

from engram.graph.schema import SourceType, Trust
from engram.models import (
    AblationFlags,
    Candidate,
    Citation,
    EvidenceItem,
    Meter,
    QueryPlan,
    Seed,
    TraceEvent,
)


class WriteInput(TypedDict, total=False):
    ns: str
    text: str
    source_type: SourceType
    source_id: str
    turn_index: int | None
    speaker: str | None
    occurred_at: datetime
    trust: Trust | None
    actor: str
    no_trust: bool
    reextract: bool  # retry a queued episode (skip hash check / insert)


class WriteState(WriteInput, total=False):
    normalized: str
    episode_id: str
    status: str  # inserted | duplicate | blocked | quarantined | queued
    guard: dict[str, Any]  # redactions, flags, blocked_reason, trust, stored, clean, identifiers
    extraction: Any  # ExtractionOutcome
    decisions: list[dict[str, Any]]
    result: Any  # AddResult
    audit_ids: list[int]
    touched_entities: list[str]
    touched_facts: list[str]
    t0: float


class ReadState(TypedDict, total=False):
    ns: str
    question: str
    as_of: datetime
    tx_as_of: datetime | None
    mode: str
    ablate: AblationFlags
    plan: QueryPlan
    mentions: list[str]
    seeds: list[Seed]  # (node_id, score, source: "entity_link"|"bm25"|"dense")
    candidates: list[Candidate]  # facts/episodes with ppr, rrf, rerank scores
    evidence: list[EvidenceItem]  # final ordered evidence within token budget
    sufficient: bool
    missing: str
    retries: int
    query: str
    answer: str
    citations: list[Citation]
    abstained: bool
    abstain_reason: str | None
    meter: Meter
    trace: list[TraceEvent]  # feeds the "why" panel
    subgraph_nodes: list[str]
    degraded: bool
    warnings: list[str]
