"""Time-travel slider: "what was true then" vs "what Engram knew then" (docs/06 §3, 03 §6)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import streamlit as st

from app.components.state import engine


def render() -> tuple[datetime, datetime | None, bool]:
    """Returns ``(as_of, tx_as_of, at_now)``."""
    st_ = engine().stats(namespace=st.session_state.ns)
    now = datetime.now(UTC).replace(microsecond=0)
    if st_.first_occurred_at is None:
        return now, None, True
    lo = st_.first_occurred_at.replace(hour=0, minute=0, second=0)
    hi = max(st_.last_occurred_at or now, lo) + timedelta(days=1)
    cols = st.columns([4, 2])
    when = cols[0].slider(
        "Time travel",
        min_value=lo,
        max_value=hi,
        value=hi,
        step=timedelta(hours=6),
        format="YYYY-MM-DD HH:mm",
    )
    mode = cols[1].radio(
        "Mode",
        ["What was true then", "What Engram knew then"],
        horizontal=False,
        label_visibility="collapsed",
    )
    at_now = when >= hi
    as_of = now if at_now else when
    tx = when if mode == "What Engram knew then" and not at_now else None
    st.session_state.as_of = None if at_now else as_of
    st.session_state.tx_mode = tx is not None
    return as_of, tx, at_now
