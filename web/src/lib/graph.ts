/** Pure graph helpers for the graph view (unit-tested; no React, no canvas). */
import type { GraphData, GraphLink, GraphNode, Note } from "./types";
import { parseNote } from "./text";

export type LinkEnd = string | { id: string };
export const endId = (e: LinkEnd): string => (typeof e === "string" ? e : e.id);

export interface Adjacency {
  neighbours: Map<string, Set<string>>;
  degree: Map<string, number>;
}

export function adjacency(links: { source: LinkEnd; target: LinkEnd }[]): Adjacency {
  const neighbours = new Map<string, Set<string>>();
  const add = (a: string, b: string) => {
    let s = neighbours.get(a);
    if (!s) neighbours.set(a, (s = new Set()));
    s.add(b);
  };
  for (const l of links) {
    const s = endId(l.source);
    const t = endId(l.target);
    add(s, t);
    add(t, s);
  }
  const degree = new Map<string, number>();
  for (const [k, v] of neighbours) degree.set(k, v.size);
  return { neighbours, degree };
}

/** Nodes within `depth` hops of `center` (inclusive). */
export function neighbourhood(adj: Adjacency, center: string, depth: number): Set<string> {
  const seen = new Set([center]);
  let frontier = [center];
  for (let d = 0; d < depth; d++) {
    const next: string[] = [];
    for (const n of frontier) {
      for (const m of adj.neighbours.get(n) ?? []) {
        if (!seen.has(m)) {
          seen.add(m);
          next.push(m);
        }
      }
    }
    frontier = next;
  }
  return seen;
}

/** Time state of a node at time `t` (ms). Entities/topics are timeless. */
export type TimeState = "hidden" | "current" | "superseded";

export function timeState(n: GraphNode, t: number | null): TimeState {
  if (n.kind === "episode") {
    if (t !== null && n.occurred_at && Date.parse(n.occurred_at) > t) return "hidden";
    return "current";
  }
  if (n.kind !== "fact") return "current";
  const from = n.valid_from ? Date.parse(n.valid_from) : -Infinity;
  const to = n.valid_to ? Date.parse(n.valid_to) : Infinity;
  if (t === null) return n.status === "superseded" || n.valid_to ? "superseded" : "current";
  if (from > t) return "hidden";
  return to <= t ? "superseded" : "current";
}

/** [first, last] event time across facts and episodes, in ms. */
export function timeRange(g: GraphData): [number, number] | null {
  let lo = Infinity;
  let hi = -Infinity;
  for (const n of g.nodes) {
    for (const v of [n.occurred_at, n.valid_from, n.valid_to]) {
      if (!v) continue;
      const x = Date.parse(v);
      if (x < lo) lo = x;
      if (x > hi) hi = x;
    }
  }
  return lo === Infinity ? null : [lo, hi];
}

/** Map graph node id → OKF note path, using each note's x-engram id. */
export function noteIndex(notes: Note[]): { byId: Map<string, string>; byTitle: Map<string, string> } {
  const byId = new Map<string, string>();
  const byTitle = new Map<string, string>();
  for (const n of notes) {
    const p = parseNote(n.text);
    if (p.engramId) byId.set(p.engramId, n.path);
    const title = p.props.title;
    if (typeof title === "string") byTitle.set(title.toLowerCase(), n.path);
    const base = n.path.split("/").pop()?.replace(/\.md$/, "");
    if (base && !byTitle.has(base.toLowerCase())) byTitle.set(base.toLowerCase(), n.path);
  }
  return { byId, byTitle };
}

/** Which note opens when a node is clicked: entity/topic → its note, fact → subject, episode → source. */
export function noteForNode(n: GraphNode, idx: Map<string, string>): string | null {
  if (n.kind === "fact" && n.subject_id) return idx.get(n.subject_id) ?? null;
  return idx.get(n.id) ?? null;
}

export function nodeLabel(n: GraphNode): string {
  if (n.kind === "entity" || n.kind === "topic") return n.name ?? n.id;
  if (n.kind === "fact") return n.predicate ?? n.id;
  return `${n.source_id ?? "episode"}${n.speaker ? ` · ${n.speaker}` : ""}`;
}

/**
 * Deterministic synthetic graph for the stress test (clearly marked synthetic; never mixed into
 * the real data views). Small-world-ish: clusters around hubs.
 */
export function syntheticGraph(count: number, seed = 13): GraphData {
  let s = seed;
  const rand = () => ((s = (s * 1103515245 + 12345) % 2147483648) / 2147483648);
  const kinds: GraphNode["kind"][] = ["entity", "fact", "fact", "episode", "episode"];
  const nodes: GraphNode[] = [];
  const links: GraphLink[] = [];
  const hubs = Math.max(4, Math.round(count / 40));
  for (let i = 0; i < count; i++) {
    const kind = i < hubs ? "entity" : (kinds[Math.floor(rand() * kinds.length)] as GraphNode["kind"]);
    nodes.push({
      id: `syn_${i}`,
      kind,
      name: `synthetic ${i}`,
      type: kind === "entity" ? (["person", "org", "identifier", "place"][i % 4] as string) : undefined,
      synthetic: true,
    });
    if (i > 0) {
      const hub = Math.floor(rand() * Math.min(i, hubs));
      links.push({ id: `syl_${i}`, source: `syn_${i}`, target: `syn_${hub}`, type: "ABOUT" });
      if (rand() < 0.35 && i > hubs) {
        const other = hubs + Math.floor(rand() * (i - hubs));
        links.push({ id: `syl_${i}_b`, source: `syn_${i}`, target: `syn_${other}`, type: "RELATES_TO" });
      }
    }
  }
  return { nodes, links };
}
