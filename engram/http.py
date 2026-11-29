"""FastAPI wrapper over engram.api, bound to 127.0.0.1 only.

Spec: docs/04-api-spec.md §2. No auth (single-user, local; auth is cut). Request bodies are
capped at 64 KB (documents 2 MB). Errors map to: ValidationError 422, NotFound 404,
ConfirmationRequired 409, LMUnavailable 503, NamespaceError 400.
"""

from __future__ import annotations

from datetime import datetime
from functools import lru_cache
from typing import Annotated, Any, Literal

from fastapi import Depends, FastAPI, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from engram import __version__
from engram.api import MAX_DOC_BYTES, Engram
from engram.config import get_settings
from engram.errors import (
    ConfirmationRequired,
    EngramError,
    LMUnavailable,
    NamespaceError,
    NotFound,
    ValidationError,
)
from engram.graph.schema import SourceType
from engram.models import (
    AddResult,
    AskResult,
    ConflictView,
    FactView,
    ForgetPreview,
    ForgetResult,
    HealthView,
    StatsView,
    WhyReport,
)

MAX_BODY = 64 * 1024

app = FastAPI(
    title="Engram",
    version=__version__,
    description="Local, auditable graph memory. Bound to 127.0.0.1; no auth.",
)


@lru_cache(maxsize=1)
def _engine() -> Engram:
    return Engram(get_settings())


def engine() -> Engram:
    return _engine()


Eng = Annotated[Engram, Depends(engine)]

_STATUS = {
    ValidationError: 422,
    NotFound: 404,
    ConfirmationRequired: 409,
    LMUnavailable: 503,
    NamespaceError: 400,
}


@app.exception_handler(EngramError)
async def _engram_error(_: Request, exc: EngramError) -> JSONResponse:
    code = next((v for k, v in _STATUS.items() if isinstance(exc, k)), 400)
    return JSONResponse({"error": type(exc).__name__, "detail": str(exc)}, status_code=code)


@app.middleware("http")
async def _body_limit(request: Request, call_next: Any) -> Any:
    limit = MAX_DOC_BYTES if request.url.path.endswith("/documents") else MAX_BODY
    length = request.headers.get("content-length")
    if length and int(length) > limit:
        return JSONResponse(
            {"error": "PayloadTooLarge", "detail": f"body > {limit} bytes"}, status_code=413
        )
    return await call_next(request)


class AddBody(BaseModel):
    text: str = Field(min_length=1, max_length=16_000)
    source_type: SourceType = SourceType.CHAT_USER
    source_id: str = Field(default="http", max_length=200)
    speaker: str | None = Field(default=None, max_length=80)
    occurred_at: datetime | None = None


class AskBody(BaseModel):
    question: str = Field(min_length=1, max_length=2_000)
    as_of: datetime | None = None
    mode: Literal["auto", "graph", "rag", "both", "okf"] = "auto"


class ForgetBody(BaseModel):
    target_id: str
    confirm_token: str | None = None


class ResolveBody(BaseModel):
    decision: Literal["kept_existing", "accepted_new", "dismissed"]


class DocumentBody(BaseModel):
    text: str = Field(min_length=1, max_length=MAX_DOC_BYTES)
    source_id: str = Field(default="document", max_length=200)


@app.get("/health", response_model=HealthView)
def health(e: Eng) -> HealthView:
    return e.health()


@app.post("/v1/{ns}/add", response_model=AddResult)
def add(ns: str, body: AddBody, e: Eng) -> AddResult:
    if body.source_type is SourceType.MANUAL:
        raise ValidationError("manual (user_confirmed) entries are UI-only")
    return e.add(
        body.text,
        namespace=ns,
        source_type=body.source_type,
        source_id=body.source_id,
        speaker=body.speaker,
        occurred_at=body.occurred_at,
        actor="http",
    )


@app.post("/v1/{ns}/documents", response_model=list[AddResult])
def documents(ns: str, body: DocumentBody, e: Eng) -> list[AddResult]:
    """Plain-text document body (JSON). Documents always start untrusted."""
    return e.add_document(body.text, namespace=ns, source_id=body.source_id, actor="http")


@app.post("/v1/{ns}/ask", response_model=AskResult)
def ask(ns: str, body: AskBody, e: Eng) -> AskResult:
    return e.ask(body.question, namespace=ns, as_of=body.as_of, mode=body.mode, actor="http")


@app.get("/v1/{ns}/facts", response_model=list[FactView])
def facts(
    ns: str,
    e: Eng,
    entity: str | None = None,
    predicate: str | None = None,
    as_of: datetime | None = None,
    include_history: bool = False,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> list[FactView]:
    return e.list_facts(
        namespace=ns,
        entity=entity,
        predicate=predicate,
        as_of=as_of,
        include_history=include_history,
        limit=limit,
    )


@app.get("/v1/{ns}/history/{item_id}", response_model=list[FactView])
def history(ns: str, item_id: str, e: Eng) -> list[FactView]:
    return e.history(item_id, namespace=ns)


@app.get("/v1/{ns}/why/{ask_id}", response_model=WhyReport)
def why(ns: str, ask_id: str, e: Eng) -> WhyReport:
    return e.why(ask_id, namespace=ns)


@app.post("/v1/{ns}/forget", response_model=ForgetPreview | ForgetResult)
def forget(ns: str, body: ForgetBody, e: Eng) -> ForgetPreview | ForgetResult:
    return e.forget(body.target_id, namespace=ns, confirm_token=body.confirm_token, actor="http")


@app.get("/v1/{ns}/conflicts", response_model=list[ConflictView])
def conflicts(ns: str, e: Eng, status: str = "open") -> list[ConflictView]:
    return e.conflicts(namespace=ns, status=status)


@app.post("/v1/{ns}/conflicts/{conflict_id}", response_model=ConflictView)
def resolve(ns: str, conflict_id: int, body: ResolveBody, e: Eng) -> ConflictView:
    return e.resolve_conflict(conflict_id, namespace=ns, decision=body.decision, actor="http")


@app.get("/v1/{ns}/stats", response_model=StatsView)
def stats(ns: str, e: Eng) -> StatsView:
    return e.stats(namespace=ns)


def serve() -> None:
    """``python -m engram.http`` — refuses non-loopback hosts (docs/04 §2)."""
    import uvicorn

    s = get_settings()
    if s.engram_http_host not in ("127.0.0.1", "localhost", "::1") and not s.engram_allow_remote:
        raise SystemExit("ENGRAM_HTTP_HOST must be loopback")
    uvicorn.run(app, host=s.engram_http_host, port=s.engram_http_port, log_level="warning")


if __name__ == "__main__":
    serve()
