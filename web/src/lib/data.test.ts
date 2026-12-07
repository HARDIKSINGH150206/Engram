import { ask, cachedQuestions, findCached } from "./data";
import type { Snapshot, Workspace } from "./types";
import snapJson from "../../public/demo/snapshot.json";

const snap = snapJson as unknown as Snapshot;
const ws: Workspace = { ...snap, mode: "cached", answerModel: null };

describe("offline snapshot", () => {
  it("holds the seeded demo and only real cached answers", () => {
    expect(snap.graph.nodes.length).toBeGreaterThan(30);
    const ids = new Set(snap.graph.nodes.map((n) => n.id));
    expect(snap.graph.links.every((l) => ids.has(l.source) && ids.has(l.target))).toBe(true);
    for (const c of Object.values(snap.cached_answers)) expect(c.generated_by).not.toBe("fake");
  });
  it("every cited ep_ id in a cached answer resolves to an episode", () => {
    for (const c of Object.values(snap.cached_answers)) {
      for (const m of c.engram.answer.matchAll(/ep_[0-9a-f]{16}/g)) expect(snap.episodes[m[0]]).toBeDefined();
    }
  });
});

describe("ask (cached mode)", () => {
  it("answers cached questions regardless of case and trailing ?", async () => {
    const q = cachedQuestions(ws)[0] as string;
    expect(findCached(ws, q.toUpperCase())).not.toBeNull();
    const out = await ask(ws, q);
    expect(out.kind).toBe("answer");
  });
  it("returns the real guardrail outcome for the injection probe", async () => {
    const probe = ws.guard_probes.find((p) => p.kind === "ask");
    expect(probe?.abstain_reason).toBe("guardrail");
    const out = await ask(ws, probe?.label ?? "");
    expect(out.kind).toBe("blocked");
  });
  it("misses honestly on anything else", async () => {
    const out = await ask(ws, "What is the capital of France?");
    expect(out.kind).toBe("miss");
  });
});
