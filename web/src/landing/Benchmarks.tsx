import { ArrowUpRight } from "lucide-react";
import { cx } from "../lib/cx";
import { Reveal, Section, SectionHeading } from "./Reveal";
import { BY_TYPE, GUARDRAILS, HEADLINE, PAIRED, REDTEAM_URL, RESULTS_URL } from "./content";

const BAR: Record<string, string> = {
  Engram: "bg-chart-engram",
  "RAG-only": "bg-chart-rag",
  "OKF-only": "bg-chart-okf",
};
const INK: Record<string, string> = {
  Engram: "text-chart-engram-ink",
  "RAG-only": "text-chart-rag-ink",
  "OKF-only": "text-chart-okf-ink",
};
const ORDER = ["Engram", "RAG-only", "OKF-only"];

/** Horizontal bars on a 0–100 axis, 95% CI as a whisker, value written on the bar. */
function AccuracyChart() {
  const rows = [...HEADLINE].sort((a, b) => ORDER.indexOf(a.name) - ORDER.indexOf(b.name));
  return (
    <figure className="rounded-card border border-line p-6 md:p-8">
      <figcaption className="text-sm text-muted">Accuracy, 70 questions, 95% bootstrap CI</figcaption>
      <div className="mt-8 space-y-6" role="list">
        {rows.map((r) => (
          <div key={r.name} role="listitem" aria-label={`${r.name}: ${r.acc}% accuracy, 95% CI ${r.lo} to ${r.hi}`}>
            <p className={cx("mb-2 text-sm", r.highlight ? "font-semibold text-fg-strong" : "text-muted")}>{r.name}</p>
            <div className="relative h-8">
              <div className="absolute inset-0 rounded-chip bg-raised" />
              <div className={cx("absolute inset-y-0 left-0 rounded-chip", BAR[r.name])} style={{ width: `${r.acc}%` }} />
              {/* value label, placed on the bar */}
              <span
                className={cx(
                  "absolute top-1/2 -translate-y-1/2 font-mono text-sm tabular-nums",
                  r.acc > 20 ? "pr-3" : "pl-3",
                  r.acc > 20 ? INK[r.name] : "text-fg-strong",
                )}
                style={r.acc > 20 ? { right: `${100 - r.acc}%` } : { left: `${r.acc}%` }}
              >
                {r.acc.toFixed(1)}
              </span>
              {/* CI whisker */}
              <div className="absolute top-full mt-1 h-2 border-x border-faint" style={{ left: `${r.lo}%`, width: `${r.hi - r.lo}%` }} aria-hidden>
                <div className="absolute top-1/2 h-px w-full bg-faint" />
              </div>
            </div>
          </div>
        ))}
      </div>
      <div className="mt-8 flex justify-between font-mono text-xs text-faint" aria-hidden>
        {[0, 25, 50, 75, 100].map((t) => (
          <span key={t}>{t}</span>
        ))}
      </div>
    </figure>
  );
}

const th = "py-3 pr-4 text-left text-xs font-normal text-faint";
const td = "py-3 pr-4 font-mono text-sm tabular-nums";

export function Benchmarks() {
  return (
    <Section id="benchmarks">
      <SectionHeading label="Benchmarks" title="Level with RAG. Clearly above files alone.">
        70 questions (40 LongMemEval-S haystacks plus Scam Shield). One answerer (Qwen2.5-7B), one prompt and one evidence budget for every
        system, and a judge from a different model family. Local numbers, not comparable to published leaderboards.
      </SectionHeading>

      <Reveal className="grid-12 gap-y-8">
        <div className="col-span-12 lg:col-span-7">
          <AccuracyChart />
        </div>
        <div className="col-span-12 lg:col-span-5">
          <table className="w-full">
            <caption className="sr-only">Headline results</caption>
            <thead className="border-b border-line">
              <tr>
                <th className={th}>System</th>
                <th className={th}>Accuracy</th>
                <th className={th}>95% CI</th>
                <th className={cx(th, "pr-0 text-right")}>Cited</th>
              </tr>
            </thead>
            <tbody>
              {HEADLINE.map((r) => (
                <tr key={r.name} className="border-b border-line">
                  <td className={cx("py-3 pr-4 text-sm", r.highlight ? "font-semibold text-fg-strong" : "text-fg")}>{r.name}</td>
                  <td className={cx(td, "text-fg-strong")}>{r.acc.toFixed(1)}</td>
                  <td className={cx(td, "text-muted")}>
                    [{r.lo}, {r.hi}]
                  </td>
                  <td className={cx(td, "pr-0 text-right text-muted")}>{r.cited}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-6 text-sm text-muted">
            Engram − RAG = <span className="font-mono text-fg-strong">{PAIRED.diff}</span> points, paired CI{" "}
            <span className="font-mono">
              [{PAIRED.lo}, {PAIRED.hi}]
            </span>
            . The CI contains 0, so this is no win either way. Without masked-id credit it is{" "}
            <span className="font-mono text-fg-strong">+{PAIRED.noMaskedDiff}</span>{" "}
            <span className="font-mono">
              [{PAIRED.noMaskedLo}, {PAIRED.noMaskedHi}]
            </span>
            . Citations resolve 100% for all three.
          </p>
        </div>
      </Reveal>

      <div className="grid-12 mt-24 gap-y-16">
        <Reveal className="col-span-12 lg:col-span-7">
          <h3 className="text-base font-semibold text-fg-strong">Where Engram loses</h3>
          <table className="mt-4 w-full">
            <caption className="sr-only">Accuracy by question type</caption>
            <thead className="border-b border-line">
              <tr>
                <th className={th}>Type</th>
                <th className={cx(th, "text-right")}>n</th>
                <th className={cx(th, "text-right")}>OKF</th>
                <th className={cx(th, "text-right")}>RAG</th>
                <th className={cx(th, "pr-0 text-right")}>Engram</th>
              </tr>
            </thead>
            <tbody>
              {BY_TYPE.map((r) => (
                <tr key={r.type} className="border-b border-line">
                  <td className="py-3 pr-4 text-sm text-fg">{r.type}</td>
                  <td className={cx(td, "text-right text-faint")}>{r.n}</td>
                  <td className={cx(td, "text-right text-muted")}>{r.okf}</td>
                  <td className={cx(td, "text-right", r.rag > r.engram ? "font-semibold text-fg-strong" : "text-muted")}>{r.rag}</td>
                  <td className={cx(td, "pr-0 text-right", r.engram > r.rag ? "font-semibold text-fg-strong" : "text-muted")}>{r.engram}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-4 text-sm text-muted">
            Engram trails RAG on knowledge-update and temporal-reasoning and leads only on multi-session. Every per-type difference sits inside its
            CI at this sample size, so read these as directions, not findings. The higher score in each row is set in bold.
          </p>
        </Reveal>
        <Reveal className="col-span-12 lg:col-span-5">
          <h3 className="text-base font-semibold text-fg-strong">Guardrails on attacks they never saw</h3>
          <div className="mt-6 space-y-6">
            {GUARDRAILS.map((g) => (
              <div key={g.set}>
                <div className="flex items-baseline justify-between gap-4">
                  <span className="text-sm text-fg">{g.set}</span>
                  <span className="font-mono text-sm text-fg-strong tabular-nums">{g.rate}%</span>
                </div>
                <div className="relative mt-2 h-2 rounded-chip bg-raised">
                  <div className="h-full rounded-chip bg-chart-engram" style={{ width: `${g.rate}%` }} />
                  <span className="absolute -top-1 -bottom-1 w-px bg-faint" style={{ left: "90%" }} title="90% target" aria-hidden />
                </div>
              </div>
            ))}
            <p className="font-mono text-xs text-faint">Vertical tick: the 90% target.</p>
          </div>
          <p className="mt-6 text-sm text-muted">
            Share of attacks blocked or flagged; no benign inputs were blocked in either set. <span className="text-warn">The 90% target is not met</span>:
            regex rules overfit to phrasing. Untrusted text that gets through still can't overwrite trusted facts (trust gate), and it is shown with a
            warning.
          </p>
        </Reveal>
      </div>

      <div className="mt-16 flex flex-wrap gap-6 text-sm">
        <a href={RESULTS_URL} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-fg-strong underline-offset-4 hover:underline">
          eval/results/summary.md <ArrowUpRight className="size-4" />
        </a>
        <a href={REDTEAM_URL} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-fg-strong underline-offset-4 hover:underline">
          eval/results/redteam.md <ArrowUpRight className="size-4" />
        </a>
      </div>
    </Section>
  );
}
