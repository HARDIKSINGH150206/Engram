import { adjacency, neighbourhood, noteForNode, syntheticGraph, timeRange, timeState } from "./graph";
import type { GraphNode } from "./types";

const fact = (over: Partial<GraphNode>): GraphNode => ({ id: "fa_1", kind: "fact", ...over });

describe("timeState", () => {
  const old = fact({ valid_from: "2026-11-01T04:36:00Z", valid_to: "2026-11-03T04:00:00Z", status: "superseded" });
  const cur = fact({ valid_from: "2026-11-03T04:00:00Z", valid_to: null, status: "active" });
  it("is current, superseded or hidden depending on the slider time", () => {
    expect(timeState(old, Date.parse("2026-11-02T00:00:00Z"))).toBe("current");
    expect(timeState(old, Date.parse("2026-11-03T05:00:00Z"))).toBe("superseded");
    expect(timeState(cur, Date.parse("2026-11-02T00:00:00Z"))).toBe("hidden");
    expect(timeState(cur, Date.parse("2026-11-04T00:00:00Z"))).toBe("current");
  });
  it("with no time, uses the stored status", () => {
    expect(timeState(old, null)).toBe("superseded");
    expect(timeState(cur, null)).toBe("current");
  });
  it("hides episodes that have not happened yet", () => {
    const ep: GraphNode = { id: "ep_1", kind: "episode", occurred_at: "2026-11-03T00:00:00Z" };
    expect(timeState(ep, Date.parse("2026-11-01T00:00:00Z"))).toBe("hidden");
  });
});

describe("neighbourhood", () => {
  const adj = adjacency([
    { source: "a", target: "b" },
    { source: "b", target: "c" },
    { source: "c", target: "d" },
  ]);
  it("expands by depth", () => {
    expect([...neighbourhood(adj, "a", 1)].sort()).toEqual(["a", "b"]);
    expect([...neighbourhood(adj, "a", 2)].sort()).toEqual(["a", "b", "c"]);
    expect(adj.degree.get("b")).toBe(2);
  });
});

describe("noteForNode", () => {
  const idx = new Map([["en_x", "concepts/x.md"]]);
  it("opens the subject note for a fact", () => {
    expect(noteForNode({ id: "fa_1", kind: "fact", subject_id: "en_x" }, idx)).toBe("concepts/x.md");
    expect(noteForNode({ id: "en_x", kind: "entity" }, idx)).toBe("concepts/x.md");
    expect(noteForNode({ id: "en_y", kind: "entity" }, idx)).toBeNull();
  });
});

describe("syntheticGraph", () => {
  it("is deterministic, connected to hubs and marked synthetic", () => {
    const a = syntheticGraph(600);
    const b = syntheticGraph(600);
    expect(a.nodes).toHaveLength(600);
    expect(a.links.length).toBeGreaterThanOrEqual(599);
    expect(a).toEqual(b);
    expect(a.nodes.every((n) => n.synthetic)).toBe(true);
  });
  it("timeRange is null for timeless graphs", () => {
    expect(timeRange(syntheticGraph(10))).toBeNull();
  });
});
