"""Engram system adapter -> api.ask(mode="auto", ablate=...). Spec: docs/08 §1, §6."""

from __future__ import annotations

from typing import Any

from engram.models import AblationFlags, AskResult
from eval.eval_data import EvalQuestion

NAME = "engram"


def answer(engine: Any, q: EvalQuestion, ablation: str | None = None) -> AskResult:
    flags = AblationFlags.parse(ablation)
    ns = q.namespace + "__notrust" if flags.no_trust else q.namespace
    return engine.ask(
        q.question, namespace=ns, as_of=q.as_of, mode="auto", ablate=flags, actor="eval"
    )
