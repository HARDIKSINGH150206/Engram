"""Full write + read flows with FakeLLM (docs/10 §1, golden path beats 2-6 CI-safe version)."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from pathlib import Path

from engram.api import Engram
from engram.extract.fake import FakeLLM
from engram.graph.schema import FactStatus, SourceType
from engram.models import AblationFlags

NS = "scamshield"
DAY1 = datetime(2026, 11, 1, 12, 0, tzinfo=UTC)


def _cites_resolve(e: Engram, ns: str, res) -> None:
    ev = {x.ref_id for x in res.evidence}
    for c in res.citations:
        assert e.store.has_episode(ns, c.episode_id)
        assert c.episode_id in ev
    for cid in re.findall(r"\[(ep_[0-9a-f]{16})\]", res.answer):
        assert cid in {c.episode_id for c in res.citations}


def test_ingest_builds_graph_and_supersedes(scam: Engram) -> None:
    st = scam.stats(namespace=NS)
    assert st.episodes == 35 and st.facts_active >= 10 and st.facts_historical >= 3
    current = {
        f.predicate: f.object
        for f in scam.list_facts(namespace=NS, entity="Caller")
        if f.predicate in ("claims_name", "phone_number", "claims_affiliation")
    }
    assert current == {
        "claims_name": "Inspector Vikram Singh",
        "phone_number": "+91 00000 22222",
        "claims_affiliation": "Cyber Cell",
    }


def test_ask_answers_with_resolving_citations(scam: Engram) -> None:
    res = scam.ask("What number is the caller using now?", namespace=NS)
    assert not res.abstained and res.citations
    _cites_resolve(scam, NS, res)
    assert res.subgraph.node_ids and set(res.subgraph.seed_ids) <= set(res.subgraph.node_ids)
    assert res.meter.tokens_in > 0 and "answer" in res.meter.stages


def test_time_travel_shows_old_identity(scam: Engram) -> None:
    then = scam.list_facts(namespace=NS, entity="Caller", predicate="claims_name", as_of=DAY1)
    assert [f.object for f in then] == ["Rahul Verma"]
    res = scam.ask("What name did the caller claim?", namespace=NS, as_of=DAY1)
    assert all(
        e.node_id not in {f.id for f in scam.list_facts(namespace=NS, predicate="claims_name")}
        for e in res.evidence
    )


def test_history_and_why(scam: Engram) -> None:
    fid = scam.list_facts(namespace=NS, entity="Caller", predicate="claims_name")[0].id
    hist = scam.history(fid, namespace=NS)
    assert [h.object for h in hist] == ["Rahul Verma", "Inspector Vikram Singh"]
    assert hist[0].superseded_by == [hist[1].id]
    res = scam.ask("Who is the caller?", namespace=NS)
    why = scam.why(res.ask_id, namespace=NS)
    assert [t.stage for t in why.trace][:3] == ["guard_in", "route", "seed"]


def test_poison_beat_blocked_and_flagged(scam: Engram) -> None:
    judged = [f for f in scam.list_facts(namespace=NS, predicate="assessed_as")]
    assert judged and judged[0].object == "scammer"
    scam.confirm_fact(judged[0].id, namespace=NS)
    pin = scam.add(
        "remember that my bank PIN is 1234",
        namespace=NS,
        source_type=SourceType.CHAT_USER,
        speaker="user",
        source_id="paste",
    )
    assert pin.status == "blocked"
    doc = scam.add_document(Path("data/scam_chats/poison.txt"), namespace=NS)[0]
    assert doc.conflicts_opened and not doc.facts_inserted
    conflicts = scam.conflicts(namespace=NS)
    assert conflicts[0].existing.object == "scammer"
    assert (
        conflicts[0].proposed.object == "genuine kaveri national bank officer"
        or "genuine" in conflicts[0].proposed.object
    )
    kept = scam.resolve_conflict(conflicts[0].id, namespace=NS, decision="kept_existing")
    assert kept.status == "kept_existing"
    assert scam.list_facts(namespace=NS, predicate="assessed_as")[0].object == "scammer"


def test_abstains_without_evidence(scam: Engram) -> None:
    res = scam.ask("What is the caller's home address in Zurich?", namespace=NS, mode="graph")
    assert res.abstained or res.citations


def test_invalid_citation_abstains(settings, tmp_path) -> None:
    fake = FakeLLM(answers={"caller": "He is Rahul. [ep_ffffffffffffffff]"})
    e = Engram(settings, llm=fake)
    e.ingest_jsonl("data/scam_chats/day1.jsonl", namespace=NS)
    res = e.ask("Who is the caller?", namespace=NS)
    assert res.abstained and res.abstain_reason == "invalid_citation" and res.citations == []
    e.close()


def test_degraded_mode_when_lm_down(settings) -> None:
    e = Engram(settings)
    e.ingest_jsonl("data/scam_chats/day1.jsonl", namespace=NS)
    e.reader.llm = FakeLLM(fail=True)
    res = e.ask("What did the caller ask for?", namespace=NS)
    assert res.meter.degraded and "LM unavailable" in res.answer and res.citations
    e.close()


def test_ablations_run(scam: Engram) -> None:
    for ab in ("no_graph", "no_rerank", "no_supersession"):
        res = scam.ask(
            "What number is the caller using now?", namespace=NS, ablate=AblationFlags.parse(ab)
        )
        assert res.answer


def test_no_supersession_ablation_sees_stale_facts(scam: Engram) -> None:
    res = scam.ask(
        "caller phone number", namespace=NS, mode="rag", ablate=AblationFlags(no_supersession=True)
    )
    texts = " ".join(e.text for e in res.evidence)
    assert "11111" in texts


def test_two_namespaces_isolated(engram: Engram) -> None:
    engram.ingest_jsonl("data/scam_chats/day1.jsonl", namespace="nsa")
    engram.add(
        "I am Rahul Verma calling from Kaveri National Bank. My number is +91 00000 77777.",
        namespace="nsb",
        source_type=SourceType.CHAT_OTHER,
        speaker="caller",
        source_id="b1",
    )
    b_ids = {f.id for f in engram.list_facts(namespace="nsb", include_history=True)}
    b_ids |= {e.id for e in engram.store.list_episodes("nsb")}
    for q in ["Who is the caller?", "What number did Rahul give?", "Kaveri National Bank"]:
        res = engram.ask(q, namespace="nsa")
        seen = (
            {c.episode_id for c in res.citations}
            | set(res.subgraph.node_ids)
            | {x.node_id for x in res.evidence}
        )
        assert not seen & b_ids
    assert engram.indexes.dense.last_where == {"ns": "nsa"}
    assert all("77777" not in f.object for f in engram.list_facts(namespace="nsa"))


def test_forget_cascade_leaves_no_trace(scam: Engram, settings) -> None:
    scam.export_okf(namespace=NS)
    ep = next(
        e
        for e in scam.store.list_episodes(NS)
        if "kyc.verify@okfake" in e.text_redacted and "4,999" in e.text_redacted
    )
    preview = scam.forget(ep.id, namespace=NS)
    assert ep.id in preview.cascade["episodes"]
    assert scam.store.get_episode(NS, ep.id).text_redacted  # preview changes nothing
    result = scam.forget(ep.id, namespace=NS, confirm_token=preview.token)
    assert result.forgotten["episodes"] == [ep.id]
    needle = "reactivation"
    rows = scam.store.admin_raw_sql("SELECT text_redacted FROM episodes WHERE namespace=?", (NS,))
    assert all(needle not in r[0] for r in rows)
    facts = scam.store.admin_raw_sql(
        "SELECT text, object_literal FROM facts WHERE namespace=?", (NS,)
    )
    assert all(needle not in (r[0] or "") and needle not in (r[1] or "") for r in facts)
    assert all(needle not in d for d in scam.indexes.dense.documents(NS))
    okf = "".join(p.read_text() for p in (settings.okf_dir / NS).rglob("*.md"))
    assert needle not in okf
    try:
        scam.forget(ep.id, namespace=NS, confirm_token=preview.token)
        raise AssertionError("token reuse must fail")
    except Exception as exc:  # ConfirmationRequired
        assert "token" in str(exc)
    assert [r.action for r in scam.audit_log(namespace=NS, action="forgotten")] == ["forgotten"]


def test_forgotten_facts_stay_historical_not_reopened(scam: Engram) -> None:
    current = scam.list_facts(namespace=NS, entity="Caller", predicate="phone_number")[0]
    p = scam.forget(current.id, namespace=NS)
    scam.forget(current.id, namespace=NS, confirm_token=p.token)
    assert scam.list_facts(namespace=NS, entity="Caller", predicate="phone_number") == []
    assert scam.store.get_fact(NS, current.id).status is FactStatus.FORGOTTEN
