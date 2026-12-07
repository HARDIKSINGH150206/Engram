import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Menu, X } from "lucide-react";
import { Logo } from "../components/Logo";
import { Github } from "../components/icons";
import { ThemeToggle } from "../components/ThemeToggle";
import { cx } from "../lib/cx";
import { DOCS_URL, GITHUB_URL } from "./content";

const LINKS = [
  { href: "#product", label: "Product" },
  { href: "#how", label: "How it works" },
  { href: "#benchmarks", label: "Benchmarks" },
  { href: DOCS_URL, label: "Docs", external: true },
];

const linkCls = "rounded-control px-3 py-2 text-sm text-muted transition-soft hover:text-fg-strong";

export function Nav() {
  const [scrolled, setScrolled] = useState(false);
  const [open, setOpen] = useState(false);
  useEffect(() => {
    const on = () => setScrolled(window.scrollY > 4);
    on();
    window.addEventListener("scroll", on, { passive: true });
    return () => window.removeEventListener("scroll", on);
  }, []);
  return (
    <header className={cx("sticky top-0 z-50 border-b bg-deep transition-soft", scrolled || open ? "border-line" : "border-transparent")}>
      <nav aria-label="Main" className="page flex h-16 items-center gap-6">
        <Link to="/" aria-label="Engram home" className="rounded-control">
          <Logo />
        </Link>
        <ul className="hidden items-center gap-1 md:flex">
          {LINKS.map((l) => (
            <li key={l.label}>
              <a href={l.href} {...(l.external ? { target: "_blank", rel: "noreferrer" } : {})} className={linkCls}>
                {l.label}
              </a>
            </li>
          ))}
        </ul>
        <div className="ml-auto flex items-center gap-1">
          <ThemeToggle />
          <a href={GITHUB_URL} target="_blank" rel="noreferrer" aria-label="Engram on GitHub" className="hidden size-9 items-center justify-center rounded-control text-muted transition-soft hover:bg-hover hover:text-fg-strong sm:inline-flex">
            <Github className="size-4" />
          </a>
          <Link to="/app" className="ml-2 inline-flex h-9 items-center rounded-control bg-accent px-4 text-sm font-semibold text-accent-ink transition-soft hover:bg-accent/85 active:bg-accent/75">
            Open app
          </Link>
          <button
            className="inline-flex size-9 items-center justify-center rounded-control text-muted hover:bg-hover hover:text-fg-strong md:hidden"
            aria-label={open ? "Close menu" : "Open menu"}
            aria-expanded={open}
            onClick={() => setOpen((o) => !o)}
          >
            {open ? <X className="size-4" /> : <Menu className="size-4" />}
          </button>
        </div>
      </nav>
      {open && (
        <ul className="page border-t border-line py-2 md:hidden">
          {[...LINKS, { href: GITHUB_URL, label: "GitHub", external: true }].map((l) => (
            <li key={l.label}>
              <a href={l.href} onClick={() => setOpen(false)} className="block py-3 text-sm text-fg-strong">
                {l.label}
              </a>
            </li>
          ))}
        </ul>
      )}
    </header>
  );
}
