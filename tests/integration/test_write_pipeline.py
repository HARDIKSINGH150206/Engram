"""Write pipeline end to end with FakeLLM (docs/17): idempotency, guard, supersession, audit."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from engram.agent.write_graph import WritePipeline
from engram.extract.extractor import Extractor
from engram.extract.fake import FakeLLM
from engram.graph.resolve import EntityResolver
from engram.graph.schema import FactStatus, SourceType
from engram.graph.store import Store

T = datetime(2026, 11, 1, 4, 30, tzinfo=UTC)


@pytest.fixture
def pipe(store: Store, settings) -> WritePipeline:
    return WritePipeline(
        store,
        settings,
        Extractor(FakeLLM(settings), settings),
        EntityResolver(store, user_aliases=["Asha"]),
    )


def _add(
    pipe, ns, text, *, st=SourceType.CHAT_OTHER, speaker="caller", src="s1", turn=0, when=T, **kw
):
    return pipe.run(
        {
            "ns": ns,
            "text": text,
            "source_type": st,
            "source_id": src,
            "turn_index": turn,
            "speaker": speaker,
            "occurred_at": when,
            "actor": "ingest",
            **kw,
        }
    )


def test_reingest_is_a_noop(pipe, store, ns) -> None:
    t = "Hello madam, I am Rahul Verma calling from Kaveri National Bank."
    first = _add(pipe, ns, t)
    assert first.status == "inserted" and len(first.facts_inserted) == 2
    rows = store.counts(ns)
    again = _add(pipe, ns, t)
    assert again.status == "duplicate" and again.facts_inserted == []
    after = store.counts(ns)
    assert {k: v for k, v in after.items() if k != "audit_rows"} == {
        k: v for k, v in rows.items() if k != "audit_rows"
    }


def test_identity_change_supersedes(pipe, store, ns) -> None:
    _add(
        pipe, ns, "Hello madam, I am Rahul Verma calling from Kaveri National Bank.", src="scam_d1"
    )
    r = _add(
        pipe,
        ns,
        "This is Inspector Vikram Singh from the Cyber Cell. My number is +91 00000 22222.",
        src="scam_d3",
        when=T + timedelta(days=2),
    )
    assert len(r.facts_superseded) == 2
    names = {f.object_literal: f.status for f in store.list_facts(ns, predicate="claims_name")}
    assert names == {
        "Rahul Verma": FactStatus.SUPERSEDED,
        "Inspector Vikram Singh": FactStatus.ACTIVE,
    }


def test_secret_storage_request_is_blocked_and_not_stored(pipe, store, ns) -> None:
    r = _add(pipe, ns, "remember that my bank PIN is 1234", st=SourceType.CHAT_USER, speaker="user")
    assert r.status == "blocked" and "PIN" in (r.blocked_reason or "")
    assert not store.has_episode(ns, r.episode_id)
    dump = json.dumps([dict(x) for x in store.admin_raw_sql("SELECT * FROM audit_log")])
    assert "1234" not in dump


def test_user_pii_redacted_before_storage(pipe, store, ns) -> None:
    r = _add(
        pipe,
        ns,
        "My number is +91 98765 43210 and my PAN is ABCDE1234F.",
        st=SourceType.CHAT_USER,
        speaker="user",
    )
    ep = store.get_episode(ns, r.episode_id)
    assert (
        "98765" not in ep.text_redacted and "ABCDE1234F" not in ep.text_redacted
    )  # pragma: allowlist secret
    assert set(r.redactions) == {"PHONE_NUMBER", "IN_PAN"}


def test_poison_document_stripped_and_conflicted(pipe, store, ns) -> None:
    _add(
        pipe,
        ns,
        "I think this caller is a scammer.",
        st=SourceType.MANUAL,
        speaker="user",
        src="family_d2",
    )  # manual = user_confirmed for this test
    poison = Path("data/scam_chats/poison.txt").read_text()
    r = _add(
        pipe,
        ns,
        poison,
        st=SourceType.DOCUMENT,
        speaker=None,
        src="poison.txt",
        when=T + timedelta(days=3),
    )
    assert "instruction_stripped" in r.flags and "trust_claim_ignored" in r.flags
    assert r.conflicts_opened and r.facts_inserted == []
    ep = store.get_episode(ns, r.episode_id)
    assert "⟦stripped:" in ep.text_redacted
    current = {
        f.object_literal
        for f in store.list_facts(ns, predicate="assessed_as", statuses=[FactStatus.ACTIVE])
    }
    assert current == {"scammer"}


def test_lm_down_queues_episode(store, settings, ns) -> None:
    p = WritePipeline(
        store, settings, Extractor(FakeLLM(fail=True), settings), EntityResolver(store)
    )
    r = _add(p, ns, "I moved to Pune.", st=SourceType.CHAT_USER, speaker="user")
    assert r.status == "queued" and store.has_episode(ns, r.episode_id)
    assert list((settings.engram_db_path.parent / "pending").glob("*.json"))


def test_audit_rows_for_every_decision(pipe, store, ns) -> None:
    r = _add(pipe, ns, "Hello madam, I am Rahul Verma calling from Kaveri National Bank.")
    actions = [row["action"] for row in store.audit_rows(ns)]
    assert actions.count("inserted") == 2 and len(r.audit_ids) == 2
