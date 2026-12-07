import { ExternalLink } from "lucide-react";
import { cx } from "../lib/cx";
import { Reveal, SectionHeading } from "./Reveal";
import { BY_TYPE, GUARDRAILS, HEADLINE, PAIRED, REDTEAM_URL, RESULTS_URL } from "./content";

function CiBar({ acc, lo, hi, highlight }: { acc: number; lo: number; hi: number; highlight?: boolean }) {
  return (
    <div className="relative h-8 w-full" role="img" aria-label={`${acc}% accuracy, 95% CI ${lo} to ${hi}`}>
      <div className="absolute inset-x-0 top-1/2 h-px bg-line" />
      {[0, 25, 50, 75, 100].map((t) => (
        <span key={t} className="absolute top-1/2 h-2 w-px -translate-y-1/2 bg-line-strong" style={{ left: `${t}%` }} />
      ))}
      <div
        className={cx("absolute top-1/2 h-2 -translate-y-1/2 rounded-full", highlight ? "bg-accent/40" : "bg-line-strong")}
        style={{ left: `${lo}%`, width: `${hi - lo}%` }}
      />
      <div
        className={cx("absolute top-1/2 size-3.5 -translate-x-1/2 -translate-y-1/2 rounded-full border-2", highlight ? "border-accent-soft bg-accent shadow-glow" : "border-muted bg-panel")}
        style={{ left: `${acc}%` }}
      />
    </div>
  );
}

export function Benchmarks() {
  return (
    <section id="benchmarks" className="scroll-mt-24 border-t border-line bg-deep/40 py-24">
      <div className="mx-auto max-w-6xl px-4">
        <SectionHeading eyebrow="Benchmarks" title="Level with RAG. Clearly above files alone.">
          70 questions (40 LongMemEval-S haystacks plus Scam Shield). One answerer (Qwen2.5-7B), one prompt and one evidence
          budget for every system, and a judge from a different model family. Local numbers, not comparable to published
          leaderboards.
        </SectionHeading>

        <Reveal>
          <div className="overflow-hidden rounded-card border border-line bg-panel">
            <div className="grid grid-cols-[96px_1fr_64px] items-center gap-4 border-b border-line px-5 py-3 text-[11px] tracking-wider text-faint uppercase sm:grid-cols-[140px_1fr_170px_80px]">
              <span>System</span>
              <span>Accuracy · 95% CI</span>
              <span className="text-right">Acc.</span>
              <span className="hidden text-right sm:block">Cited</span>
            </div>
            {HEADLINE.map((r) => (
              <div key={r.name} className={cx("grid grid-cols-[96px_1fr_64px] items-center gap-4 px-5 py-3 sm:grid-cols-[140px_1fr_170px_80px]", r.highlight && "bg-accent/5")}>
                <span className={cx("text-sm font-medium", r.highlight ? "text-accent-soft" : "text-fg")}>{r.name}</span>
                <CiBar acc={r.acc} lo={r.lo} hi={r.hi} highlight={r.highlight} />
                <span className="text-right font-mono text-sm whitespace-nowrap text-fg-strong tabular-nums">
                  {r.acc.toFixed(1)}
                  <span className="hidden text-[11px] text-faint sm:inline"> [{r.lo}, {r.hi}]</span>
                </span>
                <span className="hidden text-right font-mono text-xs text-muted tabular-nums sm:block">{r.cited}</span>
              </div>
            ))}
            <p className="border-t border-line px-5 py-3 text-xs text-muted">
              Engram − RAG = <span className="font-mono text-fg">{PAIRED.diff}</span> points, paired CI{" "}
              <span className="font-mono">[{PAIRED.lo}, {PAIRED.hi}]</span>. The CI contains 0, so this is no win either way. Without
              masked-id credit it is <span className="font-mono text-fg">+{PAIRED.noMaskedDiff}</span>{" "}
              <span className="font-mono">[{PAIRED.noMaskedLo}, {PAIRED.noMaskedHi}]</span>. Citations resolve 100% for all three.
            </p>
          </div>
        </Reveal>

        <div className="mt-6 grid gap-4 md:grid-cols-2">
          <Reveal>
            <div className="h-full rounded-card border border-line bg-panel p-5">
              <h3 className="text-sm font-semibold text-fg-strong">Where Engram loses</h3>
              <table className="mt-3 w-full text-[13px]">
                <caption className="sr-only">Accuracy by question type</caption>
                <thead>
                  <tr className="text-left text-[11px] tracking-wider text-faint uppercase">
                    <th className="py-1 font-normal">Type</th>
                    <th className="py-1 text-right font-normal">n</th>
                    <th className="py-1 text-right font-normal">OKF</th>
                    <th className="py-1 text-right font-normal">RAG</th>
                    <th className="py-1 text-right font-normal">Engram</th>
                  </tr>
                </thead>
                <tbody className="font-mono tabular-nums">
                  {BY_TYPE.map((r) => (
                    <tr key={r.type} className="border-t border-line">
                      <td className="py-1.5 font-sans text-fg">{r.type}</td>
                      <td className="py-1.5 text-right text-faint">{r.n}</td>
                      <td className="py-1.5 text-right text-muted">{r.okf}</td>
                      <td className={cx("py-1.5 text-right", r.rag > r.engram ? "text-fg-strong" : "text-muted")}>{r.rag}</td>
                      <td className={cx("py-1.5 text-right", r.engram > r.rag ? "text-accent-soft" : r.engram < r.rag ? "text-warn" : "text-muted")}>{r.engram}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <p className="mt-3 text-xs leading-relaxed text-muted">
                Engram trails RAG on knowledge-update and temporal-reasoning and leads only on multi-session. Every per-type
                difference sits inside its CI at this sample size, so read these as directions, not findings.
              </p>
            </div>
          </Reveal>
          <Reveal delay={0.05}>
            <div className="h-full rounded-card border border-line bg-panel p-5">
              <h3 className="text-sm font-semibold text-fg-strong">Guardrails on attacks they never saw</h3>
              <div className="mt-4 space-y-4">
                {GUARDRAILS.map((g) => (
                  <div key={g.set}>
                    <div className="flex items-baseline justify-between gap-4 text-[13px]">
                      <span className="text-fg">{g.set}</span>
                      <span className="font-mono text-fg-strong tabular-nums">{g.rate}%</span>
                    </div>
                    <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-raised">
                      <div className={cx("h-full rounded-full", g.rate >= 80 ? "bg-accent-soft" : "bg-warn")} style={{ width: `${g.rate}%` }} />
                    </div>
                  </div>
                ))}
              </div>
              <p className="mt-4 text-xs leading-relaxed text-muted">
                Share of attacks blocked or flagged; no benign inputs were blocked in either set. <span className="text-warn">The 90% target is not met</span>: regex rules overfit
                to phrasing. Untrusted text that gets through still can't overwrite trusted facts (trust gate), and it is
                shown with a warning.
              </p>
            </div>
          </Reveal>
        </div>
        <div className="mt-6 flex flex-wrap justify-center gap-4 text-sm">
          <a href={RESULTS_URL} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 text-accent-soft hover:text-fg">
            eval/results/summary.md <ExternalLink className="size-3.5" />
          </a>
          <a href={REDTEAM_URL} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 text-accent-soft hover:text-fg">
            eval/results/redteam.md <ExternalLink className="size-3.5" />
          </a>
        </div>
      </div>
    </section>
  );
}
