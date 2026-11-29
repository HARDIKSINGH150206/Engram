"""OKF bundle writer (incremental + full export, deterministic, atomic writes).

Spec: docs/15 (OKF v0.2, verified). Layout::

    <root>/<namespace>/index.md            root index (okf_version + x-engram counts)
    <root>/<namespace>/log.md              update history from the audit log
    <root>/<namespace>/concepts/<slug>.md  one per entity
    <root>/<namespace>/topics/<slug>.md    one per topic
    <root>/<namespace>/sources/<ep_id>.md  one per (non-forgotten) episode

Written from redacted data only. SQLite stays the source of truth; the bundle can always be
regenerated with ``export``.
"""

from __future__ import annotations

import json
import logging
import os
from collections import defaultdict
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from engram import __version__
from engram.graph.schema import (
    EdgeType,
    Entity,
    Episode,
    Fact,
    FactStatus,
    SourceType,
    Topic,
    Trust,
    iso,
)
from engram.graph.store import Store
from engram.graph.trust import label as trust_label
from engram.okf.format import EXT, OKF_VERSION, TYPE_MAP, render, slugify

LOG = logging.getLogger("engram.okf.writer")
PRODUCER = f"engram/{__version__}"

_LOG_VERBS = {
    "inserted": "Inserted",
    "inserted_historical": "Inserted (historical)",
    "superseded": "Superseded",
    "corroborated": "Corroborated",
    "flagged_conflict": "Conflict flagged",
    "conflict_resolved": "Conflict resolved",
    "blocked": "Blocked",
    "quarantined": "Quarantined",
    "forgotten": "Forgotten",
    "trust_confirmed": "Confirmed",
    "merged_entity": "Merged",
}


def _atomic_write(path: Path, content: str) -> bool:
    """Write only if content changed. Returns True when the file was (re)written."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_text(encoding="utf-8") == content:
        return False
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(content, encoding="utf-8")
    os.replace(tmp, path)
    return True


def _source_title(ep: Episode) -> str:
    who = f" ({ep.speaker})" if ep.speaker else ""
    turn = f" #{ep.turn_index}" if ep.turn_index is not None else ""
    return f"{ep.source_id}{turn}{who}"


def _actor(ep: Episode) -> str:
    if ep.source_type in (SourceType.CHAT_USER, SourceType.CHAT_OTHER, SourceType.MANUAL):
        return f"human:{slugify(ep.speaker or 'user', 40)}"
    if ep.source_type is SourceType.CHAT_ASSISTANT:
        return "process:assistant"
    return f"process:{ep.source_type.value}"


class OKFWriter:
    def __init__(self, store: Store, root: Path) -> None:
        self.store = store
        self.root = Path(root)

    def bundle_dir(self, namespace: str) -> Path:
        return self.root / namespace

    # ------------------------------------------------------------------ slugs (stable)
    def _slugs(self, ns: str, entities: Iterable[Entity]) -> dict[str, str]:
        raw = self.store.get_meta(ns, "okf_slugs")
        slugs: dict[str, str] = json.loads(raw) if raw else {}
        used = set(slugs.values())
        changed = False
        for e in sorted(entities, key=lambda x: x.id):
            if e.id in slugs:
                continue
            base = slugify(e.name)
            cand, n = base, 2
            while cand in used:
                cand, n = f"{base}-{n}", n + 1
            slugs[e.id] = cand
            used.add(cand)
            changed = True
        if changed:
            self.store.set_meta(ns, "okf_slugs", json.dumps(slugs, sort_keys=True))
        return slugs

    def _topic_slugs(self, topics: Iterable[Topic]) -> dict[str, str]:
        out, used = {}, set()
        for t in sorted(topics, key=lambda x: x.id):
            base = slugify(t.label)
            cand, n = base, 2
            while cand in used:
                cand, n = f"{base}-{n}", n + 1
            out[t.id] = cand
            used.add(cand)
        return out

    # ------------------------------------------------------------------ public
    def export(self, namespace: str) -> Path:
        """Full deterministic export of one namespace."""
        ns = namespace
        d = self.bundle_dir(ns)
        entities = [e for e in self.store.list_entities(ns) if e.name]
        episodes = self.store.list_episodes(ns)
        topics = self.store.list_topics(ns)
        slugs = self._slugs(ns, entities)
        expected: set[Path] = {d / "index.md", d / "log.md"}
        ctx = self._context(ns)
        for e in entities:
            expected.add(self._write_concept(ns, e, slugs, ctx))
        for ep in episodes:
            expected.add(self._write_source(ns, ep))
        tslugs = self._topic_slugs(topics)
        for t in topics:
            expected.add(self._write_topic(ns, t, slugs, tslugs, ctx))
        expected |= self._write_indexes(ns, entities, episodes, topics, slugs, tslugs, ctx)
        self._write_log(ns, slugs)
        for sub in ("concepts", "sources", "topics"):
            for p in (d / sub).glob("*.md") if (d / sub).exists() else []:
                if p not in expected:
                    p.unlink()
        return d

    def write_incremental(
        self, namespace: str, entity_ids: Iterable[str], episode_ids: Iterable[str]
    ) -> None:
        """After a write transaction: touched concepts + new sources + indexes (docs/15 §6)."""
        ns = namespace
        ent_ids = set(entity_ids)
        if not (self.bundle_dir(ns) / "index.md").exists():
            self.export(ns)
            return
        entities = [e for e in self.store.list_entities(ns) if e.name]
        slugs = self._slugs(ns, entities)
        ctx = self._context(ns)
        for e in entities:
            if e.id in ent_ids:
                self._write_concept(ns, e, slugs, ctx)
        for ep_id in episode_ids:
            ep = self.store.find_episode(ns, ep_id)
            if ep is not None and not ep.forgotten:
                self._write_source(ns, ep)
        topics = self.store.list_topics(ns)
        self._write_indexes(
            ns,
            entities,
            self.store.list_episodes(ns),
            topics,
            slugs,
            self._topic_slugs(topics),
            ctx,
        )
        self._write_log(ns, slugs)

    def remove(
        self, namespace: str, *, entity_ids: Iterable[str] = (), episode_ids: Iterable[str] = ()
    ) -> None:
        """Forget cascade: delete source/concept files, then regenerate the rest."""
        d = self.bundle_dir(namespace)
        raw = self.store.get_meta(namespace, "okf_slugs")
        slugs: dict[str, str] = json.loads(raw) if raw else {}
        for eid in entity_ids:
            if eid in slugs:
                (d / "concepts" / f"{slugs[eid]}.md").unlink(missing_ok=True)
        for ep in episode_ids:
            (d / "sources" / f"{ep}.md").unlink(missing_ok=True)
        if (d / "index.md").exists():
            self.export(namespace)

    # ------------------------------------------------------------------ context
    def _context(self, ns: str) -> dict[str, Any]:
        facts = [f for f in self.store.list_facts(ns) if f.status is not FactStatus.FORGOTTEN]
        by_subject: dict[str, list[Fact]] = defaultdict(list)
        by_object: dict[str, list[Fact]] = defaultdict(list)
        for f in facts:
            by_subject[f.subject_id].append(f)
            if f.object_id:
                by_object[f.object_id].append(f)
        derived: dict[str, list[str]] = defaultdict(list)
        for e in self.store.list_edges(ns, type_=EdgeType.DERIVED_FROM):
            derived[e.src].append(e.dst)
        supersedes: dict[str, list[str]] = defaultdict(list)
        superseded_by: dict[str, list[str]] = defaultdict(list)
        for e in self.store.list_edges(ns, type_=EdgeType.SUPERSEDES):
            supersedes[e.src].append(e.dst)
            superseded_by[e.dst].append(e.src)
        episodes = {ep.id: ep for ep in self.store.list_episodes(ns)}
        names = {e.id: e.name for e in self.store.list_entities(ns, include_merged=True)}
        topic_of: dict[str, str] = {}
        for t in self.store.list_topics(ns):
            for m in t.member_ids:
                topic_of[m] = t.id
        return {
            "by_subject": by_subject,
            "by_object": by_object,
            "derived": derived,
            "supersedes": supersedes,
            "superseded_by": superseded_by,
            "episodes": episodes,
            "names": names,
            "topic_of": topic_of,
            "topics": {t.id: t for t in self.store.list_topics(ns)},
            "tslugs": self._topic_slugs(self.store.list_topics(ns)),
        }

    # ------------------------------------------------------------------ concept
    def _object_md(self, f: Fact, slugs: dict[str, str], names: dict[str, str]) -> str:
        if f.is_retraction:
            return "(none — retracted)"
        if f.object_id:
            name = names.get(f.object_id, f.object_id)
            if f.object_id in slugs:
                return f"[{name}](/concepts/{slugs[f.object_id]}.md)"
            return name
        return str(f.object_literal)

    def _write_concept(
        self, ns: str, e: Entity, slugs: dict[str, str], ctx: dict[str, Any]
    ) -> Path:
        facts: list[Fact] = sorted(
            ctx["by_subject"].get(e.id, []), key=lambda f: (f.valid_from, f.id)
        )
        episodes: dict[str, Episode] = ctx["episodes"]
        current = [f for f in facts if f.status is FactStatus.ACTIVE and not f.is_retraction]
        history = [
            f
            for f in facts
            if f.status is FactStatus.SUPERSEDED
            or (f.status is FactStatus.ACTIVE and f.is_retraction)
        ]
        review = [f for f in facts if f.status is FactStatus.CONFLICTED]
        src_ids: list[str] = []
        for f in facts:
            for ep in [f.episode_id, *sorted(ctx["derived"].get(f.id, []))]:
                if ep in episodes and ep not in src_ids:
                    src_ids.append(ep)
        src_ids.sort()
        confirmed = [f for f in facts if f.trust is Trust.USER_CONFIRMED]

        front: dict[str, Any] = {
            "type": TYPE_MAP[e.type],
            "title": e.name,
            "description": (
                e.description
                or f"{TYPE_MAP[e.type]} in namespace {ns} with {len(current)} current facts."
            ),
            "tags": ["engram", ns, e.type.value],
            "status": "stable" if current or not facts else "deprecated",
            "generated": {"by": PRODUCER, "at": iso(e.updated_at)},
        }
        if confirmed:
            front["verified"] = [
                {"by": "human:user", "at": iso(max(f.recorded_at for f in confirmed))}
            ]
        if src_ids:
            front["sources"] = [
                {
                    "id": ep,
                    "resource": f"/sources/{ep}.md",
                    "title": _source_title(episodes[ep]),
                    "author": _actor(episodes[ep]),
                }
                for ep in src_ids
            ]
        front[EXT] = {
            "id": e.id,
            "namespace": ns,
            "entity_type": e.type.value,
            "aliases": list(e.aliases),
            "description": e.description,
            "created_at": iso(e.created_at),
            "updated_at": iso(e.updated_at),
            "merged_into": e.merged_into,
            "facts": [self._fact_record(f, ctx) for f in facts],
        }

        names = ctx["names"]
        lines = [f"# {e.name}", ""]

        def bullet(f: Fact, old: bool = False) -> str:
            obj = self._object_md(f, slugs, names)
            q = f" ({f.qualifier})" if f.qualifier else ""
            fn = f"[^{f.episode_id}]" if f.episode_id in episodes else ""
            if old:
                until = iso(f.valid_to)[:10] if f.valid_to else "now"
                succ = ", ".join(f"`{s}`" for s in ctx["superseded_by"].get(f.id, []))
                tail = f" · superseded by {succ}" if succ else ""
                return (
                    f"- ~~**{f.predicate}**{q}: {obj}~~ · {iso(f.valid_from)[:10]} → {until}"
                    f"{tail} · `{f.id}`{fn}"
                )
            warn = "⚠ " if f.trust is Trust.UNTRUSTED else ""
            return (
                f"- {warn}**{f.predicate}**{q}: {obj} · since {iso(f.valid_from)[:10]} · "
                f"trust: {trust_label(f.trust)} · conf {f.confidence:.2f} · `{f.id}`{fn}"
            )

        lines += ["## Current facts", ""]
        lines += [bullet(f) for f in current] or ["- (none)"]
        if history:
            lines += ["", "## History", ""] + [bullet(f, old=True) for f in history]
        if review:
            lines += ["", "## Under review (conflicts)", ""]
            lines += [
                f"- **{f.predicate}**: {self._object_md(f, slugs, names)} · proposed, "
                f"trust: {trust_label(f.trust)} · `{f.id}`"
                for f in review
            ]
        related: list[str] = []
        for f in facts:
            if f.object_id and f.object_id in slugs and f.object_id not in related:
                related.append(f.object_id)
        for f in ctx["by_object"].get(e.id, []):
            if f.subject_id in slugs and f.subject_id not in related:
                related.append(f.subject_id)
        topic = ctx["topic_of"].get(e.id)
        if related or topic:
            lines += ["", "## Related", ""]
            lines += [f"- [{names[r]}](/concepts/{slugs[r]}.md)" for r in sorted(related)]
            if topic and topic in ctx["topics"]:
                t = ctx["topics"][topic]
                lines.append(f"- Topic: [{t.label}](/topics/{ctx['tslugs'][t.id]}.md)")
        used_eps = sorted({f.episode_id for f in facts if f.episode_id in episodes})
        if used_eps:
            lines.append("")
            for ep in used_eps:
                e2 = episodes[ep]
                lines.append(f"[^{ep}]: {_source_title(e2)}, {iso(e2.occurred_at)[:10]}")
        path = self.bundle_dir(ns) / "concepts" / f"{slugs[e.id]}.md"
        _atomic_write(path, render(front, "\n".join(lines) + "\n"))
        return path

    def _fact_record(self, f: Fact, ctx: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": f.id,
            "predicate": f.predicate,
            "object_id": f.object_id,
            "object_literal": f.object_literal,
            "qualifier": f.qualifier,
            "text": f.text,
            "valid_from": iso(f.valid_from),
            "valid_to": iso(f.valid_to),
            "recorded_at": iso(f.recorded_at),
            "confidence": f.confidence,
            "trust": int(f.trust),
            "status": f.status.value,
            "episode_id": f.episode_id,
            "extractor": f.extractor,
            "derived_from": sorted(set(ctx["derived"].get(f.id, [])) | {f.episode_id}),
            "supersedes": sorted(ctx["supersedes"].get(f.id, [])),
        }

    # ------------------------------------------------------------------ source / topic
    def _write_source(self, ns: str, ep: Episode) -> Path:
        kind = (
            "Document Chunk"
            if ep.source_type in (SourceType.DOCUMENT, SourceType.TOOL)
            else "Conversation Turn"
        )
        front = {
            "type": kind,
            "title": _source_title(ep),
            "description": f"{ep.source_type.value} {kind.lower()} from {iso(ep.occurred_at)[:10]}.",
            "tags": ["engram", ns, ep.source_type.value],
            "generated": {"by": PRODUCER, "at": iso(ep.ingested_at)},
            EXT: {
                "id": ep.id,
                "namespace": ns,
                "source_type": ep.source_type.value,
                "source_id": ep.source_id,
                "turn_index": ep.turn_index,
                "speaker": ep.speaker,
                "occurred_at": iso(ep.occurred_at),
                "ingested_at": iso(ep.ingested_at),
                "trust": int(ep.trust),
                "text_hash": ep.text_hash,
                "pii_found": list(ep.pii_found),
                "injection_flags": list(ep.injection_flags),
            },
        }
        path = self.bundle_dir(ns) / "sources" / f"{ep.id}.md"
        _atomic_write(path, render(front, ep.text_redacted + "\n"))
        return path

    def _write_topic(
        self, ns: str, t: Topic, slugs: dict[str, str], tslugs: dict[str, str], ctx: dict[str, Any]
    ) -> Path:
        names = ctx["names"]
        members = [m for m in t.member_ids if m in slugs]
        front = {
            "type": "Topic",
            "title": t.label,
            "description": f"Community of {len(t.member_ids)} related entities.",
            "tags": ["engram", ns, "topic"],
            "generated": {"by": PRODUCER, "at": iso(t.computed_at)},
            EXT: {
                "id": t.id,
                "namespace": ns,
                "member_ids": list(t.member_ids),
                "computed_at": iso(t.computed_at),
            },
        }
        body = [f"# {t.label}", "", "## Members", ""]
        body += [f"- [{names[m]}](/concepts/{slugs[m]}.md)" for m in members] or ["- (none)"]
        path = self.bundle_dir(ns) / "topics" / f"{tslugs[t.id]}.md"
        _atomic_write(path, render(front, "\n".join(body) + "\n"))
        return path

    # ------------------------------------------------------------------ indexes + log
    def _write_indexes(
        self,
        ns: str,
        entities: list[Entity],
        episodes: list[Episode],
        topics: list[Topic],
        slugs: dict[str, str],
        tslugs: dict[str, str],
        ctx: dict[str, Any],
    ) -> set[Path]:
        d = self.bundle_dir(ns)
        facts = [f for fs in ctx["by_subject"].values() for f in fs]
        counts = {
            "concepts": len(entities),
            "topics": len(topics),
            "sources": len(episodes),
            "facts_active": sum(f.status is FactStatus.ACTIVE for f in facts),
            "facts_historical": sum(f.status is FactStatus.SUPERSEDED for f in facts),
        }
        root_front = {
            "okf_version": OKF_VERSION,
            EXT: {
                "namespace": ns,
                "schema_version": 1,
                "generated_by": PRODUCER,
                "counts": counts,
                "trust_levels": {1: "untrusted", 2: "inferred", 3: "user_confirmed"},
            },
        }
        root_body = [
            "# Subdirectories",
            "",
            f"* [concepts](concepts/index.md) - Entities Engram knows about ({len(entities)}).",
            f"* [topics](topics/index.md) - Communities of related entities ({len(topics)}).",
            f"* [sources](sources/index.md) - Redacted source turns and document chunks "
            f"({len(episodes)}).",
        ]
        if topics:
            root_body += ["", "# Topics", ""]
            for t in sorted(topics, key=lambda x: x.label):
                members = ", ".join(
                    f"[{ctx['names'][m]}](/concepts/{slugs[m]}.md)"
                    for m in t.member_ids
                    if m in slugs
                )
                root_body.append(f"* [{t.label}](topics/{tslugs[t.id]}.md) - {members}")
        _atomic_write(d / "index.md", render(root_front, "\n".join(root_body) + "\n"))

        by_type: dict[str, list[Entity]] = defaultdict(list)
        for e in entities:
            by_type[TYPE_MAP[e.type]].append(e)
        lines: list[str] = []
        for typ in sorted(by_type):
            lines += [f"# {typ}", ""]
            for e in sorted(by_type[typ], key=lambda x: (x.name.casefold(), x.id)):
                n = sum(f.status is FactStatus.ACTIVE for f in ctx["by_subject"].get(e.id, []))
                lines.append(f"* [{e.name}]({slugs[e.id]}.md) - {n} current facts")
            lines.append("")
        _atomic_write(d / "concepts" / "index.md", "\n".join(lines or ["# Concepts", ""]) + "\n")

        src_lines = ["# Sources", ""]
        for ep in episodes:
            src_lines.append(
                f"* [{_source_title(ep)}]({ep.id}.md) - {ep.source_type.value}, "
                f"{iso(ep.occurred_at)[:10]}"
            )
        _atomic_write(d / "sources" / "index.md", "\n".join(src_lines) + "\n")

        top_lines = ["# Topics", ""]
        for t in sorted(topics, key=lambda x: x.label):
            top_lines.append(f"* [{t.label}]({tslugs[t.id]}.md) - {len(t.member_ids)} members")
        _atomic_write(d / "topics" / "index.md", "\n".join(top_lines) + "\n")
        return {d / "concepts" / "index.md", d / "sources" / "index.md", d / "topics" / "index.md"}

    def _write_log(self, ns: str, slugs: dict[str, str]) -> None:
        rows = self.store.audit_rows(ns, limit=2000, newest_first=True)
        by_day: dict[str, list[str]] = defaultdict(list)
        for r in rows:
            verb = _LOG_VERBS.get(r["action"])
            if verb is None:
                continue
            target = r["target_id"] or ""
            ref = f"`{target}`" if target else ""
            src = r["source_episode_id"]
            src_md = f" from [{src}](/sources/{src}.md)" if src else ""
            by_day[r["ts"][:10]].append(f"* **{verb}**: {ref}{src_md} ({r['decision']}).")
        lines = ["# Engram update log", ""]
        for day in sorted(by_day, reverse=True):
            lines += [f"## {day}", "", *by_day[day], ""]
        _atomic_write(self.bundle_dir(ns) / "log.md", "\n".join(lines) + "\n")
