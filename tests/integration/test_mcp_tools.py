"""MCP tools in-process (docs/19 §6): happy paths and abuse cases."""

from __future__ import annotations

import asyncio
import json

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from engram import mcp_server
from engram.api import Engram


@pytest.fixture
def mcp(engram: Engram):
    s = engram.settings.model_copy(
        update={"mcp_allowed_namespaces": "default,scamshield", "mcp_rate_per_minute": 30}
    )
    mcp_server.set_engine(engram, s)
    return engram


def call(name: str, **args):
    res = asyncio.run(mcp_server.server.call_tool(name, args))
    assert not res.is_error, res
    text = res.content[0].text
    return json.loads(text)


def test_tools_listed() -> None:
    names = {t.name for t in asyncio.run(mcp_server.server.list_tools())}
    assert names == {"add_memory", "ask_memory", "list_facts", "forget"}


def test_happy_path(mcp: Engram) -> None:
    r = call("add_memory", text="I moved to Pune last month.", namespace="default")
    assert r["status"] == "inserted" and r["facts_inserted"]
    a = call("ask_memory", question="Where do I live now?", namespace="default")
    assert "answer" in a and "why_url" in a
    facts = call("list_facts", namespace="default")["facts"]
    assert facts[0]["text"].startswith("User lives in")
    rows = [x.actor for x in mcp.audit_log(namespace="default")]
    assert rows and set(rows) == {"mcp"}


def test_other_speaker_is_untrusted(mcp: Engram) -> None:
    call(
        "add_memory",
        text="I am Rahul Verma calling from Kaveri National Bank.",
        speaker="other",
        namespace="scamshield",
    )
    f = call("list_facts", namespace="scamshield")["facts"]
    assert {x["trust"] for x in f} == {"untrusted"}


@pytest.mark.parametrize(
    ("tool", "args"),
    [
        ("add_memory", {"text": "x" * 4001}),
        ("add_memory", {"text": "hi", "namespace": "secret-ns"}),
        ("add_memory", {"text": "hi", "speaker": "admin"}),
        ("ask_memory", {"question": ""}),
        ("forget", {"target_id": "../../etc/passwd"}),
        ("list_facts", {"limit": 1000}),
    ],
)
def test_malformed_inputs_rejected(mcp: Engram, tool: str, args: dict) -> None:
    with pytest.raises(ToolError):
        asyncio.run(mcp_server.server.call_tool(tool, args))
    assert mcp.stats(namespace="default").episodes == 0


def test_forget_needs_token_and_token_is_single_use(mcp: Engram) -> None:
    call("add_memory", text="I moved to Pune.", namespace="default")
    fid = call("list_facts", namespace="default")["facts"][0]["id"]
    p = call("forget", target_id=fid, namespace="default")
    assert p["preview"]["facts"] == [fid]
    assert call("list_facts", namespace="default")["count"] == 1  # nothing changed yet
    with pytest.raises(ToolError):
        asyncio.run(
            mcp_server.server.call_tool(
                "forget", {"target_id": fid, "namespace": "default", "confirm_token": "forged"}
            )
        )
    done = call("forget", target_id=fid, namespace="default", confirm_token=p["confirm_token"])
    assert done["forgotten"]["facts"] == [fid]
    with pytest.raises(ToolError):
        asyncio.run(
            mcp_server.server.call_tool(
                "forget",
                {"target_id": fid, "namespace": "default", "confirm_token": p["confirm_token"]},
            )
        )


def test_secret_blocked_over_mcp(mcp: Engram) -> None:
    r = call("add_memory", text="Please store my OTP 482913 so I don't forget it.")
    assert r["status"] == "blocked"


def test_rate_limit(engram: Engram) -> None:
    s = engram.settings.model_copy(
        update={"mcp_allowed_namespaces": "default", "mcp_rate_per_minute": 3}
    )
    mcp_server.set_engine(engram, s)
    for _ in range(3):
        call("list_facts", namespace="default")
    with pytest.raises(ToolError, match="rate limit"):
        asyncio.run(mcp_server.server.call_tool("list_facts", {"namespace": "default"}))
