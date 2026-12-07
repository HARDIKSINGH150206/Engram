import { useEffect, useMemo, useRef, useState } from "react";
import {
  forceCollide,
  forceLink,
  forceManyBody,
  forceSimulation,
  forceX,
  forceY,
  type SimulationLinkDatum,
  type SimulationNodeDatum,
} from "d3-force";
import type { GraphData, GraphNode } from "../lib/types";
import { cx } from "../lib/cx";
import { adjacency, endId, nodeLabel, timeState } from "../lib/graph";
import { drawShape, nodeColor, nodeShape, prefersReducedMotion, token } from "../lib/tokens";
import { useTheme } from "../lib/theme";

type SimNode = GraphNode & SimulationNodeDatum & { r: number };
type SimLink = SimulationLinkDatum<SimNode> & { type: string };

/**
 * Small canvas force graph for the landing page (d3-force only, no react-force-graph), so the
 * marketing page stays light. Highlighted ids glow; others dim when a highlight is active.
 */
export function MiniGraph({
  data,
  highlight,
  className,
  label = "Knowledge graph preview",
  showLabels = true,
}: {
  data: GraphData;
  highlight?: Set<string>;
  className?: string;
  label?: string;
  showLabels?: boolean;
}) {
  const wrap = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const [hover, setHover] = useState<SimNode | null>(null);
  const hoverRef = useRef<SimNode | null>(null);
  const hlRef = useRef<Set<string> | undefined>(highlight);
  const drawRef = useRef<() => void>(() => undefined);
  const [theme] = useTheme();

  const { nodes, links, adj } = useMemo(() => {
    const adj = adjacency(data.links);
    // isolated nodes drift to the edge and shrink the fit: leave them out of the preview
    const nodes: SimNode[] = data.nodes.filter((n) => (adj.degree.get(n.id) ?? 0) > 0).map((n) => ({
      ...n,
      r: n.kind === "entity" ? 3.5 + Math.min(4.5, Math.sqrt(adj.degree.get(n.id) ?? 1) * 1.1) : n.kind === "fact" ? 3 : 2.2,
    }));
    const ids = new Set(nodes.map((n) => n.id));
    const links: SimLink[] = data.links
      .filter((l) => ids.has(endId(l.source)) && ids.has(endId(l.target)))
      .map((l) => ({ source: endId(l.source), target: endId(l.target), type: l.type }));
    return { nodes, links, adj };
  }, [data]);

  useEffect(() => {
    hlRef.current = highlight;
    drawRef.current();
  }, [highlight]);

  useEffect(() => {
    const el = canvas.current;
    const box = wrap.current;
    if (!el || !box) return;
    const ctx = el.getContext("2d");
    if (!ctx) return;
    let w = 0;
    let h = 0;
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    const resize = () => {
      w = box.clientWidth;
      h = box.clientHeight;
      el.width = w * dpr;
      el.height = h * dpr;
      el.style.width = `${w}px`;
      el.style.height = `${h}px`;
      draw();
    };
    const line = token("--color-line-strong");
    const accent = token("--color-fg-strong");
    const fg = token("--color-fg-strong");
    const muted = token("--color-muted");

    const sim = forceSimulation<SimNode>(nodes)
      .force("link", forceLink<SimNode, SimLink>(links).id((d) => d.id).distance((l) => (l.type === "SUPERSEDES" ? 18 : 30)).strength(0.6))
      .force("charge", forceManyBody<SimNode>().strength(-42))
      .force("x", forceX<SimNode>(0).strength(0.06))
      .force("y", forceY<SimNode>(0).strength(0.09))
      .force("collide", forceCollide<SimNode>((d) => d.r + 2));

    let scale = 1;
    let offset: [number, number] = [0, 0];
    function draw() {
      if (!ctx || !w) return;
      const hl = hlRef.current && hlRef.current.size ? hlRef.current : null;
      const hv = hoverRef.current;
      const near = hv ? adj.neighbours.get(hv.id) : null;
      const lit = (id: string) => (hl ? hl.has(id) : hv ? id === hv.id || !!near?.has(id) : true);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, w, h);
      // fit the bounding box into the canvas
      let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
      for (const n of nodes) {
        x0 = Math.min(x0, (n.x ?? 0) - n.r);
        x1 = Math.max(x1, (n.x ?? 0) + n.r);
        y0 = Math.min(y0, (n.y ?? 0) - n.r);
        y1 = Math.max(y1, (n.y ?? 0) + n.r);
      }
      const pad = 28;
      const k = Math.min((w - 2 * pad) / Math.max(1, x1 - x0), (h - 2 * pad) / Math.max(1, y1 - y0), 2.6);
      const ox = w / 2 - ((x0 + x1) / 2) * k;
      const oy = h / 2 - ((y0 + y1) / 2) * k;
      ctx.translate(ox, oy);
      ctx.scale(k, k);
      for (const l of links) {
        const s = l.source as SimNode;
        const t = l.target as SimNode;
        const on = lit(s.id) && lit(t.id);
        ctx.globalAlpha = on ? (hl || hv ? 0.9 : 0.45) : 0.08;
        ctx.strokeStyle = on && (hl || hv) ? accent : line;
        ctx.lineWidth = (l.type === "SUPERSEDES" ? 1.4 : 0.8) / k;
        if (l.type === "SUPERSEDES") ctx.setLineDash([3 / k, 3 / k]);
        ctx.beginPath();
        ctx.moveTo(s.x ?? 0, s.y ?? 0);
        ctx.lineTo(t.x ?? 0, t.y ?? 0);
        ctx.stroke();
        ctx.setLineDash([]);
      }
      for (const n of nodes) {
        const on = lit(n.id);
        const sup = timeState(n, null) === "superseded";
        ctx.globalAlpha = on ? 1 : 0.15;
        const c = nodeColor(n.kind, sup);
        const shape = nodeShape(n.kind, n.type);
        if (on && (hl?.has(n.id) || hv?.id === n.id)) {
          drawShape(ctx, shape === "ring" ? "circle" : shape, n.x ?? 0, n.y ?? 0, n.r + 3 / k);
          ctx.strokeStyle = accent;
          ctx.lineWidth = 1.2 / k;
          ctx.stroke();
        }
        drawShape(ctx, shape, n.x ?? 0, n.y ?? 0, n.r);
        if (sup || shape === "ring") {
          if (sup) ctx.setLineDash([2 / k, 2 / k]);
          ctx.strokeStyle = c;
          ctx.lineWidth = 1.2 / k;
          ctx.stroke();
          ctx.setLineDash([]);
        } else {
          ctx.fillStyle = c;
          ctx.fill();
        }
      }
      if (showLabels) {
        ctx.font = `${11 / k}px ${getComputedStyle(document.body).fontFamily}`;
        ctx.textAlign = "center";
        for (const n of nodes) {
          if (n.kind !== "entity" && hv?.id !== n.id) continue;
          ctx.globalAlpha = lit(n.id) ? 0.95 : 0.15;
          ctx.fillStyle = n.kind === "entity" ? fg : muted;
          ctx.fillText(nodeLabel(n), n.x ?? 0, (n.y ?? 0) + n.r + 12 / k);
        }
      }
      ctx.globalAlpha = 1;
      scale = k;
      offset = [ox, oy];
    }
    drawRef.current = draw;

    if (prefersReducedMotion()) {
      sim.stop();
      sim.tick(300);
    } else {
      sim.alpha(1).alphaDecay(0.03);
    }
    sim.on("tick", draw);
    const ro = new ResizeObserver(resize);
    ro.observe(box);
    resize();

    const pick = (ev: PointerEvent) => {
      const rect = el.getBoundingClientRect();
      const k = scale;
      const x = (ev.clientX - rect.left - offset[0]) / k;
      const y = (ev.clientY - rect.top - offset[1]) / k;
      let best: SimNode | null = null;
      let bd = 12 / k;
      for (const n of nodes) {
        const d = Math.hypot((n.x ?? 0) - x, (n.y ?? 0) - y) - n.r;
        if (d < bd) {
          bd = d;
          best = n;
        }
      }
      if (best !== hoverRef.current) {
        hoverRef.current = best;
        setHover(best);
        draw();
      }
    };
    const leave = () => {
      hoverRef.current = null;
      setHover(null);
      draw();
    };
    el.addEventListener("pointermove", pick);
    el.addEventListener("pointerleave", leave);
    return () => {
      sim.stop();
      ro.disconnect();
      el.removeEventListener("pointermove", pick);
      el.removeEventListener("pointerleave", leave);
    };
  }, [nodes, links, adj, showLabels, theme]);

  return (
    <div ref={wrap} className={cx(className?.includes("absolute") ? "" : "relative", className)}>
      <canvas ref={canvas} role="img" aria-label={label} className="block" />
      {hover && (
        <div className="pointer-events-none absolute top-2 left-2 max-w-[80%] rounded-control border border-line-strong bg-deep/90 px-2 py-1 text-xs text-fg">
          <span className="font-mono text-fg-strong">{hover.id}</span>
          <span className="ml-2 text-muted">{hover.kind === "fact" ? hover.text : nodeLabel(hover)}</span>
        </div>
      )}
    </div>
  );
}
