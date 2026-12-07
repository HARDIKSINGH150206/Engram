import { Logo } from "../components/Logo";

/** 1200×630 Open Graph card, rendered at /og and captured to public/og.png by scripts/og.mjs. */
export function OgCard() {
  return (
    <div className="flex h-[630px] w-[1200px] flex-col justify-between border border-line bg-deep p-20">
      <Logo className="text-lg" />
      <div>
        <p className="font-display text-display font-semibold text-fg-strong">Memory that remembers why.</p>
        <p className="mt-6 max-w-3xl text-lg text-muted">Local graph memory for AI agents. Every answer cites the episode it came from.</p>
      </div>
      <p className="font-mono text-xs text-faint">github.com/HARDIKSINGH150206/Engram</p>
    </div>
  );
}
