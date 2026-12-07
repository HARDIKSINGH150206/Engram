/** Pure text helpers shared by the landing page and the app (unit-tested). */

/** Same normalisation as app/components/state.py::norm_q (cache keys). */
export function normQ(q: string): string {
  return q.trim().toLowerCase().replace(/\s+/g, " ").replace(/\?+$/, "");
}

export const EP_RE = /\b(ep_[0-9a-f]{16})\b/g;
export const ID_RE = /\b((?:ep|fa|en|tp)_[0-9a-f]{16})\b/g;

export type Segment = { kind: "text"; text: string } | { kind: "cite"; id: string };

/** Split an answer into text and `[ep_…]` citation segments (brackets dropped). */
export function splitCitations(answer: string): Segment[] {
  const out: Segment[] = [];
  const re = /\[?(ep_[0-9a-f]{16})\]?/g;
  let last = 0;
  for (const m of answer.matchAll(re)) {
    const i = m.index ?? 0;
    if (i > last) out.push({ kind: "text", text: answer.slice(last, i) });
    out.push({ kind: "cite", id: m[1] as string });
    last = i + m[0].length;
  }
  if (last < answer.length) out.push({ kind: "text", text: answer.slice(last) });
  return out;
}

/** Answers that say they don't know are shown in the abstention style. */
export function isAbstention(answer: string, abstained: boolean): boolean {
  return abstained || /^\s*i (don't|do not) know\b/i.test(answer);
}

export interface ParsedNote {
  frontmatter: string;
  props: Record<string, string | string[]>;
  body: string;
  engramId: string | null;
}

/** Split YAML frontmatter and read top-level scalars / string lists (enough for properties). */
export function parseNote(text: string): ParsedNote {
  const m = /^---\n([\s\S]*?)\n---\n?([\s\S]*)$/.exec(text);
  if (!m) return { frontmatter: "", props: {}, body: text, engramId: null };
  const fm = m[1] ?? "";
  const body = m[2] ?? "";
  const props: Record<string, string | string[]> = {};
  let listKey: string | null = null;
  for (const line of fm.split("\n")) {
    const top = /^([A-Za-z_][\w-]*):\s*(.*)$/.exec(line);
    if (top) {
      const key = top[1] as string;
      const val = (top[2] ?? "").trim();
      listKey = null;
      if (val === "") {
        props[key] = [];
        listKey = key;
      } else {
        props[key] = unquote(val);
      }
      continue;
    }
    const item = /^- (.+)$/.exec(line);
    if (item && listKey) {
      const arr = props[listKey];
      if (Array.isArray(arr)) arr.push(unquote((item[1] ?? "").trim()));
      continue;
    }
    if (listKey && /^\s/.test(line)) {
      // nested mapping (or list of mappings) under a top-level key: not a flat list, drop it
      delete props[listKey];
      listKey = null;
    }
  }
  const xe = fm.split("\nx-engram:")[1] ?? (fm.startsWith("x-engram:") ? fm : "");
  const idm = /\n {2}id: ((?:en|ep|tp)_[0-9a-f]{16})/.exec("\n" + xe);
  return { frontmatter: fm, props, body, engramId: idm ? (idm[1] as string) : null };
}

function unquote(v: string): string {
  return v.replace(/^'(.*)'$/, "$1").replace(/^"(.*)"$/, "$1");
}

/** `[[Target]]` / `[[Target|label]]` occurrences in a body. */
export function wikilinks(body: string): { target: string; label: string }[] {
  return [...body.matchAll(/\[\[([^\]|]+)(?:\|([^\]]+))?\]\]/g)].map((m) => ({
    target: (m[1] as string).trim(),
    label: ((m[2] ?? m[1]) as string).trim(),
  }));
}

/** OKF internal links `(/concepts/x.md)` or `(concepts/x.md)` → note paths. */
export function okfLinks(body: string): string[] {
  return [...body.matchAll(/\]\(\/?((?:concepts|topics|sources)\/[^)\s]+\.md)\)/g)].map(
    (m) => m[1] as string,
  );
}

export function shortDate(iso: string | null | undefined): string {
  if (!iso) return "now";
  const d = new Date(iso);
  return d.toLocaleDateString("en-GB", { day: "numeric", month: "short", timeZone: "UTC" });
}

export function dateTime(iso: string | null | undefined): string {
  if (!iso) return "";
  const d = new Date(iso);
  return d.toLocaleString("en-GB", {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "UTC",
  }) + " UTC";
}

export const TRUST_LABEL: Record<number, string> = {
  1: "untrusted",
  2: "inferred",
  3: "user confirmed",
};
