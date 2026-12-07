"""Read-only endpoints for the web UI (web/), layered on top of ``engram.http``.

The existing ``engram.http`` routes (add, ask, facts, forget, history, why, conflicts, stats)
are reused unchanged; this module only adds the views the React app needs and a CORS rule for
the Vite dev server. Everything goes through ``engram.api.Engram``; nothing here opens the
database. Bound to 127.0.0.1 like ``engram.http`` (docs/04 §2).

    uvicorn engram.webapi:app --host 127.0.0.1 --port 8000
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Annotated, Any

from fastapi import Query
from fastapi.middleware.cors import CORSMiddleware

from engram.config import get_settings
from engram.errors import NotFound
from engram.http import Eng, app

CACHED_ANSWERS = Path("data/seed/cached_answers.json")
# Vite dev server and `vite preview` only; the API stays loopback-bound.
DEV_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:4173",
    "http://127.0.0.1:4173",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=DEV_ORIGINS,
    allow_methods=["GET", "POST"],
    allow_headers=["content-type"],
)


def _json_value(v: Any) -> Any:
    if isinstance(v, datetime):
        return v.isoformat()
    if isinstance(v, list | tuple):
        return [_json_value(x) for x in v]
    return v


def graph_payload(g: Any) -> dict[str, Any]:
    """Serialize the read-only NetworkX view to ``{nodes, links}`` for react-force-graph."""
    nodes = [{"id": n, **{k: _json_value(v) for k, v in d.items()}} for n, d in g.nodes(data=True)]
    links = [
        {"id": key, "source": s, "target": t, **{k: _json_value(v) for k, v in d.items()}}
        for s, t, key, d in g.edges(keys=True, data=True)
    ]
    return {"nodes": nodes, "links": links}


@app.get("/v1/meta")
def meta() -> dict[str, Any]:
    """Tells the UI whether answers come from real models or the offline FakeLLM."""
    s = get_settings()
    return {
        "mode": "offline" if s.fake_llm else "live",
        "answer_model": None if s.fake_llm else s.answer_model,
        "cached_answers": CACHED_ANSWERS.exists(),
    }


@app.get("/v1/{ns}/graph")
def graph(ns: str, e: Eng) -> dict[str, Any]:
    return graph_payload(e.graph_snapshot(namespace=ns))


@app.get("/v1/{ns}/entities")
def entities(ns: str, e: Eng) -> list[dict[str, Any]]:
    return e.entities(namespace=ns)


@app.get("/v1/{ns}/episodes/{episode_id}")
def episode(ns: str, episode_id: str, e: Eng) -> dict[str, Any]:
    return e.episode(episode_id, namespace=ns)


@app.get("/v1/{ns}/audit")
def audit(
    ns: str, e: Eng, limit: Annotated[int, Query(ge=1, le=500)] = 100
) -> list[dict[str, Any]]:
    return [r.model_dump(mode="json") for r in e.audit_log(namespace=ns, limit=limit)]


@app.get("/v1/{ns}/notes")
def notes(ns: str, e: Eng) -> list[dict[str, str]]:
    """The namespace's OKF Markdown files (derived view, docs/15), path-relative."""
    root = (e.settings.okf_dir / e.stats(namespace=ns).namespace).resolve()
    if not root.is_dir():
        raise NotFound(f"no OKF bundle for namespace {ns!r}")
    return [
        {"path": p.relative_to(root).as_posix(), "text": p.read_text(encoding="utf-8")}
        for p in sorted(root.rglob("*.md"))
    ]


@app.get("/v1/{ns}/cached")
def cached(ns: str) -> dict[str, Any]:
    """Pre-computed real-model answers (``make demo-cache``) for this namespace."""
    if not CACHED_ANSWERS.exists():
        return {}
    data: dict[str, Any] = json.loads(CACHED_ANSWERS.read_text(encoding="utf-8"))
    return {k: v for k, v in data.items() if k.startswith(f"{ns}|")}
