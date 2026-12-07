import { useCallback, useEffect, useState } from "react";
import { loadWorkspace } from "../lib/data";
import type { Workspace } from "../lib/types";
import { ToastProvider } from "../components/toast";
import { ErrorState, Skeleton } from "../components/ui";
import { AppProvider, useApp } from "./store";
import { Ribbon } from "./Ribbon";
import { Sidebar } from "./Sidebar";
import { TabBar, TabContent } from "./Tabs";
import { RightPanel } from "./RightPanel";
import { StatusBar } from "./StatusBar";
import { CommandPalette } from "./CommandPalette";
import { useShortcuts } from "./shortcuts";
import { cx } from "../lib/cx";

export default function AppShell() {
  const [ws, setWs] = useState<Workspace | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const load = useCallback(() => {
    setErr(null);
    setAttempt((a) => a + 1);
  }, []);
  useEffect(() => {
    document.title = "Engram · Scam Shield";
    let alive = true;
    loadWorkspace()
      .then((w) => alive && setWs(w))
      .catch((e: unknown) => alive && setErr(e instanceof Error ? e.message : String(e)));
    return () => {
      alive = false;
    };
  }, [attempt]);

  if (err)
    return (
      <div className="h-full bg-base">
        <ErrorState title="Couldn't load the workspace" detail={`Neither the API nor the offline snapshot answered (${err}).`} onRetry={load} />
      </div>
    );
  if (!ws) return <ShellSkeleton />;
  return (
    <ToastProvider>
      <AppProvider ws={ws}>
        <Layout />
      </AppProvider>
    </ToastProvider>
  );
}

function ShellSkeleton() {
  return (
    <div role="status" aria-label="Loading workspace" className="flex h-full bg-base">
      <div className="w-12 border-r border-line bg-deep" />
      <div className="hidden w-64 space-y-2 border-r border-line bg-panel p-3 md:block">
        {Array.from({ length: 10 }, (_, i) => (
          <Skeleton key={i} className="h-6" />
        ))}
      </div>
      <div className="flex-1 p-6">
        <Skeleton className="h-full" />
      </div>
    </div>
  );
}

function Layout() {
  const { ui, dispatch } = useApp();
  useShortcuts();
  return (
    <div className="flex h-full flex-col bg-base text-fg">
      <div className="flex min-h-0 flex-1">
        <Ribbon />
        {/* sidebar: inline on md+, drawer on small screens */}
        {ui.sidebar && (
          <>
            <div className="fixed inset-0 z-30 bg-black/50 md:hidden" onClick={() => dispatch({ type: "sidebar", open: false })} aria-hidden />
            <Sidebar className="fixed inset-y-0 left-12 z-40 w-[min(280px,calc(100vw-3rem))] shadow-panel md:static md:z-auto md:w-64 md:shadow-none" />
          </>
        )}
        <main className="flex min-w-0 flex-1 flex-col" id="main">
          <TabBar />
          <div className="relative min-h-0 flex-1">
            <TabContent />
          </div>
        </main>
        {ui.right && (
          <>
            <div className="fixed inset-0 z-30 bg-black/50 lg:hidden" onClick={() => dispatch({ type: "right", open: false })} aria-hidden />
            <RightPanel className={cx("fixed inset-y-0 right-0 z-40 w-[min(320px,100vw)] shadow-panel lg:static lg:z-auto lg:w-72 lg:shadow-none")} />
          </>
        )}
      </div>
      <StatusBar />
      {ui.palette && <CommandPalette />}
    </div>
  );
}
