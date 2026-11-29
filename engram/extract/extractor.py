"""Text -> ExtractionResult. Prompt-only and fine-tuned modes share one interface; pydantic
validation, one repair retry, evidence-substring check, quarantine on failure.

Spec: docs/09 §3, docs/03 §5, docs/17 §1. The fine-tuned (QLoRA) model is served by LM Studio
under its own identifier, so the two modes differ only in ``EXTRACTOR_MODEL`` / ``extractor_id``.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from engram.config import Settings
from engram.extract import prompts
from engram.extract.lmstudio import LLM
from engram.graph.schema import ExtractionResult
from engram.guardrails.rails import SchemaGuard

LOG = logging.getLogger("engram.extractor")

_SCHEMA = ExtractionResult.model_json_schema()


@dataclass
class ExtractionOutcome:
    status: Literal["ok", "quarantined"]
    result: ExtractionResult
    raw: str
    error: str | None
    invented: int
    attempts: int
    tokens_in: int
    tokens_out: int
    latency_ms: int
    extractor_id: str
    guard_engine: str


class Extractor:
    def __init__(self, llm: LLM, settings: Settings, guard: SchemaGuard | None = None) -> None:
        self.llm = llm
        self.settings = settings
        self.guard = guard or SchemaGuard(use_guardrails_ai=settings.use_guardrails_ai)

    @property
    def extractor_id(self) -> str:
        return self.settings.extractor_id

    def extract(
        self,
        text: str,
        *,
        speaker: str | None,
        source_type: str,
        occurred_at: datetime,
        context: list[str] | None = None,
    ) -> ExtractionOutcome:
        """Raises ``LMUnavailable`` if LM Studio is down (the write path then queues/degrades)."""
        messages = prompts.extractor_messages(
            text,
            speaker=speaker,
            source_type=source_type,
            occurred_at=occurred_at,
            context=context,
        )
        tin = tout = ms = 0
        raw = ""
        error: str | None = None
        for attempt in (1, 2):
            resp = self.llm.chat(
                messages,
                task="extract",
                model=self.settings.extractor_model,
                max_tokens=self.settings.extractor_max_tokens,
                temperature=0.0,
                json_schema=_SCHEMA,
            )
            tin, tout, ms = tin + resp.tokens_in, tout + resp.tokens_out, ms + resp.latency_ms
            raw = resp.text
            outcome = self.guard.validate(raw, text)
            if outcome.ok and outcome.result is not None:
                return ExtractionOutcome(
                    "ok",
                    outcome.result,
                    raw,
                    None,
                    outcome.invented,
                    attempt,
                    tin,
                    tout,
                    ms,
                    self.extractor_id,
                    outcome.engine,
                )
            error = outcome.error
            LOG.info("extraction attempt %s invalid: %s", attempt, (error or "")[:200])
            # one repair retry with the validation error appended (docs/09 §3)
            messages = [
                *messages,
                {"role": "assistant", "content": raw[:4000]},
                {"role": "user", "content": prompts.REPAIR.format(error=error)},
            ]
        return ExtractionOutcome(
            "quarantined",
            ExtractionResult(),
            raw,
            error,
            0,
            2,
            tin,
            tout,
            ms,
            self.extractor_id,
            self.guard.engine,
        )
