import { createContext, useCallback, useContext, useMemo, useRef, useState, type ReactNode } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { CheckCircle2, Info, ShieldAlert, X } from "lucide-react";
import { cx } from "../lib/cx";

type ToastTone = "info" | "ok" | "danger";
interface Toast {
  id: number;
  title: string;
  body?: string;
  tone: ToastTone;
}
type Push = (t: Omit<Toast, "id" | "tone"> & { tone?: ToastTone }) => void;

const Ctx = createContext<Push>(() => undefined);

// eslint-disable-next-line react-refresh/only-export-components
export const useToast = () => useContext(Ctx);

const ICON = { info: Info, ok: CheckCircle2, danger: ShieldAlert };
const TONE = { info: "text-info", ok: "text-ok", danger: "text-danger" };

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const next = useRef(1);
  const dismiss = useCallback((id: number) => setToasts((ts) => ts.filter((t) => t.id !== id)), []);
  const push = useCallback<Push>(
    (t) => {
      const id = next.current++;
      setToasts((ts) => [...ts.slice(-3), { id, tone: "info", ...t }]);
      setTimeout(() => dismiss(id), 4500);
    },
    [dismiss],
  );
  const value = useMemo(() => push, [push]);
  return (
    <Ctx.Provider value={value}>
      {children}
      <div aria-live="polite" className="pointer-events-none fixed top-3 right-4 z-[60] flex w-[min(360px,calc(100vw-2rem))] flex-col gap-2 sm:top-auto sm:bottom-12">
        <AnimatePresence initial={false}>
          {toasts.map((t) => {
            const Icon = ICON[t.tone];
            return (
              <motion.div
                key={t.id}
                layout
                initial={{ opacity: 0, y: 12, scale: 0.98 }}
                animate={{ opacity: 1, y: 0, scale: 1 }}
                exit={{ opacity: 0, y: 8, scale: 0.98 }}
                transition={{ duration: 0.2 }}
                className="pointer-events-auto flex items-start gap-3 rounded-card border border-line-strong bg-panel/95 p-3 shadow-panel backdrop-blur"
              >
                <Icon className={cx("mt-0.5 size-4 shrink-0", TONE[t.tone])} aria-hidden />
                <div className="min-w-0 flex-1">
                  <p className="text-[13px] font-medium text-fg-strong">{t.title}</p>
                  {t.body && <p className="mt-0.5 text-xs text-muted">{t.body}</p>}
                </div>
                <button aria-label="Dismiss" className="text-faint hover:text-fg" onClick={() => dismiss(t.id)}>
                  <X className="size-3.5" />
                </button>
              </motion.div>
            );
          })}
        </AnimatePresence>
      </div>
    </Ctx.Provider>
  );
}
