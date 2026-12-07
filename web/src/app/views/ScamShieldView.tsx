import { useMemo } from "react";
import { motion } from "framer-motion";
import { AlertOctagon, Ban, CreditCard, Gavel, Phone, ShieldAlert, ShieldCheck, UserRound } from "lucide-react";
import { cx } from "../../lib/cx";
import { dateTime, shortDate, TRUST_LABEL } from "../../lib/text";
import type { Fact } from "../../lib/types";
import { useApp } from "../store";
import { Badge, EmptyState, IdChip } from "../../components/ui";

/** Display rule: which stored predicates count as which risk flag (no scores are invented). */
const RISK: Record<string, { label: string; tone: "danger" | "warn"; icon: typeof Ban }> = {
  asked_for: { label: "Asked for sensitive data", tone: "danger", icon: CreditCard },
  requested_payment: { label: "Payment demand", tone: "danger", icon: CreditCard },
  uses_payment_id: { label: "Payment ID used", tone: "danger", icon: CreditCard },
  threatened: { label: "Threat or pressure", tone: "warn", icon: Gavel },
  claims_affiliation: { label: "Claimed affiliation", tone: "warn", icon: UserRound },
  claims_name: { label: "Claimed identity", tone: "warn", icon: UserRound },
};

function Card({ title, icon, children, className }: { title: string; icon: React.ReactNode; children: React.ReactNode; className?: string }) {
  return (
    <section className={cx("rounded-card border border-line bg-panel", className)}>
      <h2 className="flex items-center gap-2 border-b border-line px-4 py-3 text-[13px] font-semibold text-fg-strong">
        <span className="text-accent-soft">{icon}</span>
        {title}
      </h2>
      <div className="p-4">{children}</div>
    </section>
  );
}

export function ScamShieldView() {
  const { ws, d, openId } = useApp();

  const cases = useMemo(() => {
    const m = new Map<string, { id: string; turns: number; first: string; last: string; speakers: Set<string>; eps: string[] }>();
    for (const n of ws.graph.nodes) {
      if (n.kind !== "episode" || !n.source_id || !n.occurred_at) continue;
      const c = m.get(n.source_id) ?? { id: n.source_id, turns: 0, first: n.occurred_at, last: n.occurred_at, speakers: new Set<string>(), eps: [] };
      c.turns++;
      c.eps.push(n.id);
      if (n.speaker) c.speakers.add(n.speaker);
      if (n.occurred_at < c.first) c.first = n.occurred_at;
      if (n.occurred_at > c.last) c.last = n.occurred_at;
      m.set(n.source_id, c);
    }
    const byEp = new Map<string, Fact[]>();
    for (const f of ws.facts) for (const e of [f.episode_id]) byEp.set(e, [...(byEp.get(e) ?? []), f]);
    return [...m.values()]
      .sort((a, b) => a.first.localeCompare(b.first))
      .map((c) => {
        const facts = c.eps.flatMap((e) => byEp.get(e) ?? []);
        return { ...c, facts, risks: facts.filter((f) => RISK[f.predicate]) };
      });
  }, [ws]);

  const numbers = useMemo(
    () =>
      ws.facts
        .filter((f) => f.predicate === "phone_number")
        .sort((a, b) => a.valid_from.localeCompare(b.valid_from)),
    [ws.facts],
  );
  const flags = useMemo(() => ws.facts.filter((f) => RISK[f.predicate]).sort((a, b) => a.valid_from.localeCompare(b.valid_from)), [ws.facts]);
  const assessment = ws.facts.find((f) => f.predicate === "assessed_as" && f.status === "active");
  const changed = ws.facts.filter((f) => f.superseded_by.length > 0);
  const untrusted = ws.facts.filter((f) => f.trust === 1 && f.status === "active").length;

  if (!ws.facts.length) return <EmptyState title="No Scam Shield data in this namespace">Seed it with <code className="font-mono">make demo-seed</code>.</EmptyState>;

  const kpis = [
    { label: "Cases", value: cases.length, hint: "conversations" },
    { label: "Risk flags", value: flags.length, hint: "from stored facts", tone: "text-danger" },
    { label: "Story changes", value: changed.length, hint: "superseded facts", tone: "text-warn" },
    { label: "Untrusted facts", value: untrusted, hint: "of " + ws.stats.facts_active + " current" },
  ];

  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto max-w-6xl space-y-4 p-4 sm:p-6">
        <header className="flex flex-wrap items-end gap-4">
          <div>
            <p className="font-mono text-[11px] tracking-widest text-faint uppercase">Scam Shield · {ws.namespace}</p>
            <h1 className="mt-1 text-2xl font-semibold tracking-tight text-fg-strong">Caller risk dashboard</h1>
            <p className="mt-1 text-sm text-muted">
              Synthetic three-day fraud call ({shortDate(ws.stats.first_occurred_at)} to {shortDate(ws.stats.last_occurred_at)}). Every row links to the turn it came from.
            </p>
          </div>
          {assessment && (
            <div className="ml-auto flex items-center gap-3 rounded-card border border-danger/40 bg-danger/10 px-4 py-3">
              <AlertOctagon className="size-5 text-danger" />
              <div>
                <p className="text-[13px] font-semibold text-danger">User assessment: {assessment.object}</p>
                <p className="text-[11px] text-muted">
                  {TRUST_LABEL[assessment.trust]} · <IdChip id={assessment.episode_id} onOpen={openId} />
                </p>
              </div>
            </div>
          )}
        </header>

        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          {kpis.map((k, i) => (
            <motion.div key={k.label} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.2, delay: i * 0.04 }} className="rounded-card border border-line bg-panel p-4">
              <p className="text-[11px] tracking-wider text-faint uppercase">{k.label}</p>
              <p className={cx("mt-1 font-mono text-3xl font-semibold text-fg-strong tabular-nums", k.tone)}>{k.value}</p>
              <p className="text-[11px] text-muted">{k.hint}</p>
            </motion.div>
          ))}
        </div>

        <div className="grid gap-4 lg:grid-cols-[1.3fr_1fr]">
          <Card title="Cases" icon={<ShieldAlert className="size-4" />}>
            <ul className="space-y-3">
              {cases.map((c) => (
                <li key={c.id} className="rounded-control border border-line bg-deep/40 p-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-[13px] text-fg-strong">{c.id}</span>
                    <Badge>{c.turns} turns</Badge>
                    <Badge>{[...c.speakers].join(", ")}</Badge>
                    {c.risks.length > 0 ? <Badge tone="danger">{c.risks.length} risk flags</Badge> : <Badge tone="ok">no risk flags</Badge>}
                    <span className="ml-auto text-[11px] text-faint">{dateTime(c.first)}</span>
                  </div>
                  {c.facts.length > 0 && (
                    <ul className="mt-2 space-y-1">
                      {c.facts.slice(0, 6).map((f) => (
                        <li key={f.id} className="flex items-start gap-2 text-[12px]">
                          <span className={cx("mt-1.5 size-1.5 shrink-0 rounded-full", f.status === "active" ? (RISK[f.predicate]?.tone === "danger" ? "bg-danger" : "bg-warn") : "bg-node-superseded")} />
                          <span className={cx("min-w-0 flex-1", f.status !== "active" && "text-faint line-through")}>{f.text}</span>
                          <IdChip id={f.episode_id} onOpen={openId} />
                        </li>
                      ))}
                    </ul>
                  )}
                </li>
              ))}
            </ul>
          </Card>

          <div className="space-y-4">
            <Card title="Caller numbers" icon={<Phone className="size-4" />}>
              {numbers.length ? (
                <table className="w-full text-[13px]">
                  <caption className="sr-only">Phone numbers the caller used</caption>
                  <thead>
                    <tr className="text-left text-[11px] tracking-wider text-faint uppercase">
                      <th className="pb-2 font-normal">Number</th>
                      <th className="pb-2 font-normal">Status</th>
                      <th className="pb-2 text-right font-normal">Source</th>
                    </tr>
                  </thead>
                  <tbody>
                    {numbers.map((f) => (
                      <tr key={f.id} className="border-t border-line">
                        <td className="py-2">
                          <button className={cx("font-mono", f.status === "active" ? "text-fg-strong hover:text-accent-soft" : "text-faint line-through")} onClick={() => f.object_id && openId(f.object_id)}>
                            {f.object}
                          </button>
                          <p className="text-[10px] text-faint">
                            {shortDate(f.valid_from)} → {f.valid_to ? shortDate(f.valid_to) : "now"}
                          </p>
                        </td>
                        <td className="py-2">{f.status === "active" ? <Badge tone="danger">current</Badge> : <Badge>superseded</Badge>}</td>
                        <td className="py-2 text-right">
                          <IdChip id={f.episode_id} onOpen={openId} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              ) : (
                <p className="text-[13px] text-faint">No phone numbers stored.</p>
              )}
            </Card>

            <Card title="Guardrail events" icon={<ShieldCheck className="size-4" />}>
              <ul className="space-y-2">
                {ws.guard_probes.map((p) => {
                  const blocked = p.status === "blocked" || p.abstain_reason === "guardrail";
                  return (
                    <li key={p.label} className="rounded-control border border-line bg-deep/40 p-2.5 text-[12px]">
                      <div className="flex items-center gap-2">
                        <Badge tone={blocked ? "danger" : "warn"}>{blocked ? "blocked" : "flagged"}</Badge>
                        <span className="text-[10px] text-faint uppercase">{p.kind === "ask" ? "question" : p.source_type}</span>
                      </div>
                      <p className="mt-1.5 truncate text-fg" title={p.label}>
                        {p.label}
                      </p>
                      <p className="mt-0.5 text-muted">{p.blocked_reason ?? p.answer}</p>
                      {p.flags && p.flags.length > 0 && <p className="mt-1 font-mono text-[10px] text-faint">{p.flags.join(" · ")}</p>}
                    </li>
                  );
                })}
              </ul>
              <p className="mt-3 text-[11px] text-faint">Outcomes of the real guardrails, recorded in a throwaway store when the snapshot was exported.</p>
            </Card>
          </div>
        </div>

        <Card title="Risk flags over time" icon={<AlertOctagon className="size-4" />}>
          <ol className="relative ml-2 space-y-3 border-l border-line pl-5">
            {flags.map((f) => {
              const r = RISK[f.predicate];
              const Icon = r?.icon ?? Ban;
              return (
                <li key={f.id} className="relative">
                  <span className={cx("absolute top-1 -left-[27px] inline-flex size-3.5 items-center justify-center rounded-full border-2 border-panel", f.status === "active" ? (r?.tone === "danger" ? "bg-danger" : "bg-warn") : "bg-node-superseded")} />
                  <div className="flex flex-wrap items-center gap-2 text-[13px]">
                    <Icon className={cx("size-3.5", r?.tone === "danger" ? "text-danger" : "text-warn")} />
                    <span className="font-medium text-fg">{r?.label}</span>
                    <span className={cx("text-muted", f.status !== "active" && "line-through")}>{f.object}</span>
                    {f.status !== "active" && <Badge>superseded</Badge>}
                    <span className="ml-auto text-[11px] text-faint">{dateTime(f.valid_from)}</span>
                    <IdChip id={f.episode_id} onOpen={openId} />
                  </div>
                </li>
              );
            })}
          </ol>
          <p className="mt-4 text-[11px] text-faint">
            Flags are stored facts grouped by predicate ({Object.keys(RISK).join(", ")}). There is no hidden risk score. {d.entitiesById.size} entities in this namespace.
          </p>
        </Card>
      </div>
    </div>
  );
}
