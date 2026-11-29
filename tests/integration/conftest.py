from __future__ import annotations

from collections.abc import Iterator

import pytest

from engram.api import Engram
from engram.config import Settings


@pytest.fixture
def engram(settings: Settings) -> Iterator[Engram]:
    s = settings.model_copy(update={"user_aliases": "Asha"})
    e = Engram(s)
    yield e
    e.close()


@pytest.fixture
def scam(engram: Engram) -> Engram:
    """Days 1-3 of the Scam Shield chats ingested into namespace `scamshield`."""
    for d in (1, 2, 3):
        engram.ingest_jsonl(f"data/scam_chats/day{d}.jsonl", namespace="scamshield")
    return engram
