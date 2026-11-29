"""Deterministic FakeLLM for tests and CI (FAKE_LLM=1).

Spec: docs/10 §3. Same interface as the LM Studio client. Behaviour per ``task``:

* ``extract``: canned extraction for the exact (normalized) input text if one exists in
  ``tests/fixtures/extractions/*.json`` or ``data/seed/canned_extractions.json``; otherwise the
  rule-based extractor in ``engram.extract.rules``.
* ``answer``: ``"<first evidence sentence> [<first evidence id>]"`` — deterministic and always
  cites, which exercises citation validation and abstention; ``I don't know.`` if no evidence.
* ``sufficiency``: sufficient iff there is at least one evidence item.
* ``router``: ``{"mode": "both", "hops": 1, "temporal": false}``.
* ``rewrite``: the question unchanged.  ``query_entities``: capitalised words / ids.
* ``judge``: correct iff the normalized gold answer is contained in the response (or both
  abstain).

``FakeLLM(fail=True)`` raises ``LMUnavailable`` on every call (degraded-mode tests).
"""

from __future__ import annotations

import hashlib
import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from engram.config import Settings
from engram.errors import LMUnavailable
from engram.extract import rules
from engram.extract.lmstudio import LLMResponse, count_message_tokens, count_tokens
from engram.graph.schema import normalize_text

_CANNED_DIRS = [Path("tests/fixtures/extractions"), Path("data/seed")]


def _key(text: str) -> str:
    return hashlib.sha256(normalize_text(text).encode()).hexdigest()


@lru_cache(maxsize=1)
def _canned() -> dict[str, Any]:
    out: dict[str, Any] = {}
    for d in _CANNED_DIRS:
        if not d.exists():
            continue
        for p in sorted(d.glob("*extractions*.json")):
            data = json.loads(p.read_text(encoding="utf-8"))
            for item in data:
                out[_key(item["text"])] = item["extraction"]
    return out


_EVIDENCE_LINE = re.compile(r"^\[(ep_[0-9a-f]{16})\]\s*(.*)$", re.M)


class FakeLLM:
    name = "fake"

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        fail: bool = False,
        answers: dict[str, str] | None = None,
    ) -> None:
        self.settings = settings
        self.fail = fail
        self.answers = answers or {}  # question substring -> forced answer (tests)
        self.calls: list[str] = []

    def list_models(self) -> list[str]:
        if self.fail:
            raise LMUnavailable("fake LLM configured to fail")
        return ["fake-extractor", "fake-answerer", "fake-judge"]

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
        self.calls.append(task)
        if self.fail:
            raise LMUnavailable(f"{task}: fake LLM configured to fail")
        prompt = messages[-1]["content"]
        handler = getattr(self, f"_{task}", None)
        text = handler(prompt, messages) if handler else ""
        return LLMResponse(
            text=text,
            tokens_in=count_message_tokens(messages),
            tokens_out=count_tokens(text),
            latency_ms=0,
            model=model or "fake",
        )

    # ---------------------------------------------------------------- tasks
    def _extract(self, prompt: str, messages: list[dict[str, str]]) -> str:
        if "Your previous output was invalid" in prompt:
            prompt = next(m["content"] for m in messages if m["role"] == "user")
        m = re.search(r"^Speaker: (.*?) \((\w+)\)$", prompt, re.M)
        speaker, source_type = (m.group(1), m.group(2)) if m else (None, "chat_user")
        text = prompt.split("TEXT (extract facts from this only):\n", 1)[-1]
        canned = _canned().get(_key(text))
        if canned is not None:
            return json.dumps(canned)
        res = rules.extract(
            text, speaker=None if speaker == "unknown" else speaker, source_type=source_type
        )
        return res.model_dump_json()

    def _answer(self, prompt: str, messages: list[dict[str, str]]) -> str:
        q = prompt.rsplit("Question:", 1)[-1].replace("Answer:", "").strip()
        for key, forced in self.answers.items():
            if key in q:
                return forced
        lines = _EVIDENCE_LINE.findall(prompt.split("Evidence:", 1)[-1])
        if not lines:
            return "I don't know."
        ep, sentence = lines[0]
        sentence = re.sub(r"^\([^)]*\)\s*", "", sentence).strip()
        return f"{sentence} [{ep}]"

    def _sufficiency(self, prompt: str, messages: list[dict[str, str]]) -> str:
        has = bool(_EVIDENCE_LINE.search(prompt.split("Evidence:", 1)[-1]))
        return json.dumps({"sufficient": has, "missing": "" if has else "relevant facts"})

    def _router(self, prompt: str, messages: list[dict[str, str]]) -> str:
        return json.dumps({"mode": "both", "hops": 1, "temporal": False})

    def _rewrite(self, prompt: str, messages: list[dict[str, str]]) -> str:
        m = re.search(r"^Question: (.*)$", prompt, re.M)
        return m.group(1) if m else prompt

    def _query_entities(self, prompt: str, messages: list[dict[str, str]]) -> str:
        q = prompt.rsplit("Question:", 1)[-1]
        names = re.findall(r"\b[A-Z][a-z]+(?: [A-Z][a-z]+)*\b|\+91[\d\s•]+|[\w.-]+@\w+", q)
        names = [n.strip() for n in names if n not in {"What", "Who", "Which", "When", "How", "I"}]
        return json.dumps({"entities": names[:6]})

    def _judge(self, prompt: str, messages: list[dict[str, str]]) -> str:
        """LongMemEval judge format (eval/judge_prompts.py): answers "yes" / "no"."""
        abst = "unanswerable question" in prompt
        gold_m = re.search(
            r"\n\n(?:Correct Answer|Rubric|Explanation): (.*?)\n\nModel Response:", prompt, re.S
        )
        resp_m = re.search(r"\n\nModel Response: (.*?)\n\n(?:Is|Does) the model", prompt, re.S)
        g = (gold_m.group(1) if gold_m else "").strip().lower()
        r = (resp_m.group(1) if resp_m else "").strip().lower()
        ok = "i don't know" in r or "i do not know" in r if abst else bool(g) and g in r
        return "yes" if ok else "no"
