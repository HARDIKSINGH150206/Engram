import { useEffect } from "react";
import { ArrowLeft } from "lucide-react";
import { Nav } from "./Nav";
import { LinkButton } from "./Buttons";

export function NotFound() {
  useEffect(() => {
    document.title = "Page not found · Engram";
  }, []);
  return (
    <div className="flex min-h-full flex-col bg-deep">
      <Nav />
      <main id="main" className="page grid-12 flex-1 content-center py-30">
        <div className="col-span-12 md:col-span-8">
          <p className="font-mono text-xs text-faint">404</p>
          <h1 className="mt-6 font-display text-xl font-semibold text-fg-strong">This page doesn't exist.</h1>
          <p className="mt-4 text-base text-muted">
            The address <code className="font-mono text-fg">{typeof window !== "undefined" ? window.location.pathname : ""}</code> has no page.
          </p>
          <div className="mt-10 flex flex-wrap gap-3">
            <LinkButton to="/">
              <ArrowLeft className="size-4" /> Back to the home page
            </LinkButton>
            <LinkButton to="/app" kind="outline">
              Open the app
            </LinkButton>
          </div>
        </div>
      </main>
    </div>
  );
}
