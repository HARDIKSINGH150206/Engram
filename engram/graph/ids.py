"""Deterministic ids: ep_/en_/fa_/tp_/ed_ + 16 hex of sha256.

Spec: docs/03 §2. Inputs are joined with the unit separator ``\\x1f`` so that field boundaries
cannot be forged by the content of a field.
"""

from __future__ import annotations

import hashlib
import hmac

from engram.graph.schema import EntityType, normalize_text

SEP = "\x1f"


def _h(*parts: object) -> str:
    raw = SEP.join("" if p is None else str(p) for p in parts)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def text_hash(text: str) -> str:
    """sha256 of the normalized ORIGINAL text (full hex), stored on the episode."""
    return hashlib.sha256(normalize_text(text).encode("utf-8")).hexdigest()


def episode_id(namespace: str, source_id: str, turn_index: int | None, text: str) -> str:
    return "ep_" + _h(namespace, source_id, turn_index, normalize_text(text))


def canonical_name(name: str) -> str:
    return normalize_text(name).casefold()


def entity_id(namespace: str, type_: EntityType | str, name: str) -> str:
    return "en_" + _h(namespace, str(type_), canonical_name(name))


def normalize_literal(value: str) -> str:
    return normalize_text(value).casefold()


def object_key(object_id: str | None, object_literal: str | None) -> str:
    """Entity object id, else ``"lit:" + normalized literal`` (docs/03 §2)."""
    if object_id:
        return object_id
    return "lit:" + normalize_literal(object_literal or "")


def fact_id(
    namespace: str,
    subject_id: str,
    predicate: str,
    obj_key: str,
    episode_id_: str,
    qualifier: str | None = None,
) -> str:
    # The qualifier is part of the fact key (docs/03 §4), so it is part of the id when present.
    if qualifier:
        return "fa_" + _h(namespace, subject_id, predicate, obj_key, episode_id_, qualifier)
    return "fa_" + _h(namespace, subject_id, predicate, obj_key, episode_id_)


def topic_id(namespace: str, member_ids: list[str]) -> str:
    return "tp_" + _h(namespace, *sorted(member_ids))


def edge_id(type_: str, src: str, dst: str, label: str | None = None) -> str:
    return "ed_" + _h(type_, src, dst, label)


def keyed_identifier_hash(key: str, value: str) -> str:
    """HMAC id for third-party identifiers (``idh_<16 hex>``), docs/17 §2 / ADR-0011."""
    digits = "".join(ch for ch in value if ch.isalnum()).casefold()
    return "idh_" + hmac.new(key.encode(), digits.encode(), hashlib.sha256).hexdigest()[:16]
