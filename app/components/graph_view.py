"""Graph panel: pyvis network of entities + facts, lit with the last answer's subgraph.

Spec: docs/06 §3. Lit nodes = yellow glow; seeds = thick border; superseded facts = grey,
dashed SUPERSEDES edge and "(old)" label; untrusted = orange outline + ⚠; episodes hidden unless
toggled. vis-network is inlined (``cdn_resources="in_line"``) so it works with Wi-Fi off.
Colour is never the only signal (labels carry "(old)" / "⚠").
"""

from __future__ import annotations

import re
from datetime import datetime

import streamlit as st
import streamlit.components.v1 as components
from pyvis.network import Network

from app.components.state import engine

CAP = 250
TYPE_COLOURS = {
    "person": "#4C78A8",
    "org": "#72B7B2",
    "place": "#54A24B",
    "identifier": "#B279A2",
    "tool": "#9D755D",
    "concept": "#BAB0AC",
    "event": "#EECA3B",
    "other": "#BAB0AC",
}


def _visible(attrs: dict, as_of: datetime, tx_as_of: datetime | None) -> str | None:
    """'current' | 'old' | None (hidden) for a fact node at the slider date."""
    if (
        attrs.get("status") not in ("active", "superseded")
        or attrs.get("object_literal") == "<none>"
    ):
        return None
    if attrs["valid_from"] > as_of or (tx_as_of is not None and attrs["recorded_at"] > tx_as_of):
        return None
    vt = attrs.get("valid_to")
    return "current" if vt is None or vt > as_of else "old"


def build(
    ns: str,
    as_of: datetime,
    tx_as_of: datetime | None,
    lit: set[str],
    seeds: set[str],
    show_episodes: bool,
) -> tuple[str, int]:
    g = engine().graph_snapshot(namespace=ns)
    net = Network(
        height="560px",
        width="100%",
        directed=True,
        cdn_resources="in_line",
        bgcolor="#ffffff",
        font_color="#222222",
    )
    net.barnes_hut(gravity=-6000, spring_length=110)
    shown: set[str] = set()
    facts = [(n, a) for n, a in g.nodes(data=True) if a.get("kind") == "fact"]
    facts.sort(key=lambda x: (x[0] not in lit, x[1]["valid_from"]))
    for n, a in facts:
        vis = _visible(a, as_of, tx_as_of)
        if vis is None or len(shown) >= CAP:
            continue
        old = vis == "old"
        untrusted = a.get("trust") == 1
        label = a["predicate"] + (" (old)" if old else "") + (" ⚠" if untrusted else "")
        net.add_node(
            n,
            label=label,
            title=a.get("text", ""),
            shape="box",
            color={
                "background": "#eeeeee" if old else "#ffffff",
                "border": "#f58518" if untrusted else ("#999999" if old else "#444444"),
                "highlight": "#ffd54f",
            },
            borderWidth=4 if n in lit else (1 if old else 2),
            font={"size": 13, "color": "#777777" if old else "#222222"},
            shapeProperties={"borderDashes": [4, 3] if old else False},
        )
        shown.add(n)
    for n, a in g.nodes(data=True):
        if a.get("kind") != "entity" or len(shown) >= CAP + 50:
            continue
        linked = any(nb in shown for nb in list(g.predecessors(n)) + list(g.successors(n)))
        if not linked and n not in lit:
            continue
        net.add_node(
            n,
            label=a.get("name", n),
            shape="dot",
            size=22 if n in lit else 14,
            color={
                "background": "#ffd54f"
                if n in lit
                else TYPE_COLOURS.get(a.get("type", "other"), "#BAB0AC"),
                "border": "#222222",
            },
            borderWidth=5 if n in seeds else (4 if n in lit else 1),
            title=f"{a.get('type')} · {', '.join(a.get('aliases', [])[:3])}",
        )
        shown.add(n)
    if show_episodes:
        for n, a in g.nodes(data=True):
            if a.get("kind") == "episode" and (n in lit or len(shown) < CAP + 80):
                occ = a.get("occurred_at")
                if occ and occ > as_of:
                    continue
                net.add_node(
                    n,
                    label=f"{a.get('speaker') or 'doc'} {occ.date() if occ else ''}",
                    shape="ellipse",
                    color="#ffd54f" if n in lit else "#f2f2f2",
                    font={"size": 10},
                )
                shown.add(n)
    for u, v, a in g.edges(data=True):
        if u not in shown or v not in shown:
            continue
        t = a.get("type")
        if t == "MENTIONS":
            continue
        dashed = t == "SUPERSEDES"
        net.add_edge(
            u,
            v,
            title=t,
            label="supersedes" if dashed else (a.get("label") or ""),
            dashes=dashed,
            color="#999999" if dashed else ("#e0a800" if u in lit and v in lit else "#bbbbbb"),
            width=3 if u in lit and v in lit else 1,
            font={"size": 9},
        )
    net.set_options(
        '{"physics": {"stabilization": {"iterations": 150}}, "interaction": {"hover": true}}'
    )
    hidden = max(
        0,
        sum(1 for _, a in g.nodes(data=True) if a.get("kind") == "fact")
        - len([n for n in shown if n.startswith("fa_")]),
    )
    return strip_cdn(net.generate_html(notebook=False)), hidden


_CDN = re.compile(
    r'<(?:script|link)[^>]+(?:src|href)="https?://[^"]+"[^>]*>(?:\s*</script>)?', re.I
)


def strip_cdn(html: str) -> str:
    """pyvis still references Bootstrap on a CDN; the graph doesn't need it and the demo must
    work with Wi-Fi off (docs/06 §1)."""
    return _CDN.sub("", html)


def render(as_of: datetime, tx_as_of: datetime | None) -> None:
    last = st.session_state.last_ask
    lit = set(last.subgraph.node_ids) if last else set()
    seeds = set(last.subgraph.seed_ids) if last else set()
    html, hidden = build(
        st.session_state.ns, as_of, tx_as_of, lit, seeds, st.session_state.show_episodes
    )
    components.html(html, height=580, scrolling=False)
    st.caption(
        "Lit = used for the last answer · thick border = seed · grey dashed = superseded "
        "(old) · orange ⚠ = untrusted source"
        + (f" · {hidden} facts not shown at this date" if hidden else "")
    )
