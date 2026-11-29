"""Shared fixtures (docs/10 §1): tmp SQLite, random namespace, FakeLLM, settings override."""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest

# Tests never need LM Studio, model downloads or the network.
os.environ.setdefault("FAKE_LLM", "1")
os.environ.setdefault("EMBED_BACKEND", "hash")
os.environ.setdefault("RERANK_BACKEND", "lexical")
os.environ.setdefault("PII_ENGINE", "regex")
os.environ.setdefault("ANONYMIZED_TELEMETRY", "False")
os.environ.setdefault("HF_HUB_OFFLINE", "1")

from engram.config import Settings
from engram.graph.store import Store


@pytest.fixture
def ns() -> str:
    """Random namespace (ULID-like, lowercase) so tests never share state."""
    return "t" + uuid.uuid4().hex[:12]


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,
        engram_db_path=tmp_path / "engram.db",
        chroma_dir=tmp_path / "chroma",
        okf_dir=tmp_path / "okf",
        log_dir=tmp_path / "logs",
        fake_llm=True,
        embed_backend="hash",
        rerank_backend="lexical",
        pii_engine="regex",
        engram_id_hmac_key="test-hmac-key",
        mask_exempt_namespaces="scamshield",
    )


@pytest.fixture
def store(settings: Settings) -> Iterator[Store]:
    s = Store(settings.engram_db_path)
    yield s
    s.close()


@pytest.fixture
def t0() -> datetime:
    return datetime(2026, 11, 1, 10, 0, tzinfo=UTC)
