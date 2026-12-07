import { useState, type ReactNode } from "react";
import { ArrowDownLeft, ArrowUpRight, ChevronRight, FileText, Link2, Quote, X } from "lucide-react";
import { cx } from "../lib/cx";
import { EP_RE, okfLinks, parseNote, shortDate, TRUST_LABEL, wikilinks, dateTime } from "../lib/text";
import { nodeLabel } from "../lib/graph";
import type { Fact } from "../lib/types";
import { useApp } from "./store";
import { Badge, IconButton, IdChip } from "../components/ui";

function Section({ title, count, icon, children, defaultOpen = true }: { title: string; count?: number; icon: ReactNode; children: ReactNode; defaultOpen?: boolean }) {
  const [open, setOpen] = useState(defaultOpen);
  return (
    <section className="border-b border-line">
      <button aria-expanded={open} onClick={() => setOpen((o) => !o)} className="flex w-full items-center gap-2 px-3 py-2.5 text-left text-[12px] font-medium text-muted hover:text-fg">
        <ChevronRight className={cx("size-3.5 transition-transform", open && "rotate-90")} aria-hidden />
        <span className="text-faint">{icon}</span>
        {title}
        {count !== undefined && <span className="ml-auto font-mono text-[10px] text-faint">{count}</span>}
      </button>
      {open && <div className="px-3 pb-3">{children}</div>}
    </section>
  );
}

export function FactRow({ f, onOpen }: { f: Fact; onOpen: (id: string) => void }) {
  const current = f.status === "active";
  return (
    <li className="rounded-control border border-line bg-deep/40 p-2 text-[12px]">
      <div className="flex items-start gap-2">
        <span className={cx("mt-1.5 size-1.5 shrink-0 rounded-full", current ? "bg-ok" : "bg-node-superseded")} aria-hidden />
        <div className="min-w-0 flex-1">
          <p className={cx(!current && "text-faint line-through")}>
            <span className="text-muted">{f.predicate}</span> <span className="text-fg">{f.object}</span>
          </p>
          <p className="mt-1 flex flex-wrap items-center gap-1.5 text-[10px] text-faint">
            <span>
              {shortDate(f.valid_from)} → {f.valid_to ? shortDate(f.valid_to) : "now"}
            </span>
            <span>·</span>
            <span className={f.trust === 1 ? "text-warn" : f.trust === 3 ? "text-ok" : ""}>{TRUST_LABEL[f.trust]}</span>
            <IdChip id={f.episode_id} onOpen={onOpen} />
          </p>
        </div>
      </div>
    </li>
  );
}

function LinkList({ paths, empty }: { paths: string[]; empty: string }) {
  const { d, openNote } = useApp();
  if (!paths.length) return <p className="text-[12px] text-faint">{empty}</p>;
  return (
    <ul className="space-y-0.5">
      {paths.map((p) => (
        <li key={p}>
          <button onClick={() => openNote(p)} className="flex w-full items-center gap-2 truncate rounded-[6px] px-2 py-1 text-left text-[13px] text-fg/90 hover:bg-hover">
            <FileText className="size-3.5 shrink-0 text-faint" aria-hidden />
            <span className="truncate">{d.titles.get(p) ?? p}</span>
          </button>
        </li>
      ))}
    </ul>
  );
}

function NoteContext({ path }: { path: string }) {
  const { ws, d, openId } = useApp();
  const note = d.notesByPath.get(path);
  if (!note) return <p className="p-3 text-[12px] text-faint">Note not found.</p>;
  const p = parseNote(note.text);
  const outgoing = [
    ...new Set([...okfLinks(p.body), ...wikilinks(p.body).map((w) => d.titleToPath.get(w.target.toLowerCase())).filter((x): x is string => !!x)]),
  ].filter((x) => x !== path && d.notesByPath.has(x));
  const unresolved = wikilinks(p.body).filter((w) => !d.titleToPath.has(w.target.toLowerCase()));
  const back = [...(d.backlinks.get(path) ?? [])].sort();
  const id = p.engramId;
  const facts = id
    ? ws.facts.filter((f) => (id.startsWith("ep_") ? f.episode_id === id || f.source_episodes.includes(id) : f.subject_id === id || f.object_id === id))
    : [];
  const cites = [...new Set([...p.body.matchAll(EP_RE)].map((m) => m[1] as string))].filter((x) => x !== id);
  return (
    <>
      <Section title="Backlinks" count={back.length} icon={<ArrowDownLeft className="size-3.5" />}>
        <LinkList paths={back} empty="No notes link here." />
      </Section>
      <Section title="Outgoing links" count={outgoing.length + unresolved.length} icon={<ArrowUpRight className="size-3.5" />}>
        <LinkList paths={outgoing} empty={unresolved.length ? "" : "No outgoing links."} />
        {unresolved.map((w) => (
          <p key={w.target} className="px-2 py-1 text-[13px] text-faint italic">
            {w.label} <span className="text-[10px]">(not created)</span>
          </p>
        ))}
      </Section>
      <Section title="Facts" count={facts.length} icon={<Link2 className="size-3.5" />}>
        {facts.length ? (
          <ul className="space-y-1.5">
            {[...facts].sort((a, b) => Number(a.status !== "active") - Number(b.status !== "active")).map((f) => (
              <FactRow key={f.id} f={f} onOpen={openId} />
            ))}
          </ul>
        ) : (
          <p className="text-[12px] text-faint">No facts attached to this note.</p>
        )}
      </Section>
      <Section title="Citations" count={cites.length} icon={<Quote className="size-3.5" />} defaultOpen={cites.length < 20}>
        {cites.length ? (
          <div className="flex flex-wrap gap-1">
            {cites.map((c) => (
              <IdChip key={c} id={c} onOpen={openId} />
            ))}
          </div>
        ) : (
          <p className="text-[12px] text-faint">No source episodes cited.</p>
        )}
      </Section>
    </>
  );
}

function NodeContext() {
  const { ws, d, ui, openId } = useApp();
  const id = ui.graphSelection;
  const node = id ? ws.graph.nodes.find((n) => n.id === id) : undefined;
  if (!node) return <p className="p-3 text-[12px] text-faint">Hover or click a node in the graph to see its details here.</p>;
  const neigh = [...(d.adj.neighbours.get(node.id) ?? [])];
  const fact = d.factsById.get(node.id);
  return (
    <>
      <div className="border-b border-line p-3">
        <Badge tone="accent">{node.kind === "entity" ? node.type : node.kind}</Badge>
        <p className="mt-2 text-sm font-medium text-fg-strong">{node.kind === "fact" ? node.text : nodeLabel(node)}</p>
        <p className="mt-1">
          <IdChip id={node.id} onOpen={openId} />
        </p>
        {node.occurred_at && <p className="mt-1 text-[11px] text-faint">{dateTime(node.occurred_at)}</p>}
      </div>
      {fact && (
        <Section title="Fact" icon={<Link2 className="size-3.5" />}>
          <ul>
            <FactRow f={fact} onOpen={openId} />
          </ul>
        </Section>
      )}
      <Section title="Connected" count={neigh.length} icon={<Link2 className="size-3.5" />}>
        <ul className="space-y-0.5">
          {neigh.slice(0, 40).map((n) => {
            const nn = ws.graph.nodes.find((x) => x.id === n);
            return (
              <li key={n}>
                <button onClick={() => openId(n)} className="flex w-full items-center gap-2 truncate rounded-[6px] px-2 py-1 text-left text-[12px] hover:bg-hover">
                  <span className="font-mono text-[10px] text-faint">{n.slice(0, 2)}</span>
                  <span className="truncate text-fg/90">{nn ? (nn.kind === "fact" ? nn.text : nodeLabel(nn)) : n}</span>
                </button>
              </li>
            );
          })}
        </ul>
      </Section>
    </>
  );
}

function AnswerContext() {
  const { ui, openId } = useApp();
  const r = ui.lastAnswer;
  if (!r) return <p className="p-3 text-[12px] text-faint">Citations of the latest answer appear here.</p>;
  return (
    <Section title="Citations" count={r.citations.length} icon={<Quote className="size-3.5" />}>
      <ul className="space-y-2">
        {r.citations.map((c) => (
          <li key={c.episode_id} className="rounded-control border border-line bg-deep/40 p-2">
            <div className="flex items-center justify-between gap-2">
              <IdChip id={c.episode_id} onOpen={openId} />
              <span className="text-[10px] text-faint">{dateTime(c.occurred_at)}</span>
            </div>
            <p className="mt-1.5 text-[12px] leading-relaxed text-fg/90">“{c.snippet}”</p>
          </li>
        ))}
      </ul>
    </Section>
  );
}

export function RightPanel({ className }: { className?: string }) {
  const { ui, dispatch } = useApp();
  const tab = ui.tabs.find((t) => t.id === ui.active);
  const title = tab?.kind === "note" ? "Linked" : tab?.kind === "graph" ? "Node" : tab?.kind === "ask" ? "Evidence" : "Context";
  return (
    <aside aria-label="Context panel" className={cx("flex flex-col border-l border-line bg-panel", className)}>
      <div className="flex h-10 shrink-0 items-center border-b border-line px-3 text-[12px] font-medium tracking-wide text-muted uppercase">
        {title}
        <IconButton label="Close panel" onClick={() => dispatch({ type: "right", open: false })} className="ml-auto size-7">
          <X className="size-3.5" />
        </IconButton>
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto">
        {tab?.kind === "note" && tab.ref ? (
          <NoteContext path={tab.ref} />
        ) : tab?.kind === "graph" ? (
          <NodeContext />
        ) : tab?.kind === "ask" ? (
          <AnswerContext />
        ) : (
          <p className="p-3 text-[12px] text-faint">Open a note to see its backlinks, outgoing links, facts and citations.</p>
        )}
      </div>
    </aside>
  );
}
