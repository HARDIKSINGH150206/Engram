"""Token and latency meter: Engram vs naive RAG (docs/06 §3, FR-11)."""

from __future__ import annotations

import streamlit as st


def render() -> None:
    last, naive = st.session_state.last_ask, st.session_state.last_naive
    if last is None:
        return
    rows = [
        {
            "system": "Engram",
            "tokens in": last.meter.tokens_in,
            "tokens out": last.meter.tokens_out,
            "latency (s)": last.meter.latency_ms / 1000,
            "retries": last.meter.retries,
            "LLM calls": last.meter.llm_calls,
        }
    ]
    if naive is not None:
        rows.append(
            {
                "system": "Naive RAG",
                "tokens in": naive.meter.tokens_in,
                "tokens out": naive.meter.tokens_out,
                "latency (s)": naive.meter.latency_ms / 1000,
                "retries": 0,
                "LLM calls": naive.meter.llm_calls,
            }
        )
    st.markdown("**Meter**")
    st.dataframe(rows, hide_index=True, use_container_width=True)
    if naive is None:
        st.caption("Turn on *Naive RAG* in the sidebar to compare on the next question.")
