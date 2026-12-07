import type { Shape } from "../lib/tokens";

/** Legend glyph matching the canvas shapes (drawShape). */
export function ShapeIcon({ shape, color, outline }: { shape: Shape; color: string; outline?: boolean }) {
  const paint = outline || shape === "ring" ? { fill: "none", stroke: color, strokeWidth: 1.5 } : { fill: color };
  return (
    <svg viewBox="0 0 12 12" className="size-3 shrink-0" aria-hidden>
      {shape === "square" && <rect x="1.5" y="1.5" width="9" height="9" {...paint} />}
      {shape === "diamond" && <path d="M6 0.8 11.2 6 6 11.2 0.8 6Z" {...paint} />}
      {shape === "triangle" && <path d="M6 1 11 10.5H1Z" {...paint} />}
      {(shape === "circle" || shape === "ring") && <circle cx="6" cy="6" r="4.6" {...paint} strokeDasharray={outline && shape === "circle" ? "2 1.5" : undefined} />}
    </svg>
  );
}
