import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Menu, X } from "lucide-react";
import { Github } from "../components/icons";
import { Logo } from "../components/Logo";
import { cx } from "../lib/cx";
import { DOCS_URL, GITHUB_URL } from "./content";

const LINKS = [
  { href: "#product", label: "Product" },
  { href: "#how", label: "How it works" },
  { href: "#benchmarks", label: "Benchmarks" },
];

export function Nav() {
  const [scrolled, setScrolled] = useState(false);
  const [open, setOpen] = useState(false);
  useEffect(() => {
    const on = () => setScrolled(window.scrollY > 8);
    on();
    window.addEventListener("scroll", on, { passive: true });
    return () => window.removeEventListener("scroll", on);
  }, []);
  return (
    <header className="sticky top-0 z-50 px-4 pt-3">
      <nav
        aria-label="Main"
        className={cx(
          "mx-auto flex h-14 max-w-6xl items-center gap-6 rounded-card border px-4 transition-soft",
          scrolled ? "glass border-line shadow-panel" : "border-transparent bg-transparent",
        )}
      >
        <Link to="/" aria-label="Engram home">
          <Logo />
        </Link>
        <ul className="hidden items-center gap-1 md:flex">
          {LINKS.map((l) => (
            <li key={l.href}>
              <a href={l.href} className="rounded-control px-3 py-2 text-sm text-muted transition-soft hover:text-fg">
                {l.label}
              </a>
            </li>
          ))}
          <li>
            <a href={DOCS_URL} target="_blank" rel="noreferrer" className="rounded-control px-3 py-2 text-sm text-muted transition-soft hover:text-fg">
              Docs
            </a>
          </li>
        </ul>
        <div className="ml-auto flex items-center gap-2">
          <a
            href={GITHUB_URL}
            target="_blank"
            rel="noreferrer"
            aria-label="Engram on GitHub"
            className="hidden size-9 items-center justify-center rounded-control text-muted transition-soft hover:bg-hover hover:text-fg sm:inline-flex"
          >
            <Github className="size-4" />
          </a>
          <Link
            to="/app"
            className="inline-flex h-9 items-center rounded-control bg-accent px-4 text-sm font-medium text-accent-ink shadow-glow transition-soft hover:brightness-110"
          >
            Open app
          </Link>
          <button
            className="inline-flex size-9 items-center justify-center rounded-control text-muted hover:bg-hover md:hidden"
            aria-label={open ? "Close menu" : "Open menu"}
            aria-expanded={open}
            onClick={() => setOpen((o) => !o)}
          >
            {open ? <X className="size-4" /> : <Menu className="size-4" />}
          </button>
        </div>
      </nav>
      {open && (
        <div className="glass mx-auto mt-2 max-w-6xl rounded-card border border-line p-2 md:hidden">
          {[...LINKS, { href: DOCS_URL, label: "Docs" }, { href: GITHUB_URL, label: "GitHub" }].map((l) => (
            <a key={l.label} href={l.href} onClick={() => setOpen(false)} className="block rounded-control px-3 py-2.5 text-sm text-fg hover:bg-hover">
              {l.label}
            </a>
          ))}
        </div>
      )}
    </header>
  );
}
