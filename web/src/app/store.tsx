/* eslint-disable react-refresh/only-export-components */
import { createContext, useCallback, useContext, useEffect, useMemo, useReducer, useState, type ReactNode } from "react";
import { adjacency, noteIndex, type Adjacency } from "../lib/graph";
import { parseNote, wikilinks, okfLinks } from "../lib/text";
import type { AskResult, Entity, Fact, Note, Workspace } from "../lib/types";

export type TabKind = "graph" | "note" | "ask" | "scam" | "episode" | "welcome";
export interface Tab {
  id: string;
  kind: TabKind;
  ref?: string;
}

interface UiState {
  tabs: Tab[];
  active: string | null;
  sidebar: boolean;
  right: boolean;
  palette: null | "commands" | "switch" | "help";
  graphSelection: string | null;
  lastAnswer: AskResult | null;
}

type Action =
  | { type: "open"; tab: Tab; background?: boolean }
  | { type: "close"; id: string }
  | { type: "activate"; id: string }
  | { type: "move"; from: number; to: number }
  | { type: "sidebar"; open?: boolean }
  | { type: "right"; open?: boolean }
  | { type: "palette"; mode: UiState["palette"] }
  | { type: "select"; id: string | null }
  | { type: "answer"; result: AskResult | null };

const tabId = (t: Omit<Tab, "id">) => `${t.kind}:${t.ref ?? ""}`;

function reducer(s: UiState, a: Action): UiState {
  switch (a.type) {
    case "open": {
      const exists = s.tabs.find((t) => t.id === a.tab.id);
      const tabs = exists ? s.tabs : [...s.tabs, a.tab];
      return { ...s, tabs, active: a.background ? s.active ?? a.tab.id : a.tab.id };
    }
    case "close": {
      const i = s.tabs.findIndex((t) => t.id === a.id);
      if (i < 0) return s;
      const tabs = s.tabs.filter((t) => t.id !== a.id);
      const active = s.active === a.id ? (tabs[Math.min(i, tabs.length - 1)]?.id ?? null) : s.active;
      return { ...s, tabs, active };
    }
    case "activate":
      return { ...s, active: a.id };
    case "move": {
      const tabs = [...s.tabs];
      const [t] = tabs.splice(a.from, 1);
      if (t) tabs.splice(a.to, 0, t);
      return { ...s, tabs };
    }
    case "sidebar":
      return { ...s, sidebar: a.open ?? !s.sidebar };
    case "right":
      return { ...s, right: a.open ?? !s.right };
    case "palette":
      return { ...s, palette: a.mode };
    case "select":
      return { ...s, graphSelection: a.id };
    case "answer":
      return { ...s, lastAnswer: a.result };
  }
}

export interface Derived {
  notes: Note[];
  notesByPath: Map<string, Note>;
  idToPath: Map<string, string>;
  titleToPath: Map<string, string>;
  factsById: Map<string, Fact>;
  entitiesById: Map<string, Entity>;
  adj: Adjacency;
  backlinks: Map<string, Set<string>>;
  titles: Map<string, string>;
}

function derive(ws: Workspace, drafts: Record<string, string>): Derived {
  const notes: Note[] = ws.notes.map((n) => (drafts[n.path] !== undefined ? { ...n, text: drafts[n.path] as string } : n));
  for (const [path, text] of Object.entries(drafts)) if (!ws.notes.some((n) => n.path === path)) notes.push({ path, text });
  const { byId, byTitle } = noteIndex(notes);
  const titles = new Map<string, string>();
  for (const n of notes) {
    const t = parseNote(n.text).props.title;
    titles.set(n.path, typeof t === "string" ? t : (n.path.split("/").pop() ?? n.path).replace(/\.md$/, ""));
  }
  const backlinks = new Map<string, Set<string>>();
  for (const n of notes) {
    const body = parseNote(n.text).body;
    const outs = [...okfLinks(body), ...wikilinks(body).map((w) => byTitle.get(w.target.toLowerCase())).filter((x): x is string => !!x)];
    for (const o of outs) {
      if (o === n.path) continue;
      let s = backlinks.get(o);
      if (!s) backlinks.set(o, (s = new Set()));
      s.add(n.path);
    }
  }
  return {
    notes,
    notesByPath: new Map(notes.map((n) => [n.path, n])),
    idToPath: byId,
    titleToPath: byTitle,
    factsById: new Map(ws.facts.map((f) => [f.id, f])),
    entitiesById: new Map(ws.entities.map((e) => [e.id, e])),
    adj: adjacency(ws.graph.links),
    backlinks,
    titles,
  };
}

interface Ctx {
  ws: Workspace;
  d: Derived;
  ui: UiState;
  dispatch: React.Dispatch<Action>;
  openTab: (kind: TabKind, ref?: string) => void;
  openNote: (path: string) => void;
  /** Open whatever an id points at: ep_ → its source note, en_/tp_ → its note, fa_ → subject note. */
  openId: (id: string) => void;
  drafts: Record<string, string>;
  setDraft: (path: string, text: string | null) => void;
}

const AppCtx = createContext<Ctx | null>(null);

export function useApp(): Ctx {
  const c = useContext(AppCtx);
  if (!c) throw new Error("useApp outside AppProvider");
  return c;
}

const DRAFTS_KEY = "engram.drafts.v1";

function initialUi(): UiState {
  const wide = typeof window === "undefined" || window.innerWidth >= 1024;
  const mid = typeof window === "undefined" || window.innerWidth >= 768;
  return {
    tabs: [
      { id: "graph:", kind: "graph" },
      { id: "note:concepts/caller.md", kind: "note", ref: "concepts/caller.md" },
    ],
    active: "graph:",
    sidebar: mid,
    right: wide,
    palette: null,
    graphSelection: null,
    lastAnswer: null,
  };
}

export function AppProvider({ ws, children }: { ws: Workspace; children: ReactNode }) {
  const [ui, dispatch] = useReducer(reducer, undefined, initialUi);
  const [drafts, setDrafts] = useState<Record<string, string>>(() => {
    try {
      return JSON.parse(localStorage.getItem(DRAFTS_KEY) ?? "{}") as Record<string, string>;
    } catch {
      return {};
    }
  });
  useEffect(() => {
    localStorage.setItem(DRAFTS_KEY, JSON.stringify(drafts));
  }, [drafts]);
  const setDraft = useCallback((path: string, text: string | null) => {
    setDrafts((d) => {
      const n = { ...d };
      if (text === null) delete n[path];
      else n[path] = text;
      return n;
    });
  }, []);

  const d = useMemo(() => derive(ws, drafts), [ws, drafts]);

  const openTab = useCallback((kind: TabKind, ref?: string) => {
    const t = { kind, ref };
    dispatch({ type: "open", tab: { ...t, id: tabId(t) } });
    if (typeof window !== "undefined" && window.innerWidth < 768) dispatch({ type: "sidebar", open: false });
  }, []);
  const openNote = useCallback((path: string) => openTab("note", path), [openTab]);
  const openId = useCallback(
    (id: string) => {
      if (id.startsWith("ep_")) {
        const p = `sources/${id}.md`;
        if (d.notesByPath.has(p)) return openNote(p);
        return openTab("episode", id);
      }
      if (id.startsWith("fa_")) {
        const f = d.factsById.get(id);
        const p = f && d.idToPath.get(f.subject_id);
        if (p) return openNote(p);
        return;
      }
      const p = d.idToPath.get(id);
      if (p) openNote(p);
    },
    [d, openNote, openTab],
  );

  const value = useMemo<Ctx>(
    () => ({ ws, d, ui, dispatch, openTab, openNote, openId, drafts, setDraft }),
    [ws, d, ui, openTab, openNote, openId, drafts, setDraft],
  );
  return <AppCtx.Provider value={value}>{children}</AppCtx.Provider>;
}

export function tabTitle(t: Tab, d: Derived): string {
  switch (t.kind) {
    case "graph":
      return "Graph view";
    case "ask":
      return "Ask";
    case "scam":
      return "Scam Shield";
    case "episode":
      return t.ref ?? "Episode";
    case "welcome":
      return "New tab";
    case "note":
      return d.titles.get(t.ref ?? "") ?? t.ref ?? "Note";
  }
}
