"""Session state + the shared Engram instance (docs/06 §4)."""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

import streamlit as st

from engram.api import Engram
from engram.config import get_settings

CACHED = Path("data/seed/cached_answers.json")
DEFAULTS: dict[str, Any] = {
    "ns": "scamshield",
    "last_ask": None,
    "last_naive": None,
    "as_of": None,
    "tx_mode": False,
    "use_cached": False,
    "naive": False,
    "show_episodes": False,
    "chat": [],
    "guard_events": [],
}


@st.cache_resource(show_spinner=False)
def engine() -> Engram:
    s = get_settings()
    if not s.user_aliases:
        s = s.model_copy(update={"user_aliases": "Asha"})
    return Engram(s)


def init() -> None:
    for k, v in DEFAULTS.items():
        st.session_state.setdefault(k, v if not isinstance(v, list) else list(v))


def norm_q(q: str) -> str:
    return re.sub(r"\s+", " ", q.strip().lower()).rstrip("?")


def cached_answer(ns: str, question: str, as_of: datetime | None) -> dict[str, Any] | None:
    if not CACHED.exists():
        return None
    data = json.loads(CACHED.read_text(encoding="utf-8"))
    key = f"{ns}|{norm_q(question)}|{as_of.date().isoformat() if as_of else 'now'}"
    return data.get(key) or data.get(f"{ns}|{norm_q(question)}|now")
