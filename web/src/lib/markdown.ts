/**
 * Turn an OKF note body into plain GFM the renderer understands:
 *   [^ep_…] references      → [ep_…](ep:ep_…)   (citation chips)
 *   [^ep_…]: text definitions → a "Sources" list at the end
 *   [[Target|label]]          → [label](wiki:Target)
 */
export function prepareMarkdown(body: string): string {
  const defs: string[] = [];
  const lines = body.split("\n").filter((line) => {
    const m = /^\[\^(ep_[0-9a-f]{16})\]:\s*(.*)$/.exec(line);
    if (m) {
      defs.push(`- [${m[1]}](ep:${m[1]}) ${m[2] ?? ""}`);
      return false;
    }
    return true;
  });
  let out = lines.join("\n").replace(/\[\^(ep_[0-9a-f]{16})\]/g, " [$1](ep:$1)");
  out = out.replace(/\[\[([^\]|]+)(?:\|([^\]]+))?\]\]/g, (_m, t: string, l?: string) => `[${(l ?? t).trim()}](wiki:${encodeURIComponent(t.trim())})`);
  if (defs.length) out = `${out.trimEnd()}\n\n## Sources\n\n${defs.join("\n")}\n`;
  return out;
}
