import { Link } from "react-router-dom";
import { ArrowRight } from "lucide-react";
import { Logo } from "../components/Logo";
import { Github } from "../components/icons";
import { LinkButton } from "./Buttons";
import { Reveal, Section } from "./Reveal";
import { DOCS_URL, GITHUB_URL, RESULTS_URL } from "./content";

export function FinalCta() {
  return (
    <Section>
      <Reveal className="grid-12 gap-y-8">
        <h2 className="col-span-12 font-display text-xl font-semibold text-fg-strong md:col-span-7">Give your agent a memory you can audit.</h2>
        <div className="col-span-12 flex flex-col items-start gap-6 md:col-span-5">
          <p className="text-base text-muted">Open the demo in the browser, or clone the repository and run it with LM Studio on your own laptop.</p>
          <div className="flex flex-wrap gap-3">
            <LinkButton to="/app">
              Open the demo <ArrowRight className="size-4" />
            </LinkButton>
            <LinkButton href={GITHUB_URL} kind="outline">
              <Github className="size-4" /> GitHub
            </LinkButton>
          </div>
        </div>
      </Reveal>
    </Section>
  );
}

const COLS = [
  { title: "Product", links: [["Overview", "#product"], ["How it works", "#how"], ["Demo", "#demo"], ["Open app", "/app"]] },
  { title: "Evidence", links: [["Benchmarks", "#benchmarks"], ["Results", RESULTS_URL], ["Docs", DOCS_URL]] },
  { title: "Project", links: [["GitHub", GITHUB_URL], ["Licence (MIT)", `${GITHUB_URL}/blob/main/LICENSE`]] },
];

export function Footer() {
  return (
    <footer className="border-t border-line py-16">
      <div className="page grid-12 gap-y-10">
        <div className="col-span-12 md:col-span-6">
          <Logo />
          <p className="mt-4 max-w-xs text-sm text-muted">Local, auditable memory for AI agents. The demo uses synthetic data only.</p>
        </div>
        {COLS.map((c) => (
          <nav key={c.title} aria-label={c.title} className="col-span-6 sm:col-span-4 md:col-span-2">
            <p className="text-xs text-faint">{c.title}</p>
            <ul className="mt-4 space-y-3">
              {c.links.map(([label, href]) => (
                <li key={label}>
                  {href?.startsWith("/") ? (
                    <Link to={href} className="text-sm text-muted transition-soft hover:text-fg-strong">
                      {label}
                    </Link>
                  ) : (
                    <a href={href} {...(href?.startsWith("http") ? { target: "_blank", rel: "noreferrer" } : {})} className="text-sm text-muted transition-soft hover:text-fg-strong">
                      {label}
                    </a>
                  )}
                </li>
              ))}
            </ul>
          </nav>
        ))}
        <p className="col-span-12 border-t border-line pt-8 text-xs text-faint">© 2026 Engram. Not affiliated with Obsidian, Google or any bank.</p>
      </div>
    </footer>
  );
}
