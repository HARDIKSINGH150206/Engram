import { lazy, Suspense } from "react";
import { FileText, MessageSquare, Network, Plus, ShieldAlert, X, ScrollText, Command } from "lucide-react";
import { cx } from "../lib/cx";
import { tabTitle, useApp, type Tab } from "./store";
import { Button, Kbd, Loading } from "../components/ui";
import { NoteView } from "./views/NoteView";
import { AskView } from "./views/AskView";
import { ScamShieldView } from "./views/ScamShieldView";
import { EpisodeView } from "./views/EpisodeView";

// react-force-graph is the heaviest dependency: only load it when a graph tab opens.
const GraphView = lazy(() => import("./views/GraphView"));

const ICON = { graph: Network, note: FileText, ask: MessageSquare, scam: ShieldAlert, episode: ScrollText, welcome: Plus };

export function TabBar() {
  const { ui, d, dispatch } = useApp();
  return (
    <div role="tablist" aria-label="Open tabs" className="flex h-10 shrink-0 items-end gap-0.5 overflow-x-auto border-b border-line bg-deep px-1 pt-1">
      {ui.tabs.map((t, i) => {
        const Icon = ICON[t.kind];
        const active = t.id === ui.active;
        const title = tabTitle(t, d);
        return (
          <div
            key={t.id}
            role="tab"
            aria-selected={active}
            tabIndex={0}
            draggable
            onDragStart={(e) => e.dataTransfer.setData("text/tab", String(i))}
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => dispatch({ type: "move", from: Number(e.dataTransfer.getData("text/tab")), to: i })}
            onClick={() => dispatch({ type: "activate", id: t.id })}
            onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && dispatch({ type: "activate", id: t.id })}
            onAuxClick={(e) => e.button === 1 && dispatch({ type: "close", id: t.id })}
            className={cx(
              "group relative flex h-9 max-w-52 min-w-0 shrink-0 cursor-pointer items-center gap-2 rounded-t-control px-3 text-[13px] transition-soft select-none",
              active ? "bg-base text-fg-strong" : "text-muted hover:bg-panel hover:text-fg",
            )}
            title={title}
          >
            {active && <span className="absolute inset-x-2 top-0 h-0.5 rounded-full bg-accent-soft" aria-hidden />}
            <Icon className="size-3.5 shrink-0" aria-hidden />
            <span className={cx("truncate", t.kind === "episode" && "font-mono text-[12px]")}>{title}</span>
            <button
              aria-label={`Close ${title}`}
              onClick={(e) => {
                e.stopPropagation();
                dispatch({ type: "close", id: t.id });
              }}
              className={cx("rounded p-0.5 text-faint hover:bg-hover hover:text-fg", !active && "opacity-0 group-hover:opacity-100 focus:opacity-100")}
            >
              <X className="size-3" />
            </button>
          </div>
        );
      })}
      <button
        aria-label="New tab"
        onClick={() => dispatch({ type: "open", tab: { id: "welcome:", kind: "welcome" } })}
        className="mb-1 ml-1 inline-flex size-7 shrink-0 items-center justify-center self-center rounded-control text-faint hover:bg-hover hover:text-fg"
      >
        <Plus className="size-4" />
      </button>
    </div>
  );
}

export function TabContent() {
  const { ui } = useApp();
  const tab = ui.tabs.find((t) => t.id === ui.active);
  if (!tab) return <Welcome />;
  return (
    <div key={tab.id} className="absolute inset-0 overflow-hidden" role="tabpanel">
      <View tab={tab} />
    </div>
  );
}

function View({ tab }: { tab: Tab }) {
  switch (tab.kind) {
    case "graph":
      return (
        <Suspense fallback={<Loading label="Loading graph engine" />}>
          <GraphView />
        </Suspense>
      );
    case "note":
      return <NoteView path={tab.ref ?? ""} />;
    case "ask":
      return <AskView />;
    case "scam":
      return <ScamShieldView />;
    case "episode":
      return <EpisodeView id={tab.ref ?? ""} />;
    case "welcome":
      return <Welcome />;
  }
}

function Welcome() {
  const { dispatch, openTab } = useApp();
  return (
    <div className="flex h-full items-center justify-center p-6">
      <div className="w-full max-w-sm text-center">
        <p className="text-sm text-muted">No file is open</p>
        <div className="mt-6 grid gap-2">
          <Button variant="subtle" onClick={() => dispatch({ type: "palette", mode: "switch" })} className="justify-between">
            <span>Go to note</span> <Kbd>Ctrl O</Kbd>
          </Button>
          <Button variant="subtle" onClick={() => openTab("graph")} className="justify-between">
            <span>Open graph view</span> <Kbd>Ctrl G</Kbd>
          </Button>
          <Button variant="subtle" onClick={() => openTab("ask")} className="justify-between">
            <span>Ask the memory</span> <Kbd>Ctrl ⇧ L</Kbd>
          </Button>
          <Button variant="subtle" onClick={() => dispatch({ type: "palette", mode: "commands" })} className="justify-between">
            <span className="inline-flex items-center gap-2">
              <Command className="size-3.5" /> All commands
            </span>
            <Kbd>Ctrl K</Kbd>
          </Button>
        </div>
      </div>
    </div>
  );
}
