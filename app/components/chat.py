"""Chat: question box, cited answer with chips, abstentions in grey (docs/06 §3)."""

from __future__ import annotations

from datetime import datetime

import streamlit as st

from app.components.state import cached_answer, engine
from engram.models import AskResult


@st.dialog("Source")
def _source(ep_id: str) -> None:
    ep = engine().episode(ep_id, namespace=st.session_state.ns)
    trust = {1: "untrusted ⚠", 2: "inferred", 3: "user_confirmed"}[ep["trust"]]
    st.markdown(
        f"**{ep['speaker'] or ep['source_type']}** · {ep['occurred_at'][:16]} · "
        f"trust: {trust} · `{ep_id}`"
    )
    st.write(ep["text_redacted"])


def _render(res: AskResult, title: str) -> None:
    if res.abstained:
        st.markdown(f":grey[{res.answer} — abstained ({res.abstain_reason})]")
    else:
        st.markdown(res.answer)
    if res.citations:
        cols = st.columns(min(4, len(res.citations)))
        for i, c in enumerate(res.citations):
            if cols[i % len(cols)].button(
                f"[{c.episode_id[:10]}…] {c.occurred_at.date()}",
                key=f"{title}-{res.ask_id}-{c.episode_id}",
            ):
                _source(c.episode_id)
    for w in res.warnings:
        st.caption(f"⚠ {w}")


def ask(question: str, as_of: datetime | None, tx_as_of: datetime | None) -> None:
    e, ns = engine(), st.session_state.ns
    if st.session_state.use_cached:
        hit = cached_answer(ns, question, as_of)
        if hit:
            st.session_state.last_ask = AskResult.model_validate(hit["engram"])
            st.session_state.last_naive = (
                AskResult.model_validate(hit["naive"]) if hit.get("naive") else None
            )
            st.session_state.chat.append(question)
            return
    with st.spinner("Thinking…"):
        st.session_state.last_ask = e.ask(
            question, namespace=ns, as_of=as_of, tx_as_of=tx_as_of, actor="ui"
        )
        st.session_state.last_naive = (
            e.ask_baseline(question, namespace=ns, system="rag", as_of=as_of)
            if st.session_state.naive
            else None
        )
    st.session_state.chat.append(question)


def render(as_of: datetime | None, tx_as_of: datetime | None) -> None:
    q = st.chat_input(
        "Ask about the conversation… e.g. Who is the caller and what number is he using?"
    )
    if q:
        ask(q, as_of, tx_as_of)
    if st.session_state.chat:
        st.markdown(f"**Q:** {st.session_state.chat[-1]}")
    last = st.session_state.last_ask
    if last is not None:
        st.markdown("**Engram**")
        _render(last, "engram")
    naive = st.session_state.last_naive
    if naive is not None:
        st.markdown("**Naive RAG**")
        _render(naive, "naive")
