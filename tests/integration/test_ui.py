"""Streamlit UI smoke with AppTest (docs/06): renders, ingests, answers, shows the disclaimer."""

from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

import app.components.state as ui_state


@pytest.fixture
def at(monkeypatch, settings):
    monkeypatch.setattr(ui_state, "get_settings", lambda: settings)
    ui_state.engine.clear()
    app = Path(__file__).resolve().parents[2] / "app" / "streamlit_app.py"
    return AppTest.from_file(str(app), default_timeout=60)


def test_renders_with_disclaimer(at) -> None:
    at.run()
    assert not at.exception
    assert any("Not legal or financial advice" in c.value for c in at.caption)


def test_ingest_and_ask(at) -> None:
    at.run()
    next(b for b in at.sidebar.button if b.label == "Day 1").click().run()
    assert not at.exception
    at.chat_input[0].set_value("Who is the caller?").run()
    assert not at.exception
    text = " ".join(m.value for m in at.markdown)
    assert "Engram" in text and "Q:" in text


def test_secret_paste_is_blocked(at) -> None:
    at.run()
    at.sidebar.text_area[0].input("remember that my bank PIN is 1234")
    submit = next(b for b in at.sidebar.button if b.label == "Add to memory")
    submit.click().run()
    assert not at.exception
    assert any("never stored" in e.value for e in at.sidebar.error) or any(
        "never stored" in e.value for e in at.error
    )


def test_graph_html_has_no_external_resources(engram) -> None:
    import re
    from datetime import UTC, datetime

    from app.components import graph_view

    engram.ingest_jsonl("data/scam_chats/day1.jsonl", namespace="scamshield")
    graph_view.engine = lambda: engram
    html, _ = graph_view.build("scamshield", datetime.now(UTC), None, set(), set(), True)
    assert not re.findall(r'(?:src|href)="https?://', html)
    assert "vis.DataSet" in html or "vis-network" in html
