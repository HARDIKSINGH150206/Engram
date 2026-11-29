"""Query classification -> QueryPlan (rules first, LLM when ambiguous).

Spec: docs/16 §2. Rules are fast and deterministic; the optional LLM call (``ROUTER_LLM=true``)
is only made when no rule fires, and is counted in the meter.
"""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime

from engram.models import QueryPlan

_TEMPORAL = re.compile(
    r"\b(used to|before|previously|originally|at first|first|earlier|formerly|old|"
    r"how long ago|when did|when was|history|changed?|on day \d|back then|initially|"
    r"in (?:january|february|march|april|may|june|july|august|september|october|november|"
    r"december))\b",
    re.I,
)
_CURRENT = re.compile(
    r"\b(now|currently|current|latest|still|these days|today|at the moment)\b", re.I
)
_MULTIHOP = re.compile(
    r"\b(the (?:person|man|woman|caller|one|company) (?:who|that|which)|"
    r"which \w+ did the|who (?:claimed|said|gave|asked)|whose)\b",
    re.I,
)
_AGGREGATE = re.compile(
    r"\b(how many|total|list all|all the|everything|so far|what (?:all|else))"
    r"\b",
    re.I,
)
_PREFERENCE = re.compile(
    r"\b(recommend|suggest|would i like|prefer|favou?rite|what should i)\b", re.I
)
_VERBATIM = re.compile(
    r"(\"|“|\bexactly\b|\bword for word\b|\bwhat did (?:you|the assistant) "
    r"say\b|\bquote\b)",
    re.I,
)
_ISO_DATE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")
_ON_DATE = re.compile(r"\b(?:on|as of|at|by)\s+(\d{4}-\d{2}-\d{2})\b", re.I)


def route_rules(question: str, as_of: datetime | None = None) -> QueryPlan:
    signals: list[str] = []
    plan = QueryPlan(as_of=as_of)
    if _TEMPORAL.search(question) or _ISO_DATE.search(question):
        plan.temporal = True
        signals.append("temporal")
    if _CURRENT.search(question):
        signals.append("current")
        if not _TEMPORAL.search(question):
            plan.temporal = False
    m = _ON_DATE.search(question)
    if m:
        plan.as_of = datetime.fromisoformat(m.group(1)).replace(hour=23, minute=59, tzinfo=UTC)
        signals.append("explicit_date")
    if _MULTIHOP.search(question):
        plan.hops = 2
        signals.append("multi_hop")
    if _AGGREGATE.search(question):
        plan.top_k = 16
        signals.append("aggregate")
    if _PREFERENCE.search(question):
        plan.hops = max(plan.hops, 1)
        signals.append("preference")
    if _VERBATIM.search(question):
        plan.mode = "both"
        plan.rag_weight = 0.8
        signals.append("verbatim")
    plan.signals = signals
    return plan


def parse_llm_plan(text: str, base: QueryPlan) -> QueryPlan:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return base
    try:
        data = json.loads(m.group(0))
    except json.JSONDecodeError:
        return base
    plan = base.model_copy()
    if data.get("mode") in ("graph", "rag", "both"):
        plan.mode = data["mode"]
    if data.get("hops") in (1, 2):
        plan.hops = int(data["hops"])
    if isinstance(data.get("temporal"), bool):
        plan.temporal = data["temporal"]
    plan.used_llm = True
    plan.signals = [*plan.signals, "llm"]
    return plan


def is_ambiguous(plan: QueryPlan) -> bool:
    return not plan.signals
