"""BM25, RRF math, dense namespace filter, rerank ordering, evidence packing (docs/16 §3-§5)."""

from __future__ import annotations

import pytest

from engram.config import Settings
from engram.models import Candidate
from engram.retrieve import fusion, rerank
from engram.retrieve.bm25 import BM25Index, tokenize
from engram.retrieve.corpus import Doc
from engram.retrieve.dense import DenseIndex, HashEmbedder


def _doc(i: str, text: str) -> Doc:
    return Doc(i, "fact", text, ["ep_" + i.zfill(16)], None, None, 2)


CORPUS = [
    _doc("1", "Caller claims to be Rahul Verma from Kaveri National Bank."),
    _doc("2", "Caller asked for the OTP."),
    _doc("3", "User prefers aisle seats on flights."),
    _doc("4", "Caller phone number is +91 00000 22222."),
]


def test_tokenize_keeps_ids() -> None:
    assert "kyc.verify@okfake" in tokenize("Pay to kyc.verify@okfake now")


def test_bm25_ranks_relevant_first() -> None:
    idx = BM25Index(CORPUS)
    hits = idx.search("what did the caller ask, the OTP?", 3)
    assert hits[0][0].node_id == "2"
    assert all(d.node_id != "3" for d, _ in hits)
    assert BM25Index([]).search("x", 3) == []


def test_rrf_math() -> None:
    fused = dict(fusion.rrf([["a", "b"], ["b", "c"]], k=60))
    assert fused["b"] == pytest.approx(1 / 62 + 1 / 61)
    assert fused["a"] == pytest.approx(1 / 61)
    assert list(dict(fusion.rrf([["a", "b"], ["b", "c"]], k=60))) == ["b", "a", "c"]
    assert fusion.normalize({"a": 2.0, "b": 1.0}) == {"a": 1.0, "b": 0.5}


def test_dense_always_filters_by_namespace(tmp_path) -> None:
    di = DenseIndex(tmp_path / "chroma", HashEmbedder())
    di.upsert("nsa", CORPUS[:2])
    di.upsert("nsb", CORPUS[2:])
    got = di.query("nsa", "caller OTP", 10)
    assert {i for i, _ in got} <= {"1", "2"} and got[0][0] == "2"
    assert di.last_where == {"ns": "nsa"}
    di.delete("nsa", ["2"])
    assert di.count("nsa") == 1 and di.count("nsb") == 2
    di.delete_namespace("nsb")
    assert di.count("nsb") == 0


def test_hash_embedder_is_deterministic_and_normalized() -> None:
    e = HashEmbedder()
    a, b = e.embed(["hello world"]), e.embed(["hello world"])
    assert a == b and abs(sum(x * x for x in a[0]) - 1) < 1e-9


def test_lexical_rerank_orders_by_overlap() -> None:
    s = rerank.LexicalReranker().score("caller phone number", [d.text for d in CORPUS])
    assert s.index(max(s)) == 3 and s[2] == 0.0


def _cand(i: str, ppr: float, rrf: float, rr: float = 0.0) -> Candidate:
    return Candidate(node_id=i, kind="fact", text=i, episode_ids=[], ppr=ppr, rrf=rrf, rerank=rr)


def test_blend_modes() -> None:
    s = Settings(_env_file=None)
    cs = [_cand("a", 1.0, 0.0, 0.2), _cand("b", 0.0, 1.0, 0.9)]
    rerank.blend(cs, s, mode="both", use_rerank=True)
    assert cs[0].score == pytest.approx(0.7 * 0.2 + 0.2) and cs[1].score == pytest.approx(0.73)
    rerank.blend(cs, s, mode="rag", use_rerank=True)
    assert [c.score for c in cs] == [0.2, 0.9]
    rerank.blend(cs, s, mode="both", use_rerank=False)
    assert [c.score for c in cs] == [pytest.approx(0.6), pytest.approx(0.4)]


def test_pack_respects_budget() -> None:
    items = [(str(i), "word " * 50, 1.0) for i in range(10)]
    packed = rerank.pack(items, budget=120)
    assert 1 <= len(packed) <= 3 and sum(p[3] for p in packed) <= 120
