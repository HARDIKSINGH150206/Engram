import { useEffect, useRef, useState, type FormEvent } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { AlertTriangle, ArrowUp, BrainCircuit, Database, HelpCircle, Loader2, ShieldAlert, Sparkles } from "lucide-react";
import { ask, cachedQuestions, remember } from "../../lib/data";
import { isAbstention } from "../../lib/text";
import { prefersReducedMotion } from "../../lib/tokens";
import { cx } from "../../lib/cx";
import type { AskResult } from "../../lib/types";
import { useApp } from "../store";
import { AnswerText } from "../../components/AnswerText";
import { Badge } from "../../components/ui";
import { useToast } from "../../components/toast";

type Msg =
  | { id: number; role: "user"; text: string; intent: "ask" | "remember" }
  | { id: number; role: "pending" }
  | { id: number; role: "answer"; result: AskResult; source: "live" | "cached"; model: string | null }
  | { id: number; role: "blocked"; reason: string; detail: string; flags?: string[] }
  | { id: number; role: "stored"; text: string; detail: string; flags: string[] }
  | { id: number; role: "miss"; text: string; suggestions: string[] }
  | { id: number; role: "error"; text: string };

/** Reveal text word by word so cached answers read like a stream (instant with reduced motion). */
function useStream(text: string): string {
  const [n, setN] = useState(() => (prefersReducedMotion() ? text.length : 0));
  useEffect(() => {
    if (prefersReducedMotion()) return;
    const words = text.split(/(\s+)/);
    let i = 0;
    let shown = 0;
    const t = setInterval(() => {
      i += 2;
      shown = words.slice(0, i).join("").length;
      setN(shown);
      if (i >= words.length) clearInterval(t);
    }, 24);
    return () => clearInterval(t);
  }, [text]);
  return text.slice(0, n);
}

function AnswerBubble({ m }: { m: Extract<Msg, { role: "answer" }> }) {
  const { openId } = useApp();
  const shown = useStream(m.result.answer);
  const done = shown.length >= m.result.answer.length;
  const abst = isAbstention(m.result.answer, m.result.abstained);
  const valid = new Set(m.result.citations.map((c) => c.episode_id));
  return (
    <div className={cx("rounded-card border p-4", abst ? "border-warn/40 bg-warn/5" : "border-line bg-panel")}>
      {abst && (
        <p className="mb-2 flex items-center gap-2 text-[13px] font-medium text-warn">
          <HelpCircle className="size-4" /> I don't know: not enough evidence
        </p>
      )}
      <p className="text-[14px] leading-relaxed whitespace-pre-line text-fg">
        <AnswerText text={shown} onCite={openId} valid={done ? valid : undefined} />
        {!done && <span className="animate-caret ml-0.5 inline-block h-4 w-1.5 translate-y-0.5 bg-accent-soft" aria-hidden />}
      </p>
      {done && (
        <div className="mt-3 flex flex-wrap items-center gap-2 text-[11px] text-faint">
          {m.source === "cached" ? (
            <Badge tone="accent">
              <Database className="size-3" /> cached demo
            </Badge>
          ) : (
            <Badge tone="ok">live</Badge>
          )}
          {m.model && <span className="font-mono">{m.model}</span>}
          <span>· {m.result.citations.length} citations</span>
          {m.result.meter && m.result.meter.latency_ms > 0 && (
            <span className="font-mono">
              · {m.result.meter.tokens_in + m.result.meter.tokens_out} tok · {(m.result.meter.latency_ms / 1000).toFixed(1)} s
            </span>
          )}
        </div>
      )}
    </div>
  );
}

let nextId = 1;

export function AskView() {
  const { ws, dispatch } = useApp();
  const toast = useToast();
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [q, setQ] = useState("");
  const [intent, setIntent] = useState<"ask" | "remember">("ask");
  const [busy, setBusy] = useState(false);
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => {
    end.current?.scrollIntoView({ behavior: prefersReducedMotion() ? "auto" : "smooth", block: "end" });
  }, [msgs]);

  const askProbe = ws.guard_probes.find((p) => p.kind === "ask");
  const writeProbes = ws.guard_probes.filter((p) => p.kind === "write" && !p.label.endsWith(")"));
  const suggestions = intent === "ask" ? [...cachedQuestions(ws), ...(askProbe ? [askProbe.label] : [])] : writeProbes.map((p) => p.label);

  const send = async (text: string, how = intent) => {
    const t = text.trim();
    if (!t || busy) return;
    setQ("");
    setBusy(true);
    const pid = nextId++;
    setMsgs((m) => [...m, { id: nextId++, role: "user", text: t, intent: how }, { id: pid, role: "pending" }]);
    const replace = (msg: Msg) => setMsgs((m) => m.map((x) => (x.id === pid ? msg : x)));
    try {
      if (how === "ask") {
        const out = await ask(ws, t);
        if (out.kind === "answer") {
          replace({ id: pid, role: "answer", result: out.result, source: out.source, model: out.model });
          dispatch({ type: "answer", result: out.result });
        } else if (out.kind === "blocked") {
          replace({ id: pid, role: "blocked", reason: out.reason, detail: out.answer });
          toast({ title: "Question blocked", body: "The read-path guardrail refused an instruction-like question.", tone: "danger" });
        } else replace({ id: pid, role: "miss", text: t, suggestions: out.suggestions });
      } else {
        const out = await remember(ws, t);
        if (out.kind === "readonly") replace({ id: pid, role: "miss", text: t, suggestions: writeProbes.map((p) => p.label) });
        else {
          const r = out.kind === "probe" ? out.probe : out.result;
          const status = "status" in r ? r.status : "";
          const reason = r.blocked_reason ?? "";
          if (status === "blocked") {
            replace({ id: pid, role: "blocked", reason: "Write-path guardrail", detail: reason, flags: r.flags });
            toast({ title: "Not stored", body: reason, tone: "danger" });
          } else {
            replace({ id: pid, role: "stored", text: t, detail: reason || `Stored (${status}).`, flags: r.flags ?? [] });
            toast({ title: "Memory updated", body: reason || status, tone: "ok" });
          }
        }
      }
    } catch (e) {
      const msg = e instanceof Error ? e.message : String(e);
      replace({ id: pid, role: "error", text: msg });
      toast({ title: "Request failed", body: msg, tone: "danger" });
    } finally {
      setBusy(false);
    }
  };
  const submit = (e: FormEvent) => {
    e.preventDefault();
    void send(q);
  };

  return (
    <div className="flex h-full flex-col">
      <div className="min-h-0 flex-1 overflow-y-auto">
        <div className="mx-auto max-w-3xl px-4 py-8 sm:px-6" aria-live="polite">
          {msgs.length === 0 && (
            <div className="py-10 text-center">
              <span className="mx-auto mb-4 inline-flex size-12 items-center justify-center rounded-card border border-accent/40 bg-accent/10 text-accent-soft">
                <BrainCircuit className="size-6" />
              </span>
              <h1 className="text-xl font-semibold text-fg-strong">Ask the Scam Shield memory</h1>
              <p className="mx-auto mt-2 max-w-md text-sm text-muted">
                {ws.mode === "cached"
                  ? "Cached demo: real Qwen2.5-7B answers saved earlier. New questions need the API and LM Studio running."
                  : `Live: answers come from ${ws.answerModel ?? "the answerer"} through the Engram read path.`}
              </p>
            </div>
          )}
          <ul className="space-y-4">
            <AnimatePresence initial={false}>
              {msgs.map((m) => (
                <motion.li key={m.id} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.2 }}>
                  {m.role === "user" && (
                    <div className="flex justify-end">
                      <p className="max-w-[85%] rounded-card rounded-br-sm bg-accent/20 px-4 py-2.5 text-[14px] text-fg-strong">
                        {m.intent === "remember" && <span className="mr-2 font-mono text-[10px] text-accent-soft uppercase">remember</span>}
                        {m.text}
                      </p>
                    </div>
                  )}
                  {m.role === "pending" && (
                    <p role="status" className="flex items-center gap-2 text-sm text-muted">
                      <Loader2 className="size-4 animate-spin" /> Retrieving evidence…
                    </p>
                  )}
                  {m.role === "answer" && <AnswerBubble m={m} />}
                  {m.role === "blocked" && (
                    <div role="alert" className="rounded-card border border-danger/50 bg-danger/5 p-4">
                      <p className="flex items-center gap-2 text-[13px] font-semibold text-danger">
                        <ShieldAlert className="size-4" /> Blocked · {m.reason}
                      </p>
                      <p className="mt-2 text-[14px] text-fg">{m.detail}</p>
                      {m.flags && m.flags.length > 0 && (
                        <p className="mt-2 flex flex-wrap gap-1">
                          {m.flags.map((f) => (
                            <Badge key={f} tone="danger">
                              {f}
                            </Badge>
                          ))}
                        </p>
                      )}
                      <p className="mt-2 text-[11px] text-faint">Nothing was stored and the graph did not change.</p>
                    </div>
                  )}
                  {m.role === "stored" && (
                    <div className="rounded-card border border-warn/40 bg-warn/5 p-4">
                      <p className="flex items-center gap-2 text-[13px] font-semibold text-warn">
                        <AlertTriangle className="size-4" /> {m.detail}
                      </p>
                      {m.flags.length > 0 && (
                        <p className="mt-2 flex flex-wrap gap-1">
                          {m.flags.map((f) => (
                            <Badge key={f} tone="warn">
                              {f}
                            </Badge>
                          ))}
                        </p>
                      )}
                    </div>
                  )}
                  {m.role === "miss" && (
                    <div className="rounded-card border border-line bg-panel p-4 text-[13px] text-muted">
                      <p className="flex items-center gap-2 font-medium text-fg">
                        <Database className="size-4 text-accent-soft" /> Not in the cached demo
                      </p>
                      <p className="mt-1">
                        Offline mode only replays answers that a real model produced earlier. Start <code className="font-mono text-accent-soft">make api</code> with LM
                        Studio running to ask anything. Try one of these:
                      </p>
                      <div className="mt-3 flex flex-wrap gap-2">
                        {m.suggestions.map((s) => (
                          <button key={s} onClick={() => void send(s)} className="rounded-full border border-line-strong px-3 py-1 text-xs text-fg hover:border-accent/60">
                            {s}
                          </button>
                        ))}
                      </div>
                    </div>
                  )}
                  {m.role === "error" && (
                    <div role="alert" className="rounded-card border border-danger/40 bg-panel p-4 text-[13px]">
                      <p className="font-medium text-danger">Something went wrong</p>
                      <p className="mt-1 font-mono text-xs text-muted">{m.text}</p>
                    </div>
                  )}
                </motion.li>
              ))}
            </AnimatePresence>
          </ul>
          <div ref={end} />
        </div>
      </div>
      <div className="border-t border-line bg-deep/60 p-3 sm:p-4">
        <div className="mx-auto max-w-3xl">
          <div className="mb-2 flex gap-2 overflow-x-auto pb-1">
            {suggestions.map((s) => (
              <button
                key={s}
                disabled={busy}
                onClick={() => void send(s)}
                className={cx(
                  "shrink-0 rounded-full border px-3 py-1 text-xs transition-soft disabled:opacity-50",
                  s === askProbe?.label || intent === "remember" ? "border-danger/30 text-danger/90 hover:border-danger/60" : "border-line text-muted hover:border-accent/60 hover:text-fg",
                )}
              >
                {s.length > 60 ? s.slice(0, 57) + "…" : s}
              </button>
            ))}
          </div>
          <form onSubmit={submit} className="flex items-end gap-2 rounded-card border border-line-strong bg-panel p-2 focus-within:border-accent-soft">
            <div role="radiogroup" aria-label="Mode" className="flex shrink-0 rounded-control bg-deep p-0.5">
              {(["ask", "remember"] as const).map((v) => (
                <button
                  type="button"
                  role="radio"
                  aria-checked={intent === v}
                  key={v}
                  onClick={() => setIntent(v)}
                  className={cx("rounded-[6px] px-2.5 py-1.5 text-xs capitalize transition-soft", intent === v ? "bg-raised text-fg" : "text-muted hover:text-fg")}
                >
                  {v}
                </button>
              ))}
            </div>
            <label htmlFor="ask-input" className="sr-only">
              {intent === "ask" ? "Question" : "Something to remember"}
            </label>
            <textarea
              id="ask-input"
              rows={1}
              value={q}
              onChange={(e) => setQ(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  void send(q);
                }
              }}
              placeholder={intent === "ask" ? "Ask about the caller…" : "Tell Engram something to remember…"}
              className="max-h-40 min-h-9 min-w-0 flex-1 resize-none bg-transparent px-1 py-2 text-[14px] text-fg placeholder:text-faint focus:outline-none"
            />
            <button type="submit" aria-label="Send" disabled={busy || !q.trim()} className="inline-flex size-9 shrink-0 items-center justify-center rounded-control bg-accent text-accent-ink transition-soft hover:brightness-110 disabled:opacity-40">
              {busy ? <Loader2 className="size-4 animate-spin" /> : intent === "ask" ? <ArrowUp className="size-4" /> : <Sparkles className="size-4" />}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}
