"""Public Python API: class Engram with add, add_conversation, add_document, ask, list_facts,
history, why, forget, conflicts, resolve_conflict, confirm_fact, stats, export_okf, health.

Spec: docs/04-api-spec.md §1. UI, MCP, HTTP and eval call only this module. Input limits are
enforced here so every surface shares them (docs/04 §1 "Input limits").
"""

from __future__ import annotations

import json
import logging
import secrets
import threading
import time
from collections.abc import Mapping, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from engram import audit
from engram.agent.read_graph import ReadPipeline
from engram.agent.write_graph import SideEffects, WritePipeline
from engram.audit import Action
from engram.config import Settings, get_settings
from engram.errors import (
    ConfirmationRequired,
    LMUnavailable,
    NamespaceError,
    NotFound,
    ValidationError,
)
from engram.extract.extractor import Extractor
from engram.extract.lmstudio import LLM, get_llm
from engram.graph.predicates import normalize_predicate
from engram.graph.resolve import EntityResolver, match_key
from engram.graph.schema import (
    EdgeType,
    Fact,
    FactStatus,
    SourceType,
    Trust,
    parse_dt,
    to_utc,
    utcnow,
    valid_id,
    valid_namespace,
)
from engram.graph.store import Store
from engram.graph.supersede import Superseder, rebuild_relates_to
from engram.models import (
    AblationFlags,
    AddResult,
    AskResult,
    AuditRow,
    Citation,
    ConflictView,
    EvidenceItem,
    FactView,
    ForgetPreview,
    ForgetResult,
    HealthView,
    Mode,
    QueryPlan,
    StatsView,
    TraceEvent,
    Turn,
    WhyReport,
)
from engram.okf.writer import OKFWriter
from engram.retrieve.indexes import Indexes

LOG = logging.getLogger("engram.api")

MAX_TEXT = 16_000
MAX_QUESTION = 2_000
MAX_DOC_BYTES = 2 * 1024 * 1024
DOC_SUFFIXES = (".txt", ".md", ".pdf")

SPEAKER_SOURCE: dict[str, SourceType] = {
    "user": SourceType.CHAT_USER,
    "me": SourceType.CHAT_USER,
    "assistant": SourceType.CHAT_ASSISTANT,
}


def _check_ns(namespace: str) -> str:
    if not isinstance(namespace, str) or not valid_namespace(namespace):
        raise NamespaceError(
            f"invalid namespace {namespace!r} (expected ^[a-z0-9][a-z0-9_-]{{0,63}}$)"
        )
    return namespace


def _check_id(value: str, prefixes: tuple[str, ...] = ("ep", "en", "fa", "tp")) -> str:
    if not isinstance(value, str) or not valid_id(value) or value[:2] not in prefixes:
        raise ValidationError(f"invalid id {value!r}")
    return value


def _check_text(text: str, limit: int, what: str) -> str:
    if not isinstance(text, str) or not text.strip():
        raise ValidationError(f"{what} must be non-empty")
    if len(text) > limit:
        raise ValidationError(f"{what} too long ({len(text)} > {limit} chars)")
    return text


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return to_utc(dt) if dt.tzinfo else parse_dt(dt)


class Engram:
    def __init__(self, settings: Settings | None = None, *, llm: LLM | None = None) -> None:
        self.settings = settings or get_settings()
        s = self.settings
        self.store = Store(s.engram_db_path)
        self.llm: LLM = llm or get_llm(s)
        self.indexes = Indexes(self.store, s)
        self.okf = OKFWriter(self.store, s.okf_dir)
        self._embedder: Any = None
        self._reranker: Any = None
        self.resolver = EntityResolver(
            self.store,
            fuzzy_min=s.resolve_fuzzy_min,
            embed_min=s.resolve_embed_min,
            user_aliases=s.user_alias_list,
        )
        self.extractor = Extractor(self.llm, s)
        self.writer = WritePipeline(
            self.store,
            s,
            self.extractor,
            self.resolver,
            SideEffects(indexes=self.indexes, okf=self.okf),
        )
        self._reader: ReadPipeline | None = None
        self._tokens: dict[str, tuple[str, str, float, dict[str, list[str]]]] = {}
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ lazy components
    @property
    def embedder(self) -> Any:
        if self._embedder is None:
            from engram.retrieve.dense import get_embedder

            self._embedder = get_embedder(self.settings)
        return self._embedder

    @property
    def reranker(self) -> Any:
        if self._reranker is None:
            from engram.retrieve.rerank import get_reranker

            self._reranker = get_reranker(self.settings)
        return self._reranker

    @property
    def reader(self) -> ReadPipeline:
        if self._reader is None:
            self._reader = ReadPipeline(
                self.store, self.settings, self.llm, self.indexes, self.reranker, self.embedder
            )
        return self._reader

    def close(self) -> None:
        self.store.close()

    # ================================================================== write
    def add(
        self,
        text: str,
        *,
        namespace: str,
        source_type: SourceType = SourceType.CHAT_USER,
        source_id: str = "manual",
        turn_index: int | None = None,
        speaker: str | None = None,
        occurred_at: datetime | None = None,
        trust: Trust | None = None,
        actor: str = "api",
        no_trust: bool = False,
    ) -> AddResult:
        ns = _check_ns(namespace)
        _check_text(text, MAX_TEXT, "text")
        st = SourceType(source_type)
        if not source_id or len(source_id) > 200:
            raise ValidationError("source_id must be 1-200 chars")
        with self._lock:
            return self.writer.run(
                {
                    "ns": ns,
                    "text": text,
                    "source_type": st,
                    "source_id": source_id,
                    "turn_index": turn_index,
                    "speaker": speaker,
                    "occurred_at": _aware(occurred_at) or utcnow(),
                    "trust": trust,
                    "actor": actor,
                    "no_trust": no_trust,
                }
            )

    def add_conversation(
        self,
        turns: Sequence[Turn],
        *,
        namespace: str,
        source_id: str,
        source_type_by_speaker: Mapping[str, SourceType] | None = None,
        actor: str = "api",
        no_trust: bool = False,
    ) -> list[AddResult]:
        mapping = {**SPEAKER_SOURCE, **(source_type_by_speaker or {})}
        out = []
        for t in sorted(turns, key=lambda x: (x.turn_index, x.occurred_at)):
            st = mapping.get(t.speaker.lower(), SourceType.CHAT_OTHER)
            out.append(
                self.add(
                    t.text,
                    namespace=namespace,
                    source_type=st,
                    source_id=source_id,
                    turn_index=t.turn_index,
                    speaker=t.speaker,
                    occurred_at=t.occurred_at,
                    actor=actor,
                    no_trust=no_trust,
                )
            )
        return out

    def ingest_jsonl(
        self,
        path: Path | str,
        *,
        namespace: str,
        source_type: SourceType | None = None,
        actor: str = "ingest",
        no_trust: bool = False,
    ) -> list[AddResult]:
        """JSONL conversation file (docs/04 §4); sessions are ingested in file order."""
        sessions: dict[str, list[Turn]] = {}
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            t = Turn.model_validate(json.loads(line))
            sessions.setdefault(t.session_id, []).append(t)
        override = (
            {t.speaker.lower(): source_type for ts in sessions.values() for t in ts}
            if source_type
            else None
        )
        out: list[AddResult] = []
        for sid, turns in sessions.items():
            out += self.add_conversation(
                turns,
                namespace=namespace,
                source_id=sid,
                source_type_by_speaker=override,
                actor=actor,
                no_trust=no_trust,
            )
        return out

    def add_document(
        self,
        path_or_text: str | Path,
        *,
        namespace: str,
        source_id: str | None = None,
        chunk_tokens: int = 400,
        overlap_tokens: int = 60,
        occurred_at: datetime | None = None,
        actor: str = "api",
    ) -> list[AddResult]:
        """Documents always start UNTRUSTED (docs/03 §3)."""
        ns = _check_ns(namespace)
        text, sid = self._read_document(path_or_text, source_id)
        chunks = _chunk(text, chunk_tokens, overlap_tokens)
        when = _aware(occurred_at) or utcnow()
        return [
            self.add(
                c,
                namespace=ns,
                source_type=SourceType.DOCUMENT,
                source_id=sid,
                turn_index=i,
                speaker=None,
                occurred_at=when,
                actor=actor,
            )
            for i, c in enumerate(chunks)
        ]

    @staticmethod
    def _read_document(path_or_text: str | Path, source_id: str | None) -> tuple[str, str]:
        p = (
            Path(path_or_text)
            if isinstance(path_or_text, Path)
            or (
                isinstance(path_or_text, str)
                and len(path_or_text) < 4096
                and "\n" not in path_or_text
                and Path(path_or_text).suffix.lower() in DOC_SUFFIXES
                and Path(path_or_text).exists()
            )
            else None
        )
        if p is None:
            text = str(path_or_text)
            if len(text.encode()) > MAX_DOC_BYTES:
                raise ValidationError("document larger than 2 MB")
            return text, source_id or "document"
        if p.suffix.lower() not in DOC_SUFFIXES:
            raise ValidationError(f"unsupported document type {p.suffix}")
        if p.stat().st_size > MAX_DOC_BYTES:
            raise ValidationError("document larger than 2 MB")
        if p.suffix.lower() == ".pdf":
            try:
                from pypdf import PdfReader
            except ImportError as exc:
                raise ValidationError("PDF support needs pypdf (pip install pypdf)") from exc
            text = "\n".join(page.extract_text() or "" for page in PdfReader(str(p)).pages)
        else:
            text = p.read_text(encoding="utf-8", errors="replace")
        return text, source_id or p.name

    def retry_pending(self) -> list[AddResult]:
        """Re-run extraction for episodes queued while LM Studio was down."""
        d = self.settings.engram_db_path.parent / "pending"
        out = []
        for f in sorted(d.glob("*.json")) if d.exists() else []:
            item = json.loads(f.read_text(encoding="utf-8"))
            ep = self.store.find_episode(item["ns"], item["episode_id"])
            if ep is None:
                f.unlink()
                continue
            try:
                with self._lock:
                    res = self.writer.run(
                        {
                            "ns": item["ns"],
                            "text": ep.text_redacted,
                            "source_type": SourceType(item["source_type"]),
                            "source_id": item["source_id"],
                            "turn_index": item["turn_index"],
                            "speaker": item["speaker"],
                            "occurred_at": ep.occurred_at,
                            "actor": "system",
                            "reextract": True,
                        }
                    )
            except LMUnavailable:
                break
            if res.status != "queued":
                f.unlink()
            out.append(res)
        return out

    # ================================================================== read
    def ask(
        self,
        question: str,
        *,
        namespace: str,
        as_of: datetime | None = None,
        mode: Mode = "auto",
        ablate: AblationFlags | None = None,
        max_evidence_tokens: int | None = None,
        tx_as_of: datetime | None = None,
        actor: str = "api",
    ) -> AskResult:
        ns = _check_ns(namespace)
        _check_text(question, MAX_QUESTION, "question")
        if mode not in ("auto", "graph", "rag", "both", "okf"):
            raise ValidationError(f"unknown mode {mode!r}")
        if mode == "okf":
            return self.ask_baseline(question, namespace=ns, system="okf", as_of=as_of)
        res = self.reader.run(
            ns,
            question,
            as_of=_aware(as_of),
            mode=mode,
            ablate=ablate,
            max_evidence_tokens=max_evidence_tokens or self.settings.max_evidence_tokens,
            tx_as_of=_aware(tx_as_of),
        )
        audit.record(
            self.store,
            ns,
            actor=actor,
            action=Action.ASKED,
            decision="abstained" if res.abstained else "answered",
            details={
                "citations": [c.episode_id for c in res.citations][:20],
                "mode": mode,
                "abstained": res.abstained,
            },
        )
        return res

    def ask_baseline(
        self,
        question: str,
        *,
        namespace: str,
        system: Literal["rag", "okf"],
        as_of: datetime | None = None,
    ) -> AskResult:
        """Naive RAG-only or OKF-only baseline on the same answerer and prompt (docs/08 §1).
        Used by the UI "Naive RAG" toggle and by eval/systems."""
        ns = _check_ns(namespace)
        _check_text(question, MAX_QUESTION, "question")
        from engram.baselines import okf_only, rag_only

        if system == "rag":
            return rag_only.answer(self, ns, question, as_of=_aware(as_of) or utcnow())
        return okf_only.answer(self, ns, question, as_of=_aware(as_of) or utcnow())

    # ================================================================== facts
    def _fact_view(self, ns: str, f: Fact, names: dict[str, str] | None = None) -> FactView:
        names = (
            names
            if names is not None
            else {e.id: e.name for e in self.store.list_entities(ns, include_merged=True)}
        )
        obj = names.get(f.object_id, f.object_id or "") if f.object_id else (f.object_literal or "")
        sup = [e.dst for e in self.store.list_edges(ns, type_=EdgeType.SUPERSEDES, src=f.id)]
        by = [e.src for e in self.store.list_edges(ns, type_=EdgeType.SUPERSEDES, dst=f.id)]
        return FactView(
            id=f.id,
            subject_id=f.subject_id,
            subject=names.get(f.subject_id, f.subject_id),
            predicate=f.predicate,
            object=obj,
            object_id=f.object_id,
            qualifier=f.qualifier,
            text=f.text,
            valid_from=f.valid_from,
            valid_to=f.valid_to,
            recorded_at=f.recorded_at,
            confidence=f.confidence,
            trust=f.trust,
            status=f.status,
            episode_id=f.episode_id,
            source_episodes=self.store.sources_of(ns, f.id),
            supersedes=sup,
            superseded_by=by,
        )

    def _entity_ids(self, ns: str, entity: str) -> list[str]:
        if valid_id(entity) and entity.startswith("en_"):
            return [entity]
        key = match_key(entity)
        out = [
            e.id
            for e in self.store.list_entities(ns)
            if key in {match_key(e.name), *(match_key(a) for a in e.aliases)}
        ]
        if not out:
            raise NotFound(f"entity {entity!r}")
        return out

    def list_facts(
        self,
        *,
        namespace: str,
        entity: str | None = None,
        predicate: str | None = None,
        as_of: datetime | None = None,
        include_history: bool = False,
        limit: int = 100,
        include_conflicted: bool = False,
    ) -> list[FactView]:
        ns = _check_ns(namespace)
        if not 1 <= limit <= 500:
            raise ValidationError("limit must be 1-500")
        statuses = [FactStatus.ACTIVE]
        if include_history or as_of is not None:
            statuses.append(FactStatus.SUPERSEDED)
        if include_conflicted:
            statuses.append(FactStatus.CONFLICTED)
        pred = normalize_predicate(predicate) if predicate else None
        facts: list[Fact] = []
        for eid in self._entity_ids(ns, entity) if entity else [None]:
            facts += self.store.list_facts(ns, entity_id=eid, predicate=pred, statuses=statuses)
        when = _aware(as_of)
        if when is not None and not include_history:
            facts = [f for f in facts if f.valid_at(when) and f.recorded_at <= utcnow()]
        facts = [f for f in facts if not f.is_retraction or include_history]
        names = {e.id: e.name for e in self.store.list_entities(ns, include_merged=True)}
        uniq = {f.id: f for f in facts}
        ordered = sorted(uniq.values(), key=lambda f: (f.valid_from, f.id))[:limit]
        return [self._fact_view(ns, f, names) for f in ordered]

    def history(self, fact_or_entity_id: str, *, namespace: str) -> list[FactView]:
        ns = _check_ns(namespace)
        _check_id(fact_or_entity_id, ("fa", "en"))
        if fact_or_entity_id.startswith("fa_"):
            f = self.store.get_fact(ns, fact_or_entity_id)
            facts = self.store.facts_for_key(ns, f.subject_id, f.predicate, f.qualifier)
        else:
            self.store.get_entity(ns, fact_or_entity_id)
            facts = self.store.list_facts(ns, entity_id=fact_or_entity_id)
        facts = [f for f in facts if f.status is not FactStatus.FORGOTTEN]
        return [self._fact_view(ns, f) for f in facts]

    def why(self, ask_id: str, *, namespace: str) -> WhyReport:
        ns = _check_ns(namespace)
        if not ask_id.startswith("ask_") or len(ask_id) > 40:
            raise ValidationError("invalid ask id")
        row = self.store.get_ask(ns, ask_id)
        p = row["payload"]
        cits = [Citation.model_validate(c) for c in p.get("citations", [])]
        targets = {c.episode_id for c in cits} | {f for c in cits for f in c.fact_ids}
        return WhyReport(
            ask_id=ask_id,
            question=row["question"],
            plan=QueryPlan.model_validate(p["plan"]),
            trace=[TraceEvent.model_validate(t) for t in p.get("trace", [])],
            citations=cits,
            evidence=[EvidenceItem.model_validate(e) for e in p.get("evidence", [])],
            audit=audit.rows(self.store, ns, target_ids=sorted(targets), limit=100)
            if targets
            else [],
        )

    # ================================================================== governance
    def _cascade(self, ns: str, target: str) -> dict[str, list[str]]:
        facts: set[str] = set()
        entities: set[str] = set()
        episodes: set[str] = set()
        if target.startswith("fa_"):
            f = self.store.get_fact(ns, target)
            if f.status is not FactStatus.FORGOTTEN:
                facts.add(f.id)
        elif target.startswith("en_"):
            self.store.get_entity(ns, target)
            entities.add(target)
            facts |= {
                f.id
                for f in self.store.list_facts(ns, entity_id=target)
                if f.status is not FactStatus.FORGOTTEN
            }
        elif target.startswith("ep_"):
            self.store.get_episode(ns, target)
            episodes.add(target)
            for e in self.store.list_edges(ns, type_=EdgeType.DERIVED_FROM, dst=target):
                src = self.store.find_fact(ns, e.src)
                if src is None or src.status is FactStatus.FORGOTTEN:
                    continue
                if set(self.store.sources_of(ns, src.id)) <= {target}:
                    facts.add(src.id)
        else:
            raise ValidationError("forget target must be a fa_/en_/ep_ id")
        return {"facts": sorted(facts), "entities": sorted(entities), "episodes": sorted(episodes)}

    def forget(
        self,
        target_id: str,
        *,
        namespace: str,
        confirm_token: str | None = None,
        actor: str = "api",
    ) -> ForgetPreview | ForgetResult:
        """Two-step: preview (+ single-use token, 5 min) → confirm (docs/04 §1, docs/17 §6)."""
        ns = _check_ns(namespace)
        _check_id(target_id, ("fa", "en", "ep"))
        now = time.monotonic()
        if confirm_token is None:
            cascade = self._cascade(ns, target_id)
            token = secrets.token_urlsafe(18)
            with self._lock:
                self._tokens = {k: v for k, v in self._tokens.items() if v[2] > now}
                self._tokens[token] = (
                    ns,
                    target_id,
                    now + self.settings.forget_token_ttl_s,
                    cascade,
                )
            return ForgetPreview(
                target_id=target_id,
                token=token,
                expires_in_s=self.settings.forget_token_ttl_s,
                cascade=cascade,
            )
        with self._lock:
            entry = self._tokens.pop(confirm_token, None)
        if entry is None or entry[2] < now:
            raise ConfirmationRequired("confirmation token invalid, used or expired")
        if entry[0] != ns or entry[1] != target_id:
            raise ConfirmationRequired("confirmation token is bound to another target")
        return self._apply_forget(ns, target_id, self._cascade(ns, target_id), actor)

    def _apply_forget(
        self, ns: str, target: str, cascade: dict[str, list[str]], actor: str
    ) -> ForgetResult:
        subjects: set[str] = set()
        with self._lock, self.store.transaction():
            for fid in cascade["facts"]:
                f = self.store.get_fact(ns, fid)
                subjects.add(f.subject_id)
                self.store.update_fact(
                    ns, fid, status=FactStatus.FORGOTTEN, text="", object_literal=None
                )
            for eid in cascade["entities"]:
                self.store.wipe_entity(ns, eid)
                self.store.delete_edges(ns, type_=EdgeType.MENTIONS, dst=eid)
                self.store.delete_edges(ns, type_=EdgeType.IN_TOPIC, src=eid)
                self.store.delete_edges(ns, type_=EdgeType.RELATES_TO, src=eid)
                self.store.delete_edges(ns, type_=EdgeType.RELATES_TO, dst=eid)
            for ep in cascade["episodes"]:
                self.store.wipe_episode(ns, ep)
                self.store.drop_quarantine(ns, ep)
                self.store.delete_edges(ns, type_=EdgeType.MENTIONS, src=ep)
                for e in self.store.list_edges(ns, type_=EdgeType.DERIVED_FROM, dst=ep):
                    if e.src in cascade["facts"]:
                        continue
                    self.store.delete_edges(ns, type_=EdgeType.DERIVED_FROM, ids=[e.id])
                    kept = self.store.find_fact(ns, e.src)
                    if kept is not None and kept.episode_id == ep:
                        others = [x for x in self.store.sources_of(ns, kept.id) if x != ep]
                        if others:
                            self.store.update_fact(ns, kept.id, episode_id=others[0])
            for subj in subjects:
                rebuild_relates_to(self.store, ns, subj)
            ids_all = cascade["facts"] + cascade["entities"] + cascade["episodes"]
            self.store.purge_asks_referencing(ns, ids_all)
            aid = audit.record(
                self.store,
                ns,
                actor=actor,
                action=Action.FORGOTTEN,
                decision="forgotten",
                target_id=target,
                details={"cascade": {k: len(v) for k, v in cascade.items()}},
            )
        try:
            self.indexes.delete_nodes(ns, cascade["facts"] + cascade["episodes"])
        except Exception as exc:
            LOG.warning("vector delete failed; run reindex: %s", exc)
            self.store.set_meta(ns, "index_dirty", "1")
        try:
            self.okf.remove(ns, entity_ids=cascade["entities"], episode_ids=cascade["episodes"])
            if (self.okf.bundle_dir(ns) / "index.md").exists():
                self.okf.export(ns)
        except OSError as exc:
            LOG.warning("OKF rewrite failed; run export-okf: %s", exc)
        return ForgetResult(target_id=target, forgotten=cascade, audit_ids=[aid])

    def conflicts(self, *, namespace: str, status: str | None = "open") -> list[ConflictView]:
        ns = _check_ns(namespace)
        out = []
        for c in self.store.list_conflicts(ns, status=status):
            ex = self.store.find_fact(ns, c["existing_fact_id"])
            pr = self.store.find_fact(ns, c["proposed_fact_id"])
            if ex is None or pr is None:
                continue
            out.append(
                ConflictView(
                    id=c["id"],
                    namespace=ns,
                    existing=self._fact_view(ns, ex),
                    proposed=self._fact_view(ns, pr),
                    reason=c["reason"],
                    status=c["status"],
                    created_at=parse_dt(c["created_at"]),  # type: ignore[arg-type]
                    resolved_at=parse_dt(c["resolved_at"]),
                    resolved_by=c["resolved_by"],
                )
            )
        return out

    def resolve_conflict(
        self,
        conflict_id: int,
        *,
        namespace: str,
        decision: Literal["kept_existing", "accepted_new", "dismissed"],
        actor: str = "ui",
    ) -> ConflictView:
        ns = _check_ns(namespace)
        if decision not in ("kept_existing", "accepted_new", "dismissed"):
            raise ValidationError(f"unknown decision {decision!r}")
        c = self.store.get_conflict(ns, conflict_id)
        if c["status"] != "open":
            raise ValidationError(f"conflict {conflict_id} already {c['status']}")
        touched: list[str] = [c["proposed_fact_id"]]
        with self._lock, self.store.transaction():
            if decision == "accepted_new":
                out = Superseder(
                    self.store, user_entity_id=self.resolver.user_id(ns)
                ).accept_conflicted(ns, c["proposed_fact_id"])
                touched += out.superseded
            self.store.resolve_conflict(ns, conflict_id, decision, actor)
            audit.record(
                self.store,
                ns,
                actor=actor,
                action=Action.CONFLICT_RESOLVED,
                decision=decision,
                target_id=c["proposed_fact_id"],
                details={"conflict_id": conflict_id, "existing_fact_id": c["existing_fact_id"]},
            )
        self._after_fact_change(ns, touched)
        return next(v for v in self.conflicts(namespace=ns, status=None) if v.id == conflict_id)

    def confirm_fact(self, fact_id: str, *, namespace: str, actor: str = "ui") -> FactView:
        """Raise trust to USER_CONFIRMED (UI button only; MCP cannot do this)."""
        ns = _check_ns(namespace)
        _check_id(fact_id, ("fa",))
        if actor == "mcp":
            raise ValidationError("MCP clients cannot confirm facts")
        f = self.store.get_fact(ns, fact_id)
        if f.status in (FactStatus.FORGOTTEN, FactStatus.CONFLICTED):
            raise ValidationError(f"cannot confirm a {f.status.value} fact; resolve it first")
        with self._lock, self.store.transaction():
            self.store.update_fact(ns, fact_id, trust=Trust.USER_CONFIRMED)
            Superseder(self.store).recompute_key(ns, fact_id)
            audit.record(
                self.store,
                ns,
                actor=actor,
                action=Action.TRUST_CONFIRMED,
                decision="user_confirmed",
                target_id=fact_id,
                trust=int(Trust.USER_CONFIRMED),
            )
        self._after_fact_change(ns, [fact_id])
        return self._fact_view(ns, self.store.get_fact(ns, fact_id))

    def _after_fact_change(self, ns: str, fact_ids: list[str]) -> None:
        try:
            self.indexes.upsert_nodes(ns, fact_ids, [])
        except Exception as exc:
            LOG.warning("index update failed: %s", exc)
        ents = set()
        for fid in fact_ids:
            f = self.store.find_fact(ns, fid)
            if f:
                ents.add(f.subject_id)
                if f.object_id:
                    ents.add(f.object_id)
        try:
            self.okf.write_incremental(ns, ents, [])
        except OSError as exc:
            LOG.warning("OKF write failed: %s", exc)

    # ================================================================== ops
    def stats(self, *, namespace: str) -> StatsView:
        ns = _check_ns(namespace)
        return StatsView(namespace=ns, **self.store.counts(ns))

    def audit_log(
        self, *, namespace: str, limit: int = 200, action: str | None = None
    ) -> list[AuditRow]:
        return audit.rows(self.store, _check_ns(namespace), limit=min(limit, 500), action=action)

    def entities(self, *, namespace: str) -> list[dict[str, Any]]:
        ns = _check_ns(namespace)
        return [e.model_dump(mode="json") for e in self.store.list_entities(ns) if e.name]

    def graph_snapshot(self, *, namespace: str) -> Any:
        """Read-only NetworkX view for the UI graph panel (never write to it)."""
        return self.store.graph(_check_ns(namespace))

    def episode(self, episode_id: str, *, namespace: str) -> dict[str, Any]:
        ns = _check_ns(namespace)
        ep = self.store.get_episode(ns, _check_id(episode_id, ("ep",)))
        return ep.model_dump(mode="json")

    def export_okf(self, *, namespace: str, out_dir: Path | None = None) -> Path:
        ns = _check_ns(namespace)
        if out_dir is not None:
            target = Path(out_dir)
            w = OKFWriter(self.store, target.parent if target.name == ns else target)
            return w.export(ns)
        return self.okf.export(ns)

    def reindex(self, *, namespace: str) -> int:
        return self.indexes.reindex(_check_ns(namespace))

    def compute_topics(self, *, namespace: str) -> int:
        from engram.graph.topics import compute_topics

        ns = _check_ns(namespace)
        with self._lock:
            n = compute_topics(self.store, ns)
        self.okf.export(ns)
        return n

    def health(self) -> HealthView:
        s = self.settings
        db_ok = True
        try:
            self.store.admin_raw_sql("SELECT 1")
        except Exception:  # health must never raise
            db_ok = False
        try:
            models = self.llm.list_models()
            reachable = True
        except LMUnavailable as exc:
            return HealthView(
                ok=False,
                lmstudio_reachable=False,
                db_ok=db_ok,
                fake_llm=s.fake_llm,
                detail=str(exc),
            )
        wanted = [s.answer_model, s.extractor_model]
        missing = [] if s.fake_llm else [m for m in wanted if m not in models]
        return HealthView(
            ok=db_ok and reachable and not missing,
            lmstudio_reachable=reachable,
            models=models,
            missing_models=missing,
            db_ok=db_ok,
            fake_llm=s.fake_llm,
            detail="FakeLLM active" if s.fake_llm else "",
        )


def _chunk(text: str, chunk_tokens: int, overlap_tokens: int) -> list[str]:
    try:
        from langchain_text_splitters import RecursiveCharacterTextSplitter

        splitter = RecursiveCharacterTextSplitter.from_tiktoken_encoder(
            encoding_name="cl100k_base", chunk_size=chunk_tokens, chunk_overlap=overlap_tokens
        )
        parts = splitter.split_text(text)
    except Exception:  # offline without the tiktoken file: character approximation
        from langchain_text_splitters import RecursiveCharacterTextSplitter

        splitter = RecursiveCharacterTextSplitter(
            chunk_size=chunk_tokens * 4, chunk_overlap=overlap_tokens * 4
        )
        parts = splitter.split_text(text)
    return [p for p in (x.strip() for x in parts) if p][:500] or (
        [text.strip()] if text.strip() else []
    )
