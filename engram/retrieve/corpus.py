"""Retrieval corpus: fact sentences + episode chunks per namespace, rendered from SQLite.

Spec: docs/16 §3-§4. Stripped injection spans are never indexed (docs/17 §2, docs/18 T9).
Retractions and conflicted/forgotten facts are not retrievable.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from engram.graph.schema import Episode, Fact, FactStatus, iso
from engram.graph.store import Store
from engram.graph.trust import label as trust_label
from engram.guardrails.injection import indexable

Kind = Literal["fact", "episode"]
RETRIEVABLE = (FactStatus.ACTIVE, FactStatus.SUPERSEDED)


@dataclass
class Doc:
    node_id: str
    kind: Kind
    text: str
    episode_ids: list[str]
    valid_from: datetime | None
    valid_to: datetime | None
    trust: int
    occurred_at: datetime | None = None


def fact_sentence(f: Fact, subject: str, obj: str) -> str:
    q = f" ({f.qualifier})" if f.qualifier else ""
    base = f.text.strip() if f.text and f.text.strip() else f"{subject} {f.predicate}{q} {obj}"
    return base if base.endswith(".") else base + "."


def object_display(store: Store, ns: str, f: Fact, names: dict[str, str] | None = None) -> str:
    if f.object_id:
        if names is not None and f.object_id in names:
            return names[f.object_id]
        e = store.find_entity(ns, f.object_id)
        return e.name if e else f.object_id
    return f.object_literal or ""


def fact_docs(store: Store, ns: str, facts: list[Fact] | None = None) -> list[Doc]:
    names = {e.id: e.name for e in store.list_entities(ns, include_merged=True)}
    out = []
    for f in facts if facts is not None else store.list_facts(ns, statuses=RETRIEVABLE):
        if f.status not in RETRIEVABLE or f.is_retraction:
            continue
        subj = names.get(f.subject_id, f.subject_id)
        text = fact_sentence(f, subj, object_display(store, ns, f, names))
        out.append(
            Doc(
                f.id,
                "fact",
                text,
                store.sources_of(ns, f.id),
                f.valid_from,
                f.valid_to,
                int(f.trust),
            )
        )
    return out


def episode_doc(ep: Episode) -> Doc | None:
    text = indexable(ep.text_redacted)
    if ep.forgotten or not text:
        return None
    who = f"{ep.speaker}: " if ep.speaker else ""
    return Doc(ep.id, "episode", who + text, [ep.id], None, None, int(ep.trust), ep.occurred_at)


def episode_docs(store: Store, ns: str, episodes: list[Episode] | None = None) -> list[Doc]:
    eps = episodes if episodes is not None else store.list_episodes(ns)
    return [d for d in (episode_doc(e) for e in eps) if d is not None]


def all_docs(store: Store, ns: str) -> list[Doc]:
    return fact_docs(store, ns) + episode_docs(store, ns)


def render_fact_evidence(
    doc: Doc, *, historical: bool, speaker: str | None, occurred: datetime | None
) -> str:
    """``(2026-11-03, caller, untrusted) Caller claims … (current)`` — docs/16 §4 step 5."""
    when = iso(occurred or doc.valid_from)
    head = ", ".join(x for x in [(when or "")[:10], speaker, trust_label(doc.trust)] if x)
    if historical or doc.valid_to is not None:
        vf = (iso(doc.valid_from) or "")[:10]
        vt = (iso(doc.valid_to) or "now")[:10]
        tail = f"(historical: valid {vf} → {vt})"
    else:
        tail = "(current)"
    return f"({head}) {doc.text} {tail}"
