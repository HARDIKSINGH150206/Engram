import { Database, Radio } from "lucide-react";
import { Badge } from "../components/ui";
import { useApp } from "./store";

export function StatusBar() {
  const { ws, ui, d } = useApp();
  const tab = ui.tabs.find((t) => t.id === ui.active);
  const note = tab?.kind === "note" ? d.notesByPath.get(tab.ref ?? "") : undefined;
  const words = note ? note.text.split(/\s+/).filter(Boolean).length : null;
  return (
    <footer className="flex h-7 shrink-0 items-center gap-3 overflow-x-auto border-t border-line bg-deep px-3 text-[11px] whitespace-nowrap text-muted">
      {ws.mode === "cached" ? (
        <Badge tone="accent" className="!py-0">
          <Database className="size-3" aria-hidden /> cached demo
        </Badge>
      ) : (
        <Badge tone="ok" className="!py-0">
          <Radio className="size-3" aria-hidden /> live · {ws.answerModel}
        </Badge>
      )}
      <span className="font-mono">{ws.namespace}</span>
      <span className="hidden sm:inline">{ws.stats.entities} entities</span>
      <span>
        {ws.stats.facts_active} facts <span className="text-faint">(+{ws.stats.facts_historical} superseded)</span>
      </span>
      <span className="hidden sm:inline">{ws.stats.episodes} episodes</span>
      {ws.stats.conflicts_open > 0 && <span className="text-warn">{ws.stats.conflicts_open} open conflicts</span>}
      <span className="ml-auto hidden md:inline">{words !== null ? `${words} words` : ""}</span>
      <span className="hidden text-faint md:inline">SQLite is the source of truth</span>
    </footer>
  );
}
