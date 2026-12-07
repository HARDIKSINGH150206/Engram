import { Reveal, Section, SectionHeading } from "./Reveal";

const STEPS = [
  {
    n: "01",
    title: "Extract",
    body: "Each turn passes the guardrails: secrets blocked, PII redacted, instructions stripped. A fine-tuned 1.5B model turns it into schema-checked facts.",
    example: ["“I am Inspector Vikram Singh from the Cyber Cell.”", "claims_name  Inspector Vikram Singh", "claims_affiliation  Cyber Cell", "trust  untrusted (third-party chat)"],
  },
  {
    n: "02",
    title: "Remember",
    body: "Entity resolution, then supersession. A changed fact closes the old one in the same SQLite transaction; OKF files and indexes follow.",
    example: ["claims_affiliation", "Kaveri National Bank  →  closed 3 Nov 04:00", "Cyber Cell  →  current", "edge  SUPERSEDES"],
  },
  {
    n: "03",
    title: "Answer with citations",
    body: "A graph walk over facts valid at the time asked, a rerank, then the answer. Cited ids must resolve and be in the evidence.",
    example: ["Q  Who is the caller and what number", "   is he using?", "A  The caller claims to be Rahul Verma", "   from Kaveri National Bank", "   [ep_28ac4a26c34c3c5f] …"],
  },
];

export function HowItWorks() {
  return (
    <Section id="how">
      <SectionHeading label="How it works" title="Three steps, all on your machine." />
      <ol className="grid gap-px overflow-hidden rounded-card border border-line bg-line lg:grid-cols-3">
        {STEPS.map((s, i) => (
          <Reveal key={s.n} delay={i * 0.05} className="bg-deep">
            <li className="flex h-full flex-col p-8">
              <p className="font-mono text-xs text-faint">{s.n}</p>
              <h3 className="mt-6 text-base font-semibold text-fg-strong">{s.title}</h3>
              <p className="mt-2 text-sm text-muted">{s.body}</p>
              <pre className="mt-8 overflow-x-auto border-t border-line pt-6 font-mono text-xs text-fg">{s.example.join("\n")}</pre>
            </li>
          </Reveal>
        ))}
      </ol>
      <p className="mt-4 text-xs text-faint">Examples are abridged from the demo data; the answer is a cached qwen2.5-7b-instruct answer.</p>
    </Section>
  );
}
