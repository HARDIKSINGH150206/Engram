/** Canvas code can't use Tailwind classes: read the same tokens from theme.css at runtime. */

const FALLBACK: Record<string, string> = {
  "--color-base": "#1e1e1e",
  "--color-deep": "#161616",
  "--color-line": "#2d2d2d",
  "--color-fg": "#dadada",
  "--color-muted": "#999999",
  "--color-accent": "#7c3aed",
  "--color-accent-soft": "#a78bfa",
  "--color-danger": "#f87171",
};

const cache = new Map<string, string>();

export function token(name: string): string {
  const hit = cache.get(name);
  if (hit) return hit;
  let v = "";
  if (typeof window !== "undefined") {
    v = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  }
  v = v || FALLBACK[name] || "#888888";
  cache.set(name, v);
  return v;
}

/** Node colour by kind and entity type. */
export function nodeColor(kind: string, type?: string, superseded = false): string {
  if (superseded) return token("--color-node-superseded");
  if (kind === "fact") return token("--color-node-fact");
  if (kind === "episode") return token("--color-node-episode");
  if (kind === "topic") return token("--color-node-topic");
  switch (type) {
    case "person":
      return token("--color-node-person");
    case "org":
      return token("--color-node-org");
    case "identifier":
      return token("--color-node-identifier");
    case "place":
      return token("--color-node-place");
    default:
      return token("--color-node-other");
  }
}

export const LEGEND: { label: string; varName: string }[] = [
  { label: "Person", varName: "--color-node-person" },
  { label: "Organisation", varName: "--color-node-org" },
  { label: "Identifier", varName: "--color-node-identifier" },
  { label: "Other entity", varName: "--color-node-other" },
  { label: "Fact", varName: "--color-node-fact" },
  { label: "Episode", varName: "--color-node-episode" },
  { label: "Topic", varName: "--color-node-topic" },
  { label: "Superseded", varName: "--color-node-superseded" },
];

export function prefersReducedMotion(): boolean {
  return typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
}
