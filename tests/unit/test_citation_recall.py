"""citation_recall: the no_trust namespace has different episode ids, so compare on turns."""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

from eval import run_eval
from eval.eval_data import EvalQuestion


class _Store:
    """Episodes by (namespace, id); ids differ per namespace like the real hash-of-namespace ids."""

    def __init__(self) -> None:
        self.eps: dict[tuple[str, str], Any] = {}

    def add(self, ns: str, ep_id: str, source_id: str, turn: int | None) -> None:
        self.eps[(ns, ep_id)] = SimpleNamespace(source_id=source_id, turn_index=turn)

    def has_episode(self, ns: str, ep_id: str) -> bool:
        return (ns, ep_id) in self.eps

    def get_episode(self, ns: str, ep_id: str) -> Any:
        return self.eps[(ns, ep_id)]


def _q(source: str = "scam", evidence: list[str] | None = None, **kw: Any) -> EvalQuestion:
    return EvalQuestion(
        id="q1",
        namespace="scam_main",
        question="Q?",
        answer="A",
        category="multi-hop",
        as_of=datetime(2025, 1, 1, tzinfo=UTC),
        source=source,
        evidence_ids=["ep_gold"] if evidence is None else evidence,
        **kw,
    )


def _engine() -> Any:
    st = _Store()
    st.add("scam_main", "ep_gold", "scam_d3", 6)
    st.add("scam_main__notrust", "ep_nt_gold", "scam_d3", 6)  # same turn, different id
    st.add("scam_main__notrust", "ep_nt_other", "scam_d3", 2)
    return SimpleNamespace(store=st)


def test_base_namespace_compares_ids() -> None:
    e = _engine()
    assert run_eval.citation_recall(e, _q(), ["ep_gold"], "scam_main") is True
    assert run_eval.citation_recall(e, _q(), ["ep_other"], "scam_main") is False


def test_notrust_compares_source_and_turn_not_ids() -> None:
    e = _engine()
    assert run_eval.citation_recall(e, _q(), ["ep_nt_gold"], "scam_main__notrust") is True
    assert run_eval.citation_recall(e, _q(), ["ep_nt_other"], "scam_main__notrust") is False
    assert run_eval.citation_recall(e, _q(), [], "scam_main__notrust") is False


def test_abstention_and_no_evidence_are_not_scored() -> None:
    e = _engine()
    assert run_eval.citation_recall(e, _q(abstention=True), ["ep_gold"], "scam_main") is None
    assert run_eval.citation_recall(e, _q(evidence=[]), ["ep_gold"], "scam_main") is None


def test_lme_compares_session_ids() -> None:
    e = _engine()
    e.store.add("lme_x", "ep_1", "answer_abc", 0)
    q = _q(source="lme", evidence=["answer_abc"])
    assert run_eval.citation_recall(e, q, ["ep_1"], "lme_x") is True
    assert (
        run_eval.citation_recall(e, _q(source="lme", evidence=["other"]), ["ep_1"], "lme_x")
        is False
    )


def test_recompute_uses_stored_citations_and_namespace() -> None:
    e = _engine()
    row = {
        "source": "scam",
        "qid": "q1",
        "namespace": "scam_main__notrust",
        "citations": ["ep_nt_gold"],
        "citation_recall": False,  # written by the old id-only comparison
    }
    (out,) = run_eval.recompute_citation_recall(e, [_q()], [row])
    assert out["citation_recall"] is True and row["citation_recall"] is False
