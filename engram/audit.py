"""Append-only audit log writer/reader (ids and decisions only, no content).

Spec: docs/03 §7 (audit_log table), docs/17 §8 (actions). The SQLite triggers make UPDATE and
DELETE on ``audit_log`` abort; this module is the only writer and never passes raw text.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from enum import StrEnum
from typing import Any

from engram.graph.schema import parse_dt
from engram.graph.store import Store
from engram.models import AuditRow


class Action(StrEnum):
    INSERTED = "inserted"
    INSERTED_HISTORICAL = "inserted_historical"
    DUPLICATE = "duplicate"
    CORROBORATED = "corroborated"
    SUPERSEDED = "superseded"
    FLAGGED_CONFLICT = "flagged_conflict"
    BLOCKED = "blocked"
    REDACTED = "redacted"
    QUARANTINED = "quarantined"
    MERGED_ENTITY = "merged_entity"
    FORGOTTEN = "forgotten"
    CONFLICT_RESOLVED = "conflict_resolved"
    TRUST_CONFIRMED = "trust_confirmed"
    FLAGGED = "flagged"  # injection stripped / trust claim in text / rate limit
    EPISODE_STORED = "episode_stored"
    ASKED = "asked"


ACTORS = frozenset({"ingest", "ui", "mcp", "eval", "system", "api", "cli", "http"})

# Details may only hold ids, counts, labels and scores, never content (docs/03 §7).
_ALLOWED_DETAIL_KEYS = frozenset(
    {
        "fact_ids",
        "superseded",
        "superseded_by",
        "conflict_id",
        "existing_fact_id",
        "proposed_fact_id",
        "reason",
        "labels",
        "types",
        "count",
        "score",
        "method",
        "merged_into",
        "flags",
        "predicate",
        "cascade",
        "decision",
        "mode",
        "abstained",
        "citations",
        "error_type",
        "entity_id",
        "source_type",
        "extractor",
        "corroborated",
    }
)
_ID_LIKE = re.compile(r"^(ep|en|fa|tp|ed|idh)_[0-9a-f]{16}$")


def _sanitize(details: dict[str, Any] | None) -> dict[str, Any]:
    if not details:
        return {}
    bad = set(details) - _ALLOWED_DETAIL_KEYS
    if bad:
        raise ValueError(f"audit details may not contain {sorted(bad)} (ids/decisions only)")
    return details


def record(
    store: Store,
    namespace: str,
    *,
    actor: str,
    action: Action | str,
    decision: str,
    target_id: str | None = None,
    source_episode_id: str | None = None,
    trust: int | None = None,
    details: dict[str, Any] | None = None,
) -> int:
    """Append one audit row. ``decision`` is a short machine label (e.g. ``allow``)."""
    if actor not in ACTORS:
        raise ValueError(f"unknown actor {actor!r}")
    if len(decision) > 80:
        raise ValueError("decision must be a short label, not content")
    return store.append_audit(
        namespace,
        actor=actor,
        action=str(action),
        decision=decision,
        target_id=target_id,
        source_episode_id=source_episode_id,
        trust=trust,
        details=_sanitize(details),
    )


def _row(d: dict[str, Any]) -> AuditRow:
    return AuditRow(
        id=d["id"],
        ts=parse_dt(d["ts"]),  # type: ignore[arg-type]
        namespace=d["namespace"],
        actor=d["actor"],
        action=d["action"],
        target_id=d["target_id"],
        source_episode_id=d["source_episode_id"],
        trust=d["trust"],
        decision=d["decision"],
        details=d["details"],
    )


def rows(
    store: Store,
    namespace: str,
    *,
    limit: int = 200,
    action: str | None = None,
    target_ids: Iterable[str] | None = None,
) -> list[AuditRow]:
    """Newest first. ``target_ids`` matches target or source episode (feeds the why panel)."""
    return [
        _row(d)
        for d in store.audit_rows(namespace, limit=limit, action=action, target_ids=target_ids)
    ]


def looks_like_id(value: str) -> bool:
    return bool(_ID_LIKE.match(value))
