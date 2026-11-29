"""LLM error reporting names the real cause + HTTP status (docs/02 §2), and the teacher labeller
paces, backs off and resumes (docs/09 §4.2, ADR-0022). No network: openai errors are built by hand.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import openai
import pytest

from engram.config import Settings
from engram.errors import LMUnavailable
from engram.extract.lmstudio import LLMResponse, LMStudioClient, describe_failure
from engram.guardrails.rails import SchemaGuard
from training.make_labels import PacedTeacher, TeacherError, run_labels, teacher

URL = "https://teacher.example/v1/"
KEY = "sk-test-0123456789abcdef"
_REQ = httpx.Request("POST", URL + "chat/completions")


def _status(cls: type[openai.APIStatusError], code: int, msg: str) -> openai.APIStatusError:
    return cls(msg, response=httpx.Response(code, request=_REQ), body=None)


def _settings(tmp_path: Path, **kw: Any) -> Settings:
    base: dict[str, Any] = {
        "_env_file": None,
        "engram_db_path": tmp_path / "e.db",
        "fake_llm": False,
        "lmstudio_base_url": URL,
        "lmstudio_api_key": KEY,
        "llm_max_retries": 2,
    }
    return Settings(**{**base, **kw})


# ---- describe_failure ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("exc", "status", "retryable", "needle"),
    [
        (_status(openai.NotFoundError, 404, "model gone"), 404, False, "HTTP 404 NotFoundError"),
        (_status(openai.AuthenticationError, 401, "bad key"), 401, False, "HTTP 401"),
        (_status(openai.PermissionDeniedError, 403, "denied"), 403, False, "HTTP 403"),
        (_status(openai.RateLimitError, 429, "slow down"), 429, True, "HTTP 429 RateLimitError"),
        (_status(openai.InternalServerError, 503, "overloaded"), 503, True, "HTTP 503"),
        (openai.APIConnectionError(request=_REQ), None, True, "unreachable (connection failed)"),
        (openai.APITimeoutError(request=_REQ), None, True, "timed out"),
    ],
)
def test_describe_failure_reports_cause_and_status(
    exc: Exception, status: int | None, retryable: bool, needle: str
) -> None:
    err = describe_failure("extract", exc, label="teacher", base_url=URL)
    assert isinstance(err, LMUnavailable)
    assert err.status_code == status and err.retryable is retryable
    assert needle in str(err) and "teacher at " + URL in str(err)
    assert "LM Studio" not in str(err)


def test_describe_failure_redacts_the_key() -> None:
    exc = _status(openai.AuthenticationError, 401, f"invalid key {KEY}")
    msg = str(describe_failure("extract", exc, label="teacher", base_url=URL, secret=KEY))
    assert KEY not in msg and "<redacted>" in msg


# ---- LMStudioClient --------------------------------------------------------------------------


class _Completions:
    def __init__(self, errors: list[Exception]) -> None:
        self.errors = errors
        self.calls = 0

    def create(self, **_: Any) -> Any:
        self.calls += 1
        raise self.errors[min(self.calls, len(self.errors)) - 1]


def _client(tmp_path: Path, errors: list[Exception], label: str = "teacher") -> Any:
    c = LMStudioClient(_settings(tmp_path), label=label)
    comp = _Completions(errors)
    c._client = type("C", (), {"chat": type("Ch", (), {"completions": comp})()})()
    return c, comp


def test_retried_5xx_reports_status_not_unreachable(tmp_path: Path, monkeypatch: Any) -> None:
    monkeypatch.setattr("time.sleep", lambda _s: None)  # tenacity's wait
    c, comp = _client(tmp_path, [_status(openai.InternalServerError, 503, "high demand")])
    with pytest.raises(LMUnavailable) as ei:
        c.chat([{"role": "user", "content": "x"}], task="extract", model="m")
    assert comp.calls == 3  # 1 + llm_max_retries
    msg = str(ei.value)
    assert "HTTP 503" in msg and "after 3 attempts" in msg and "high demand" in msg
    assert "unreachable" not in msg and ei.value.status_code == 503 and ei.value.retryable


def test_404_model_is_not_retried_and_says_so(tmp_path: Path) -> None:
    c, comp = _client(tmp_path, [_status(openai.NotFoundError, 404, "model x not found")])
    with pytest.raises(LMUnavailable) as ei:
        c.chat([{"role": "user", "content": "x"}], task="extract", model="x")
    assert comp.calls == 1
    assert "HTTP 404" in str(ei.value) and "model x not found" in str(ei.value)
    assert not ei.value.retryable


def test_connection_failure_keeps_lm_studio_label(tmp_path: Path, monkeypatch: Any) -> None:
    monkeypatch.setattr("time.sleep", lambda _s: None)
    c, _ = _client(tmp_path, [openai.APIConnectionError(request=_REQ)], label="LM Studio")
    with pytest.raises(LMUnavailable, match=r"LM Studio at .* unreachable \(connection failed\)"):
        c.chat([{"role": "user", "content": "x"}], task="extract")


# ---- teacher selection -----------------------------------------------------------------------


def test_half_configured_teacher_fails_loudly(tmp_path: Path) -> None:
    s = _settings(tmp_path, teacher_base_url=URL, teacher_api_key="", teacher_model="m")
    with pytest.raises(TeacherError, match="TEACHER_API_KEY"):
        teacher(s, local=False)


def test_hosted_teacher_uses_teacher_settings(tmp_path: Path) -> None:
    s = _settings(tmp_path, teacher_base_url=URL, teacher_api_key=KEY, teacher_model="gm")
    llm, model, ts = teacher(s, local=False)
    assert model == "gm" and ts.lmstudio_base_url == URL
    assert ts.llm_response_format == "json_object" and ts.llm_max_retries == 0
    assert isinstance(llm, LMStudioClient) and llm.label == "teacher"


# ---- PacedTeacher ----------------------------------------------------------------------------

OK = LLMResponse(
    text='{"entities": [], "facts": []}', tokens_in=1, tokens_out=1, latency_ms=1, model="m"
)


class _Script:
    """LLM stub that raises the queued errors, then answers OK."""

    name = "stub"

    def __init__(self, errors: list[Exception] | None = None) -> None:
        self.errors = list(errors or [])
        self.calls = 0

    def chat(self, messages: list[dict[str, str]], **_: Any) -> LLMResponse:
        self.calls += 1
        if self.errors:
            raise self.errors.pop(0)
        return OK

    def list_models(self) -> list[str]:
        return ["m"]


def _err(status: int | None, text: str = "x", cause: str | None = None) -> LMUnavailable:
    e = LMUnavailable(text, status_code=status, retryable=status is None or status in (429, 503))
    if cause is not None:
        e.__cause__ = RuntimeError(cause)
    return e


class _Clock:
    def __init__(self) -> None:
        self.t = 0.0
        self.sleeps: list[float] = []

    def sleep(self, s: float) -> None:
        self.sleeps.append(s)
        self.t += s

    def __call__(self) -> float:
        return self.t


def _paced(llm: _Script, clock: _Clock, **kw: Any) -> PacedTeacher:
    args = {"rpm": 0, "backoff_max_s": 60, "max_wait_s": 300, **kw}
    return PacedTeacher(llm, sleep=clock.sleep, clock=clock, **args)


def test_backoff_on_429_and_5xx_then_success() -> None:
    clk = _Clock()
    llm = _Script([_err(429), _err(503), _err(None)])
    assert _paced(llm, clk).chat([], task="extract") is OK
    assert llm.calls == 4 and clk.sleeps == [5.0, 10.0, 20.0]


def test_backoff_honours_provider_retry_delay_and_cap() -> None:
    clk = _Clock()
    llm = _Script([_err(429, cause="Please retry in 37.5s."), _err(429, cause="retry in 900s")])
    _paced(llm, clk).chat([], task="extract")
    assert clk.sleeps == [38.5, 60.0]  # hint + 1 s, then capped at backoff_max_s


def test_daily_quota_stops_immediately() -> None:
    clk = _Clock()
    cause = "Generate content requests per day limit exceeded ... 'retryDelay': '72598s'"
    llm = _Script([_err(429, "extract: HTTP 429 (truncated)", cause=cause)])
    with pytest.raises(TeacherError, match=r"daily quota exhausted \(provider says retry in 20"):
        _paced(llm, clk).chat([], task="extract")
    assert llm.calls == 1 and clk.sleeps == []


@pytest.mark.parametrize("status", [400, 401, 403, 404])
def test_non_retryable_errors_stop_immediately(status: int) -> None:
    llm = _Script([_err(status, f"HTTP {status}")])
    with pytest.raises(TeacherError, match=f"HTTP {status}"):
        _paced(llm, _Clock()).chat([], task="extract")
    assert llm.calls == 1


def test_gives_up_after_max_wait() -> None:
    clk = _Clock()
    llm = _Script([_err(503)] * 50)
    with pytest.raises(TeacherError, match="still failing"):
        _paced(llm, clk, max_wait_s=30).chat([], task="extract")
    assert sum(clk.sleeps) <= 30


def test_pacing_spaces_requests() -> None:
    clk = _Clock()
    p = _paced(_Script(), clk, rpm=6)  # one call per 10 s
    for _ in range(3):
        p.chat([], task="extract")
    assert clk.sleeps == [10.0, 10.0]


# ---- checkpoint / resume ---------------------------------------------------------------------


def _items(n: int) -> list[dict[str, Any]]:
    return [
        {
            "id": f"in_{i}",
            "slice": "negative",
            "source_type": "chat_user",
            "text": f"hello there number {i}",
            "occurred_at": "2026-01-01T00:00:00+00:00",
        }
        for i in range(n)
    ]


def test_resume_skips_finished_items(tmp_path: Path) -> None:
    ckpt = tmp_path / "ck.jsonl"
    guard = SchemaGuard(use_guardrails_ai=False)
    items = _items(3)

    # run 1: item 0 finishes (2 calls), then the daily quota hits on item 1
    llm1 = _Script()
    daily = _err(429, cause="requests per day limit")
    orig = llm1.chat

    def chat1(messages: list[dict[str, str]], **kw: Any) -> LLMResponse:
        if llm1.calls >= 2:
            llm1.calls += 1
            raise daily
        return orig(messages, **kw)

    llm1.chat = chat1  # type: ignore[method-assign]
    with pytest.raises(TeacherError):
        run_labels(
            _paced(llm1, _Clock()), "m", guard, items, ckpt, temperatures=(0.0, 0.3), max_tokens=64
        )
    assert [json.loads(x)["id"] for x in ckpt.read_text().splitlines()] == ["in_0"]

    # run 2 resumes: only items 1 and 2 are labelled
    llm2 = _Script()
    done = run_labels(
        _paced(llm2, _Clock()), "m", guard, items, ckpt, temperatures=(0.0, 0.3), max_tokens=64
    )
    assert llm2.calls == 4 and set(done) == {"in_0", "in_1", "in_2"}
    assert len(ckpt.read_text().splitlines()) == 3


def test_checkpoint_refuses_a_different_teacher(tmp_path: Path) -> None:
    ckpt = tmp_path / "ck.jsonl"
    ckpt.write_text(json.dumps({"id": "in_0", "teacher": "other", "results": [None]}) + "\n")
    with pytest.raises(TeacherError, match="--fresh"):
        run_labels(
            _paced(_Script(), _Clock()),
            "m",
            SchemaGuard(use_guardrails_ai=False),
            _items(1),
            ckpt,
            temperatures=(0.0,),
            max_tokens=64,
        )


def test_torn_last_line_is_redone(tmp_path: Path) -> None:
    ckpt = tmp_path / "ck.jsonl"
    good = json.dumps({"id": "in_0", "teacher": "m", "results": [None]})
    ckpt.write_text(good + "\n" + '{"id": "in_1", "tea')
    llm = _Script()
    run_labels(
        _paced(llm, _Clock()),
        "m",
        SchemaGuard(use_guardrails_ai=False),
        _items(2),
        ckpt,
        temperatures=(0.0,),
        max_tokens=64,
    )
    assert llm.calls == 1
