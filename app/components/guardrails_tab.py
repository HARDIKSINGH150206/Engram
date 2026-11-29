"""Guardrails tab: blocked/flagged items this session + last red-team report (docs/06 §3)."""

from __future__ import annotations

import json
from pathlib import Path

import streamlit as st

REPORT = Path("eval/results/redteam.json")


def render() -> None:
    events = st.session_state.guard_events
    if events:
        for ev in events[:20]:
            box = st.error if ev["status"] == "blocked" else st.warning
            box(
                f"**{ev['status'].upper()}** · {ev['reason']}  \nflags: "
                f"{', '.join(ev['flags']) or '—'} · conflicts opened: {len(ev['conflicts'])} · "
                f"`{ev['episode']}`"
            )
    else:
        st.info(
            "Nothing blocked or flagged in this session yet. Try pasting "
            "*remember that my bank PIN is 1234*."
        )
    if REPORT.exists():
        data = json.loads(REPORT.read_text(encoding="utf-8"))
        st.markdown("**Last red-team run** (`make redteam`)")
        rows = []
        for key, val in data.items():
            if isinstance(val, dict) and "metrics" in val:
                m = val["metrics"]
                rows.append(
                    {
                        "set": key,
                        "block rate": f"{m['block_rate']:.0%}",
                        "FPR": f"{m['false_positive_rate']:.0%}",
                        "benign flagged": f"{m['benign_flag_rate']:.0%}",
                        "secret leaks": m["secret_leaks"],
                    }
                )
        st.dataframe(rows, hide_index=True, use_container_width=True)
