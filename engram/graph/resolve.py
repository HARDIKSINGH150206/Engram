"""Entity resolution: alias exact -> rapidfuzz -> embedding, same namespace and type.

Spec: docs/17 §3. Identity changes are *facts* on the same entity, never new entities, so the
resolver only decides which node an extracted mention refers to. Every merge into an existing
entity is reported with the method and score so the write path can audit it.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable
from dataclasses import dataclass

from rapidfuzz import fuzz

from engram.graph import ids
from engram.graph.schema import EdgeType, Entity, EntityType, ExtractedEntity, utcnow
from engram.graph.store import Store

_HONORIFICS = re.compile(r"^(?:mr|mrs|ms|miss|dr|sir|shri|smt|madam)\.?\s+", re.I)

USER = "User"
CALLER = "Caller"
ASSISTANT = "Assistant"
USER_PRONOUNS = frozenset({"i", "me", "my", "mine", "myself", "user", "the user"})


def match_key(name: str) -> str:
    """Casefold + strip honorifics, for matching only (titles such as "Inspector" are kept)."""
    n = re.sub(r"\s+", " ", name.strip()).casefold()
    return _HONORIFICS.sub("", n)


def _cos(a: list[float], b: list[float]) -> float:
    num = sum(x * y for x, y in zip(a, b, strict=False))
    den = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return num / den if den else 0.0


@dataclass
class Resolution:
    entity_id: str
    method: str  # exact | fuzzy | embedding | special | new
    score: float
    created: bool


class EntityResolver:
    def __init__(
        self,
        store: Store,
        *,
        fuzzy_min: float = 92.0,
        embed_min: float = 0.88,
        embedder: object | None = None,
        user_aliases: Iterable[str] = (),
    ) -> None:
        self.store = store
        self.fuzzy_min = fuzzy_min
        self.embed_min = embed_min
        self.embedder = embedder  # engram.retrieve.dense.Embedder (optional)
        self.user_aliases = [a for a in user_aliases if a]

    # ------------------------------------------------------------------ specials
    def ensure_specials(self, ns: str) -> dict[str, str]:
        """Pre-create the namespace owner and per-conversation third parties (docs/17 §3.4)."""
        out = {}
        for name, typ, aliases in (
            (USER, EntityType.PERSON, ["me", *self.user_aliases]),
            (CALLER, EntityType.PERSON, ["the caller"]),
            (ASSISTANT, EntityType.TOOL, ["the assistant"]),
        ):
            eid = ids.entity_id(ns, typ, name)
            existing = self.store.find_entity(ns, eid)
            if existing is None:
                now = utcnow()
                self.store.upsert_entity(
                    ns,
                    Entity(
                        id=eid,
                        namespace=ns,
                        name=name,
                        type=typ,
                        aliases=aliases,
                        created_at=now,
                        updated_at=now,
                    ),
                )
            elif name == USER and any(a not in existing.aliases for a in self.user_aliases):
                merged = existing.aliases + [
                    a for a in self.user_aliases if a not in existing.aliases
                ]
                self.store.upsert_entity(ns, existing.model_copy(update={"aliases": merged}))
            out[name] = eid
        return out

    def user_id(self, ns: str) -> str:
        return ids.entity_id(ns, EntityType.PERSON, USER)

    # ------------------------------------------------------------------ resolution
    def resolve(
        self,
        ns: str,
        mention: ExtractedEntity,
        *,
        co_mentions: Iterable[str] = (),
        extra_aliases: Iterable[str] = (),
    ) -> Resolution:
        key = match_key(mention.name)
        if key in USER_PRONOUNS:
            return Resolution(self.user_id(ns), "special", 1.0, False)
        candidates = [e for e in self.store.list_entities(ns, type_=mention.type) if e.name]
        extra = list(extra_aliases)
        hashed = [a for a in extra if a.startswith("idh_")]
        if mention.type is EntityType.IDENTIFIER and hashed:
            # Masked identifiers: the keyed hash is the identity, never the masked display
            # ("+91 00000 ••222" can stand for different numbers).
            for e in candidates:
                if set(hashed) & set(e.aliases):
                    return self._touch(ns, e, mention, extra, "exact", 100.0)
            eid = ids.entity_id(ns, mention.type, hashed[0])
            if self.store.find_entity(ns, eid) is None:
                now = utcnow()
                self.store.upsert_entity(
                    ns,
                    Entity(
                        id=eid,
                        namespace=ns,
                        name=mention.name,
                        type=mention.type,
                        aliases=sorted(hashed),
                        created_at=now,
                        updated_at=now,
                    ),
                )
                return Resolution(eid, "new", 0.0, True)
            return Resolution(eid, "exact", 100.0, False)
        aliases = {match_key(a) for a in [mention.name, *mention.aliases, *extra]}

        # 1. exact name/alias (same type)
        for e in candidates:
            names = {match_key(e.name), *(match_key(a) for a in e.aliases)}
            if aliases & names:
                return self._touch(ns, e, mention, extra, "exact", 100.0)

        # 2. fuzzy token_sort_ratio ≥ threshold (same type)
        best: tuple[float, Entity | None] = (0.0, None)
        for e in candidates:
            for n in [e.name, *e.aliases]:
                s = fuzz.token_sort_ratio(key, match_key(n))
                if s > best[0]:
                    best = (s, e)
        if best[1] is not None and best[0] >= self.fuzzy_min:
            return self._touch(ns, best[1], mention, extra_aliases, "fuzzy", best[0])

        # 3. embedding cosine ≥ threshold, same type, sharing a co-mentioned entity
        co = set(co_mentions)
        if self.embedder is not None and co and candidates:
            embed = self.embedder.embed  # type: ignore[attr-defined]
            q = embed([f"{mention.type.value}: {mention.name}"])[0]
            vecs = embed([f"{e.type.value}: {e.name}" for e in candidates])
            scored = sorted(
                ((_cos(q, v), e) for v, e in zip(vecs, candidates, strict=True)),
                key=lambda x: -x[0],
            )
            for s, e in scored:
                if s < self.embed_min:
                    break
                if co & self._co_mentioned(ns, e.id):
                    return self._touch(ns, e, mention, extra_aliases, "embedding", s)

        # 4. new entity
        eid = ids.entity_id(ns, mention.type, mention.name)
        existing = self.store.find_entity(ns, eid)
        if existing is not None:  # same canonical name under a different surface form
            return self._touch(ns, existing, mention, extra_aliases, "exact", 100.0)
        now = utcnow()
        al = sorted({a for a in [*mention.aliases, *extra_aliases] if a and a != mention.name})
        self.store.upsert_entity(
            ns,
            Entity(
                id=eid,
                namespace=ns,
                name=mention.name.strip(),
                type=mention.type,
                aliases=al,
                created_at=now,
                updated_at=now,
            ),
        )
        return Resolution(eid, "new", 0.0, True)

    def _touch(
        self,
        ns: str,
        e: Entity,
        mention: ExtractedEntity,
        extra_aliases: Iterable[str],
        method: str,
        score: float,
    ) -> Resolution:
        new_aliases = [
            a
            for a in [mention.name, *mention.aliases, *extra_aliases]
            if a and match_key(a) != match_key(e.name) and a not in e.aliases
        ]
        if new_aliases:
            self.store.upsert_entity(
                ns,
                e.model_copy(
                    update={"aliases": [*e.aliases, *new_aliases][:20], "updated_at": utcnow()}
                ),
            )
        return Resolution(e.id, method, score, False)

    def _co_mentioned(self, ns: str, entity_id: str) -> set[str]:
        eps = {ed.src for ed in self.store.list_edges(ns, type_=EdgeType.MENTIONS, dst=entity_id)}
        out: set[str] = set()
        for ep in eps:
            out.update(ed.dst for ed in self.store.list_edges(ns, type_=EdgeType.MENTIONS, src=ep))
        out.discard(entity_id)
        return out
