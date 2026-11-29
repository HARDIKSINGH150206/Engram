"""Why this answer: plan, seeds, PPR, rerank, sufficiency, citations, audit (docs/06 §3)."""

from __future__ import annotations

import streamlit as st

from app.components.state import engine


def render() -> None:
    last = st.session_state.last_ask
    if last is None:
        st.info("Ask a question to see how the answer was built.")
        return
    try:
        why = engine().why(last.ask_id, namespace=st.session_state.ns)
    except Exception:  # cached answers have no stored trace
        st.info("This answer came from the cache; no trace is stored for it.")
        return
    p = why.plan
    st.markdown(
        f"**Plan:** mode `{p.mode}` · hops {p.hops} · temporal {p.temporal} · top_k "
        f"{p.top_k} · signals {', '.join(p.signals) or '—'}"
    )
    st.markdown("**Trace**")
    st.dataframe(
        [{"stage": t.stage, "ms": t.ms, "details": str(t.details)[:160]} for t in why.trace],
        hide_index=True,
        use_container_width=True,
    )
    st.markdown("**Evidence given to the model** (score order)")
    for ev in why.evidence:
        st.markdown(f"- `{ev.score:.2f}` {ev.text}")
    st.markdown("**Audit trail for cited facts/episodes**")
    st.dataframe(
        [
            {
                "ts": a.ts,
                "actor": a.actor,
                "action": a.action,
                "target": a.target_id,
                "trust": a.trust,
                "decision": a.decision,
            }
            for a in why.audit
        ],
        hide_index=True,
        use_container_width=True,
    )
