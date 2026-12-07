import { useEffect } from "react";
import { useApp } from "./store";

export const SHORTCUTS: { keys: string; what: string }[] = [
  { keys: "Ctrl/⌘ K", what: "Command palette" },
  { keys: "Ctrl/⌘ O", what: "Quick switcher (notes)" },
  { keys: "Ctrl/⌘ G", what: "Graph view" },
  { keys: "Ctrl/⌘ Shift L", what: "Ask (chat)" },
  { keys: "Ctrl/⌘ E", what: "Toggle edit / preview in a note" },
  { keys: "Ctrl/⌘ B", what: "Toggle left sidebar" },
  { keys: "Ctrl/⌘ Shift B", what: "Toggle right panel" },
  { keys: "Alt 1–9", what: "Go to tab n" },
  { keys: "Alt W", what: "Close tab" },
  { keys: "?", what: "This help" },
  { keys: "Esc", what: "Close palette / dialog" },
];

function typing(e: KeyboardEvent): boolean {
  const t = e.target as HTMLElement | null;
  return !!t && (t.tagName === "INPUT" || t.tagName === "TEXTAREA" || t.isContentEditable);
}

export function useShortcuts() {
  const { ui, dispatch, openTab } = useApp();
  useEffect(() => {
    const on = (e: KeyboardEvent) => {
      const mod = e.ctrlKey || e.metaKey;
      const k = e.key.toLowerCase();
      if (mod && !e.shiftKey && k === "k") {
        e.preventDefault();
        dispatch({ type: "palette", mode: ui.palette === "commands" ? null : "commands" });
      } else if (mod && !e.shiftKey && k === "o") {
        e.preventDefault();
        dispatch({ type: "palette", mode: "switch" });
      } else if (mod && !e.shiftKey && k === "g") {
        e.preventDefault();
        openTab("graph");
      } else if (mod && e.shiftKey && k === "l") {
        e.preventDefault();
        openTab("ask");
      } else if (mod && !e.shiftKey && k === "b") {
        e.preventDefault();
        dispatch({ type: "sidebar" });
      } else if (mod && e.shiftKey && k === "b") {
        e.preventDefault();
        dispatch({ type: "right" });
      } else if (e.altKey && /^[1-9]$/.test(e.key)) {
        const t = ui.tabs[Number(e.key) - 1];
        if (t) {
          e.preventDefault();
          dispatch({ type: "activate", id: t.id });
        }
      } else if (e.altKey && k === "w") {
        if (ui.active) {
          e.preventDefault();
          dispatch({ type: "close", id: ui.active });
        }
      } else if (e.key === "?" && !typing(e) && !mod) {
        e.preventDefault();
        dispatch({ type: "palette", mode: "help" });
      }
    };
    window.addEventListener("keydown", on);
    return () => window.removeEventListener("keydown", on);
  }, [ui.palette, ui.tabs, ui.active, dispatch, openTab]);
}
