import { Link } from "react-router-dom";
import type { ReactNode } from "react";
import { cx } from "../lib/cx";

const BASE = "inline-flex h-11 items-center justify-center gap-2 rounded-control px-5 text-sm font-semibold transition-soft";
const KIND = {
  primary: "bg-accent text-accent-ink hover:bg-accent/85 active:bg-accent/75",
  outline: "border border-line-strong text-fg-strong hover:border-fg-strong hover:bg-hover active:bg-raised",
};

export function LinkButton({ to, href, kind = "primary", children, className }: { to?: string; href?: string; kind?: keyof typeof KIND; children: ReactNode; className?: string }) {
  const cls = cx(BASE, KIND[kind], className);
  if (to)
    return (
      <Link to={to} className={cls}>
        {children}
      </Link>
    );
  return (
    <a href={href} target="_blank" rel="noreferrer" className={cls}>
      {children}
    </a>
  );
}
