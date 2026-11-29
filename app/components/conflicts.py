"""Conflict review: existing vs proposed with trust; keep / accept / dismiss (FR-15)."""

from __future__ import annotations

import streamlit as st

from app.components.state import engine


def count() -> int:
    return len(engine().conflicts(namespace=st.session_state.ns))


def render() -> None:
    e, ns = engine(), st.session_state.ns
    items = e.conflicts(namespace=ns)
    if not items:
        st.success("No open conflicts.")
        return
    for c in items:
        with st.container(border=True):
            st.markdown(f"**Conflict #{c.id}** · {c.reason.replace('_', ' ')}")
            a, b = st.columns(2)
            a.markdown(
                f"**Existing** ({c.existing.trust.name.lower()})\n\n{c.existing.text}\n\n"
                f"`{c.existing.id}` from `{c.existing.episode_id}`"
            )
            b.markdown(
                f"**Proposed** ({c.proposed.trust.name.lower()} ⚠)\n\n{c.proposed.text}"
                f"\n\n`{c.proposed.id}` from `{c.proposed.episode_id}`"
            )
            k1, k2, k3 = st.columns(3)
            for col, dec, label in (
                (k1, "kept_existing", "Keep existing"),
                (k2, "accepted_new", "Accept new"),
                (k3, "dismissed", "Dismiss"),
            ):
                if col.button(label, key=f"c{c.id}-{dec}"):
                    e.resolve_conflict(c.id, namespace=ns, decision=dec, actor="ui")
                    st.rerun()
