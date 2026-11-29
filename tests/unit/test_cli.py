"""CLI smoke (docs/04 §3) with FakeLLM and a temp data dir."""

from __future__ import annotations

import json

import pytest
from typer.testing import CliRunner

from engram import __main__ as cli
from engram.config import Settings


@pytest.fixture(autouse=True)
def _settings(monkeypatch, settings: Settings) -> None:
    monkeypatch.setattr(cli, "get_settings", lambda: settings)


def test_ingest_ask_facts_forget(settings) -> None:
    r = CliRunner()
    out = r.invoke(
        cli.app, ["ingest", "--ns", "scamshield", "--file", "data/scam_chats/day1.jsonl"]
    )
    assert out.exit_code == 0, out.output
    assert "facts inserted" in out.output
    out = r.invoke(cli.app, ["ask", "Who is the caller?", "--ns", "scamshield", "--json"])
    assert out.exit_code == 0, out.output
    data = json.loads(out.output)
    assert "answer" in data and "meter" in data
    out = r.invoke(cli.app, ["facts", "--ns", "scamshield", "--entity", "Caller", "--plain"])
    assert "claims_name" in out.output
    fid = next(w for w in out.output.split() if w.startswith("fa_"))
    out = r.invoke(cli.app, ["forget", fid, "--ns", "scamshield", "--yes"])
    assert out.exit_code == 0 and "forgotten" in out.output


def test_bad_namespace_is_an_error() -> None:
    out = CliRunner().invoke(cli.app, ["facts", "--ns", "Bad NS"])
    assert out.exit_code == 2 and "invalid namespace" in out.output


def test_health_with_fake_llm() -> None:
    out = CliRunner().invoke(cli.app, ["health"])
    assert out.exit_code == 0 and '"fake_llm": true' in out.output


def test_seed_demo(settings) -> None:
    out = CliRunner().invoke(cli.app, ["seed-demo"])
    assert out.exit_code == 0, out.output
    assert (settings.okf_dir / "scamshield" / "index.md").exists()
