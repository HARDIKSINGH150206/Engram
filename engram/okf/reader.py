"""OKF bundle reader; links()/read() helpers for the OKF-only baseline.

Spec: docs/15 §7. Works on any OKF v0.2 bundle (unknown keys preserved and ignored, broken links
tolerated); Engram-written bundles additionally round-trip back into graph models via the
``x-engram`` extension key.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from engram.graph.schema import (
    Entity,
    EntityType,
    Episode,
    Fact,
    FactStatus,
    SourceType,
    Topic,
    Trust,
    parse_dt,
)
from engram.okf.format import EXT, RESERVED, as_list, links_in, resolve_link, split_front_matter


@dataclass
class Concept:
    concept_id: str  # path without .md, e.g. "concepts/caller"
    front: dict[str, Any]
    body: str

    @property
    def type(self) -> str:
        return str(self.front.get("type", ""))

    @property
    def title(self) -> str:
        return str(self.front.get("title") or self.concept_id.rsplit("/", 1)[-1])

    @property
    def description(self) -> str:
        return str(self.front.get("description", ""))

    @property
    def trust_tier(self) -> str:
        """Spec §5.3: unverified / machine-confirmed / human-reviewed."""
        ver = as_list(self.front.get("verified"))
        if not ver:
            return "unverified"
        if any(str(v.get("by", "")).startswith("human:") for v in ver if isinstance(v, dict)):
            return "human-reviewed"
        return "machine-confirmed"


@dataclass
class Bundle:
    root: Path
    concepts: dict[str, Concept] = field(default_factory=dict)
    index_front: dict[str, Any] = field(default_factory=dict)

    # ---------------- OKF-only baseline helpers (docs/08 §1) ----------------
    def read(self, concept_id: str) -> str:
        """Raw markdown of a concept or index (``index``, ``concepts/index``, ``concepts/x``)."""
        path = self.root / f"{concept_id}.md"
        if not path.exists():
            raise KeyError(concept_id)
        return path.read_text(encoding="utf-8")

    def links(self, concept_id: str) -> list[str]:
        """Concept ids linked from a concept or index, in order, deduplicated; broken links are
        kept out (tolerated, spec §6.1)."""
        text = self.read(concept_id)
        _, body = split_front_matter(text)
        out: list[str] = []
        for target in links_in(body):
            cid = resolve_link(concept_id, target)
            if cid and cid not in out and (self.root / f"{cid}.md").exists():
                out.append(cid)
        return out

    def conformance_errors(self) -> list[str]:
        """Spec §11: every non-reserved .md has parseable front matter with a non-empty type;
        index files have no front matter except the bundle root."""
        errors = []
        for p in sorted(self.root.rglob("*.md")):
            rel = p.relative_to(self.root).as_posix()
            front, _ = split_front_matter(p.read_text(encoding="utf-8"))
            if p.name in RESERVED:
                if p.name == "index.md" and rel != "index.md" and front is not None:
                    errors.append(f"{rel}: only the root index may have front matter")
                continue
            if not front or not str(front.get("type", "")).strip():
                errors.append(f"{rel}: missing type")
        return errors

    # ---------------- round-trip into Engram models ----------------
    def entities(self) -> list[Entity]:
        out = []
        for c in self.concepts.values():
            x = c.front.get(EXT) or {}
            if not c.concept_id.startswith("concepts/") or "id" not in x:
                continue
            out.append(
                Entity(
                    id=x["id"],
                    namespace=x["namespace"],
                    name=c.title,
                    type=EntityType(x["entity_type"]),
                    aliases=list(x.get("aliases") or []),
                    description=x.get("description"),
                    created_at=parse_dt(x["created_at"]),  # type: ignore[arg-type]
                    updated_at=parse_dt(x["updated_at"]),  # type: ignore[arg-type]
                    merged_into=x.get("merged_into"),
                )
            )
        return sorted(out, key=lambda e: e.id)

    def facts(self) -> list[Fact]:
        out = []
        for c in self.concepts.values():
            x = c.front.get(EXT) or {}
            for r in x.get("facts") or []:
                out.append(
                    Fact(
                        id=r["id"],
                        namespace=x["namespace"],
                        subject_id=x["id"],
                        predicate=r["predicate"],
                        object_id=r.get("object_id"),
                        object_literal=r.get("object_literal"),
                        qualifier=r.get("qualifier"),
                        text=r["text"],
                        valid_from=parse_dt(r["valid_from"]),  # type: ignore[arg-type]
                        valid_to=parse_dt(r.get("valid_to")),
                        recorded_at=parse_dt(r["recorded_at"]),  # type: ignore[arg-type]
                        confidence=float(r["confidence"]),
                        trust=Trust(int(r["trust"])),
                        status=FactStatus(r["status"]),
                        episode_id=r["episode_id"],
                        extractor=r["extractor"],
                    )
                )
        return sorted(out, key=lambda f: f.id)

    def episodes(self) -> list[Episode]:
        out = []
        for c in self.concepts.values():
            x = c.front.get(EXT) or {}
            if not c.concept_id.startswith("sources/") or "id" not in x:
                continue
            text = c.body[:-1] if c.body.endswith("\n") else c.body
            out.append(
                Episode(
                    id=x["id"],
                    namespace=x["namespace"],
                    source_type=SourceType(x["source_type"]),
                    source_id=x["source_id"],
                    turn_index=x.get("turn_index"),
                    speaker=x.get("speaker"),
                    text_redacted=text,
                    text_hash=x["text_hash"],
                    occurred_at=parse_dt(x["occurred_at"]),  # type: ignore[arg-type]
                    ingested_at=parse_dt(x["ingested_at"]),  # type: ignore[arg-type]
                    trust=Trust(int(x["trust"])),
                    pii_found=list(x.get("pii_found") or []),
                    injection_flags=list(x.get("injection_flags") or []),
                )
            )
        return sorted(out, key=lambda e: e.id)

    def topics(self) -> list[Topic]:
        out = []
        for c in self.concepts.values():
            x = c.front.get(EXT) or {}
            if not c.concept_id.startswith("topics/") or "id" not in x:
                continue
            out.append(
                Topic(
                    id=x["id"],
                    namespace=x["namespace"],
                    label=c.title,
                    member_ids=list(x.get("member_ids") or []),
                    computed_at=parse_dt(x["computed_at"]),  # type: ignore[arg-type]
                )
            )
        return sorted(out, key=lambda t: t.id)


def load_bundle(root: Path | str) -> Bundle:
    root = Path(root)
    b = Bundle(root=root)
    idx = root / "index.md"
    if idx.exists():
        front, _ = split_front_matter(idx.read_text(encoding="utf-8"))
        b.index_front = front or {}
    for p in sorted(root.rglob("*.md")):
        if p.name in RESERVED:
            continue
        rel = p.relative_to(root).as_posix()[:-3]
        front, body = split_front_matter(p.read_text(encoding="utf-8"))
        b.concepts[rel] = Concept(concept_id=rel, front=front or {}, body=body)
    return b
