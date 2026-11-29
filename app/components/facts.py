"""Facts table with history toggle, Confirm (raise trust) and Forget (preview → confirm)."""

from __future__ import annotations

import streamlit as st

from app.components.state import engine


def render() -> None:
    e, ns = engine(), st.session_state.ns
    hist = st.toggle("Include history", value=True, key="facts_hist")
    facts = e.list_facts(namespace=ns, include_history=hist, limit=500)
    if not facts:
        st.info("No facts yet — ingest Day 1 from the sidebar.")
        return
    st.dataframe(
        [
            {
                "id": f.id,
                "subject": f.subject,
                "predicate": f.predicate,
                "object": f.object,
                "from": f.valid_from.date(),
                "to": f.valid_to.date() if f.valid_to else "now",
                "trust": ("⚠ " if f.trust.value == 1 else "") + f.trust.name.lower(),
                "status": f.status.value + (" (old)" if f.status.value == "superseded" else ""),
            }
            for f in facts
        ],
        hide_index=True,
        use_container_width=True,
    )
    ids = [f.id for f in facts]
    labels = {f.id: f"{f.subject} {f.predicate} {f.object} ({f.id})" for f in facts}
    c1, c2 = st.columns(2)
    pick = c1.selectbox("Fact", ids, format_func=lambda i: labels[i], key="fact_pick")
    if c1.button("✅ Confirm (user_confirmed)"):
        e.confirm_fact(pick, namespace=ns, actor="ui")
        st.success("Trust raised to user_confirmed")
        st.rerun()
    if c2.button("🗑 Forget…"):
        st.session_state.forget_preview = e.forget(pick, namespace=ns, actor="ui")
    pv = st.session_state.get("forget_preview")
    if pv is not None:
        c2.warning(
            f"Will erase: {sum(len(v) for v in pv.cascade.values())} items "
            f"{pv.cascade} (from db, vectors and OKF files)"
        )
        if c2.button("Confirm erase"):
            e.forget(pv.target_id, namespace=ns, confirm_token=pv.token, actor="ui")
            st.session_state.forget_preview = None
            st.success("Forgotten (audit row written, ids only)")
            st.rerun()
