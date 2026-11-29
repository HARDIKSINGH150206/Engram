"""OpenAI-compatible LM Studio client: timeouts, retries (tenacity), temperature 0, JSON schema
output, token counting, FAKE_LLM switch.

Spec: docs/02 §2, docs/09 §3. Every LLM call in Engram goes through :class:`LLM` (this client or
the FakeLLM), so timeouts, retries, determinism and token metering live in one place.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Protocol

from tenacity import (
    RetryError,
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from engram.config import Settings
from engram.errors import LMUnavailable

LOG = logging.getLogger("engram.llm")


@dataclass
class LLMResponse:
    text: str
    tokens_in: int
    tokens_out: int
    latency_ms: int
    model: str


class LLM(Protocol):
    name: str

    def chat(
        self,
        messages: list[dict[str, str]],
        *,
        task: str,
        model: str | None = None,
        max_tokens: int = 300,
        temperature: float = 0.0,
        json_schema: dict[str, Any] | None = None,
        stop: list[str] | None = None,
    ) -> LLMResponse: ...

    def list_models(self) -> list[str]: ...


@lru_cache(maxsize=1)
def _encoder() -> Any:
    try:
        import tiktoken

        return tiktoken.get_encoding("cl100k_base")
    except Exception as exc:  # offline first run: fall back to a length estimate
        LOG.warning("tiktoken unavailable (%s); token counts are length/4 estimates", exc)
        return None


def count_tokens(text: str) -> int:
    """Approximate token count (cl100k_base, docs/16 §5 — explicitly an approximation)."""
    enc = _encoder()
    if enc is None:
        return max(1, len(text) // 4)
    return len(enc.encode(text, disallowed_special=()))


def count_message_tokens(messages: list[dict[str, str]]) -> int:
    return sum(count_tokens(m.get("content", "")) + 4 for m in messages)


class LMStudioClient:
    """Thin wrapper over the ``openai`` SDK pointed at LM Studio (``localhost:1234/v1``)."""

    name = "lmstudio"

    def __init__(self, settings: Settings) -> None:
        from openai import OpenAI

        self.settings = settings
        self._client = OpenAI(
            base_url=settings.lmstudio_base_url,
            api_key=settings.lmstudio_api_key,
            timeout=settings.llm_timeout_s,
            max_retries=0,  # retries are ours (tenacity), so they are visible and bounded
        )
        self._schema_supported = settings.llm_response_format == "json_schema"

    def _response_format(self, schema: dict[str, Any] | None) -> dict[str, Any] | None:
        if schema is None or self.settings.llm_response_format == "none":
            return None
        if self._schema_supported:
            return {
                "type": "json_schema",
                "json_schema": {"name": "output", "schema": schema, "strict": True},
            }
        return {"type": "json_object"}

    def chat(
        self,
        messages: list[dict[str, str]],
        *,
        task: str,
        model: str | None = None,
        max_tokens: int = 300,
        temperature: float = 0.0,
        json_schema: dict[str, Any] | None = None,
        stop: list[str] | None = None,
    ) -> LLMResponse:
        import openai

        mdl = model or self.settings.answer_model
        transient = (openai.APIConnectionError, openai.APITimeoutError, openai.InternalServerError)

        @retry(
            reraise=False,
            stop=stop_after_attempt(self.settings.llm_max_retries + 1),
            wait=wait_exponential(multiplier=0.5, max=4),
            retry=retry_if_exception_type(transient),
        )
        def _call(fmt: dict[str, Any] | None) -> Any:
            kwargs: dict[str, Any] = {
                "model": mdl,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
            }
            if stop:
                kwargs["stop"] = stop
            if fmt is not None:
                kwargs["response_format"] = fmt
            return self._client.chat.completions.create(**kwargs)

        t0 = time.perf_counter()
        fmt = self._response_format(json_schema)
        try:
            try:
                resp = _call(fmt)
            except openai.BadRequestError:
                if fmt is None or fmt.get("type") != "json_schema":
                    raise
                # Older LM Studio builds reject json_schema: degrade to json_object once.
                LOG.warning("LM Studio rejected json_schema; falling back to json_object")
                self._schema_supported = False
                resp = _call(self._response_format(json_schema))
        except RetryError as exc:
            raise LMUnavailable(f"{task}: LM Studio unreachable after retries") from exc
        except (openai.APIError, OSError) as exc:
            raise LMUnavailable(f"{task}: {type(exc).__name__}: {exc}") from exc
        ms = int((time.perf_counter() - t0) * 1000)
        text = resp.choices[0].message.content or ""
        usage = getattr(resp, "usage", None)
        tin = getattr(usage, "prompt_tokens", None) or count_message_tokens(messages)
        tout = getattr(usage, "completion_tokens", None) or count_tokens(text)
        if self.settings.engram_trace:
            LOG.info("llm task=%s model=%s in=%s out=%s ms=%s", task, mdl, tin, tout, ms)
        return LLMResponse(text=text, tokens_in=tin, tokens_out=tout, latency_ms=ms, model=mdl)

    def list_models(self) -> list[str]:
        import openai

        try:
            return sorted(m.id for m in self._client.models.list().data)
        except (openai.APIError, OSError) as exc:
            raise LMUnavailable(str(exc)) from exc


def get_llm(settings: Settings) -> LLM:
    """FakeLLM when ``FAKE_LLM=1`` (tests, CI), else the LM Studio client."""
    if settings.fake_llm:
        from engram.extract.fake import FakeLLM

        return FakeLLM(settings)
    return LMStudioClient(settings)
