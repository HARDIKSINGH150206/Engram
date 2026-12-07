"""Web UI read endpoints (engram.webapi) on top of the HTTP API."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from engram import http, webapi
from engram.api import Engram


@pytest.fixture
def client(engram: Engram):
    http.app.dependency_overrides[http.engine] = lambda: engram
    yield TestClient(webapi.app)
    http.app.dependency_overrides.clear()


def test_graph_episode_notes(client: TestClient) -> None:
    r = client.post("/v1/demo/add", json={"text": "I moved to Pune last month.", "speaker": "user"})
    ep = r.json()["episode_id"]
    g = client.get("/v1/demo/graph").json()
    kinds = {n["kind"] for n in g["nodes"]}
    assert {"episode", "fact", "entity"} <= kinds
    ids = {n["id"] for n in g["nodes"]}
    assert all(link["source"] in ids and link["target"] in ids for link in g["links"])
    assert client.get(f"/v1/demo/episodes/{ep}").json()["id"] == ep
    notes = client.get("/v1/demo/notes").json()
    assert any(n["path"] == "index.md" for n in notes)
    assert all(not n["path"].startswith("/") and ".." not in n["path"] for n in notes)
    assert client.get("/v1/demo/audit").status_code == 200
    assert client.get("/v1/meta").json()["mode"] in ("live", "offline")


def test_namespace_validated(client: TestClient) -> None:
    assert client.get("/v1/Bad NS/graph").status_code == 400
    assert client.get("/v1/..%2F..%2Fetc/notes").status_code in (400, 404)


def test_cors_dev_origin_only(client: TestClient) -> None:
    ok = client.get("/v1/meta", headers={"origin": "http://localhost:5173"})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:5173"
    bad = client.get("/v1/meta", headers={"origin": "https://evil.example"})
    assert "access-control-allow-origin" not in bad.headers
