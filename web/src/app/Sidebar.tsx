import { useMemo, useState } from "react";
import { ChevronRight, FilePlus2, FileText, Search, X } from "lucide-react";
import { cx } from "../lib/cx";
import { useApp } from "./store";
import { EmptyState, IconButton } from "../components/ui";
import { useToast } from "../components/toast";
import { draftTemplate, newDraftPath } from "./drafts";
import type { Fact } from "../lib/types";

const SECTIONS: { key: string; label: string; open: boolean }[] = [
  { key: "concepts", label: "Concepts", open: true },
  { key: "topics", label: "Topics", open: true },
  { key: "drafts", label: "Drafts", open: true },
  { key: "sources", label: "Sources", open: false },
  { key: "", label: "Bundle", open: false },
];

export function Sidebar({ className }: { className?: string }) {
  const { ws, d, ui, openNote, openId, setDraft, dispatch } = useApp();
  const toast = useToast();
  const [q, setQ] = useState("");
  const [open, setOpen] = useState<Record<string, boolean>>(() => Object.fromEntries(SECTIONS.map((s) => [s.key, s.open])));
  const [view, setView] = useState<"files" | "facts">("files");
  const activePath = ui.tabs.find((t) => t.id === ui.active && t.kind === "note")?.ref;

  const groups = useMemo(() => {
    const ql = q.trim().toLowerCase();
    const g: Record<string, string[]> = {};
    for (const n of d.notes) {
      if (n.path.endsWith("index.md") && n.path !== "index.md") continue;
      const title = d.titles.get(n.path) ?? n.path;
      if (ql && !title.toLowerCase().includes(ql) && !n.path.includes(ql)) continue;
      const top = n.path.includes("/") ? (n.path.split("/")[0] as string) : "";
      (g[top] ??= []).push(n.path);
    }
    for (const k of Object.keys(g)) g[k]?.sort((a, b) => (d.titles.get(a) ?? a).localeCompare(d.titles.get(b) ?? b));
    return g;
  }, [d, q]);

  const factGroups = useMemo(() => {
    const ql = q.trim().toLowerCase();
    const m = new Map<string, Fact[]>();
    for (const f of ws.facts) {
      if (ql && !f.text.toLowerCase().includes(ql)) continue;
      const arr = m.get(f.subject) ?? [];
      arr.push(f);
      m.set(f.subject, arr);
    }
    return [...m.entries()].sort((a, b) => b[1].length - a[1].length);
  }, [ws.facts, q]);

  const newNote = () => {
    const p = newDraftPath(new Set(d.notes.map((n) => n.path)));
    const title = p.replace("drafts/", "").replace(".md", "");
    setDraft(p, draftTemplate(title));
    openNote(p);
    toast({ title: "Draft created", body: "Drafts live in this browser only; the graph stays the source of truth." });
  };

  return (
    <aside aria-label="File explorer" className={cx("flex flex-col border-r border-line bg-panel", className)}>
      <div className="flex items-center gap-1 border-b border-line p-2">
        <div role="tablist" aria-label="Explorer view" className="flex flex-1 rounded-control bg-deep p-0.5">
          {(["files", "facts"] as const).map((v) => (
            <button
              key={v}
              role="tab"
              aria-selected={view === v}
              onClick={() => setView(v)}
              className={cx("flex-1 rounded-[6px] px-2 py-1 text-xs capitalize transition-soft", view === v ? "bg-raised text-fg" : "text-muted hover:text-fg")}
            >
              {v}
            </button>
          ))}
        </div>
        <IconButton label="New note (local draft)" onClick={newNote} className="size-8">
          <FilePlus2 className="size-4" />
        </IconButton>
        <IconButton label="Close sidebar" onClick={() => dispatch({ type: "sidebar", open: false })} className="size-8 md:hidden">
          <X className="size-4" />
        </IconButton>
      </div>
      <div className="px-2 pt-2">
        <label className="flex items-center gap-2 rounded-control border border-line bg-deep px-2 focus-within:border-accent-soft">
          <Search className="size-3.5 text-faint" aria-hidden />
          <span className="sr-only">Filter</span>
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder={view === "files" ? "Filter notes…" : "Filter facts…"} className="h-8 min-w-0 flex-1 bg-transparent text-[13px] placeholder:text-faint focus:outline-none" />
        </label>
        <div className="mt-2 flex items-center justify-between px-1 text-[11px] text-faint">
          <span className="font-mono">ns: {ws.namespace}</span>
          <span>{view === "files" ? `${d.notes.length} notes` : `${ws.facts.length} facts`}</span>
        </div>
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto p-2">
        {view === "files" ? (
          SECTIONS.map((s) => {
            const items = groups[s.key];
            if (!items?.length) return null;
            const isOpen = q ? true : open[s.key];
            return (
              <div key={s.key || "root"} className="mb-1">
                <button
                  className="flex w-full items-center gap-1 rounded-[6px] px-1.5 py-1 text-left text-[12px] font-medium text-muted hover:bg-hover hover:text-fg"
                  aria-expanded={isOpen}
                  onClick={() => setOpen((o) => ({ ...o, [s.key]: !o[s.key] }))}
                >
                  <ChevronRight className={cx("size-3.5 transition-transform", isOpen && "rotate-90")} aria-hidden />
                  {s.label}
                  <span className="ml-auto font-mono text-[10px] text-faint">{items.length}</span>
                </button>
                {isOpen && (
                  <ul className="ml-3 border-l border-line pl-1">
                    {items.map((p) => (
                      <li key={p}>
                        <button
                          onClick={() => openNote(p)}
                          aria-current={activePath === p}
                          className={cx(
                            "flex w-full items-center gap-1.5 truncate rounded-[6px] px-2 py-1 text-left text-[13px] transition-soft",
                            activePath === p ? "bg-accent/15 text-fg-strong" : "text-fg/85 hover:bg-hover hover:text-fg",
                          )}
                        >
                          <FileText className="size-3.5 shrink-0 text-faint" aria-hidden />
                          <span className={cx("truncate", s.key === "sources" && "font-mono text-[12px]")}>{s.key === "sources" ? p.slice(8, -3) : d.titles.get(p)}</span>
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            );
          })
        ) : factGroups.length ? (
          factGroups.map(([subject, facts]) => (
            <div key={subject} className="mb-3">
              <p className="px-1.5 py-1 text-[12px] font-medium text-muted">{subject}</p>
              <ul>
                {facts.map((f) => (
                  <li key={f.id}>
                    <button onClick={() => openId(f.episode_id)} title={`Open source ${f.episode_id}`} className="flex w-full items-start gap-2 rounded-[6px] px-2 py-1 text-left text-[12px] hover:bg-hover">
                      <span className={cx("mt-1.5 size-1.5 shrink-0 rounded-full", f.status === "active" ? "bg-ok" : "bg-node-superseded")} aria-hidden />
                      <span className={cx("min-w-0", f.status !== "active" && "text-faint line-through")}>
                        <span className="text-muted">{f.predicate}</span> {f.object}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          ))
        ) : (
          <EmptyState title="No facts match" />
        )}
        {view === "files" && !Object.keys(groups).length && <EmptyState title="No notes match">Try a shorter filter.</EmptyState>}
      </div>
    </aside>
  );
}
