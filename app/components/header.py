"""Header: namespace picker, LM Studio health dot, degraded banner (docs/06 §3)."""

from __future__ import annotations

import time

import streamlit as st

from app.components.state import engine


@st.cache_data(ttl=10, show_spinner=False)
def _health() -> dict:
    h = engine().health()
    return {
        "ok": h.lmstudio_reachable,
        "fake": h.fake_llm,
        "missing": h.missing_models,
        "t": time.time(),
    }


def render() -> None:
    left, mid, right = st.columns([3, 2, 2])
    left.markdown("### Engram · Scam Shield")
    st.session_state.ns = mid.text_input(
        "namespace", st.session_state.ns, label_visibility="collapsed"
    )
    h = _health()
    if h["fake"]:
        right.markdown("🟡 **FakeLLM** (offline test mode)")
    elif h["ok"] and not h["missing"]:
        right.markdown("🟢 LM Studio OK")
    elif h["ok"]:
        right.markdown(f"🟠 LM Studio up, missing: {', '.join(h['missing'])}")
    else:
        right.markdown("🔴 LM Studio unreachable")
    last = st.session_state.last_ask
    if last is not None and last.meter.degraded:
        st.warning(
            "Degraded mode: LM Studio failed — answers show the most relevant memories "
            "with citations instead of a generated answer."
        )
