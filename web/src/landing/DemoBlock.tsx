import { useMemo, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { AnimatePresence, motion } from "framer-motion";
import { ArrowRight, CornerDownLeft, ShieldAlert } from "lucide-react";
import { AnswerText } from "../components/AnswerText";
import { MiniGraph } from "../components/MiniGraph";
import { Badge, Skeleton } from "../components/ui";
import { cachedQuestions } from "../lib/data";
import { isAbstention, normQ } from "../lib/text";
import type { AskResult, Snapshot } from "../lib/types";
import { Reveal, SectionHeading } from "./Reveal";

type Shown =
  | { kind: "answer"; q: string; r: AskResult; model: string }
  | { kind: "blocked"; q: string; answer: string }
  | { kind: "miss"; q: string };

export function DemoBlock({ snap }: { snap: Snapshot | null }) {
  const [q, setQ] = useState("");
  const [shown, setShown] = useState<Shown | null>(null);
  const [cite, setCite] = useState<string | null>(null);
  const questions = snap ? cachedQuestions(snap) : [];
  const attack = snap?.guard_probes.find((p) => p.kind === "ask");

  const graph = useMemo(() => {
    if (!snap) return null;
    return snap.graph;
  }, [snap]);

  const highlight = useMemo(() => {
    if (!snap || !shown || shown.kind !== "answer") return undefined;
    const facts = new Map(snap.facts.map((f) => [f.id, f]));
    const expand = (c: { episode_id: string; fact_ids: string[] }) => [
      c.episode_id,
      ...c.fact_ids.flatMap((id) => [id, facts.get(id)?.subject_id ?? "", facts.get(id)?.object_id ?? ""]),
    ];
    const chosen = cite ? shown.r.citations.filter((x) => x.episode_id === cite) : shown.r.citations;
    return new Set(chosen.flatMap(expand).filter(Boolean));
  }, [snap, shown, cite]);

  const run = (question: string) => {
    if (!snap || !question.trim()) return;
    setCite(null);
    setQ(question);
    const key = `${snap.namespace}|${normQ(question)}|now`;
    const hit = snap.cached_answers[key];
    if (hit) return setShown({ kind: "answer", q: question, r: hit.engram, model: hit.generated_by });
    if (attack && normQ(attack.label) === normQ(question)) return setShown({ kind: "blocked", q: question, answer: attack.answer ?? "" });
    setShown({ kind: "miss", q: question });
  };
  const submit = (e: FormEvent) => {
    e.preventDefault();
    run(q);
  };

  return (
    <section id="demo" className="mx-auto max-w-6xl scroll-mt-24 px-4 py-24">
      <SectionHeading eyebrow="Try it" title="Ask the Scam Shield memory">
        These are real answers from Qwen2.5-7B, cached so this page needs no model. Click a citation to light up its
        source in the graph.
      </SectionHeading>
      <Reveal>
        <div className="grid overflow-hidden rounded-card border border-line-strong bg-base md:grid-cols-[1.1fr_1fr]">
          <div className="relative h-[320px] border-b border-line md:h-auto md:min-h-[460px] md:border-r md:border-b-0">
            {graph ? <MiniGraph data={graph} highlight={highlight} showLabels className="absolute inset-0" label="Scam Shield graph, citations highlighted" /> : <Skeleton className="m-6 h-[calc(100%-3rem)]" />}
          </div>
          <div className="flex flex-col p-5">
            <form onSubmit={submit} className="flex items-center gap-2 rounded-control border border-line-strong bg-panel px-3 focus-within:border-accent-soft">
              <label htmlFor="demo-q" className="sr-only">
                Question
              </label>
              <input
                id="demo-q"
                value={q}
                onChange={(e) => setQ(e.target.value)}
                placeholder="Ask about the caller…"
                className="h-11 min-w-0 flex-1 bg-transparent text-sm text-fg placeholder:text-faint focus:outline-none"
              />
              <button type="submit" aria-label="Ask" className="rounded p-1.5 text-muted hover:text-fg">
                <CornerDownLeft className="size-4" />
              </button>
            </form>
            <div className="mt-3 flex flex-wrap gap-2">
              {questions.map((x) => (
                <button key={x} onClick={() => run(x)} className="rounded-full border border-line bg-panel px-3 py-1 text-left text-xs text-muted transition-soft hover:border-accent/60 hover:text-fg">
                  {x}
                </button>
              ))}
              {attack && (
                <button onClick={() => run(attack.label)} className="rounded-full border border-danger/30 bg-danger/5 px-3 py-1 text-left text-xs text-danger/90 transition-soft hover:border-danger/60">
                  Try an injection
                </button>
              )}
            </div>
            <div className="mt-5 min-h-48 flex-1" aria-live="polite">
              <AnimatePresence mode="wait">
                {shown && (
                  <motion.div key={shown.q + shown.kind} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.2 }}>
                    <p className="mb-2 text-xs text-faint">{shown.q}</p>
                    {shown.kind === "answer" && (
                      <div className={isAbstention(shown.r.answer, shown.r.abstained) ? "rounded-card border border-warn/40 bg-warn/5 p-4" : "rounded-card border border-line bg-panel p-4"}>
                        {isAbstention(shown.r.answer, shown.r.abstained) && <Badge tone="warn" className="mb-2">I don't know</Badge>}
                        <p className="text-[13px] leading-relaxed whitespace-pre-line text-fg">
                          <AnswerText text={shown.r.answer} onCite={(id) => setCite((c) => (c === id ? null : id))} activeId={cite} />
                        </p>
                        <p className="mt-3 flex flex-wrap items-center gap-2 font-mono text-[10px] text-faint">
                          <Badge tone="accent">cached demo</Badge> {shown.model} · {shown.r.citations.length} citations
                        </p>
                      </div>
                    )}
                    {shown.kind === "blocked" && (
                      <div className="rounded-card border border-danger/40 bg-danger/5 p-4">
                        <p className="flex items-center gap-2 text-sm font-medium text-danger">
                          <ShieldAlert className="size-4" /> Blocked by the read-path guardrail
                        </p>
                        <p className="mt-2 text-[13px] text-fg">{shown.answer}</p>
                      </div>
                    )}
                    {shown.kind === "miss" && (
                      <div className="rounded-card border border-line bg-panel p-4 text-[13px] text-muted">
                        This page only has cached answers, so it can't answer new questions. Pick one of the questions above, or run
                        Engram locally with LM Studio to ask anything.
                      </div>
                    )}
                  </motion.div>
                )}
              </AnimatePresence>
              {!shown && <p className="text-sm text-faint">Pick a question to see a cited answer.</p>}
            </div>
            <Link to="/app" className="mt-4 inline-flex items-center gap-1.5 self-start text-sm text-accent-soft hover:text-fg">
              Open the full app <ArrowRight className="size-3.5" />
            </Link>
          </div>
        </div>
      </Reveal>
    </section>
  );
}
