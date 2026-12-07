import { useMemo } from "react";
import { Link } from "react-router-dom";
import { motion } from "framer-motion";
import { ArrowRight, ShieldCheck } from "lucide-react";
import { Github } from "../components/icons";
import { MiniGraph } from "../components/MiniGraph";
import { IdChip, Skeleton } from "../components/ui";
import type { Snapshot } from "../lib/types";
import { GITHUB_URL } from "./content";

const BEAMS = [12, 28, 47, 66, 83];

export function Hero({ snap }: { snap: Snapshot | null }) {
  const graph = useMemo(() => {
    if (!snap) return null;
    const keep = snap.graph.nodes.filter((n) => n.kind !== "episode");
    const ids = new Set(keep.map((n) => n.id));
    const links = snap.graph.links.filter((l) => ids.has(l.source) && ids.has(l.target));
    // drop nodes with no links among the kept ones, so the layout fits nicely
    const linked = new Set(links.flatMap((l) => [l.source, l.target]));
    return { nodes: keep.filter((n) => linked.has(n.id)), links };
  }, [snap]);
  const sup = snap?.facts.find((f) => f.superseded_by.length > 0 && f.predicate === "phone_number");
  const now = sup && snap?.facts.find((f) => f.id === sup.superseded_by[0]);

  return (
    <section className="relative isolate overflow-hidden pt-16 pb-24 sm:pt-24">
      {/* background: grid + vignette + falling beams */}
      <div aria-hidden className="bg-grid absolute inset-0 -z-10 [mask-image:radial-gradient(ellipse_70%_60%_at_50%_0%,black,transparent)]" />
      <div aria-hidden className="absolute top-[-10%] left-1/2 -z-10 h-[520px] w-[900px] -translate-x-1/2 rounded-full bg-accent/20 blur-[120px]" />
      <div aria-hidden className="absolute inset-0 -z-10 overflow-hidden">
        {BEAMS.map((x, i) => (
          <span
            key={x}
            className="animate-beam absolute top-0 h-40 w-px bg-gradient-to-b from-transparent via-accent-soft/70 to-transparent"
            style={{ left: `${x}%`, animationDelay: `${i * 1.3}s` }}
          />
        ))}
      </div>

      <div className="mx-auto max-w-6xl px-4 text-center">
        <motion.a
          href="#benchmarks"
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.25 }}
          className="mx-auto mb-8 inline-flex items-center gap-2 rounded-full border border-line-strong bg-panel/70 px-3 py-1 text-xs text-muted backdrop-blur transition-soft hover:border-accent/60 hover:text-fg"
        >
          <span className="size-1.5 rounded-full bg-ok" />
          Open source · runs on a laptop · honest benchmarks
          <ArrowRight className="size-3" />
        </motion.a>
        <motion.h1
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.25, delay: 0.05 }}
          className="text-gradient mx-auto max-w-4xl text-5xl leading-[1.05] font-semibold tracking-tight sm:text-7xl"
        >
          Memory that remembers why.
        </motion.h1>
        <motion.p
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.25, delay: 0.1 }}
          className="mx-auto mt-6 max-w-2xl text-base leading-relaxed text-muted sm:text-lg"
        >
          Local-first graph memory for AI agents: every answer cites its source, changed facts replace old ones,
          and guardrails keep poisoned text out.
        </motion.p>
        <motion.div
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.25, delay: 0.15 }}
          className="mt-10 flex flex-col items-center justify-center gap-3 sm:flex-row"
        >
          <Link
            to="/app"
            className="inline-flex h-12 items-center gap-2 rounded-control bg-accent px-6 text-[15px] font-medium text-accent-ink shadow-glow transition-soft hover:brightness-110"
          >
            Open the demo <ArrowRight className="size-4" />
          </Link>
          <a
            href={GITHUB_URL}
            target="_blank"
            rel="noreferrer"
            className="inline-flex h-12 items-center gap-2 rounded-control border border-line-strong bg-panel/60 px-6 text-[15px] font-medium text-fg backdrop-blur transition-soft hover:border-accent-soft/60"
          >
            <Github className="size-4" /> View on GitHub
          </a>
        </motion.div>
      </div>

      {/* floating product window */}
      <motion.div
        initial={{ opacity: 0, y: 32 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5, delay: 0.2, ease: [0.22, 1, 0.36, 1] }}
        className="relative mx-auto mt-16 max-w-5xl px-4"
      >
        <div className="animate-float overflow-hidden rounded-card border border-line-strong bg-base shadow-glow">
          <div className="flex h-9 items-center gap-2 border-b border-line bg-panel px-3">
            <span className="size-2.5 rounded-full bg-line-strong" />
            <span className="size-2.5 rounded-full bg-line-strong" />
            <span className="size-2.5 rounded-full bg-line-strong" />
            <span className="ml-3 font-mono text-[11px] text-faint">engram · scamshield · graph</span>
          </div>
          <div className="grid md:grid-cols-[1fr_300px]">
            <div className="relative h-[300px] sm:h-[380px]">
              {graph ? (
                <MiniGraph data={graph} className="h-full w-full" label="Live Scam Shield knowledge graph" />
              ) : (
                <Skeleton className="m-6 h-[calc(100%-3rem)]" />
              )}
            </div>
            <aside className="hidden border-l border-line bg-panel/60 p-4 text-left md:block">
              <p className="font-mono text-[10px] tracking-widest text-faint uppercase">Caller · phone_number</p>
              {sup && now ? (
                <div className="mt-3 space-y-3 text-[13px]">
                  <div className="rounded-control border border-line p-3">
                    <p className="text-faint line-through">{sup.object}</p>
                    <p className="mt-1 text-[11px] text-faint">superseded · trust untrusted</p>
                  </div>
                  <div className="rounded-control border border-accent/50 bg-accent/10 p-3">
                    <p className="font-medium text-fg-strong">{now.object}</p>
                    <p className="mt-1 text-[11px] text-muted">
                      current · from <IdChip id={now.episode_id} />
                    </p>
                  </div>
                  <div className="flex items-center gap-2 rounded-control border border-danger/40 bg-danger/10 p-3 text-xs text-danger">
                    <ShieldCheck className="size-4 shrink-0" /> PIN storage request blocked
                  </div>
                </div>
              ) : (
                <div className="mt-3 space-y-3">
                  <Skeleton className="h-14" />
                  <Skeleton className="h-14" />
                  <Skeleton className="h-10" />
                </div>
              )}
            </aside>
          </div>
        </div>
      </motion.div>
    </section>
  );
}
