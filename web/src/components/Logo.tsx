import { cx } from "../lib/cx";

export function LogoMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={cx("size-6", className)} aria-hidden>
      <defs>
        <linearGradient id="engram-g" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="var(--color-accent-soft)" />
          <stop offset="1" stopColor="var(--color-accent)" />
        </linearGradient>
      </defs>
      <g stroke="url(#engram-g)" strokeWidth="2" fill="none" strokeLinecap="round">
        <path d="M10 11 L22 9 L20 22 L9 21 Z" />
        <path d="M10 11 L20 22" />
      </g>
      <g fill="url(#engram-g)">
        <circle cx="10" cy="11" r="3" />
        <circle cx="22" cy="9" r="2.5" />
        <circle cx="20" cy="22" r="3" />
        <circle cx="9" cy="21" r="2" />
      </g>
    </svg>
  );
}

export function Logo({ className }: { className?: string }) {
  return (
    <span className={cx("inline-flex items-center gap-2 font-semibold tracking-tight text-fg-strong", className)}>
      <LogoMark />
      Engram
    </span>
  );
}
