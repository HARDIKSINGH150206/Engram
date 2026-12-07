import { useEffect, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { Brain, Database, MessageSquareQuote } from "lucide-react";
import { IdChip } from "../components/ui";
import { cx } from "../lib/cx";
import { prefersReducedMotion } from "../lib/tokens";
import { SectionHeading } from "./Reveal";

const STEPS = [
  {
    n: "01",
    title: "Extract",
    icon: Brain,
    body: "Each turn passes the guardrails (secrets blocked, PII redacted, instructions stripped), then a fine-tuned 1.5B extractor turns it into schema-checked facts.",
    demo: (
      <div className="space-y-2 font-mono text-[12px]">
        <p className="text-muted">“I am Inspector Vikram Singh from the Cyber Cell…”</p>
        <p className="text-accent-soft">→ claims_name: Inspector Vikram Singh</p>
        <p className="text-accent-soft">→ claims_affiliation: Cyber Cell</p>
        <p className="text-faint">trust: untrusted (channel: chat_other)</p>
      </div>
    ),
  },
  {
    n: "02",
    title: "Remember",
    icon: Database,
    body: "Entity resolution, then supersession: a changed fact closes the old one instead of sitting next to it. One SQLite transaction, then OKF files and indexes.",
    demo: (
      <div className="space-y-2 text-[13px]">
        <p>
          <span className="text-faint line-through">Kaveri National Bank</span> <span className="text-accent-soft">→</span>{" "}
          <span className="text-fg-strong">Cyber Cell</span>
        </p>
        <p className="font-mono text-[11px] text-faint">valid_to = 2026-11-03 04:00 UTC · SUPERSEDES</p>
      </div>
    ),
  },
  {
    n: "03",
    title: "Answer with citations",
    icon: MessageSquareQuote,
    body: "Graph walk over the facts valid at the time asked, rerank, answer. Every cited id must resolve and be in the evidence, or Engram says it doesn't know.",
    demo: (
      <p className="text-[13px] leading-relaxed">
        The caller now says he is from the Cyber Cell <IdChip id="ep_814883816a9b626a" />.
      </p>
    ),
  },
];

export function HowItWorks() {
  const [active, setActive] = useState(0);
  const [paused, setPaused] = useState(false);
  useEffect(() => {
    if (paused || prefersReducedMotion()) return;
    const t = setInterval(() => setActive((a) => (a + 1) % STEPS.length), 3500);
    return () => clearInterval(t);
  }, [paused]);
  const step = STEPS[active] ?? STEPS[0]!;
  return (
    <section id="how" className="scroll-mt-24 border-t border-line bg-deep/40 py-24">
      <div className="mx-auto max-w-6xl px-4">
        <SectionHeading eyebrow="How it works" title="Three steps, all on your machine" />
        <div className="grid gap-6 md:grid-cols-[1fr_1.1fr]" onMouseEnter={() => setPaused(true)} onMouseLeave={() => setPaused(false)}>
          <ol className="space-y-3">
            {STEPS.map((s, i) => (
              <li key={s.n}>
                <button
                  onClick={() => setActive(i)}
                  aria-current={i === active}
                  className={cx(
                    "relative w-full overflow-hidden rounded-card border p-5 text-left transition-soft",
                    i === active ? "border-accent/60 bg-panel shadow-glow" : "border-line bg-panel/40 hover:border-line-strong",
                  )}
                >
                  <div className="flex items-center gap-3">
                    <span className="font-mono text-xs text-accent-soft">{s.n}</span>
                    <s.icon className="size-4 text-muted" aria-hidden />
                    <span className="font-semibold text-fg-strong">{s.title}</span>
                  </div>
                  <p className="mt-2 text-sm leading-relaxed text-muted">{s.body}</p>
                  {i === active && !paused && (
                    <motion.span
                      key={`bar-${active}`}
                      className="absolute bottom-0 left-0 h-0.5 bg-accent-soft"
                      initial={{ width: "0%" }}
                      animate={{ width: "100%" }}
                      transition={{ duration: 3.5, ease: "linear" }}
                    />
                  )}
                </button>
              </li>
            ))}
          </ol>
          <div className="relative min-h-64 overflow-hidden rounded-card border border-line bg-base p-6">
            <div aria-hidden className="bg-grid absolute inset-0 opacity-50" />
            <AnimatePresence mode="wait">
              <motion.div
                key={step.n}
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -10 }}
                transition={{ duration: 0.2 }}
                className="relative"
              >
                <p className="mb-4 font-mono text-[11px] tracking-widest text-faint uppercase">
                  step {step.n} · {step.title}
                </p>
                <div className="rounded-card border border-line-strong bg-panel p-5">{step.demo}</div>
              </motion.div>
            </AnimatePresence>
          </div>
        </div>
      </div>
    </section>
  );
}
