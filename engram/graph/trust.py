"""Trust ordering and gate: can_supersede(new, old) -> ALLOW | CONFLICT.

Spec: docs/17 §5, ADR-0016. Trust comes from the channel (source type), never from text
(CLAUDE.md hard rule 6); this module only compares levels that were already assigned.
"""

from __future__ import annotations

from enum import StrEnum

from engram.graph.schema import DEFAULT_TRUST, Fact, SourceType, Trust


class GateDecision(StrEnum):
    ALLOW = "allow"
    CONFLICT = "conflict"


LABELS: dict[Trust, str] = {
    Trust.UNTRUSTED: "untrusted",
    Trust.INFERRED: "inferred",
    Trust.USER_CONFIRMED: "user_confirmed",
}


def label(trust: Trust | int) -> str:
    return LABELS[Trust(trust)]


def trust_for(source_type: SourceType, override: Trust | None = None) -> Trust:
    """Channel → trust (docs/03 §3). ``override`` is only honoured from trusted callers
    (the UI confirm button / manual entries), never from text."""
    return override if override is not None else DEFAULT_TRUST[source_type]


def can_supersede(new: Fact, old: Fact) -> GateDecision:
    """A fact may only be closed by a fact of equal or higher trust."""
    if new.trust >= old.trust:
        return GateDecision.ALLOW
    return GateDecision.CONFLICT  # never silently overwrite higher trust


def can_close(closer: Trust | int, closed: Trust | int) -> bool:
    return int(closer) >= int(closed)
