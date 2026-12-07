import { useMemo } from "react";
import { ArrowRight } from "lucide-react";
import { MiniGraph } from "../components/MiniGraph";
import { ShapeIcon } from "../components/ShapeIcon";
import { Skeleton } from "../components/ui";
import { Github } from "../components/icons";
import type { Snapshot } from "../lib/types";
import { LEGEND } from "../lib/tokens";
import { LinkButton } from "./Buttons";
import { GITHUB_URL } from "./content";

export function Hero({ snap }: { snap: Snapshot | null }) {
  const graph = useMemo(() => {
    if (!snap) return null;
    const keep = snap.graph.nodes.filter((n) => n.kind !== "episode");
    const ids = new Set(keep.map((n) => n.id));
    return { nodes: keep, links: snap.graph.links.filter((l) => ids.has(l.source) && ids.has(l.target)) };
  }, [snap]);

  return (
    <section className="pt-16 pb-30 md:pt-24 md:pb-40">
      <div className="page grid-12 gap-y-16">
        <div className="col-span-12 flex flex-col justify-center lg:col-span-5">
          <p className="font-mono text-xs text-faint uppercase">Open source · runs on a laptop</p>
          <h1 className="mt-6 font-display text-display font-semibold text-fg-strong">Memory that remembers why.</h1>
          <p className="mt-6 max-w-md text-lg text-muted">
            A local knowledge graph for AI agents. Every answer cites the episode it came from. When a fact changes, the old one is closed, not
            contradicted.
          </p>
          <div className="mt-10 flex flex-wrap gap-3">
            <LinkButton to="/app">
              Open the demo <ArrowRight className="size-4" />
            </LinkButton>
            <LinkButton href={GITHUB_URL} kind="outline">
              <Github className="size-4" /> View on GitHub
            </LinkButton>
          </div>
        </div>

        <figure className="col-span-12 lg:col-span-7">
          <div className="overflow-hidden rounded-card border border-line bg-base">
            <div className="flex h-10 items-center justify-between border-b border-line px-4 font-mono text-xs text-faint">
              <span>scamshield / graph</span>
              <span className="hidden sm:inline">{snap ? `${snap.stats.entities} entities · ${snap.stats.facts_active} facts · ${snap.stats.facts_historical} superseded` : ""}</span>
            </div>
            <div className="h-[320px] sm:h-[440px]">
              {graph ? <MiniGraph data={graph} className="h-full w-full" label="Scam Shield knowledge graph from the demo data" /> : <Skeleton className="m-6 h-[calc(100%-3rem)]" />}
            </div>
            <ul className="flex flex-wrap gap-x-5 gap-y-2 border-t border-line px-4 py-3 text-xs text-muted" aria-label="Legend">
              {LEGEND.filter((l) => l.label !== "Episode").map((l) => (
                <li key={l.label} className="flex items-center gap-2">
                  <ShapeIcon shape={l.shape} color={`var(${l.varName})`} outline={l.outline} />
                  {l.label}
                </li>
              ))}
            </ul>
          </div>
          <figcaption className="mt-3 text-xs text-faint">The demo graph, drawn live from the synthetic Scam Shield data. Hover a node to see its id.</figcaption>
        </figure>
      </div>
    </section>
  );
}
