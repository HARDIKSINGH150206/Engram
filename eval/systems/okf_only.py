"""OKF-only baseline: link-following agent over the OKF bundle. Spec: docs/08 §1.

Implemented in ``engram.baselines.okf_only``; same answerer, prompt and evidence budget.
"""

from __future__ import annotations

from typing import Any

from engram.models import AskResult
from eval.eval_data import EvalQuestion

NAME = "okf"


def answer(engine: Any, q: EvalQuestion, ablation: str | None = None) -> AskResult:
    return engine.ask_baseline(q.question, namespace=q.namespace, system="okf", as_of=q.as_of)
