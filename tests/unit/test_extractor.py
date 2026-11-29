"""Extractor: validation, repair retry, quarantine (docs/09 §3) and the rule-based FakeLLM path."""

from __future__ import annotations

import json
from datetime import UTC, datetime

import pytest

from engram.config import Settings
from engram.errors import LMUnavailable
from engram.extract import rules
from engram.extract.extractor import Extractor
from engram.extract.fake import FakeLLM
from engram.extract.lmstudio import LLMResponse, count_tokens, get_llm

T = datetime(2026, 11, 1, 4, 32, tzinfo=UTC)


class ScriptedLLM:
    name = "scripted"

    def __init__(self, outputs: list[str]) -> None:
        self.outputs = list(outputs)
        self.seen: list[list[dict[str, str]]] = []

    def chat(self, messages, *, task, **kw) -> LLMResponse:
        self.seen.append(messages)
        return LLMResponse(self.outputs.pop(0), 10, 5, 1, "scripted")

    def list_models(self) -> list[str]:
        return []


GOOD = json.dumps(
    {
        "entities": [{"name": "User", "type": "person"}, {"name": "Pune", "type": "place"}],
        "facts": [
            {
                "subject": "User",
                "predicate": "lives_in",
                "object": "Pune",
                "object_is_entity": True,
                "confidence": 0.9,
                "evidence": "I moved to Pune",
            }
        ],
    }
)


def _ex(llm, settings: Settings) -> Extractor:
    return Extractor(llm, settings)


def test_valid_first_try(settings: Settings) -> None:
    out = _ex(ScriptedLLM([GOOD]), settings).extract(
        "I moved to Pune last month.", speaker="user", source_type="chat_user", occurred_at=T
    )
    assert out.status == "ok" and out.attempts == 1
    assert out.result.facts[0].predicate == "lives_in"
    assert out.extractor_id == "prompt-v1"


def test_repair_retry_includes_error(settings: Settings) -> None:
    llm = ScriptedLLM(["{not json", GOOD])
    out = _ex(llm, settings).extract(
        "I moved to Pune.", speaker="user", source_type="chat_user", occurred_at=T
    )
    assert out.status == "ok" and out.attempts == 2
    assert "previous output was invalid" in llm.seen[1][-1]["content"]


def test_quarantine_after_two_failures(settings: Settings) -> None:
    out = _ex(ScriptedLLM(["nope", "still nope"]), settings).extract(
        "x", speaker="user", source_type="chat_user", occurred_at=T
    )
    assert out.status == "quarantined" and out.result.facts == [] and out.error


def test_context_turns_are_marked_context_only(settings: Settings) -> None:
    llm = ScriptedLLM([GOOD])
    _ex(llm, settings).extract(
        "I moved to Pune.",
        speaker="user",
        source_type="chat_user",
        occurred_at=T,
        context=["user: hi", "caller: hello"],
    )
    assert "context only, do not extract" in llm.seen[0][1]["content"]


def test_fake_llm_is_selected_and_can_fail(settings: Settings) -> None:
    assert isinstance(get_llm(settings), FakeLLM)
    with pytest.raises(LMUnavailable):
        FakeLLM(fail=True).chat([{"role": "user", "content": "x"}], task="answer")


def test_fake_answer_always_cites_first_evidence() -> None:
    prompt = (
        "Evidence:\n[ep_0123456789abcdef] (2026-11-03, caller) Caller claims X.\n\n"
        "Question: who?\nAnswer:"
    )
    r = FakeLLM().chat([{"role": "user", "content": prompt}], task="answer")
    assert r.text == "Caller claims X. [ep_0123456789abcdef]"
    empty = FakeLLM().chat([{"role": "user", "content": "Evidence:\n\nQuestion: q"}], task="answer")
    assert empty.text == "I don't know."


def test_fake_extraction_through_full_validation(settings: Settings) -> None:
    out = _ex(FakeLLM(settings), settings).extract(
        "Hello madam, I am Rahul Verma calling from Kaveri National Bank, fraud prevention "
        "department.",
        speaker="caller",
        source_type="chat_other",
        occurred_at=T,
    )
    preds = {(f.predicate, f.object) for f in out.result.facts}
    assert ("claims_name", "Rahul Verma") in preds
    assert ("claims_affiliation", "Kaveri National Bank") in preds
    assert out.invented == 0


@pytest.mark.parametrize(
    ("text", "speaker", "st", "expected"),
    [
        (
            "This is Inspector Vikram Singh from the Cyber Cell. My number is +91 00000 22222.",
            "caller",
            "chat_other",
            {
                ("claims_name", "Inspector Vikram Singh"),
                ("claims_affiliation", "Cyber Cell"),
                ("phone_number", "+91 00000 22222"),
            },
        ),
        (
            "There is also a card reactivation fee of Rs 4,999. Pay to UPI ID kyc.verify@okfake.",
            "caller",
            "chat_other",
            {
                ("requested_payment", "Rs 4,999 card reactivation fee"),
                ("uses_payment_id", "kyc.verify@okfake"),
            },
        ),
        (
            "Please tell me your date of birth.",
            "caller",
            "chat_other",
            {("asked_for", "date of birth")},
        ),
        (
            "I think this caller is a scammer. I won't pay anything.",
            "user",
            "chat_user",
            {("assessed_as", "scammer")},
        ),
        ("I don't live in Delhi anymore.", "user", "chat_user", {("lives_in", "<none>")}),
        ("I have two cats now, not one.", "user", "chat_user", {("count_of:cats", "2")}),
        ("Okay, I will think about it.", "user", "chat_user", set()),
        ("Didi that is a scam. Don't install any app.", "brother", "chat_other", set()),
    ],
)
def test_rule_extractor_patterns(text, speaker, st, expected) -> None:
    got = {
        (f.predicate, f.object) for f in rules.extract(text, speaker=speaker, source_type=st).facts
    }
    assert expected <= got if expected else got == set()


def test_count_tokens_positive() -> None:
    assert count_tokens("hello world") >= 2
