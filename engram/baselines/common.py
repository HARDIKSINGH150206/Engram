"""Shared answer step for baselines: same prompt template, same answerer, same validator."""

from __future__ import annotations

import time
import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from engram.agent import citations
from engram.errors import LMUnavailable
from engram.extract import prompts
from engram.models import AskResult, EvidenceItem, Meter, QueryPlan, SubgraphView

if TYPE_CHECKING:
    from engram.api import Engram


def answer_with_evidence(
    engram: Engram,
    ns: str,
    question: str,
    evidence: list[EvidenceItem],
    as_of: datetime,
    meter: Meter,
    t0: float,
    plan_mode: str,
) -> AskResult:
    s = engram.settings
    if not evidence:
        meter.latency_ms = int((time.perf_counter() - t0) * 1000)
        return AskResult(
            ask_id="ask_" + uuid.uuid4().hex[:16],
            answer="I don't know.",
            abstained=True,
            abstain_reason="insufficient_evidence",
            meter=meter,
            plan=QueryPlan(mode="rag", signals=[plan_mode]),
        )
    block = "\n".join(e.text for e in evidence)
    ta = time.perf_counter()
    try:
        r = engram.llm.chat(
            prompts.answer_messages(question, block, as_of),
            task="answer",
            model=s.answer_model,
            max_tokens=s.answer_max_tokens,
            temperature=0.0,
            stop=["\n\nQuestion:"],
        )
        text = r.text.strip()
        meter.tokens_in += r.tokens_in
        meter.tokens_out += r.tokens_out
        meter.llm_calls += 1
    except LMUnavailable:
        text = "LM unavailable — showing the most relevant memories:\n" + "\n".join(
            f"- {e.text}" for e in evidence[:3]
        )
        meter.degraded = True
    meter.stages["answer"] = int((time.perf_counter() - ta) * 1000)
    chk = citations.validate(
        engram.store,
        ns,
        text,
        evidence,
        strict=s.strict_citations,
        hmac_key=s.engram_id_hmac_key,
        snippet_chars=s.snippet_chars,
    )
    meter.latency_ms = int((time.perf_counter() - t0) * 1000)
    return AskResult(
        ask_id="ask_" + uuid.uuid4().hex[:16],
        answer=chk.answer,
        abstained=chk.abstained,
        abstain_reason=chk.abstain_reason,
        citations=chk.citations,
        subgraph=SubgraphView(node_ids=[c.episode_id for c in chk.citations]),
        plan=QueryPlan(mode="rag", signals=[plan_mode]),
        meter=meter,
        evidence=evidence,
        warnings=chk.warnings,
    )
