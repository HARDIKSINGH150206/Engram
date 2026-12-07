import { Ban, FileCheck2, GitBranch, Laptop, Network, ShieldAlert, WifiOff } from "lucide-react";
import type { ReactNode } from "react";
import { AnswerText } from "../components/AnswerText";
import { cx } from "../lib/cx";
import type { Snapshot } from "../lib/types";
import { Reveal, SectionHeading } from "./Reveal";
import { SpotlightCard } from "./Spotlight";
import { TECH } from "./content";

export function TechStrip() {
  return (
    <section aria-label="Built with" className="border-y border-line bg-deep/60 py-8">
      <p className="mb-5 text-center text-xs tracking-widest text-faint uppercase">Built on open, local tools</p>
      <ul className="mx-auto flex max-w-5xl flex-wrap items-center justify-center gap-x-8 gap-y-3 px-4">
        {TECH.map((t) => (
          <li key={t} className="font-mono text-sm text-muted transition-soft hover:text-fg">
            {t}
          </li>
        ))}
      </ul>
    </section>
  );
}

function Cell({ title, body, icon, className, children, compact }: { title: string; body: string; icon: ReactNode; className?: string; children: ReactNode; compact?: boolean }) {
  return (
    <SpotlightCard className={cx("flex h-full flex-col", className)}>
      <div className="flex h-full flex-col">
        <div className={cx("relative flex-1 overflow-hidden border-b border-line bg-base/60 p-5", compact ? "min-h-0" : "min-h-44")}>{children}</div>
        <div className="p-5">
          <h3 className="flex items-center gap-2 text-[15px] font-semibold text-fg-strong">
            <span className="text-accent-soft">{icon}</span>
            {title}
          </h3>
          <p className="mt-1.5 text-sm leading-relaxed text-muted">{body}</p>
        </div>
      </div>
    </SpotlightCard>
  );
}

export function Bento({ snap }: { snap: Snapshot | null }) {
  const cached = snap ? Object.values(snap.cached_answers).find((c) => c.engram.answer.startsWith("The caller claims")) : undefined;
  const supersede = snap?.facts.filter((f) => f.superseded_by.length > 0).slice(0, 2) ?? [];
  const byId = new Map(snap?.facts.map((f) => [f.id, f]) ?? []);
  const blocked = snap?.guard_probes.filter((p) => p.kind === "write") ?? [];
  const phones = snap?.entities.filter((e) => e.type === "identifier" && e.name.startsWith("+91")) ?? [];

  return (
    <section id="product" className="mx-auto max-w-6xl scroll-mt-24 px-4 py-24">
      <SectionHeading eyebrow="Product" title="A memory you can open up and inspect">
        Engram stores what your agent learns as a temporal knowledge graph and plain Markdown files. You can
        see every fact, where it came from, and when it stopped being true.
      </SectionHeading>
      <div className="grid gap-4 md:grid-cols-3">
        <Reveal className="md:col-span-2">
          <Cell
            className="h-full"
            title="Knowledge graph"
            icon={<Network className="size-4" />}
            body="Entities, facts and source turns in SQLite, with NetworkX as a rebuildable view. Retrieval walks the graph with Personalized PageRank."
          >
            <svg viewBox="0 0 520 180" className="h-full w-full" aria-hidden>
              {[[60, 90, 180, 40], [60, 90, 190, 140], [180, 40, 320, 70], [190, 140, 320, 70], [320, 70, 460, 40], [320, 70, 450, 140], [190, 140, 300, 165]].map(([a, b, c, d], i) => (
                <line key={i} x1={a} y1={b} x2={c} y2={d} stroke="var(--color-line-strong)" strokeWidth="1.2" className="transition-soft group-hover:stroke-[var(--color-accent-soft)]" />
              ))}
              {[[60, 90, 11, "--color-node-person"], [180, 40, 7, "--color-node-fact"], [190, 140, 7, "--color-node-fact"], [320, 70, 13, "--color-node-org"], [460, 40, 8, "--color-node-identifier"], [450, 140, 6, "--color-node-fact"], [300, 165, 5, "--color-node-episode"]].map(([x, y, r, c], i) => (
                <circle key={i} cx={x} cy={y} r={r} fill={`var(${c})`} />
              ))}
              <text x="60" y="118" textAnchor="middle" fill="var(--color-fg)" fontSize="11">Caller</text>
              <text x="320" y="100" textAnchor="middle" fill="var(--color-fg)" fontSize="11">Cyber Cell</text>
            </svg>
          </Cell>
        </Reveal>
        <Reveal delay={0.05} className="h-full">
          <Cell title="Citations on every answer" icon={<FileCheck2 className="size-4" />} body="Answers cite ep_ ids that must resolve and must be in the evidence. Otherwise Engram abstains.">
            <p className="text-[13px] leading-relaxed text-fg">
              {cached ? <AnswerText text={cached.engram.answer} /> : <span className="text-muted">Loading a cached answer…</span>}
            </p>
            <p className="mt-3 font-mono text-[10px] text-faint">{cached ? `cached · ${cached.generated_by}` : ""}</p>
          </Cell>
        </Reveal>
        <Reveal className="h-full">
          <Cell title="Supersession" icon={<GitBranch className="size-4" />} body="When a fact changes, the old one closes and a SUPERSEDES edge keeps the history. Nothing contradicts itself.">
            <ul className="space-y-2 text-[13px]">
              {supersede.map((f) => (
                <li key={f.id} className="rounded-control border border-line p-2">
                  <span className="text-faint line-through">{f.object}</span>
                  <span className="mx-2 text-accent-soft">→</span>
                  <span className="text-fg-strong">{byId.get(f.superseded_by[0] ?? "")?.object}</span>
                  <span className="ml-2 font-mono text-[10px] text-faint">{f.predicate}</span>
                </li>
              ))}
            </ul>
          </Cell>
        </Reveal>
        <Reveal delay={0.05} className="h-full">
          <Cell title="Guardrails and trust scoring" icon={<ShieldAlert className="size-4" />} body="Trust comes from the channel, never from the text. Secrets are never stored. Low trust never overwrites high trust.">
            <ul className="space-y-2 text-[12px]">
              {blocked.slice(0, 3).map((p) => (
                <li key={p.label} className="flex items-start gap-2 rounded-control border border-line p-2">
                  <Ban className={cx("mt-0.5 size-3.5 shrink-0", p.status === "blocked" ? "text-danger" : "text-warn")} />
                  <span className="min-w-0">
                    <span className="block truncate text-fg">{p.label}</span>
                    <span className="block truncate text-faint">{p.blocked_reason}</span>
                  </span>
                </li>
              ))}
            </ul>
          </Cell>
        </Reveal>
        <Reveal delay={0.1} className="h-full">
          <Cell title="Scam Shield" icon={<ShieldAlert className="size-4" />} body="The demo: three days of a synthetic bank-fraud call. Engram tracks the caller's changing story and numbers.">
            <ul className="space-y-2 font-mono text-[12px]">
              {phones.map((p, i) => (
                <li key={p.id} className="flex items-center justify-between rounded-control border border-line px-2 py-1.5">
                  <span className={i === 0 ? "text-faint line-through" : "text-fg"}>{p.name}</span>
                  <span className={i === 0 ? "text-faint" : "text-danger"}>{i === 0 ? "old" : "high risk"}</span>
                </li>
              ))}
            </ul>
          </Cell>
        </Reveal>
        <Reveal className="md:col-span-3">
          <Cell compact title="Runs 100% locally" icon={<Laptop className="size-4" />} body="LM Studio serves the models on your laptop. Turn the Wi-Fi off and it still works. Memory is a SQLite file and a folder of Markdown you own.">
            <div className="flex flex-wrap items-center justify-center gap-3">
              {["SQLite · source of truth", "OKF Markdown export", "LM Studio · localhost:1234", "Qwen2.5-7B answerer", "QLoRA 1.5B extractor"].map((t) => (
                <span key={t} className="rounded-full border border-line-strong bg-panel px-3 py-1.5 font-mono text-[12px] text-muted">
                  {t}
                </span>
              ))}
              <span className="inline-flex items-center gap-1.5 rounded-full border border-ok/40 bg-ok/10 px-3 py-1.5 text-[12px] text-ok">
                <WifiOff className="size-3.5" /> works offline
              </span>
            </div>
          </Cell>
        </Reveal>
      </div>
    </section>
  );
}
