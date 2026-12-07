import { Link } from "react-router-dom";
import { ArrowRight} from "lucide-react";
import { Github } from "../components/icons";
import { Logo } from "../components/Logo";
import { Reveal } from "./Reveal";
import { DOCS_URL, GITHUB_URL, RESULTS_URL } from "./content";

export function FinalCta() {
  return (
    <section className="relative isolate overflow-hidden px-4 py-28 text-center">
      <div aria-hidden className="bg-grid absolute inset-0 -z-10 [mask-image:radial-gradient(ellipse_50%_60%_at_50%_50%,black,transparent)]" />
      <div aria-hidden className="absolute top-1/2 left-1/2 -z-10 h-72 w-[640px] -translate-x-1/2 -translate-y-1/2 rounded-full bg-accent/20 blur-[100px]" />
      <Reveal>
        <h2 className="text-gradient mx-auto max-w-2xl text-4xl font-semibold tracking-tight sm:text-5xl">Give your agent a memory you can audit.</h2>
        <p className="mx-auto mt-4 max-w-lg text-muted">Open the demo in your browser, or clone the repo and run it on your own laptop.</p>
        <div className="mt-8 flex flex-col items-center justify-center gap-3 sm:flex-row">
          <Link to="/app" className="inline-flex h-12 items-center gap-2 rounded-control bg-accent px-6 font-medium text-accent-ink shadow-glow transition-soft hover:brightness-110">
            Open the demo <ArrowRight className="size-4" />
          </Link>
          <a href={GITHUB_URL} target="_blank" rel="noreferrer" className="inline-flex h-12 items-center gap-2 rounded-control border border-line-strong px-6 font-medium text-fg transition-soft hover:border-accent-soft/60">
            <Github className="size-4" /> Star on GitHub
          </a>
        </div>
      </Reveal>
    </section>
  );
}

const COLS = [
  { title: "Product", links: [["Knowledge graph", "#product"], ["How it works", "#how"], ["Try the demo", "#demo"], ["Open app", "/app"]] },
  { title: "Evidence", links: [["Benchmarks", "#benchmarks"], ["Results", RESULTS_URL], ["Docs", DOCS_URL]] },
  { title: "Project", links: [["GitHub", GITHUB_URL], ["Licence (MIT)", `${GITHUB_URL}/blob/main/LICENSE`]] },
];

export function Footer() {
  return (
    <footer className="border-t border-line bg-deep px-4 py-12">
      <div className="mx-auto grid max-w-6xl gap-8 sm:grid-cols-[1.5fr_repeat(3,1fr)]">
        <div>
          <Logo />
          <p className="mt-3 max-w-xs text-sm text-muted">Local, auditable memory for AI agents. Synthetic demo data only.</p>
        </div>
        {COLS.map((c) => (
          <nav key={c.title} aria-label={c.title}>
            <p className="text-xs font-medium tracking-wider text-faint uppercase">{c.title}</p>
            <ul className="mt-3 space-y-2">
              {c.links.map(([label, href]) => (
                <li key={label}>
                  {href?.startsWith("/") ? (
                    <Link to={href} className="text-sm text-muted transition-soft hover:text-fg">
                      {label}
                    </Link>
                  ) : (
                    <a href={href} {...(href?.startsWith("http") ? { target: "_blank", rel: "noreferrer" } : {})} className="text-sm text-muted transition-soft hover:text-fg">
                      {label}
                    </a>
                  )}
                </li>
              ))}
            </ul>
          </nav>
        ))}
      </div>
      <p className="mx-auto mt-10 max-w-6xl text-xs text-faint">© 2026 Engram. Not affiliated with Obsidian, Google or any bank.</p>
    </footer>
  );
}
