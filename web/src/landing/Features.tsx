import { FileCheck2, GitCommitHorizontal, HardDrive, Network, PhoneOff, ShieldCheck, type LucideIcon } from "lucide-react";
import { Reveal, Section, SectionHeading } from "./Reveal";
import { TECH } from "./content";

export function TechStrip() {
  return (
    <section aria-label="Built with" className="border-t border-line py-10">
      <div className="page grid-12 gap-y-4">
        <p className="col-span-12 font-mono text-xs text-faint uppercase md:col-span-3">Built on</p>
        <ul className="col-span-12 flex flex-wrap gap-x-8 gap-y-2 md:col-span-9">
          {TECH.map((t) => (
            <li key={t} className="text-sm text-muted">
              {t}
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

const FEATURES: { icon: LucideIcon; title: string; body: string }[] = [
  {
    icon: Network,
    title: "A graph you can inspect",
    body: "Entities, facts and the turns they came from live in SQLite. The graph and the Markdown notes are views you can rebuild.",
  },
  {
    icon: FileCheck2,
    title: "Citations on every answer",
    body: "Every answer cites the episode it came from. If a cited id is not in the evidence, Engram says it does not know.",
  },
  {
    icon: GitCommitHorizontal,
    title: "Facts that update",
    body: "A changed fact closes the old one and links them with SUPERSEDES. History stays readable; the answer uses the current fact.",
  },
  {
    icon: ShieldCheck,
    title: "Trust from the channel",
    body: "PINs, OTPs and passwords are never stored. Text cannot raise its own trust, and low trust cannot overwrite high trust.",
  },
  {
    icon: PhoneOff,
    title: "Scam Shield demo",
    body: "Three days of a synthetic bank-fraud call. The caller changes name, employer and number; Engram keeps the timeline.",
  },
  {
    icon: HardDrive,
    title: "Runs on your laptop",
    body: "Models are served by LM Studio. Memory is one SQLite file and a folder of OKF Markdown you can read and move.",
  },
];

export function Features() {
  return (
    <Section id="product">
      <SectionHeading label="Product" title="Memory you can read, check and correct.">
        Engram turns conversations and documents into a temporal knowledge graph and plain Markdown files.
      </SectionHeading>
      <Reveal>
        <ul className="grid gap-px overflow-hidden rounded-card border border-line bg-line sm:grid-cols-2 lg:grid-cols-3">
          {FEATURES.map((f) => (
            <li key={f.title} className="bg-deep p-8">
              <f.icon className="size-5 text-fg-strong" aria-hidden />
              <h3 className="mt-6 text-base font-semibold text-fg-strong">{f.title}</h3>
              <p className="mt-2 text-sm text-muted">{f.body}</p>
            </li>
          ))}
        </ul>
      </Reveal>
    </Section>
  );
}
