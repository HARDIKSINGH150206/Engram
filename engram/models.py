"""API-facing result types shared by api.py, the agent flows, HTTP, MCP, UI and eval.

Spec: docs/04 §1 (result types) and docs/16 §1 (read-state pieces). Graph records themselves
live in ``engram.graph.schema``.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from engram.graph.schema import FactStatus, Trust

AddStatus = Literal["inserted", "duplicate", "blocked", "quarantined", "queued"]
Mode = Literal["auto", "graph", "rag", "both", "okf"]


class Turn(BaseModel):
    """One conversation turn (docs/04 §4 JSONL format)."""

    session_id: str
    turn_index: int
    speaker: str
    occurred_at: datetime
    text: str


class AddResult(BaseModel):
    episode_id: str
    status: AddStatus
    facts_inserted: list[str] = []
    facts_superseded: list[tuple[str, str]] = []  # (new_id, old_id)
    facts_corroborated: list[str] = []
    conflicts_opened: list[int] = []
    redactions: list[str] = []  # PII types redacted
    flags: list[str] = []  # injection / poisoning flags
    blocked_reason: str | None = None  # guardrail message, human readable
    audit_ids: list[int] = []
    latency_ms: int = 0


class AblationFlags(BaseModel):
    no_graph: bool = False
    no_rerank: bool = False
    no_supersession: bool = False
    no_trust: bool = False

    @classmethod
    def parse(cls, names: str | list[str] | None) -> AblationFlags:
        if not names:
            return cls()
        items = names.split(",") if isinstance(names, str) else names
        return cls(**{n.strip(): True for n in items if n.strip()})

    def label(self) -> str:
        on = [k for k, v in self.model_dump().items() if v]
        return "+".join(on) if on else "full"


class QueryPlan(BaseModel):
    mode: Literal["graph", "rag", "both"] = "both"
    hops: int = 1
    temporal: bool = False
    as_of: datetime | None = None
    top_k: int = 10
    rag_weight: float = 0.5
    signals: list[str] = []
    used_llm: bool = False


class Seed(BaseModel):
    node_id: str
    score: float
    source: Literal["entity_link", "bm25", "dense", "rrf"]


class Candidate(BaseModel):
    node_id: str  # fa_ or ep_
    kind: Literal["fact", "episode"]
    text: str
    episode_ids: list[str]
    ppr: float = 0.0
    rrf: float = 0.0
    rerank: float = 0.0
    score: float = 0.0
    historical: bool = False
    valid_from: datetime | None = None
    valid_to: datetime | None = None
    trust: int | None = None
    occurred_at: datetime | None = None


class EvidenceItem(BaseModel):
    ref_id: str  # the id the model is asked to cite (ep_…)
    node_id: str  # fa_… or ep_…
    text: str  # rendered evidence line
    tokens: int
    score: float


class TraceEvent(BaseModel):
    stage: str
    ms: int
    details: dict[str, Any] = {}


class Citation(BaseModel):
    episode_id: str
    fact_ids: list[str] = []
    snippet: str  # ≤ 240 chars from episode.text_redacted
    occurred_at: datetime


class Meter(BaseModel):
    tokens_in: int = 0
    tokens_out: int = 0
    latency_ms: int = 0
    stages: dict[str, int] = {}  # route, seed, expand, rerank, sufficiency, answer (ms)
    retries: int = 0
    degraded: bool = False
    llm_calls: int = 0


class SubgraphView(BaseModel):
    node_ids: list[str] = []
    edge_ids: list[str] = []
    seed_ids: list[str] = []


class AskResult(BaseModel):
    ask_id: str
    answer: str
    abstained: bool
    abstain_reason: str | None = None  # "insufficient_evidence" | "invalid_citation" | "guardrail"
    citations: list[Citation] = []
    subgraph: SubgraphView = Field(default_factory=SubgraphView)
    plan: QueryPlan = Field(default_factory=QueryPlan)
    meter: Meter = Field(default_factory=Meter)
    evidence: list[EvidenceItem] = []
    warnings: list[str] = []

    def to_mcp(self) -> dict[str, Any]:
        return {
            "answer": self.answer,
            "abstained": self.abstained,
            "abstain_reason": self.abstain_reason,
            "citations": [
                {
                    "episode_id": c.episode_id,
                    "snippet": c.snippet,
                    "occurred_at": c.occurred_at.isoformat(),
                }
                for c in self.citations
            ],
            "plan": self.plan.model_dump(mode="json"),
            "ask_id": self.ask_id,
        }


class FactView(BaseModel):
    id: str
    subject_id: str
    subject: str
    predicate: str
    object: str
    object_id: str | None = None
    qualifier: str | None = None
    text: str
    valid_from: datetime
    valid_to: datetime | None
    recorded_at: datetime
    confidence: float
    trust: Trust
    status: FactStatus
    episode_id: str
    source_episodes: list[str] = []
    supersedes: list[str] = []
    superseded_by: list[str] = []


class AuditRow(BaseModel):
    id: int
    ts: datetime
    namespace: str
    actor: str
    action: str
    target_id: str | None
    source_episode_id: str | None
    trust: int | None
    decision: str
    details: dict[str, Any] = {}


class WhyReport(BaseModel):
    ask_id: str
    question: str
    plan: QueryPlan
    trace: list[TraceEvent]
    citations: list[Citation]
    evidence: list[EvidenceItem]
    audit: list[AuditRow]


class ForgetPreview(BaseModel):
    target_id: str
    token: str
    expires_in_s: int
    cascade: dict[str, list[str]]  # {"facts": [...], "entities": [...], "episodes": [...]}


class ForgetResult(BaseModel):
    target_id: str
    forgotten: dict[str, list[str]]
    audit_ids: list[int] = []


class ConflictView(BaseModel):
    id: int
    namespace: str
    existing: FactView
    proposed: FactView
    reason: str
    status: str
    created_at: datetime
    resolved_at: datetime | None = None
    resolved_by: str | None = None


class StatsView(BaseModel):
    namespace: str
    episodes: int
    entities: int
    facts_active: int
    facts_historical: int
    facts_conflicted: int
    facts_forgotten: int
    conflicts_open: int
    audit_rows: int
    first_occurred_at: datetime | None = None
    last_occurred_at: datetime | None = None


class HealthView(BaseModel):
    ok: bool
    lmstudio_reachable: bool
    models: list[str] = []
    missing_models: list[str] = []
    db_ok: bool
    fake_llm: bool
    detail: str = ""
