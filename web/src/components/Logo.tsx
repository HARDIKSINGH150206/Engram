import { cx } from "../lib/cx";

/** Monogram: an "E" in a rounded square, drawn in the current text colour. */
export function LogoMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={cx("size-6", className)} aria-hidden>
      <rect x="1" y="1" width="30" height="30" rx="7" fill="currentColor" />
      <path d="M10 8.5h12v3H13.6v3h7.4v3h-7.4v3H22v3H10z" fill="var(--color-deep)" />
    </svg>
  );
}

export function Logo({ className }: { className?: string }) {
  return (
    <span className={cx("inline-flex items-center gap-2 font-semibold text-fg-strong", className)}>
      <LogoMark className="size-5" />
      Engram
    </span>
  );
}
