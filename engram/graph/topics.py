"""Community detection (Louvain via NetworkX) -> Topic nodes. Batch job.

Spec: docs/02 §2, docs/03 §1. Runs over the entity projection (RELATES_TO edges + entities
co-mentioned in an episode), writes Topic rows and IN_TOPIC edges. Never on the write path.
"""

from __future__ import annotations

from collections import Counter
from itertools import combinations

import networkx as nx

from engram.graph import ids
from engram.graph.schema import Edge, EdgeType, Topic, utcnow
from engram.graph.store import EDGE_WEIGHTS, Store

SEED = 13


def entity_projection(store: Store, ns: str) -> nx.Graph:
    g = nx.Graph()
    names = {e.id: e.name for e in store.list_entities(ns) if e.name}
    g.add_nodes_from(names)
    for e in store.list_edges(ns, type_=EdgeType.RELATES_TO):
        if e.src in names and e.dst in names:
            w = g[e.src][e.dst]["weight"] + 1.0 if g.has_edge(e.src, e.dst) else 1.0
            g.add_edge(e.src, e.dst, weight=w)
    by_ep: dict[str, list[str]] = {}
    for e in store.list_edges(ns, type_=EdgeType.MENTIONS):
        if e.dst in names:
            by_ep.setdefault(e.src, []).append(e.dst)
    for ents in by_ep.values():
        for a, b in combinations(sorted(set(ents)), 2):
            w = g[a][b]["weight"] + 0.5 if g.has_edge(a, b) else 0.5
            g.add_edge(a, b, weight=w)
    return g


def _label(store: Store, ns: str, members: list[str], g: nx.Graph) -> str:
    degree = Counter({m: g.degree(m, weight="weight") for m in members})
    top = [store.get_entity(ns, m).name for m, _ in degree.most_common(2)]
    return " & ".join(top) if top else "Topic"


def compute_topics(store: Store, ns: str, *, min_size: int = 2) -> int:
    """Recompute topics for a namespace; returns the number of topics written."""
    g = entity_projection(store, ns)
    if g.number_of_edges() == 0:
        store.replace_topics(ns, [])
        return 0
    comms = nx.community.louvain_communities(g, weight="weight", seed=SEED)
    topics = []
    now = utcnow()
    for members in sorted((sorted(c) for c in comms if len(c) >= min_size), key=lambda m: m[0]):
        topics.append(
            Topic(
                id=ids.topic_id(ns, members),
                namespace=ns,
                label=_label(store, ns, members, g),
                member_ids=members,
                computed_at=now,
            )
        )
    with store.transaction():
        store.replace_topics(ns, topics)
        for t in topics:
            for m in t.member_ids:
                store.add_edge(
                    ns,
                    Edge(
                        id=ids.edge_id(EdgeType.IN_TOPIC.value, m, t.id),
                        namespace=ns,
                        type=EdgeType.IN_TOPIC,
                        src=m,
                        dst=t.id,
                        weight=EDGE_WEIGHTS[EdgeType.IN_TOPIC],
                        created_at=now,
                    ),
                )
    return len(topics)
