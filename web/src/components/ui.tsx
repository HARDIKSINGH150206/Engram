import { forwardRef, type ButtonHTMLAttributes, type ReactNode } from "react";
import { AlertTriangle, Inbox, Loader2 } from "lucide-react";
import { cx } from "../lib/cx";

type Variant = "primary" | "ghost" | "outline" | "subtle";
type Size = "sm" | "md" | "lg";

const VARIANT: Record<Variant, string> = {
  primary: "bg-accent text-accent-ink hover:bg-accent/85 active:bg-accent/75",
  outline: "border border-line-strong text-fg-strong hover:border-fg-strong hover:bg-hover active:bg-raised",
  ghost: "text-muted hover:text-fg-strong hover:bg-hover active:bg-raised",
  subtle: "border border-line bg-raised text-fg-strong hover:bg-hover hover:border-line-strong active:bg-raised",
};
const SIZE: Record<Size, string> = {
  sm: "h-8 px-3 text-sm gap-2",
  md: "h-10 px-4 text-sm gap-2",
  lg: "h-12 px-6 text-base gap-2",
};

export const Button = forwardRef<
  HTMLButtonElement,
  ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; size?: Size }
>(function Button({ variant = "subtle", size = "md", className, ...rest }, ref) {
  return (
    <button
      ref={ref}
      className={cx(
        "inline-flex items-center justify-center rounded-control font-semibold transition-soft disabled:opacity-40 disabled:pointer-events-none",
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
        "disabled:opacity-40 disabled:pointer-events-none",
        active ? "bg-hover text-fg-strong" : "text-muted hover:bg-hover hover:text-fg-strong active:bg-raised",
        className,
      )}
      {...rest}
    >
      {children}
    </button>
  );
}

type Tone = "neutral" | "accent" | "ok" | "warn" | "danger";
const TONE: Record<Tone, string> = {
  neutral: "border-line-strong text-muted",
  accent: "border-fg-strong text-fg-strong",
  ok: "border-ok/50 text-ok",
  warn: "border-warn/50 text-warn",
  danger: "border-danger/50 text-danger",
};

export function Badge({ tone = "neutral", className, children }: { tone?: Tone; className?: string; children: ReactNode }) {
  return (
    <span
      className={cx(
        "inline-flex items-center gap-1 whitespace-nowrap rounded-chip border px-2 py-0.5 text-xs",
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
    "inline-flex items-center rounded-chip border px-1.5 py-px align-baseline font-mono text-xs transition-soft",
    active ? "border-accent bg-accent text-accent-ink" : "border-line-strong bg-raised text-fg-strong",
    className,
  );
  if (!onOpen) return <code className={base}>{id}</code>;
  return (
    <button type="button" className={cx(base, !active && "hover:border-fg-strong hover:bg-hover active:bg-raised")} onClick={() => onOpen(id)} title={`Open ${id}`}>
      {id}
    </button>
  );
}

export function Kbd({ children }: { children: ReactNode }) {
  return (
    <kbd className="rounded-chip border border-line-strong px-1.5 py-px font-mono text-xs text-muted">{children}</kbd>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={cx("animate-pulse rounded-control bg-raised", className)} aria-hidden />;
}

export function Loading({ label = "Loading" }: { label?: string }) {
  return (
    <div role="status" className="flex h-full min-h-40 items-center justify-center gap-2 text-sm text-muted">
      <Loader2 className="size-4 animate-spin" strokeWidth={1.5} aria-hidden /> {label}…
    </div>
  );
}

export function EmptyState({ title, children, icon }: { title: string; children?: ReactNode; icon?: ReactNode }) {
  return (
    <div className="flex h-full min-h-40 flex-col items-center justify-center gap-2 p-8 text-center">
      <div className="text-faint">{icon ?? <Inbox className="size-6" aria-hidden />}</div>
      <p className="text-sm font-semibold text-fg-strong">{title}</p>
      {children && <div className="max-w-sm text-sm text-muted">{children}</div>}
    </div>
  );
}

export function ErrorState({ title, detail, onRetry }: { title: string; detail?: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="flex h-full min-h-40 flex-col items-center justify-center gap-3 p-8 text-center">
      <AlertTriangle className="size-6 text-danger" aria-hidden />
      <p className="text-sm font-semibold text-fg-strong">{title}</p>
      {detail && <p className="max-w-md font-mono text-xs text-muted">{detail}</p>}
      {onRetry && (
        <Button size="sm" variant="outline" onClick={onRetry}>
          Retry
        </Button>
      )}
    </div>
  );
}
