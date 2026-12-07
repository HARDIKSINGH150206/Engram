/** Canvas code can't use Tailwind classes: read the same tokens from theme.css at runtime. */
import { currentTheme } from "./theme";

const cache = new Map<string, string>();

export function token(name: string): string {
  const key = `${currentTheme()}:${name}`;
  const hit = cache.get(key);
  if (hit) return hit;
  let v = "";
  if (typeof window !== "undefined") v = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  v = v || "#888888";
  cache.set(key, v);
  return v;
}

/** Fill colour by kind: greyscale; superseded is drawn as a muted outline by the caller. */
export function nodeColor(kind: string, superseded = false): string {
  if (superseded) return token("--color-node-superseded");
  if (kind === "fact") return token("--color-node-fact");
  if (kind === "episode") return token("--color-node-episode");
  if (kind === "topic") return token("--color-node-topic");
  return token("--color-node-entity");
}

export type Shape = "circle" | "square" | "diamond" | "triangle" | "ring";

/** Shape carries the entity type, so colour is free to carry meaning only. */
export function nodeShape(kind: string, type?: string): Shape {
  if (kind === "topic") return "ring";
  if (kind !== "entity") return "circle";
  if (type === "org") return "square";
  if (type === "identifier") return "diamond";
  if (type === "place" || type === "tool") return "triangle";
  return "circle";
}

export function drawShape(ctx: CanvasRenderingContext2D, shape: Shape, x: number, y: number, r: number) {
  ctx.beginPath();
  switch (shape) {
    case "square":
      ctx.rect(x - r * 0.9, y - r * 0.9, r * 1.8, r * 1.8);
      break;
    case "diamond":
      ctx.moveTo(x, y - r * 1.2);
      ctx.lineTo(x + r * 1.2, y);
      ctx.lineTo(x, y + r * 1.2);
      ctx.lineTo(x - r * 1.2, y);
      ctx.closePath();
      break;
    case "triangle":
      ctx.moveTo(x, y - r * 1.2);
      ctx.lineTo(x + r * 1.1, y + r * 0.8);
      ctx.lineTo(x - r * 1.1, y + r * 0.8);
      ctx.closePath();
      break;
    default:
      ctx.arc(x, y, r, 0, Math.PI * 2);
  }
}

export const LEGEND: { label: string; shape: Shape; varName: string; outline?: boolean }[] = [
  { label: "Person", shape: "circle", varName: "--color-node-entity" },
  { label: "Organisation", shape: "square", varName: "--color-node-entity" },
  { label: "Identifier", shape: "diamond", varName: "--color-node-entity" },
  { label: "Fact", shape: "circle", varName: "--color-node-fact" },
  { label: "Episode", shape: "circle", varName: "--color-node-episode" },
  { label: "Topic", shape: "ring", varName: "--color-node-topic", outline: true },
  { label: "Superseded", shape: "circle", varName: "--color-node-superseded", outline: true },
];

export function prefersReducedMotion(): boolean {
  return typeof window !== "undefined" && !!window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
}
