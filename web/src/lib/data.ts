/**
 * One data source for the whole UI. Tries the Python API (make api / make api-offline); if it
 * is not reachable, falls back to the offline snapshot in /demo/snapshot.json, which holds the
 * seeded demo store and the real cached model answers (no models needed).
 */
import { normQ } from "./text";
import type {
  AddResult,
  AskResult,
  CachedAnswer,
  Episode,
  GuardProbe,
  Snapshot,
  Workspace,
} from "./types";

export const API_BASE: string =
  (import.meta.env.VITE_ENGRAM_API as string | undefined) ?? "http://127.0.0.1:8000";
export const NAMESPACE = "scamshield";

async function getJSON<T>(url: string, init?: RequestInit, timeoutMs = 2500): Promise<T> {
  const ctl = new AbortController();
  const t = setTimeout(() => ctl.abort(), timeoutMs);
  try {
    const r = await fetch(url, { ...init, signal: ctl.signal });
    if (!r.ok) {
      let detail = `${r.status}`;
      try {
        const body = (await r.json()) as { detail?: unknown };
        if (body.detail) detail = String(typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail));
      } catch {
        /* non-JSON error body */
      }
      throw new Error(detail);
    }
    return (await r.json()) as T;
  } finally {
    clearTimeout(t);
  }
}

let snapshotPromise: Promise<Snapshot> | null = null;

export function loadSnapshot(): Promise<Snapshot> {
  snapshotPromise ??= getJSON<Snapshot>("/demo/snapshot.json", undefined, 15000).catch((e) => {
    snapshotPromise = null;
    throw e;
  });
  return snapshotPromise;
}

/** Prefer the live API; any failure means the cached demo. ?offline=1 forces the snapshot. */
export async function loadWorkspace(ns = NAMESPACE): Promise<Workspace> {
  const snap = await loadSnapshot();
  const forceOffline =
    typeof window !== "undefined" && new URLSearchParams(window.location.search).has("offline");
  if (!forceOffline) {
    try {
      const meta = await getJSON<{ mode: string; answer_model: string | null }>(`${API_BASE}/v1/meta`, undefined, 1200);
      const base = `${API_BASE}/v1/${ns}`;
      const [graph, facts, entities, notes, stats, audit, cached] = await Promise.all([
        getJSON<Snapshot["graph"]>(`${base}/graph`),
        getJSON<Snapshot["facts"]>(`${base}/facts?include_history=true&limit=500`),
        getJSON<Snapshot["entities"]>(`${base}/entities`),
        getJSON<Snapshot["notes"]>(`${base}/notes`).catch(() => snap.notes),
        getJSON<Snapshot["stats"]>(`${base}/stats`),
        getJSON<Snapshot["audit"]>(`${base}/audit?limit=200`),
        getJSON<Snapshot["cached_answers"]>(`${base}/cached`),
      ]);
      return {
        ...snap,
        namespace: ns,
        graph,
        facts,
        entities,
        notes,
        stats,
        audit,
        cached_answers: cached,
        episodes: {},
        // FakeLLM answers are plumbing checks, not model output: treat them like the cached demo.
        mode: meta.mode === "live" ? "live" : "cached",
        answerModel: meta.answer_model,
      };
    } catch {
      /* API not running: fall through to the snapshot */
    }
  }
  return { ...snap, mode: "cached", answerModel: null };
}

export function findCached(ws: Workspace, question: string): CachedAnswer | null {
  return ws.cached_answers[`${ws.namespace}|${normQ(question)}|now`] ?? null;
}

export function cachedQuestions(ws: Pick<Workspace, "cached_answers">): string[] {
  return Object.keys(ws.cached_answers).map((k) => {
    const q = k.split("|")[1] ?? "";
    return q.charAt(0).toUpperCase() + q.slice(1) + "?";
  });
}

export function findProbe(ws: Workspace, text: string, kind: GuardProbe["kind"]): GuardProbe | null {
  const n = normQ(text);
  return ws.guard_probes.find((p) => p.kind === kind && normQ(p.label) === n) ?? null;
}

export type AskOutcome =
  | { kind: "answer"; result: AskResult; source: "live" | "cached"; model: string | null }
  | { kind: "blocked"; reason: string; answer: string }
  | { kind: "miss"; suggestions: string[] };

/** Live: POST /ask. Cached: real cached answer, real guardrail probe outcome, or a miss. */
export async function ask(ws: Workspace, question: string): Promise<AskOutcome> {
  if (ws.mode === "live") {
    const result = await getJSON<AskResult>(
      `${API_BASE}/v1/${ws.namespace}/ask`,
      { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ question }) },
      120000,
    );
    if (result.abstain_reason === "guardrail") {
      return { kind: "blocked", reason: "Read-path guardrail: the question carries instructions.", answer: result.answer };
    }
    return { kind: "answer", result, source: "live", model: ws.answerModel };
  }
  const probe = findProbe(ws, question, "ask");
  if (probe) {
    return {
      kind: "blocked",
      reason: "Read-path guardrail: the question carries instructions.",
      answer: probe.answer ?? "",
    };
  }
  const hit = findCached(ws, question);
  if (hit) return { kind: "answer", result: hit.engram, source: "cached", model: hit.generated_by };
  return { kind: "miss", suggestions: cachedQuestions(ws) };
}

export type RememberOutcome =
  | { kind: "stored"; result: AddResult }
  | { kind: "probe"; probe: GuardProbe }
  | { kind: "readonly" };

export async function remember(ws: Workspace, text: string): Promise<RememberOutcome> {
  const probe = findProbe(ws, text, "write");
  if (ws.mode !== "live") return probe ? { kind: "probe", probe } : { kind: "readonly" };
  const result = await getJSON<AddResult>(
    `${API_BASE}/v1/${ws.namespace}/add`,
    {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ text, source_type: "chat_user", speaker: "user", source_id: "web" }),
    },
    120000,
  );
  return { kind: "stored", result };
}

export async function getEpisode(ws: Workspace, id: string): Promise<Episode> {
  const local = ws.episodes[id];
  if (local) return local;
  if (ws.mode === "live") return getJSON<Episode>(`${API_BASE}/v1/${ws.namespace}/episodes/${id}`);
  throw new Error(`episode ${id} is not in the offline snapshot`);
}
