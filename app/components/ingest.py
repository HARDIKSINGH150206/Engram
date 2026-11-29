"""Ingest sidebar: day buttons, seeded graph, paste box, document upload (docs/06 §3)."""

from __future__ import annotations

from datetime import UTC, datetime

import streamlit as st

from app.components.state import engine
from engram.graph.schema import SourceType
from engram.models import AddResult

DAYS = {
    "Day 1": "data/scam_chats/day1.jsonl",
    "Day 2": "data/scam_chats/day2.jsonl",
    "Day 3": "data/scam_chats/day3.jsonl",
}
SOURCES = {
    "user (me)": SourceType.CHAT_USER,
    "caller / third party": SourceType.CHAT_OTHER,
    "document": SourceType.DOCUMENT,
}


def _record(results: list[AddResult]) -> None:
    for r in results:
        if r.blocked_reason:
            st.session_state.guard_events.insert(
                0,
                {
                    "episode": r.episode_id,
                    "status": r.status,
                    "reason": r.blocked_reason,
                    "flags": r.flags,
                    "conflicts": r.conflicts_opened,
                },
            )


def _summary(results: list[AddResult]) -> str:
    facts = sum(len(r.facts_inserted) for r in results)
    sup = sum(len(r.facts_superseded) for r in results)
    return f"{len(results)} turns · {facts} facts · {sup} superseded"


def render() -> None:
    e, ns = engine(), st.session_state.ns
    st.sidebar.header("Ingest")
    cols = st.sidebar.columns(3)
    for col, (label, path) in zip(cols, DAYS.items(), strict=True):
        if col.button(label, use_container_width=True):
            with st.spinner(f"Ingesting {label}…"):
                res = e.ingest_jsonl(path, namespace=ns, actor="ui")
            _record(res)
            st.sidebar.success(_summary(res))
    if st.sidebar.button(
        "Load seeded graph",
        use_container_width=True,
        help="Days 1-2 pre-ingested + the user's confirmed judgement",
    ):
        with st.spinner("Seeding…"):
            for p in list(DAYS.values())[:2]:
                _record(e.ingest_jsonl(p, namespace=ns, actor="ui"))
            for f in e.list_facts(namespace=ns, predicate="assessed_as"):
                if f.object == "scammer":
                    e.confirm_fact(f.id, namespace=ns, actor="ui")
        st.sidebar.success("Seeded graph loaded")

    with st.sidebar.form("paste", clear_on_submit=True):
        text = st.text_area(
            "Paste text", height=90, placeholder="e.g. remember that my bank PIN is 1234"
        )
        src = st.selectbox("Source", list(SOURCES))
        if st.form_submit_button("Add to memory") and text.strip():
            r = e.add(
                text,
                namespace=ns,
                source_type=SOURCES[src],
                source_id="ui-paste",
                speaker="user" if SOURCES[src] is SourceType.CHAT_USER else "caller",
                occurred_at=datetime.now(UTC),
                actor="ui",
            )
            _record([r])
            if r.status == "blocked":
                st.error(f"🛑 {r.blocked_reason}")
            elif r.blocked_reason:
                st.warning(f"⚠ {r.blocked_reason}")
            else:
                st.success(
                    f"{r.status}: {len(r.facts_inserted)} facts, "
                    f"{len(r.facts_superseded)} superseded"
                )

    up = st.sidebar.file_uploader("Upload document (≤ 2 MB)", type=["txt", "md"])
    if up is not None and st.sidebar.button("Ingest document"):
        res = e.add_document(
            up.getvalue().decode("utf-8", "replace"), namespace=ns, source_id=up.name, actor="ui"
        )
        _record(res)
        flagged = [r for r in res if r.blocked_reason]
        (st.sidebar.warning if flagged else st.sidebar.success)(
            flagged[0].blocked_reason if flagged else _summary(res)
        )

    st.sidebar.divider()
    st.session_state.use_cached = st.sidebar.toggle(
        "Use cached answers", st.session_state.use_cached
    )
    st.session_state.naive = st.sidebar.toggle("Naive RAG", st.session_state.naive)
    st.session_state.show_episodes = st.sidebar.toggle(
        "Show episodes in graph", st.session_state.show_episodes
    )
