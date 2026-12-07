import { useMemo, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { AnimatePresence, motion } from "framer-motion";
import { ArrowRight, CornerDownLeft, ShieldX } from "lucide-react";
import { AnswerText } from "../components/AnswerText";
import { MiniGraph } from "../components/MiniGraph";
import { Badge, Skeleton } from "../components/ui";
import { cachedQuestions } from "../lib/data";
import { isAbstention, normQ } from "../lib/text";
import type { AskResult, Snapshot } from "../lib/types";
import { cx } from "../lib/cx";
import { Reveal, Section, SectionHeading } from "./Reveal";

type Shown =
  | { kind: "answer"; q: string; r: AskResult; model: string }
  | { kind: "blocked"; q: string; answer: string }
  | { kind: "miss"; q: string };

const chip = "rounded-chip border px-3 py-2 text-left text-sm transition-soft";

export function DemoBlock({ snap }: { snap: Snapshot | null }) {
  const [q, setQ] = useState("");
  const [shown, setShown] = useState<Shown | null>(null);
  const [cite, setCite] = useState<string | null>(null);
  const questions = snap ? cachedQuestions(snap) : [];
  const attack = snap?.guard_probes.find((p) => p.kind === "ask");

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
    const hit = snap.cached_answers[`${snap.namespace}|${normQ(question)}|now`];
    if (hit) return setShown({ kind: "answer", q: question, r: hit.engram, model: hit.generated_by });
    if (attack && normQ(attack.label) === normQ(question)) return setShown({ kind: "blocked", q: question, answer: attack.answer ?? "" });
    setShown({ kind: "miss", q: question });
  };
  const submit = (e: FormEvent) => {
    e.preventDefault();
    run(q);
  };

  return (
    <Section id="demo">
      <SectionHeading label="Try it" title="Ask the Scam Shield memory.">
        These are real answers from qwen2.5-7b-instruct, saved earlier so this page needs no model. Select a citation to see its source in the
        graph.
      </SectionHeading>
      <Reveal className="grid-12 gap-y-6">
        <div className="col-span-12 overflow-hidden rounded-card border border-line bg-base lg:col-span-7">
          <div className="flex h-10 items-center border-b border-line px-4 font-mono text-xs text-faint">scamshield / graph · citations highlighted</div>
          <div className="relative h-[320px] md:h-[480px]">
            {snap ? <MiniGraph data={snap.graph} highlight={highlight} className="absolute inset-0" label="Scam Shield graph with the cited nodes highlighted" /> : <Skeleton className="m-6 h-[calc(100%-3rem)]" />}
          </div>
        </div>
        <div className="col-span-12 flex flex-col lg:col-span-5">
          <form onSubmit={submit} className="flex items-center gap-2 rounded-control border border-line-strong bg-base px-3 transition-soft focus-within:border-fg-strong">
            <label htmlFor="demo-q" className="sr-only">
              Question
            </label>
            <input
              id="demo-q"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Ask about the caller"
              className="h-11 min-w-0 flex-1 bg-transparent text-sm text-fg-strong placeholder:text-faint focus:outline-none"
            />
            <button type="submit" aria-label="Ask" className="rounded-control p-2 text-muted transition-soft hover:bg-hover hover:text-fg-strong">
              <CornerDownLeft className="size-4" />
            </button>
          </form>
          <ul className="mt-4 flex flex-col gap-2">
            {questions.map((x) => (
              <li key={x}>
                <button onClick={() => run(x)} className={cx(chip, "w-full", shown?.q === x ? "border-fg-strong text-fg-strong" : "border-line text-muted hover:border-line-strong hover:text-fg-strong")}>
                  {x}
                </button>
              </li>
            ))}
            {attack && (
              <li>
                <button onClick={() => run(attack.label)} className={cx(chip, "w-full border-line text-muted hover:border-danger/60 hover:text-danger")}>
                  Try a prompt injection
                </button>
              </li>
            )}
          </ul>
          <div className="mt-6 min-h-40 flex-1 border-t border-line pt-6" aria-live="polite">
            <AnimatePresence mode="wait">
              {shown ? (
                <motion.div key={shown.q + shown.kind} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.2 }}>
                  {shown.kind === "answer" && (
                    <>
                      {isAbstention(shown.r.answer, shown.r.abstained) && (
                        <Badge tone="warn" className="mb-3">
                          Not enough evidence
                        </Badge>
                      )}
                      <p className="text-sm whitespace-pre-line text-fg">
                        <AnswerText text={shown.r.answer} onCite={(id) => setCite((c) => (c === id ? null : id))} activeId={cite} />
                      </p>
                      <p className="mt-4 font-mono text-xs text-faint">
                        cached · {shown.model} · {shown.r.citations.length} citations
                      </p>
                    </>
                  )}
                  {shown.kind === "blocked" && (
                    <div className="border-l border-danger pl-4">
                      <p className="flex items-center gap-2 text-sm font-semibold text-danger">
                        <ShieldX className="size-4" /> Blocked by the read-path guardrail
                      </p>
                      <p className="mt-2 text-sm text-fg">{shown.answer}</p>
                    </div>
                  )}
                  {shown.kind === "miss" && (
                    <p className="text-sm text-muted">This page only replays saved answers, so it can't answer new questions. Pick one above, or run Engram locally to ask anything.</p>
                  )}
                </motion.div>
              ) : (
                <p className="text-sm text-faint">Pick a question to see a cited answer.</p>
              )}
            </AnimatePresence>
          </div>
          <Link to="/app" className="mt-6 inline-flex items-center gap-2 self-start text-sm text-fg-strong underline-offset-4 hover:underline">
            Open the full app <ArrowRight className="size-4" />
          </Link>
        </div>
      </Reveal>
    </Section>
  );
}
