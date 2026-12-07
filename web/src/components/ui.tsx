import { forwardRef, type ButtonHTMLAttributes, type ReactNode } from "react";
import { AlertTriangle, Inbox, Loader2 } from "lucide-react";
import { cx } from "../lib/cx";

type Variant = "primary" | "ghost" | "outline" | "subtle";
type Size = "sm" | "md" | "lg";

const VARIANT: Record<Variant, string> = {
  primary:
    "bg-accent text-accent-ink hover:bg-[color-mix(in_oklab,var(--color-accent)_88%,white)] shadow-glow",
  outline: "border border-line-strong text-fg hover:border-accent-soft/60 hover:bg-hover",
  ghost: "text-muted hover:text-fg hover:bg-hover",
  subtle: "bg-raised text-fg hover:bg-hover border border-line",
};
const SIZE: Record<Size, string> = {
  sm: "h-8 px-3 text-[13px] gap-1.5",
  md: "h-10 px-4 text-sm gap-2",
  lg: "h-12 px-6 text-[15px] gap-2",
};

export const Button = forwardRef<
  HTMLButtonElement,
  ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; size?: Size }
>(function Button({ variant = "subtle", size = "md", className, ...rest }, ref) {
  return (
    <button
      ref={ref}
      className={cx(
        "inline-flex items-center justify-center rounded-control font-medium transition-soft disabled:opacity-50 disabled:pointer-events-none",
        VARIANT[variant],
        SIZE[size],
        className,
      )}
      {...rest}
    />
  );
});

export function IconButton({
  label,
  active,
  className,
  children,
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & { label: string; active?: boolean }) {
  return (
    <button
      aria-label={label}
      title={label}
      aria-pressed={active}
      className={cx(
        "inline-flex size-9 items-center justify-center rounded-control transition-soft",
        active ? "bg-accent/20 text-accent-soft" : "text-muted hover:bg-hover hover:text-fg",
        className,
      )}
      {...rest}
    >
      {children}
    </button>
  );
}

type Tone = "neutral" | "accent" | "ok" | "warn" | "danger" | "info";
const TONE: Record<Tone, string> = {
  neutral: "border-line-strong text-muted bg-raised/60",
  accent: "border-accent/50 text-accent-soft bg-accent/10",
  ok: "border-ok/40 text-ok bg-ok/10",
  warn: "border-warn/40 text-warn bg-warn/10",
  danger: "border-danger/40 text-danger bg-danger/10",
  info: "border-info/40 text-info bg-info/10",
};

export function Badge({ tone = "neutral", className, children }: { tone?: Tone; className?: string; children: ReactNode }) {
  return (
    <span
      className={cx(
        "inline-flex items-center gap-1 whitespace-nowrap rounded-chip border px-2 py-0.5 text-[11px] font-medium tracking-wide",
        TONE[tone],
        className,
      )}
    >
      {children}
    </span>
  );
}

export function IdChip({
  id,
  onOpen,
  active,
  className,
}: {
  id: string;
  onOpen?: (id: string) => void;
  active?: boolean;
  className?: string;
}) {
  const base = cx(
    "inline-flex items-center rounded-chip border px-1.5 py-px align-baseline font-mono text-[11px] transition-soft",
    active ? "border-accent-soft bg-accent/25 text-fg-strong" : "border-accent/40 bg-accent/10 text-accent-soft",
    className,
  );
  if (!onOpen) return <code className={base}>{id}</code>;
  return (
    <button type="button" className={cx(base, "hover:bg-accent/25 hover:text-fg-strong")} onClick={() => onOpen(id)} title={`Open ${id}`}>
      {id}
    </button>
  );
}

export function Kbd({ children }: { children: ReactNode }) {
  return (
    <kbd className="rounded border border-line-strong bg-raised px-1.5 py-px font-mono text-[10px] text-muted">{children}</kbd>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={cx("animate-pulse rounded-control bg-raised", className)} aria-hidden />;
}

export function Loading({ label = "Loading" }: { label?: string }) {
  return (
    <div role="status" className="flex h-full min-h-40 items-center justify-center gap-2 text-sm text-muted">
      <Loader2 className="size-4 animate-spin" aria-hidden /> {label}…
    </div>
  );
}

export function EmptyState({ title, children, icon }: { title: string; children?: ReactNode; icon?: ReactNode }) {
  return (
    <div className="flex h-full min-h-40 flex-col items-center justify-center gap-2 p-8 text-center">
      <div className="text-faint">{icon ?? <Inbox className="size-6" aria-hidden />}</div>
      <p className="text-sm font-medium text-fg">{title}</p>
      {children && <div className="max-w-sm text-[13px] text-muted">{children}</div>}
    </div>
  );
}

export function ErrorState({ title, detail, onRetry }: { title: string; detail?: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="flex h-full min-h-40 flex-col items-center justify-center gap-3 p-8 text-center">
      <AlertTriangle className="size-6 text-danger" aria-hidden />
      <p className="text-sm font-medium text-fg">{title}</p>
      {detail && <p className="max-w-md font-mono text-xs text-muted">{detail}</p>}
      {onRetry && (
        <Button size="sm" variant="outline" onClick={onRetry}>
          Retry
        </Button>
      )}
    </div>
  );
}
