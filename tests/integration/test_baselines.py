"""RAG-only and OKF-only baselines share the answerer, prompt and citation rules (docs/08 §1)."""

import itertools

from engram.api import Engram
from engram.baselines.rag_only import build_chunks

NS = "scamshield"


def test_chunks_are_turn_aligned_with_overlap(scam: Engram) -> None:
    chunks = build_chunks(scam.store, NS, chunk_tokens=60, overlap_tokens=20)
    assert len(chunks) > 3
    for c in chunks:
        assert all(line.startswith("[ep_") for line in c.text.split("\n"))
    assert any(set(a.episode_ids) & set(b.episode_ids) for a, b in itertools.pairwise(chunks))


def test_rag_baseline_answers_with_valid_citations(scam: Engram) -> None:
    res = scam.ask_baseline("What number is the caller using now?", namespace=NS, system="rag")
    assert not res.abstained and res.citations
    ev = {e.ref_id for e in res.evidence}
    assert all(c.episode_id in ev for c in res.citations)
    texts = " ".join(e.text for e in res.evidence)
    assert "11111" in texts  # naive RAG still sees the stale number


def test_okf_baseline_reads_bundle_and_cites(scam: Engram) -> None:
    res = scam.ask("Who does the caller claim to be?", namespace=NS, mode="okf")
    assert res.plan.signals == ["okf_only"]
    assert res.evidence and all(e.text.startswith("[ep_") for e in res.evidence)
    assert res.abstained or res.citations
