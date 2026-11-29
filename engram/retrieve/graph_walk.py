"""Entity linking, k-hop ego graph, valid-time filter, Personalized PageRank.

Spec: docs/16 §3-§4, edge weights docs/03 §8. Facts are reified as nodes, so one entity "hop"
(entity → fact → entity) is two edges; the ego radius is ``2·hops + 1`` so each fact's source
episode is included.
"""

from __future__ import annotations

import re
from collections import deque
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime

import networkx as nx
from rapidfuzz import fuzz

from engram.graph.resolve import USER, USER_PRONOUNS, match_key
from engram.graph.schema import NONE_OBJECT, EdgeType
from engram.graph.store import EDGE_WEIGHTS, Store
from engram.models import Seed


@dataclass
class LinkConfig:
    fuzzy_min: float = 88.0
    embed_min: float = 0.85


def link_entities(
    store: Store,
    ns: str,
    mentions: Iterable[str],
    question: str,
    cfg: LinkConfig,
    embedder: object | None = None,
) -> list[Seed]:
    """Mentions → entity seeds: alias exact → token_set_ratio ≥ 88 → name embedding ≥ 0.85.
    First-person pronouns in the question link to the namespace owner."""
    ents = [e for e in store.list_entities(ns) if e.name]
    seeds: dict[str, float] = {}
    words = {w.strip("?.,!").casefold() for w in question.split()}
    if words & {"i", "me", "my", "mine", "myself"}:
        for e in ents:
            if e.name == USER:
                seeds[e.id] = 1.0
    qkey = re.sub(r"\s+", " ", re.sub(r"[^\w\s@.+•-]|(?<=\w)[.](?=\s|$)", " ", match_key(question)))
    for e in ents:
        names = [e.name, *e.aliases]
        if any(len(match_key(n)) > 2 and f" {match_key(n)} " in f" {qkey} " for n in names):
            seeds[e.id] = 1.0
    ments = [m for m in mentions if m and match_key(m) not in USER_PRONOUNS]
    for m in ments:
        mk = match_key(m)
        best, best_e = 0.0, None
        for e in ents:
            for n in (e.name, *e.aliases):
                s = fuzz.token_set_ratio(mk, match_key(n))
                if s > best:
                    best, best_e = s, e
        if best_e is not None and best >= cfg.fuzzy_min:
            seeds[best_e.id] = max(seeds.get(best_e.id, 0.0), 1.0)
            continue
        if embedder is not None and ents:
            embed = embedder.embed  # type: ignore[attr-defined]
            q = embed([m])[0]
            vecs = embed([e.name for e in ents])
            for e, v in zip(ents, vecs, strict=True):
                c = sum(a * b for a, b in zip(q, v, strict=False))
                if c >= cfg.embed_min:
                    seeds[e.id] = max(seeds.get(e.id, 0.0), c)
    return [Seed(node_id=i, score=s, source="entity_link") for i, s in sorted(seeds.items())]


def fact_allowed(
    attrs: dict,
    as_of: datetime,
    *,
    temporal: bool,
    ignore_validity: bool,
    tx_as_of: datetime | None = None,
) -> tuple[bool, bool]:
    """``(keep, historical)`` for a fact node under the valid-time filter (docs/03 §6)."""
    if attrs.get("status") not in ("active", "superseded"):
        return False, False  # conflicted / forgotten are not retrievable by default
    if attrs.get("object_literal") == NONE_OBJECT:
        return False, False
    if tx_as_of is not None and attrs["recorded_at"] > tx_as_of:
        return False, False
    if ignore_validity:
        return True, False
    vf, vt = attrs["valid_from"], attrs.get("valid_to")
    valid_now = vf <= as_of and (vt is None or vt > as_of)
    if valid_now:
        return True, False
    if temporal and vf <= as_of:
        return True, True
    return False, False


def filtered_view(
    g: nx.MultiDiGraph,
    as_of: datetime,
    *,
    temporal: bool,
    ignore_validity: bool,
    tx_as_of: datetime | None = None,
) -> tuple[nx.MultiDiGraph, set[str]]:
    """Subgraph without invalid fact nodes, plus the set of historical fact ids kept."""
    drop, historical = set(), set()
    for n, a in g.nodes(data=True):
        if a.get("kind") != "fact":
            continue
        keep, hist = fact_allowed(
            a, as_of, temporal=temporal, ignore_validity=ignore_validity, tx_as_of=tx_as_of
        )
        if not keep:
            drop.add(n)
        elif hist:
            historical.add(n)
    return g.subgraph([n for n in g.nodes if n not in drop]), historical


def ego_nodes(g: nx.MultiDiGraph, seeds: Iterable[str], radius: int, cap: int) -> list[str]:
    """BFS (undirected) from all seeds up to ``radius`` edges; nearest first, capped."""
    order: list[str] = []
    seen: set[str] = set()
    q: deque[tuple[str, int]] = deque()
    for s in seeds:
        if s in g and s not in seen:
            seen.add(s)
            q.append((s, 0))
    while q and len(order) < cap:
        n, d = q.popleft()
        order.append(n)
        if d == radius:
            continue
        for nb in sorted(set(g.successors(n)) | set(g.predecessors(n))):
            if nb not in seen:
                seen.add(nb)
                q.append((nb, d + 1))
    return order


def ppr(
    g: nx.MultiDiGraph,
    nodes: list[str],
    personalization: dict[str, float],
    *,
    alpha: float,
    max_iter: int,
    tol: float,
    temporal: bool,
) -> dict[str, float]:
    """PageRank with restart on an undirected weighted projection (docs/03 §8 weights)."""
    ug = nx.Graph()
    ug.add_nodes_from(nodes)
    sub = g.subgraph(nodes)
    for u, v, a in sub.edges(data=True):
        w = EDGE_WEIGHTS.get(a.get("type", ""), 0.2)
        if temporal and a.get("type") == EdgeType.SUPERSEDES.value:
            w = 1.0
        if ug.has_edge(u, v):
            ug[u][v]["weight"] += w
        else:
            ug.add_edge(u, v, weight=w)
    pers = {n: w for n, w in personalization.items() if n in ug and w > 0}
    if not pers or ug.number_of_edges() == 0:
        return {n: (personalization.get(n, 0.0)) for n in nodes}
    try:
        return nx.pagerank(
            ug, alpha=alpha, personalization=pers, weight="weight", max_iter=max_iter, tol=tol
        )
    except nx.PowerIterationFailedConvergence:
        return {n: pers.get(n, 0.0) for n in nodes}
