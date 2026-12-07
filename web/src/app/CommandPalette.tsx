import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { motion } from "framer-motion";
import { useNavigate } from "react-router-dom";
import { FileText, Hash, Search } from "lucide-react";
import { cx } from "../lib/cx";
import { useApp } from "./store";
import { SHORTCUTS } from "./shortcuts";
import { Kbd } from "../components/ui";
import { draftTemplate, newDraftPath } from "./drafts";
import { fuzzy } from "../lib/fuzzy";

interface Item {
  id: string;
  label: string;
  hint?: string;
  icon?: ReactNode;
  run: () => void;
}

export function CommandPalette() {
  const { ui, d, ws, dispatch, openTab, openNote, openId, setDraft } = useApp();
  const nav = useNavigate();
  const mode = ui.palette;
  const [q, setQ] = useState("");
  const [sel, setSel] = useState(0);
  const input = useRef<HTMLInputElement>(null);
  const close = () => dispatch({ type: "palette", mode: null });
  useEffect(() => {
    input.current?.focus();
  }, [mode]);

  const items = useMemo<Item[]>(() => {
    if (mode === "switch") {
      const notes: Item[] = d.notes.map((n) => ({
        id: n.path,
        label: d.titles.get(n.path) ?? n.path,
        hint: n.path,
        icon: <FileText className="size-3.5" />,
        run: () => openNote(n.path),
      }));
      const ids: Item[] = /^(ep|fa|en|tp)_/.test(q)
        ? [...ws.facts.map((f) => f.id), ...ws.entities.map((e) => e.id)]
            .filter((i) => i.startsWith(q))
            .slice(0, 20)
            .map((i) => ({ id: i, label: i, hint: "open by id", icon: <Hash className="size-3.5" />, run: () => openId(i) }))
        : [];
      return [...ids, ...notes];
    }
    return [
      { id: "graph", label: "Open graph view", hint: "Ctrl G", run: () => openTab("graph") },
      { id: "ask", label: "Ask the memory", hint: "Ctrl ⇧ L", run: () => openTab("ask") },
      { id: "scam", label: "Open Scam Shield dashboard", run: () => openTab("scam") },
      { id: "switch", label: "Quick switcher: go to note", hint: "Ctrl O", run: () => setTimeout(() => dispatch({ type: "palette", mode: "switch" })) },
      {
        id: "new",
        label: "New note (local draft)",
        run: () => {
          const p = newDraftPath(new Set(d.notes.map((n) => n.path)));
          setDraft(p, draftTemplate(p.slice(7, -3)));
          openNote(p);
        },
      },
      { id: "caller", label: "Open note: Caller", run: () => openNote("concepts/caller.md") },
      { id: "index", label: "Open bundle index", run: () => openNote("index.md") },
      { id: "sidebar", label: "Toggle left sidebar", hint: "Ctrl B", run: () => dispatch({ type: "sidebar" }) },
      { id: "right", label: "Toggle right panel", hint: "Ctrl ⇧ B", run: () => dispatch({ type: "right" }) },
      { id: "help", label: "Show keyboard shortcuts", hint: "?", run: () => setTimeout(() => dispatch({ type: "palette", mode: "help" })) },
      { id: "home", label: "Go to the landing page", run: () => nav("/") },
      { id: "offline", label: "Reload in cached demo mode", run: () => (window.location.href = "/app?offline=1") },
    ];
  }, [mode, d, ws, q, openNote, openId, openTab, dispatch, setDraft, nav]);

  const shown = useMemo(
    () =>
      items
        .map((it) => ({ it, s: fuzzy(q, it.label + " " + (it.hint ?? "")) }))
        .filter((x): x is { it: Item; s: number } => x.s !== null)
        .sort((a, b) => a.s - b.s)
        .slice(0, 50)
        .map((x) => x.it),
    [items, q],
  );

  const run = (it: Item | undefined) => {
    if (!it) return;
    close();
    it.run();
  };

  return (
    <div className="fixed inset-0 z-[70] flex items-start justify-center bg-black/55 px-4 pt-[12vh]" onMouseDown={close}>
      <motion.div
        role="dialog"
        aria-modal="true"
        aria-label={mode === "help" ? "Keyboard shortcuts" : mode === "switch" ? "Quick switcher" : "Command palette"}
        initial={{ opacity: 0, y: -8, scale: 0.98 }}
        animate={{ opacity: 1, y: 0, scale: 1 }}
        transition={{ duration: 0.15 }}
        onMouseDown={(e) => e.stopPropagation()}
        onKeyDown={(e) => {
          if (e.key === "Escape") close();
          if (mode === "help") return;
          if (e.key === "ArrowDown") {
            e.preventDefault();
            setSel((s) => Math.min(s + 1, shown.length - 1));
          } else if (e.key === "ArrowUp") {
            e.preventDefault();
            setSel((s) => Math.max(s - 1, 0));
          } else if (e.key === "Enter") {
            e.preventDefault();
            run(shown[sel]);
          }
        }}
        className="w-full max-w-xl overflow-hidden rounded-card border border-line-strong bg-panel shadow-panel"
      >
        {mode === "help" ? (
          <div className="p-5" tabIndex={-1} ref={(el) => el?.focus()}>
            <h2 className="mb-4 text-sm font-semibold text-fg-strong">Keyboard shortcuts</h2>
            <ul className="space-y-2">
              {SHORTCUTS.map((s) => (
                <li key={s.keys} className="flex items-center justify-between text-[13px]">
                  <span className="text-fg">{s.what}</span>
                  <Kbd>{s.keys}</Kbd>
                </li>
              ))}
            </ul>
          </div>
        ) : (
          <>
            <div className="flex items-center gap-2 border-b border-line px-4">
              <Search className="size-4 text-faint" aria-hidden />
              <input
                ref={input}
                value={q}
                onChange={(e) => {
                  setQ(e.target.value);
                  setSel(0);
                }}
                placeholder={mode === "switch" ? "Find a note, or paste an ep_/fa_/en_ id…" : "Type a command…"}
                aria-label="Search"
                aria-controls="palette-list"
                aria-activedescendant={shown[sel] ? `pal-${shown[sel].id}` : undefined}
                className="h-12 flex-1 bg-transparent text-sm text-fg placeholder:text-faint focus:outline-none"
              />
              <Kbd>Esc</Kbd>
            </div>
            <ul id="palette-list" role="listbox" className="max-h-[50vh] overflow-y-auto p-1.5">
              {shown.length === 0 && <li className="px-3 py-6 text-center text-sm text-muted">No matches</li>}
              {shown.map((it, i) => (
                <li
                  key={it.id}
                  id={`pal-${it.id}`}
                  role="option"
                  aria-selected={i === sel}
                  onMouseMove={() => setSel(i)}
                  onClick={() => run(it)}
                  className={cx("flex cursor-pointer items-center gap-3 rounded-control px-3 py-2 text-[13px]", i === sel ? "bg-accent/20 text-fg-strong" : "text-fg")}
                >
                  {it.icon && <span className="text-faint">{it.icon}</span>}
                  <span className="truncate">{it.label}</span>
                  {it.hint && <span className="ml-auto shrink-0 truncate font-mono text-[11px] text-faint">{it.hint}</span>}
                </li>
              ))}
            </ul>
          </>
        )}
      </motion.div>
    </div>
  );
}
