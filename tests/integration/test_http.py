"""HTTP API contract and error mapping (docs/04 §2)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from engram import http
from engram.api import Engram


@pytest.fixture
def client(engram: Engram):
    http.app.dependency_overrides[http.engine] = lambda: engram
    yield TestClient(http.app)
    http.app.dependency_overrides.clear()


def test_add_ask_facts_roundtrip(client: TestClient) -> None:
    r = client.post("/v1/demo/add", json={"text": "I moved to Pune last month.", "speaker": "user"})
    assert r.status_code == 200 and r.json()["status"] == "inserted"
    r = client.post("/v1/demo/ask", json={"question": "Where do I live?"})
    assert r.status_code == 200 and "answer" in r.json()
    r = client.get("/v1/demo/facts", params={"predicate": "lives_in"})
    assert [f["object"] for f in r.json()] == ["Pune"]
    assert client.get("/v1/demo/stats").json()["episodes"] == 1


def test_error_mapping(client: TestClient) -> None:
    assert client.post("/v1/Bad NS/add", json={"text": "x"}).status_code == 400
    assert client.get("/v1/demo/history/fa_0000000000000000").status_code == 404
    assert client.get("/v1/demo/history/not-an-id").status_code == 422
    assert client.post("/v1/demo/ask", json={"question": ""}).status_code == 422
    r = client.post(
        "/v1/demo/forget", json={"target_id": "fa_0000000000000000", "confirm_token": "nope"}
    )
    assert r.status_code in (404, 409)


def test_manual_trust_not_settable_over_http(client: TestClient) -> None:
    r = client.post("/v1/demo/add", json={"text": "I live in Goa", "source_type": "manual"})
    assert r.status_code == 422


def test_body_limit(client: TestClient) -> None:
    big = "x" * (70 * 1024)
    r = client.post(
        "/v1/demo/add",
        content='{"text": "' + big + '"}',
        headers={"content-type": "application/json"},
    )
    assert r.status_code == 413


def test_forget_two_step(client: TestClient) -> None:
    client.post("/v1/demo/add", json={"text": "I moved to Pune.", "speaker": "user"})
    fid = client.get("/v1/demo/facts").json()[0]["id"]
    p = client.post("/v1/demo/forget", json={"target_id": fid}).json()
    assert p["cascade"]["facts"] == [fid]
    done = client.post("/v1/demo/forget", json={"target_id": fid, "confirm_token": p["token"]})
    assert done.status_code == 200 and done.json()["forgotten"]["facts"] == [fid]
