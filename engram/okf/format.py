"""Shared OKF v0.2 helpers: front-matter (de)serialisation, slugs, type mapping, link parsing.

Spec: docs/15 (verified against okf/SPEC.md @ c7947f6). Only ``engram/okf/`` knows the format.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

import yaml

from engram.graph.schema import EntityType

OKF_VERSION = "0.2"
EXT = "x-engram"
RESERVED = frozenset({"index.md", "log.md"})

TYPE_MAP: dict[EntityType, str] = {
    EntityType.PERSON: "Person",
    EntityType.ORG: "Organization",
    EntityType.PLACE: "Place",
    EntityType.TOOL: "Tool",
    EntityType.CONCEPT: "Concept",
    EntityType.IDENTIFIER: "Identifier",
    EntityType.EVENT: "Event",
    EntityType.OTHER: "Entity",
}

_SLUG_STRIP = re.compile(r"[^a-z0-9]+")
_LINK_RE = re.compile(r"(?<!!)\[[^\]]*\]\(([^)\s]+)\)")


def slugify(name: str, max_len: int = 60) -> str:
    ascii_ = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    slug = _SLUG_STRIP.sub("-", ascii_).strip("-")[:max_len].strip("-")
    return slug or "entity"


class _Dumper(yaml.SafeDumper):
    pass


def _str_repr(dumper: yaml.SafeDumper, data: str) -> yaml.Node:
    if "\n" in data:
        return dumper.represent_scalar("tag:yaml.org,2002:str", data, style="|")
    return dumper.represent_scalar("tag:yaml.org,2002:str", data)


_Dumper.add_representer(str, _str_repr)


def dump_yaml(data: dict[str, Any]) -> str:
    return yaml.dump(
        data,
        Dumper=_Dumper,
        sort_keys=False,
        allow_unicode=True,
        width=1000,
        default_flow_style=False,
    )


def render(front: dict[str, Any] | None, body: str) -> str:
    if front is None:
        return body if body.endswith("\n") else body + "\n"
    out = "---\n" + dump_yaml(front) + "---\n\n" + body
    return out if out.endswith("\n") else out + "\n"


def split_front_matter(text: str) -> tuple[dict[str, Any] | None, str]:
    """Return ``(front_matter_or_None, body)``. A bare file has no front matter."""
    if not text.startswith("---\n"):
        return None, text
    end = text.find("\n---\n", 4)
    if end == -1:
        return None, text
    front = yaml.safe_load(text[4:end]) or {}
    body = text[end + 5 :]
    if body.startswith("\n"):
        body = body[1:]
    return front, body


def links_in(body: str) -> list[str]:
    """Targets of standard markdown links (images excluded), in order of appearance."""
    return [m.group(1) for m in _LINK_RE.finditer(body)]


def resolve_link(from_concept: str, target: str) -> str | None:
    """Concept id for a link target, or None for external links (spec §6.1).

    ``/concepts/x.md`` → ``concepts/x``; ``./x.md`` / ``../topics/y.md`` resolve against the
    linking concept's directory; directory links (``concepts/``) resolve to their index.
    """
    if re.match(r"^[a-z]+://", target) or target.startswith(("mailto:", "#")):
        return None
    target = target.split("#", 1)[0]
    if target.startswith("/"):
        parts = target.lstrip("/").split("/")
    else:
        base = from_concept.split("/")[:-1]
        parts = [*base, *target.split("/")]
    out: list[str] = []
    for p in parts:
        if p in ("", "."):
            continue
        if p == "..":
            if out:
                out.pop()
            continue
        out.append(p)
    if not out:
        return "index"
    path = "/".join(out)
    if target.endswith("/"):
        return path + "/index"
    return path[:-3] if path.endswith(".md") else path


def as_list(v: Any) -> list[Any]:
    """Spec §5.2: a bare ``verified`` mapping is a one-element list."""
    if v is None:
        return []
    return v if isinstance(v, list) else [v]
