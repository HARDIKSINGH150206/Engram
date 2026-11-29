"""Streamlit UI entry point. Calls only engram.api.Engram.

Spec: docs/06-frontend-plan.md. Run: ``streamlit run app/streamlit_app.py`` (port 8501).
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st  # noqa: E402

from app.components import (  # noqa: E402
    audit,
    chat,
    conflicts,
    facts,
    graph_view,
    guardrails_tab,
    header,
    ingest,
    meter,
    state,
    time_slider,
    why,
)

DISCLAIMER = "Synthetic demo data. Not legal or financial advice."

st.set_page_config(page_title="Engram · Scam Shield", layout="wide")
css = Path(__file__).with_name("style.css")
if css.exists():
    st.markdown(f"<style>{css.read_text()}</style>", unsafe_allow_html=True)

state.init()
header.render()
ingest.render()

left, right = st.columns([3, 2])
with left:
    as_of, tx_as_of, at_now = time_slider.render()
    graph_view.render(as_of, tx_as_of)
with right:
    chat.render(None if at_now else as_of, tx_as_of)
    meter.render()

n_conf = conflicts.count()
tabs = st.tabs(["Why this answer", "Facts", f"Conflicts ({n_conf})", "Audit log", "Guardrails"])
with tabs[0]:
    why.render()
with tabs[1]:
    facts.render()
with tabs[2]:
    conflicts.render()
with tabs[3]:
    audit.render()
with tabs[4]:
    guardrails_tab.render()

st.markdown(f'<div class="engram-footer">{DISCLAIMER}</div>', unsafe_allow_html=True)
st.caption(DISCLAIMER)
