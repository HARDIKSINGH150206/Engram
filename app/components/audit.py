"""Audit log tab: latest 200 rows, filter by action (append-only; ids and decisions only)."""

from __future__ import annotations

import streamlit as st

from app.components.state import engine

ACTIONS = [
    "(all)",
    "inserted",
    "inserted_historical",
    "superseded",
    "corroborated",
    "flagged_conflict",
    "flagged",
    "blocked",
    "redacted",
    "quarantined",
    "forgotten",
    "conflict_resolved",
    "trust_confirmed",
    "duplicate",
    "asked",
]


def render() -> None:
    act = st.selectbox("Action", ACTIONS, key="audit_filter")
    rows = engine().audit_log(
        namespace=st.session_state.ns, limit=200, action=None if act == "(all)" else act
    )
    st.dataframe(
        [
            {
                "id": r.id,
                "ts": r.ts,
                "actor": r.actor,
                "action": r.action,
                "target": r.target_id,
                "source": r.source_episode_id,
                "trust": r.trust,
                "decision": r.decision,
                "details": r.details,
            }
            for r in rows
        ],
        hide_index=True,
        use_container_width=True,
    )
