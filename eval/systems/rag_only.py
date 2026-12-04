"""RAG-only baseline: BM25 + dense -> RRF -> rerank over raw chunks. Spec: docs/08 §1.

Implemented in ``engram.baselines.rag_only`` (so the UI can reach it through engram.api); this
adapter keeps the eval interface uniform.
"""

from __future__ import annotations

from typing import Any

from engram.models import AskResult
from eval.eval_data import EvalQuestion

NAME = "rag"


def answer(engine: Any, q: EvalQuestion, ablation: str | None = None) -> AskResult:
    return engine.ask_baseline(q.question, namespace=q.namespace, system="rag", as_of=q.as_of)
