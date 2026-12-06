"""The shared answer prompt (docs/08 §3.2) must not contain an id-shaped example (ADR-0033)."""

from __future__ import annotations

import re
from datetime import UTC, datetime

from engram.extract import prompts

REAL_ID = re.compile(r"\b(?:ep|fa)_[0-9a-f]{16}\b")


def test_answer_prompt_has_no_copyable_citation_id() -> None:
    # a 7B answerer copied the old example id and the validator then abstained
    assert not REAL_ID.search(prompts.ANSWER)
    msg = prompts.answer_messages(
        "Q?", "[ep_0123456789abcdef] (2026-01-01, user) text", datetime.now(UTC)
    )
    shown = REAL_ID.findall(msg[0]["content"])
    assert shown == ["ep_0123456789abcdef"]  # only the evidence's own id


def test_answer_prompt_still_tells_the_model_how_to_cite() -> None:
    assert "[ep_<id from the item>]" in prompts.ANSWER and "never invent an id" in prompts.ANSWER
