import { Link } from "react-router-dom";
import { Command, FolderTree, HelpCircle, Home, MessageSquare, Network, PanelRight, ShieldAlert } from "lucide-react";
import { IconButton } from "../components/ui";
import { LogoMark } from "../components/Logo";
import { ThemeToggle } from "../components/ThemeToggle";
import { useApp } from "./store";

export function Ribbon() {
  const { ui, dispatch, openTab } = useApp();
  const activeKind = ui.tabs.find((t) => t.id === ui.active)?.kind;
  return (
    <nav aria-label="Ribbon" className="z-50 flex w-12 shrink-0 flex-col items-center gap-1 border-r border-line bg-deep py-2">
      <Link to="/" aria-label="Engram home" className="mb-2 rounded-control p-1.5 hover:bg-hover">
        <LogoMark className="size-5 text-fg-strong" />
      </Link>
      <IconButton label="Toggle file explorer (Ctrl+B)" active={ui.sidebar} onClick={() => dispatch({ type: "sidebar" })}>
        <FolderTree className="size-[18px]" />
      </IconButton>
      <IconButton label="Graph view (Ctrl+G)" active={activeKind === "graph"} onClick={() => openTab("graph")}>
        <Network className="size-[18px]" />
      </IconButton>
      <IconButton label="Ask (Ctrl+Shift+L)" active={activeKind === "ask"} onClick={() => openTab("ask")}>
        <MessageSquare className="size-[18px]" />
      </IconButton>
      <IconButton label="Scam Shield" active={activeKind === "scam"} onClick={() => openTab("scam")}>
        <ShieldAlert className="size-[18px]" />
      </IconButton>
      <IconButton label="Command palette (Ctrl+K)" onClick={() => dispatch({ type: "palette", mode: "commands" })}>
        <Command className="size-[18px]" />
      </IconButton>
      <div className="mt-auto flex flex-col items-center gap-1">
        <IconButton label="Toggle right panel (Ctrl+Shift+B)" active={ui.right} onClick={() => dispatch({ type: "right" })}>
          <PanelRight className="size-[18px]" />
        </IconButton>
        <ThemeToggle />
        <IconButton label="Keyboard shortcuts (?)" onClick={() => dispatch({ type: "palette", mode: "help" })}>
          <HelpCircle className="size-[18px]" />
        </IconButton>
        <Link to="/" aria-label="Back to the landing page" title="Back to the landing page" className="inline-flex size-9 items-center justify-center rounded-control text-muted hover:bg-hover hover:text-fg">
          <Home className="size-[18px]" />
        </Link>
      </div>
    </nav>
  );
}
