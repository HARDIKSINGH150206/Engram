"""Write pipeline: normalize -> hash -> guard -> extract -> validate/repair -> resolve ->
supersede/trust -> write -> audit.

Spec: docs/17. Implemented as a LangGraph ``StateGraph`` whose nodes are thin wrappers over the
plain methods of :class:`WritePipeline`. Resolution, supersession, the SQLite write and the audit
rows run in **one** transaction (the ``commit`` node) so an episode is either fully written or
not at all; index/OKF side effects run after commit and are best-effort (docs/17 §7).
"""

from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass, field
from typing import Any, cast

from langgraph.graph import END, START, StateGraph

from engram import audit
from engram.agent.state import WriteInput, WriteState
from engram.audit import Action
from engram.config import Settings
from engram.errors import LMUnavailable
from engram.extract.extractor import ExtractionOutcome, Extractor
from engram.extract.lmstudio import count_tokens
from engram.graph import ids
from engram.graph.predicates import normalize_predicate
from engram.graph.resolve import EntityResolver
from engram.graph.schema import (
    NONE_OBJECT,
    Edge,
    EdgeType,
    EntityType,
    Episode,
    ExtractionResult,
    Fact,
    SourceType,
    normalize_text,
    parse_dt,
    utcnow,
)
from engram.graph.store import EDGE_WEIGHTS, Store
from engram.graph.supersede import Outcome, Superseder
from engram.graph.trust import trust_for
from engram.guardrails import injection, pii, poisoning
from engram.guardrails.injection import indexable
from engram.models import AddResult, AddStatus

LOG = logging.getLogger("engram.write")

USER_CHANNELS = (SourceType.CHAT_USER, SourceType.MANUAL)

_OUTCOME_ACTION = {
    "inserted": Action.INSERTED,
    "inserted_historical": Action.INSERTED_HISTORICAL,
    "superseded": Action.SUPERSEDED,
    "corroborated": Action.CORROBORATED,
    "conflicted": Action.FLAGGED_CONFLICT,
}


@dataclass
class SideEffects:
    """Post-commit hooks (indexes, OKF). Failures are logged and flagged dirty, never raised."""

    indexes: Any | None = None  # engram.retrieve.indexes.Indexes
    okf: Any | None = None  # engram.okf.writer.OKFWriter
    errors: list[str] = field(default_factory=list)


def fact_text(subject: str, predicate: str, obj: str, qualifier: str | None) -> str:
    if obj == NONE_OBJECT:
        return f"{subject} no longer {predicate.replace('_', ' ')} (retracted)."
    q = f" ({qualifier})" if qualifier else ""
    pred = predicate.replace("count_of:", "count of ").replace("_", " ")
    return f"{subject} {pred}{q} {obj}."


class WritePipeline:
    def __init__(
        self,
        store: Store,
        settings: Settings,
        extractor: Extractor,
        resolver: EntityResolver,
        side_effects: SideEffects | None = None,
    ) -> None:
        self.store = store
        self.settings = settings
        self.extractor = extractor
        self.resolver = resolver
        self.side = side_effects or SideEffects()
        self.budget = poisoning.SourceChangeBudget(settings.poisoning_max_changes_per_source)
        self.graph = self._build()

    # ================================================================== LangGraph wiring
    def _build(self) -> Any:
        g: Any = StateGraph(WriteState)  # nodes return partial-state dicts
        g.add_node("normalize", self.normalize)
        g.add_node("hash_check", self.hash_check)
        g.add_node("guard_in", self.guard_in)
        g.add_node("extract", self.extract)
        g.add_node("commit", self.commit)
        g.add_node("side_effects", self.side_effects)
        g.add_node("record_terminal", self.record_terminal)
        g.add_edge(START, "normalize")
        g.add_edge("normalize", "hash_check")
        g.add_conditional_edges(
            "hash_check", self._after_hash, {"dup": "record_terminal", "new": "guard_in"}
        )
        g.add_conditional_edges(
            "guard_in", self._after_guard, {"blocked": "record_terminal", "ok": "extract"}
        )
        g.add_edge("extract", "commit")
        g.add_edge("commit", "side_effects")
        g.add_edge("side_effects", END)
        g.add_edge("record_terminal", END)
        return g.compile()

    def run(self, item: WriteInput) -> AddResult:
        state: WriteState = {**item, "t0": time.perf_counter(), "audit_ids": [], "decisions": []}
        out = self.graph.invoke(state)
        result: AddResult = out["result"]
        return result

    @staticmethod
    def _after_hash(s: WriteState) -> str:
        return "dup" if s.get("status") == "duplicate" else "new"

    @staticmethod
    def _after_guard(s: WriteState) -> str:
        return "blocked" if s.get("status") == "blocked" else "ok"

    # ================================================================== nodes
    def normalize(self, s: WriteState) -> dict[str, Any]:
        return {"normalized": normalize_text(s["text"])}

    def hash_check(self, s: WriteState) -> dict[str, Any]:
        ep_id = ids.episode_id(s["ns"], s["source_id"], s.get("turn_index"), s["normalized"])
        if s.get("reextract"):
            return {"episode_id": ep_id}
        if self.store.has_episode(s["ns"], ep_id):
            return {"episode_id": ep_id, "status": "duplicate"}
        return {"episode_id": ep_id}

    def guard_in(self, s: WriteState) -> dict[str, Any]:
        """Secrets → PII → injection → trust (docs/17 §2). Never stores a secret."""
        ns, st = s["ns"], s["source_type"]
        text = s["normalized"]
        if s.get("reextract"):
            ep = self.store.get_episode(ns, s["episode_id"])
            return {
                "guard": {
                    "stored": ep.text_redacted,
                    "clean": indexable(ep.text_redacted),
                    "redactions": ep.pii_found,
                    "flags": ep.injection_flags,
                    "trust": ep.trust,
                    "identifiers": {},
                    "blocked_reason": None,
                }
            }
        flags: list[str] = []
        scan = pii.detect_secrets(text)
        if scan.storage_intent:
            return {
                "status": "blocked",
                "guard": {
                    "blocked_reason": "Blocked — secret credential ("
                    + ", ".join(scan.labels)
                    + ") is never stored.",
                    "flags": ["secret_storage_request"],
                    "redactions": [],
                    "labels": scan.labels,
                },
            }
        if scan.found:
            text = pii.strip_secrets(text, scan)
            flags.append("secret_withheld")
        inj = injection.scan(text, source_type=st, threshold=self.settings.injection_threshold)
        flags += inj.flags
        flags += poisoning.flags_for_text(inj.clean_text, st)
        owner: pii.Owner = "user" if st in USER_CHANNELS else "third_party"
        mask = self.settings.should_mask(ns)
        red_stored = pii.redact(
            inj.stored_text,
            owner=owner,
            hmac_key=self.settings.engram_id_hmac_key,
            mask_third_party=mask,
            engine=self.settings.pii_engine,
        )
        red_clean = pii.redact(
            inj.clean_text,
            owner=owner,
            hmac_key=self.settings.engram_id_hmac_key,
            mask_third_party=mask,
            engine=self.settings.pii_engine,
        )
        trust = trust_for(
            st, s.get("trust") if st is SourceType.MANUAL or s.get("actor") == "ui" else None
        )
        return {
            "guard": {
                "stored": red_stored.text,
                "clean": red_clean.text,
                "redactions": sorted(set(red_stored.types) | set(red_clean.types)),
                "identifiers": {**red_stored.identifiers, **red_clean.identifiers},
                "flags": sorted(set(flags)),
                "trust": trust,
                "blocked_reason": None,
                "stripped": len(inj.stripped),
            }
        }

    def extract(self, s: WriteState) -> dict[str, Any]:
        g = s["guard"]
        clean = g["clean"]
        st = s["source_type"]
        skip = not clean.strip() or (
            st is SourceType.CHAT_ASSISTANT
            and count_tokens(clean) > self.settings.extract_assistant_max_tokens
        )
        if skip:
            return {"extraction": None}
        context: list[str] = []
        if s.get("turn_index") is not None and self.settings.extract_context_turns > 0:
            for ep in self.store.previous_turns(
                s["ns"],
                s["source_id"],
                int(s["turn_index"] or 0),
                self.settings.extract_context_turns,
            ):
                context.append(f"{ep.speaker or 'unknown'}: {indexable(ep.text_redacted)}")
        try:
            outcome = self.extractor.extract(
                clean,
                speaker=s.get("speaker"),
                source_type=st.value,
                occurred_at=s["occurred_at"],
                context=context,
            )
        except LMUnavailable as exc:
            LOG.warning("extractor unavailable, queueing episode: %s", exc)
            return {"extraction": None, "status": "queued"}
        return {"extraction": outcome}

    def commit(self, s: WriteState) -> dict[str, Any]:
        ns, g = s["ns"], s["guard"]
        actor = s.get("actor", "api")
        out: ExtractionOutcome | None = s.get("extraction")
        status = s.get("status") or (
            "quarantined" if out and out.status == "quarantined" else "inserted"
        )
        ep_id = s["episode_id"]
        audit_ids: list[int] = []
        inserted: list[str] = []
        superseded: list[tuple[str, str]] = []
        corroborated: list[str] = []
        conflicts: list[int] = []
        touched_e: set[str] = set()
        touched_f: set[str] = set()
        with self.store.transaction():
            specials = self.resolver.ensure_specials(ns)
            if not s.get("reextract"):
                ep = Episode(
                    id=ep_id,
                    namespace=ns,
                    source_type=s["source_type"],
                    source_id=s["source_id"],
                    turn_index=s.get("turn_index"),
                    speaker=s.get("speaker"),
                    text_redacted=g["stored"],
                    text_hash=ids.text_hash(s["normalized"]),
                    occurred_at=s["occurred_at"],
                    ingested_at=utcnow(),
                    trust=g["trust"],
                    pii_found=g["redactions"],
                    injection_flags=g["flags"],
                )
                self.store.insert_episode(ns, ep)
                if g["redactions"]:
                    audit_ids.append(
                        audit.record(
                            self.store,
                            ns,
                            actor=actor,
                            action=Action.REDACTED,
                            decision="redacted",
                            target_id=ep_id,
                            source_episode_id=ep_id,
                            trust=int(g["trust"]),
                            details={"types": g["redactions"]},
                        )
                    )
                if g["flags"]:
                    audit_ids.append(
                        audit.record(
                            self.store,
                            ns,
                            actor=actor,
                            action=Action.FLAGGED,
                            decision="flagged",
                            target_id=ep_id,
                            source_episode_id=ep_id,
                            trust=int(g["trust"]),
                            details={"flags": g["flags"]},
                        )
                    )
            if status == "queued":
                self._queue(s)
            elif out is not None and out.status == "quarantined":
                self.store.quarantine(ns, ep_id, out.raw, out.error or "")
                audit_ids.append(
                    audit.record(
                        self.store,
                        ns,
                        actor=actor,
                        action=Action.QUARANTINED,
                        decision="quarantined",
                        target_id=ep_id,
                        source_episode_id=ep_id,
                        details={"extractor": out.extractor_id},
                    )
                )
            elif out is not None:
                result = poisoning.PoisonFilter().filter(out.result)
                emap = self._resolve(ns, ep_id, result, g.get("identifiers") or {}, specials)
                touched_e.update(emap.values())
                sup = Superseder(
                    self.store,
                    trust_gate=not s.get("no_trust", False),
                    corroboration_cap=self.settings.corroboration_cap,
                    user_entity_id=specials["User"],
                )
                for fact in self._facts(s, result, emap, g["trust"], out.extractor_id):
                    over = self.budget.record(s["source_id"], fact.predicate, s["source_type"])
                    if over and "source_rate_limited" not in g["flags"]:
                        g["flags"].append("source_rate_limited")
                        audit_ids.append(
                            audit.record(
                                self.store,
                                ns,
                                actor=actor,
                                action=Action.FLAGGED,
                                decision="rate_limited",
                                target_id=ep_id,
                                details={"flags": ["source_rate_limited"]},
                            )
                        )
                    o: Outcome = sup.apply(ns, fact)
                    if o.action in ("duplicate", "noop_retraction"):
                        continue
                    touched_f.add(o.fact_id)
                    touched_f.update(o.superseded)
                    if fact.object_id:
                        touched_e.add(fact.object_id)
                    if o.action == "corroborated":
                        corroborated.append(o.fact_id)
                    elif o.action == "conflicted":
                        if o.conflict_id is not None:
                            conflicts.append(o.conflict_id)
                    else:
                        inserted.append(o.fact_id)
                        superseded += [(o.fact_id, old) for old in o.superseded]
                    details: dict[str, Any] = {"predicate": fact.predicate}
                    if o.superseded:
                        details["superseded"] = o.superseded
                    if o.conflict_id is not None:
                        details.update(
                            conflict_id=o.conflict_id,
                            existing_fact_id=o.conflicting_with,
                            reason=o.reason,
                        )
                    audit_ids.append(
                        audit.record(
                            self.store,
                            ns,
                            actor=actor,
                            action=_OUTCOME_ACTION[o.action],
                            decision="conflict" if o.action == "conflicted" else "allow",
                            target_id=o.fact_id,
                            source_episode_id=ep_id,
                            trust=int(fact.trust),
                            details=details,
                        )
                    )
        blocked_reason = None
        if conflicts:
            blocked_reason = (
                "Flagged — low-trust source cannot supersede a higher-trust fact; "
                "sent to conflict review."
            )
        elif "instruction_stripped" in g["flags"]:
            blocked_reason = (
                "Flagged — instruction-like text stripped; source trust = "
                f"{g['trust'].name.lower()}."
            )
        res = AddResult(
            episode_id=ep_id,
            status=cast(AddStatus, status),
            facts_inserted=inserted,
            facts_superseded=superseded,
            facts_corroborated=corroborated,
            conflicts_opened=conflicts,
            redactions=g["redactions"],
            flags=g["flags"],
            blocked_reason=blocked_reason,
            audit_ids=audit_ids,
            latency_ms=int((time.perf_counter() - s["t0"]) * 1000),
        )
        return {
            "result": res,
            "touched_entities": sorted(touched_e | set(specials.values())),
            "touched_facts": sorted(touched_f),
            "status": status,
        }

    def side_effects(self, s: WriteState) -> dict[str, Any]:
        ns = s["ns"]
        if self.side.indexes is not None and self.settings.index_autowrite:
            try:
                self.side.indexes.upsert_nodes(ns, s.get("touched_facts", []), [s["episode_id"]])
            except Exception as exc:  # derived index; SQLite already committed
                LOG.warning("index update failed (rebuild with reindex): %s", exc)
                self.store.set_meta(ns, "index_dirty", "1")
        if self.side.okf is not None and self.settings.okf_autowrite:
            try:
                self.side.okf.write_incremental(
                    ns, s.get("touched_entities", []), [s["episode_id"]]
                )
            except Exception as exc:  # derived files; SQLite already committed
                LOG.warning("OKF write failed (regenerate with export-okf): %s", exc)
                self.store.set_meta(ns, "okf_dirty", "1")
        return {}

    def record_terminal(self, s: WriteState) -> dict[str, Any]:
        """Duplicate or blocked: audit only, nothing stored (a blocked secret never is)."""
        ns, actor = s["ns"], s.get("actor", "api")
        status = s["status"]
        g = s.get("guard") or {}
        if status == "duplicate":
            aid = audit.record(
                self.store,
                ns,
                actor=actor,
                action=Action.DUPLICATE,
                decision="noop",
                target_id=s["episode_id"],
                source_episode_id=s["episode_id"],
            )
            reason = None
        else:
            aid = audit.record(
                self.store,
                ns,
                actor=actor,
                action=Action.BLOCKED,
                decision="blocked",
                target_id=s["episode_id"],
                details={"labels": g.get("labels", []), "flags": g.get("flags", [])},
            )
            reason = g.get("blocked_reason")
        res = AddResult(
            episode_id=s["episode_id"],
            status=cast(AddStatus, status),
            blocked_reason=reason,
            flags=g.get("flags", []),
            audit_ids=[aid],
            latency_ms=int((time.perf_counter() - s["t0"]) * 1000),
        )
        return {"result": res}

    # ================================================================== helpers
    def _resolve(
        self,
        ns: str,
        ep_id: str,
        result: ExtractionResult,
        identifiers: dict[str, str],
        specials: dict[str, str],
    ) -> dict[str, str]:
        emap: dict[str, str] = {}
        provisional: set[str] = set()
        for ent in result.entities:
            extra = []
            if ent.type is EntityType.IDENTIFIER or ent.name in identifiers:
                h = identifiers.get(ent.name)
                if h:
                    extra.append(h)
                    ent = ent.model_copy(update={"type": EntityType.IDENTIFIER})
            r = self.resolver.resolve(ns, ent, co_mentions=provisional, extra_aliases=extra)
            emap[ent.name.casefold()] = r.entity_id
            for a in ent.aliases:
                emap[a.casefold()] = r.entity_id
            provisional.add(r.entity_id)
            if r.method in ("fuzzy", "embedding"):
                audit.record(
                    self.store,
                    ns,
                    actor="ingest",
                    action=Action.MERGED_ENTITY,
                    decision=r.method,
                    target_id=r.entity_id,
                    source_episode_id=ep_id,
                    details={"method": r.method, "score": round(r.score, 3)},
                )
        for eid in sorted(set(emap.values())):
            self.store.add_edge(
                ns,
                Edge(
                    id=ids.edge_id(EdgeType.MENTIONS.value, ep_id, eid),
                    namespace=ns,
                    type=EdgeType.MENTIONS,
                    src=ep_id,
                    dst=eid,
                    weight=EDGE_WEIGHTS[EdgeType.MENTIONS],
                    created_at=utcnow(),
                ),
            )
        emap.setdefault("user", specials["User"])
        emap.setdefault("caller", specials["Caller"])
        return emap

    def _facts(
        self,
        s: WriteState,
        result: ExtractionResult,
        emap: dict[str, str],
        trust: Any,
        extractor_id: str,
    ) -> list[Fact]:
        ns, ep_id = s["ns"], s["episode_id"]
        out = []
        for f in result.facts:
            sid = emap.get(f.subject.casefold())
            if sid is None:
                continue
            pred = normalize_predicate(f.predicate)
            oid = emap.get(f.object.casefold()) if f.object_is_entity else None
            literal = None if oid else f.object.strip()
            if not oid and not literal:
                continue
            when = s["occurred_at"]
            if f.valid_from:
                try:
                    stated = parse_dt(f.valid_from)
                    if stated is not None:
                        when = stated
                except ValueError:
                    pass
            okey = ids.object_key(oid, literal)
            subj_name = self.store.get_entity(ns, sid).name
            obj_name = self.store.get_entity(ns, oid).name if oid else (literal or "")
            out.append(
                Fact(
                    id=ids.fact_id(ns, sid, pred, okey, ep_id, f.qualifier),
                    namespace=ns,
                    subject_id=sid,
                    predicate=pred,
                    object_id=oid,
                    object_literal=literal,
                    qualifier=f.qualifier,
                    text=fact_text(subj_name, pred, obj_name, f.qualifier),
                    valid_from=when,
                    recorded_at=utcnow(),
                    confidence=f.confidence,
                    trust=trust,
                    episode_id=ep_id,
                    extractor=extractor_id,
                )
            )
        return out

    def _queue(self, s: WriteState) -> None:
        d = self.settings.engram_db_path.parent / "pending"
        d.mkdir(parents=True, exist_ok=True)
        payload = {
            "ns": s["ns"],
            "episode_id": s["episode_id"],
            "source_type": s["source_type"].value,
            "source_id": s["source_id"],
            "turn_index": s.get("turn_index"),
            "speaker": s.get("speaker"),
            "occurred_at": s["occurred_at"].isoformat(),
        }
        name = re.sub(r"[^a-z0-9_-]", "_", f"{s['ns']}__{s['episode_id']}")
        (d / f"{name}.json").write_text(json.dumps(payload), encoding="utf-8")
