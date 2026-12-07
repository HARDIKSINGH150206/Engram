import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import ForceGraph2D, { type ForceGraphMethods, type LinkObject, type NodeObject } from "react-force-graph-2d";
import { forceX, forceY } from "d3-force";
import { AnimatePresence, motion } from "framer-motion";
import { Crosshair, FlaskConical, Maximize2, Minus, Pause, Play, Plus, Search, Settings2, Sparkles, X } from "lucide-react";
import { adjacency, endId, neighbourhood, nodeLabel, noteForNode, syntheticGraph, timeRange, timeState } from "../../lib/graph";
import { drawShape, LEGEND, nodeColor, nodeShape, prefersReducedMotion, token } from "../../lib/tokens";
import { useTheme } from "../../lib/theme";
import { ShapeIcon } from "../../components/ShapeIcon";
import { dateTime } from "../../lib/text";
import { cx } from "../../lib/cx";
import type { GraphLink, GraphNode, NodeKind } from "../../lib/types";
import { useApp } from "../store";
import { Badge, EmptyState, IconButton } from "../../components/ui";

type N = NodeObject<GraphNode>;
type L = LinkObject<GraphNode, GraphLink>;

const STRESS_NODES = 800;
const KINDS: { kind: NodeKind; label: string }[] = [
  { kind: "entity", label: "Entities" },
  { kind: "fact", label: "Facts" },
  { kind: "episode", label: "Episodes" },
  { kind: "topic", label: "Topics" },
];

function useSize<T extends HTMLElement>() {
  const ref = useRef<T>(null);
  const [size, setSize] = useState({ w: 0, h: 0 });
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => e && setSize({ w: e.contentRect.width, h: e.contentRect.height }));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return [ref, size] as const;
}

function useFps(enabled: boolean): number | null {
  const [fps, setFps] = useState<number | null>(null);
  useEffect(() => {
    if (!enabled) return;
    let frames = 0;
    let last = performance.now();
    let raf = 0;
    const loop = (t: number) => {
      frames++;
      if (t - last >= 1000) {
        setFps(Math.round((frames * 1000) / (t - last)));
        frames = 0;
        last = t;
      }
      raf = requestAnimationFrame(loop);
    };
    raf = requestAnimationFrame(loop);
    return () => {
      cancelAnimationFrame(raf);
      setFps(null);
    };
  }, [enabled]);
  return fps;
}

export default function GraphView() {
  const { ws, d, ui, dispatch, openNote } = useApp();
  const fg = useRef<ForceGraphMethods<N, L> | undefined>(undefined);
  const [wrap, size] = useSize<HTMLDivElement>();
  const mounted = size.w > 0;
  const fitted = useRef<unknown>(null);

  const [stress, setStress] = useState(false);
  const [local, setLocal] = useState(false);
  const [depth, setDepth] = useState(1);
  const [q, setQ] = useState("");
  const [kinds, setKinds] = useState<Record<NodeKind, boolean>>({ entity: true, fact: true, episode: true, topic: true });
  const [showSuperseded, setShowSuperseded] = useState(true);
  const [labels, setLabels] = useState(true);
  const [orphans, setOrphans] = useState(true);
  const [settings, setSettings] = useState(false);
  const [charge, setCharge] = useState(-60);
  const [distance, setDistance] = useState(36);
  const [gravity, setGravity] = useState(0.06);
  const [nodeScale, setNodeScale] = useState(1);
  const [hover, setHover] = useState<string | null>(null);
  const [showAnswer, setShowAnswer] = useState(false);
  const [playing, setPlaying] = useState(false);

  // time slider: null = now (everything, superseded drawn hollow)
  const range = useMemo(() => timeRange(ws.graph), [ws.graph]);
  const [time, setTime] = useState<number | null>(null);

  // local graph centre = the most recent note tab's entity, else the Caller
  const center = useMemo(() => {
    const notes = ui.tabs.filter((t) => t.kind === "note" && t.ref);
    for (let i = notes.length - 1; i >= 0; i--) {
      const ref = notes[i]?.ref ?? "";
      for (const [id, p] of d.idToPath) if (p === ref && ws.graph.nodes.some((n) => n.id === id)) return id;
    }
    return ws.entities.find((e) => e.name === "Caller")?.id ?? ws.graph.nodes[0]?.id ?? null;
  }, [ui.tabs, d.idToPath, ws]);

  const base = useMemo(() => (stress ? syntheticGraph(STRESS_NODES) : ws.graph), [stress, ws.graph]);
  const baseAdj = useMemo(() => (stress ? adjacency(base.links) : d.adj), [stress, base, d.adj]);

  const data = useMemo(() => {
    let nodes = base.nodes;
    let links = base.links;
    if (local && center && !stress) {
      const keep = neighbourhood(baseAdj, center, depth);
      nodes = nodes.filter((n) => keep.has(n.id));
      links = links.filter((l) => keep.has(endId(l.source)) && keep.has(endId(l.target)));
    }
    // force-graph mutates its input: always hand it copies
    return { nodes: nodes.map((n) => ({ ...n })) as N[], links: links.map((l) => ({ ...l, source: endId(l.source), target: endId(l.target) })) as L[] };
  }, [base, baseAdj, local, center, depth, stress]);

  const adj = useMemo(() => adjacency(data.links as { source: string; target: string }[]), [data]);

  // an entity "exists" from its first fact (as subject or object)
  const entityFrom = useMemo(() => {
    const m = new Map<string, number>();
    for (const f of ws.facts) {
      const t = Date.parse(f.valid_from);
      for (const id of [f.subject_id, f.object_id]) if (id && t < (m.get(id) ?? Infinity)) m.set(id, t);
    }
    return m;
  }, [ws.facts]);

  const visible = useCallback(
    (n: GraphNode) => {
      if (!kinds[n.kind]) return false;
      if (!orphans && !adj.degree.get(n.id)) return false;
      const ts = timeState(n, time);
      if (ts === "hidden") return false;
      if (time !== null && n.kind === "entity" && (entityFrom.get(n.id) ?? -Infinity) > time) return false;
      if (!showSuperseded && ts === "superseded") return false;
      return true;
    },
    [kinds, time, showSuperseded, orphans, adj, entityFrom],
  );

  // fit to linked, visible nodes; orphans stay drawn but don't shrink the view
  const connected = useCallback((n: N) => visible(n as GraphNode) && (adj.degree.get(n.id as string) ?? 0) > 0, [visible, adj]);
  const connectedRef = useRef(connected);
  useEffect(() => {
    connectedRef.current = connected;
  }, [connected]);

  const matches = useMemo(() => {
    const s = q.trim().toLowerCase();
    if (!s) return null;
    return new Set(data.nodes.filter((n) => (n.kind === "fact" ? n.text ?? "" : nodeLabel(n)).toLowerCase().includes(s) || n.id.includes(s)).map((n) => n.id));
  }, [q, data]);

  const answerSet = useMemo(() => (showAnswer && ui.lastAnswer?.subgraph ? new Set(ui.lastAnswer.subgraph.node_ids) : null), [showAnswer, ui.lastAnswer]);

  const highlight = useMemo(() => {
    if (hover) return new Set([hover, ...(adj.neighbours.get(hover) ?? [])]);
    return matches ?? answerSet;
  }, [hover, adj, matches, answerSet]);

  // forces
  useEffect(() => {
    const g = fg.current;
    if (!g) return;
    g.d3Force("charge")?.strength?.(charge);
    g.d3Force("link")?.distance?.((l: L) => (l.type === "SUPERSEDES" ? distance * 0.6 : distance));
    g.d3Force("x", forceX(0).strength(gravity));
    g.d3Force("y", forceY(0).strength(gravity));
    g.d3ReheatSimulation();
  }, [charge, distance, gravity, data, mounted]);

  useEffect(() => {
    const t = setTimeout(() => fg.current?.zoomToFit(prefersReducedMotion() ? 0 : 400, 48, connectedRef.current), stress ? 1600 : 700);
    return () => clearTimeout(t);
  }, [data, stress, mounted]);

  // timeline playback
  useEffect(() => {
    if (!playing || !range) return;
    const step = (range[1] - range[0]) / 60;
    const id = setInterval(() => {
      setTime((t) => {
        const next = (t ?? range[0]) + step;
        if (next >= range[1]) {
          setPlaying(false);
          return null;
        }
        return next;
      });
    }, 120);
    return () => clearInterval(id);
  }, [playing, range]);

  const fps = useFps(stress);
  const [theme] = useTheme();
  const colors = useMemo(
    () => ({ line: token("--color-line-strong"), accent: token("--color-fg-strong"), fg: token("--color-fg-strong"), muted: token("--color-muted"), bg: token("--color-base"), theme }),
    [theme],
  );
  const font = useMemo(() => getComputedStyle(document.body).fontFamily, []);

  const radius = useCallback((n: GraphNode) => {
    const deg = adj.degree.get(n.id) ?? 0;
    const k = n.kind === "entity" ? 3 : n.kind === "topic" ? 3 : n.kind === "fact" ? 2.2 : 1.6;
    // size grows with degree but is capped, so hubs don't swallow their labels
    return (k + Math.min(Math.sqrt(deg) * (n.kind === "entity" ? 0.9 : 0.5), 5)) * nodeScale;
  }, [adj, nodeScale]);

  const paintNode = useCallback(
    (node: N, ctx: CanvasRenderingContext2D, scale: number) => {
      const n = node as GraphNode & { x?: number; y?: number };
      const x = n.x ?? 0;
      const y = n.y ?? 0;
      const r = radius(n);
      const sup = timeState(n, time) === "superseded";
      const lit = !highlight || highlight.has(n.id);
      const c = nodeColor(n.kind, sup);
      const shape = nodeShape(n.kind, n.type);
      ctx.globalAlpha = lit ? 1 : 0.12;
      if (lit && highlight && (n.id === hover || matches?.has(n.id) || answerSet?.has(n.id))) {
        // selection ring: a hairline in the primary text colour, no glow
        drawShape(ctx, shape === "ring" ? "circle" : shape, x, y, r + 2.5 + 1 / scale);
        ctx.strokeStyle = colors.accent;
        ctx.lineWidth = 1.2 / scale + 0.3;
        ctx.stroke();
      }
      drawShape(ctx, shape, x, y, r);
      if (sup || shape === "ring") {
        if (sup) ctx.setLineDash([2 / scale, 2 / scale]);
        ctx.strokeStyle = c;
        ctx.lineWidth = 1.2 / scale + 0.4;
        ctx.stroke();
        ctx.setLineDash([]);
      } else {
        ctx.fillStyle = c;
        ctx.fill();
      }
      const showLabel = labels && (n.id === hover || (lit && highlight && highlight.size < 40) || (n.kind === "entity" && scale > 0.7) || (n.kind === "topic" && scale > 0.7) || scale > 2.6);
      if (showLabel && (lit || n.kind === "entity")) {
        const fs = Math.max(10 / scale, 1.5);
        ctx.font = `${n.kind === "entity" ? 600 : 400} ${fs}px ${font}`;
        ctx.textAlign = "center";
        ctx.textBaseline = "top";
        ctx.fillStyle = n.kind === "entity" ? colors.fg : colors.muted;
        const text = nodeLabel(n);
        ctx.fillText(text.length > 28 ? text.slice(0, 27) + "…" : text, x, y + r + 2 / scale);
      }
      ctx.globalAlpha = 1;
    },
    [radius, time, highlight, hover, matches, answerSet, colors, labels, font],
  );

  const paintArea = useCallback((node: N, color: string, ctx: CanvasRenderingContext2D) => {
    ctx.fillStyle = color;
    ctx.beginPath();
    ctx.arc(node.x ?? 0, node.y ?? 0, radius(node as GraphNode) + 2, 0, 2 * Math.PI);
    ctx.fill();
  }, [radius]);

  const linkColor = useCallback(
    (l: L) => {
      const s = endId(l.source as string);
      const t = endId(l.target as string);
      if (highlight) return highlight.has(s) && highlight.has(t) ? colors.accent : `${colors.line}22`;
      return l.type === "SUPERSEDES" ? colors.accent : `${colors.line}`;
    },
    [highlight, colors],
  );

  const onNodeClick = useCallback(
    (node: N) => {
      const n = node as GraphNode;
      if (n.synthetic) return;
      dispatch({ type: "select", id: n.id });
      const p = noteForNode(n, d.idToPath);
      if (p) openNote(p);
    },
    [d.idToPath, dispatch, openNote],
  );

  const focusFirst = () => {
    if (!matches?.size) return;
    const first = data.nodes.find((n) => matches.has(n.id));
    if (first?.x !== undefined && first.y !== undefined) {
      fg.current?.centerAt(first.x, first.y, 400);
      fg.current?.zoom(3, 400);
      dispatch({ type: "select", id: first.id });
    }
  };

  const hoverNode = hover ? (data.nodes.find((n) => n.id === hover) as GraphNode | undefined) : undefined;
  const visibleCount = data.nodes.filter(visible).length;

  if (!ws.graph.nodes.length) return <EmptyState title="The graph is empty">Add memories through the API or seed the demo with <code className="font-mono">make demo-seed</code>.</EmptyState>;

  return (
    <div className="relative h-full w-full overflow-hidden bg-base">
      <div ref={wrap} className="absolute inset-0" aria-label="Knowledge graph. Use the search box to find and focus nodes." role="img">
        {size.w > 0 && (
          <ForceGraph2D<GraphNode, GraphLink>
            ref={fg}
            width={size.w}
            height={size.h}
            graphData={data}
            backgroundColor={colors.bg}
            nodeId="id"
            nodeCanvasObject={paintNode}
            nodePointerAreaPaint={paintArea}
            nodeVisibility={visible}
            linkVisibility={(l: L) => {
              const s = l.source as N | string;
              const t = l.target as N | string;
              return typeof s === "object" && typeof t === "object" ? visible(s as GraphNode) && visible(t as GraphNode) : true;
            }}
            linkColor={linkColor}
            linkWidth={(l: L) => (highlight && highlight.has(endId(l.source as string)) && highlight.has(endId(l.target as string)) ? 1.6 : l.type === "SUPERSEDES" ? 1.2 : 0.6)}
            linkLineDash={(l: L) => (l.type === "SUPERSEDES" ? [3, 2] : null)}
            linkDirectionalArrowLength={(l: L) => (l.type === "SUPERSEDES" ? 3 : 0)}
            linkDirectionalArrowRelPos={1}
            onNodeHover={(n: N | null) => setHover(n ? (n.id as string) : null)}
            onNodeClick={onNodeClick}
            onBackgroundClick={() => dispatch({ type: "select", id: null })}
            onEngineStop={() => {
              if (fitted.current === data) return;
              fitted.current = data;
              fg.current?.zoomToFit(prefersReducedMotion() ? 0 : 400, 40, connected);
            }}
            cooldownTicks={stress ? 160 : 220}
            warmupTicks={stress ? 40 : 0}
            d3AlphaDecay={0.03}
            d3VelocityDecay={0.32}
            minZoom={0.2}
            maxZoom={12}
          />
        )}
      </div>

      {/* top toolbar */}
      <div className="pointer-events-none absolute inset-x-3 top-3 flex flex-wrap items-start gap-2">
        <label className="bg-panel pointer-events-auto flex h-9 w-full max-w-72 items-center gap-2 rounded-control border border-line px-2.5 focus-within:border-fg-strong sm:w-72">
          <Search className="size-3.5 text-faint" aria-hidden />
          <span className="sr-only">Search the graph</span>
          <input value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === "Enter" && focusFirst()} placeholder="Search nodes… (Enter to focus)" className="min-w-0 flex-1 bg-transparent text-sm placeholder:text-faint focus:outline-none" />
          {matches && <span className="font-mono text-xs text-faint">{matches.size}</span>}
          {q && (
            <button aria-label="Clear search" onClick={() => setQ("")} className="text-faint hover:text-fg">
              <X className="size-3.5" />
            </button>
          )}
        </label>
        <div className="bg-panel pointer-events-auto flex h-9 items-center gap-0.5 rounded-control border border-line px-1">
          {KINDS.map((k) => (
            <button
              key={k.kind}
              aria-pressed={kinds[k.kind]}
              onClick={() => setKinds((s) => ({ ...s, [k.kind]: !s[k.kind] }))}
              className={cx("rounded-control px-2 py-1 text-xs transition-soft", kinds[k.kind] ? "text-fg" : "text-faint line-through")}
            >
              {k.label}
            </button>
          ))}
        </div>
        <div className="bg-panel pointer-events-auto flex h-9 items-center gap-2 rounded-control border border-line px-2.5 text-xs">
          <label className="flex cursor-pointer items-center gap-1.5">
            <input type="checkbox" checked={local} onChange={(e) => setLocal(e.target.checked)} disabled={stress}  />
            Local graph
          </label>
          {local && !stress && (
            <label className="flex items-center gap-1.5 text-muted">
              depth
              <input type="range" min={1} max={3} value={depth} onChange={(e) => setDepth(Number(e.target.value))} className="w-16" aria-label="Local graph depth" />
              <span className="w-3 font-mono text-fg">{depth}</span>
            </label>
          )}
        </div>
        <div className="pointer-events-auto ml-auto flex items-center gap-1">
          {ui.lastAnswer && !stress && (
            <IconButton label="Highlight the last answer's subgraph" active={showAnswer} onClick={() => setShowAnswer((s) => !s)} className="bg-panel border border-line">
              <Sparkles className="size-4" />
            </IconButton>
          )}
          <IconButton label={stress ? "Back to real data" : `Stress test: ${STRESS_NODES} synthetic nodes`} active={stress} onClick={() => { setStress((s) => !s); setLocal(false); setTime(null); }} className="bg-panel border border-line">
            <FlaskConical className="size-4" />
          </IconButton>
          <IconButton label="Graph settings" active={settings} onClick={() => setSettings((s) => !s)} className="bg-panel border border-line">
            <Settings2 className="size-4" />
          </IconButton>
        </div>
      </div>

      {/* status chips */}
      <div className="pointer-events-none absolute top-15 left-3 flex flex-wrap gap-2 sm:top-14">
        {stress && (
          <Badge tone="warn" className="bg-panel">
            Synthetic stress test · {STRESS_NODES} generated nodes, not real data{fps !== null && ` · ${fps} fps`}
          </Badge>
        )}
        {local && center && !stress && <Badge tone="accent" className="bg-panel">Local graph around {nodeLabel(ws.graph.nodes.find((n) => n.id === center) ?? { id: center, kind: "entity" })}</Badge>}
        {time !== null && <Badge tone="neutral" className="bg-panel">As of {dateTime(new Date(time).toISOString())}</Badge>}
      </div>

      {/* settings panel */}
      <AnimatePresence>
        {settings && (
          <motion.div
            initial={{ opacity: 0, x: 12 }}
            animate={{ opacity: 1, x: 0 }}
            exit={{ opacity: 0, x: 12 }}
            transition={{ duration: 0.18 }}
            className="bg-panel absolute top-14 right-3 z-10 w-64 rounded-card border border-line-strong p-4 text-xs"
          >
            <p className="mb-3 text-fg-strong">Display</p>
            <Toggle label="Labels" checked={labels} onChange={setLabels} />
            <Toggle label="Show superseded facts" checked={showSuperseded} onChange={setShowSuperseded} />
            <Toggle label="Show orphans" checked={orphans} onChange={setOrphans} />
            <Slider label="Node size" value={nodeScale} min={0.5} max={2.5} step={0.1} onChange={setNodeScale} />
            <p className="mt-4 mb-3 text-fg-strong">Forces</p>
            <Slider label="Repel" value={-charge} min={5} max={300} step={5} onChange={(v) => setCharge(-v)} />
            <Slider label="Link distance" value={distance} min={8} max={160} step={2} onChange={setDistance} />
            <Slider label="Centre gravity" value={gravity} min={0} max={0.3} step={0.01} onChange={setGravity} />
            <button onClick={() => { setCharge(-60); setDistance(36); setGravity(0.06); setNodeScale(1); }} className="mt-3 text-muted underline-offset-4 hover:text-fg-strong hover:underline">
              Reset
            </button>
          </motion.div>
        )}
      </AnimatePresence>

      {/* hover card */}
      {hoverNode && (
        <div className="bg-panel pointer-events-none absolute right-3 bottom-24 max-w-xs rounded-card border border-line-strong p-3 text-xs sm:bottom-28">
          <p className="flex items-center gap-2">
            <ShapeIcon shape={nodeShape(hoverNode.kind, hoverNode.type)} color={nodeColor(hoverNode.kind, timeState(hoverNode, time) === "superseded")} outline={timeState(hoverNode, time) === "superseded"} />
            <span className="text-fg-strong">{hoverNode.kind === "fact" ? hoverNode.text : nodeLabel(hoverNode)}</span>
          </p>
          <p className="mt-1 font-mono text-xs text-faint">{hoverNode.id}</p>
          {hoverNode.kind === "fact" && (
            <p className="mt-1 text-muted">
              {timeState(hoverNode, time) === "superseded" ? "superseded" : "current"} · {adj.degree.get(hoverNode.id) ?? 0} links
            </p>
          )}
          {!hoverNode.synthetic && <p className="mt-1 text-faint">Click to open its note</p>}
        </div>
      )}

      {/* bottom: legend, timeline, zoom */}
      <div className="pointer-events-none absolute inset-x-3 bottom-3 flex flex-wrap items-end gap-2">
        <ul className="bg-panel pointer-events-auto hidden flex-wrap gap-x-3 gap-y-1 rounded-control border border-line px-3 py-2 text-xs text-muted md:flex md:max-w-80" aria-label="Legend">
          {LEGEND.map((l) => (
            <li key={l.label} className="flex items-center gap-1.5">
              <ShapeIcon shape={l.shape} color={`var(${l.varName})`} outline={l.outline} />
              {l.label}
            </li>
          ))}
        </ul>
        {range && !stress && (
          <div className="bg-panel pointer-events-auto order-first flex w-full min-w-0 items-center gap-2 rounded-control border border-line px-3 py-2 text-xs md:order-none md:w-auto md:max-w-xl md:flex-1">
            <IconButton label={playing ? "Pause timeline" : "Play timeline"} className="size-7" onClick={() => { if (!playing && time === null) setTime(range[0]); setPlaying((p) => !p); }}>
              {playing ? <Pause className="size-3.5" /> : <Play className="size-3.5" />}
            </IconButton>
            <input
              type="range"
              aria-label="Timeline: show the graph as of a date"
              min={range[0]}
              max={range[1]}
              step={60_000}
              value={time ?? range[1]}
              onChange={(e) => {
                setPlaying(false);
                const v = Number(e.target.value);
                setTime(v >= range[1] ? null : v);
              }}
              className="min-w-0 flex-1"
            />
            <span className="w-28 shrink-0 text-right font-mono text-xs text-muted">{time === null ? "now" : dateTime(new Date(time).toISOString()).replace(" UTC", "")}</span>
          </div>
        )}
        <div className="bg-panel pointer-events-auto ml-auto flex items-center gap-0.5 rounded-control border border-line p-0.5">
          <IconButton label="Zoom in" className="size-8" onClick={() => fg.current?.zoom((fg.current?.zoom() ?? 1) * 1.4, 200)}>
            <Plus className="size-4" />
          </IconButton>
          <IconButton label="Zoom out" className="size-8" onClick={() => fg.current?.zoom((fg.current?.zoom() ?? 1) / 1.4, 200)}>
            <Minus className="size-4" />
          </IconButton>
          <IconButton label="Fit to screen" className="size-8" onClick={() => fg.current?.zoomToFit(300, 48, connected)}>
            <Maximize2 className="size-4" />
          </IconButton>
          {local && (
            <IconButton label="Centre on note" className="size-8" onClick={() => fg.current?.zoomToFit(300, 80)}>
              <Crosshair className="size-4" />
            </IconButton>
          )}
        </div>
      </div>
      <p className="sr-only" aria-live="polite">
        {visibleCount} of {data.nodes.length} nodes visible{time !== null ? ` as of ${dateTime(new Date(time).toISOString())}` : ""}.
      </p>
    </div>
  );
}

function Toggle({ label, checked, onChange }: { label: string; checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <label className="mb-2 flex cursor-pointer items-center justify-between text-muted">
      {label}
      <input type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)}  />
    </label>
  );
}

function Slider({ label, value, min, max, step, onChange }: { label: string; value: number; min: number; max: number; step: number; onChange: (v: number) => void }) {
  return (
    <label className="mb-2 block text-muted">
      <span className="flex justify-between">
        {label} <span className="font-mono text-fg">{Number.isInteger(step) ? value : value.toFixed(2)}</span>
      </span>
      <input type="range" min={min} max={max} step={step} value={value} onChange={(e) => onChange(Number(e.target.value))} className="mt-1 w-full" />
    </label>
  );
}
