/**
 * Automated WCAG contrast check of the design tokens in theme.css, for both themes.
 * Every text token must reach AA (4.5:1) on every surface it can sit on.
 */
/// <reference types="node" />
import { readFileSync } from "node:fs";

const css = readFileSync(`${__dirname}/theme.css`, "utf8");

function block(selector: RegExp): Record<string, string> {
  const m = selector.exec(css);
  if (!m) throw new Error(`block not found: ${selector}`);
  const out: Record<string, string> = {};
  for (const d of (m[1] ?? "").matchAll(/--color-([\w-]+):\s*(#[0-9a-fA-F]{6})/g)) out[d[1] as string] = (d[2] as string).toLowerCase();
  return out;
}

const dark = block(/@theme \{([\s\S]*?)\n\}/);
const light = { ...dark, ...block(/\[data-theme="light"\] \{([\s\S]*?)\n\}/) };

function lum(hex: string): number {
  const c = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
  return 0.2126 * (c[0] as number) + 0.7152 * (c[1] as number) + 0.0722 * (c[2] as number);
}
export function contrast(a: string, b: string): number {
  const [x, y] = [lum(a), lum(b)];
  return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05);
}

const TEXT = ["fg-strong", "fg", "muted", "faint", "ok", "warn", "danger"];
const SURFACES = ["deep", "base", "panel", "raised", "hover"];

describe.each([
  ["dark", dark],
  ["light", light],
])("%s theme", (_name, t) => {
  it.each(TEXT.flatMap((fg) => SURFACES.map((bg) => [fg, bg])))("%s on %s passes AA", (fg, bg) => {
    const ratio = contrast(t[fg] as string, t[bg] as string);
    expect(ratio, `${fg} ${t[fg]} on ${bg} ${t[bg]} = ${ratio.toFixed(2)}`).toBeGreaterThanOrEqual(4.5);
  });
  it.each(["engram", "rag", "okf"])("bar label on the %s bar passes AA", (k) => {
    expect(contrast(t[`chart-${k}-ink`] as string, t[`chart-${k}`] as string)).toBeGreaterThanOrEqual(4.5);
  });
  it("primary button text passes AA", () => {
    expect(contrast(t["accent-ink"] as string, t["accent"] as string)).toBeGreaterThanOrEqual(4.5);
  });
  it("is greyscale except the three semantic colours", () => {
    for (const [k, v] of Object.entries(t)) {
      if (["ok", "warn", "danger"].includes(k)) continue;
      const [r, g, b] = [1, 3, 5].map((i) => v.slice(i, i + 2));
      expect(r === g && g === b, `--color-${k} ${v} is not neutral`).toBe(true);
    }
  });
});
