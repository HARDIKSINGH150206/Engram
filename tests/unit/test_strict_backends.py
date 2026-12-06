"""strict_backends: a missing embedder / reranker raises instead of silently falling back."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from engram.config import Settings
from engram.errors import BackendUnavailable
from engram.retrieve import dense, rerank
from engram.retrieve.indexes import Indexes


def _broken(*_a: object, **_k: object) -> None:
    raise OSError("model not found")


def test_embedder_falls_back_only_when_not_strict(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(dense, "_st", _broken)
    assert dense.get_embedder(Settings(embed_backend="st")).name == "hash-384"
    with pytest.raises(BackendUnavailable):
        dense.get_embedder(Settings(embed_backend="st", strict_backends=True))


def test_reranker_falls_back_only_when_not_strict(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rerank, "_ce", _broken)
    assert rerank.get_reranker(Settings(rerank_backend="cross_encoder")).name == "lexical"
    with pytest.raises(BackendUnavailable):
        rerank.get_reranker(Settings(rerank_backend="cross_encoder", strict_backends=True))


def test_strict_rejects_configured_stand_ins() -> None:
    with pytest.raises(BackendUnavailable):
        dense.get_embedder(Settings(embed_backend="hash", strict_backends=True))
    with pytest.raises(BackendUnavailable):
        rerank.get_reranker(Settings(rerank_backend="lexical", strict_backends=True))


class _Idx:
    def __init__(self) -> None:
        self.docs = [SimpleNamespace(node_id="fa_1", kind="fact")]

    def search(self, _q: str, _k: int) -> list:
        return [(self.docs[0], 1.0)]


class _BrokenDense:
    def query(self, *_a: object) -> list:
        raise BackendUnavailable("embedder gone")


def _indexes(strict: bool) -> Indexes:
    ix = Indexes.__new__(Indexes)
    ix.settings = Settings(strict_backends=strict)
    ix.bm25 = SimpleNamespace(get=lambda ns: _Idx())  # type: ignore[assignment]
    ix._dense = _BrokenDense()  # type: ignore[assignment]
    return ix


def test_hybrid_degrades_to_bm25_only_when_not_strict() -> None:
    assert [h.node_id for h in _indexes(False).hybrid("ns", "q")] == ["fa_1"]
    with pytest.raises(BackendUnavailable):
        _indexes(True).hybrid("ns", "q")
