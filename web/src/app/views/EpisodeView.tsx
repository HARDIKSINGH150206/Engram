import { useEffect, useState } from "react";
import { getEpisode } from "../../lib/data";
import { dateTime, TRUST_LABEL } from "../../lib/text";
import type { Episode } from "../../lib/types";
import { useApp } from "../store";
import { FactRow } from "../RightPanel";
import { Badge, ErrorState, IdChip, Loading } from "../../components/ui";

/** A source turn by id (used when the OKF bundle has no sources/ note for it). */
export function EpisodeView({ id }: { id: string }) {
  const { ws, openId } = useApp();
  const [ep, setEp] = useState<Episode | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [n, setN] = useState(0);
  useEffect(() => {
    let alive = true;
    getEpisode(ws, id)
      .then((e) => {
        if (!alive) return;
        setEp(e);
        setErr(null);
      })
      .catch((e: unknown) => alive && setErr(e instanceof Error ? e.message : String(e)));
    return () => {
      alive = false;
    };
  }, [ws, id, n]);
  if (err) return <ErrorState title="Couldn't open this episode" detail={err} onRetry={() => setN((x) => x + 1)} />;
  if (!ep) return <Loading label="Loading episode" />;
  const facts = ws.facts.filter((f) => f.episode_id === id || f.source_episodes.includes(id));
  return (
    <div className="h-full overflow-y-auto">
      <article className="mx-auto max-w-3xl px-6 py-8 sm:px-10">
        <p className="flex flex-wrap items-center gap-2">
          <IdChip id={ep.id} />
          <Badge>{ep.source_type}</Badge>
          <Badge tone={ep.trust === 1 ? "warn" : ep.trust === 3 ? "ok" : "neutral"}>{TRUST_LABEL[ep.trust]}</Badge>
          {ep.injection_flags.map((f) => (
            <Badge key={f} tone="danger">
              {f}
            </Badge>
          ))}
        </p>
        <h1 className="mt-4 text-2xl font-semibold text-fg-strong">
          {ep.source_id} #{ep.turn_index} {ep.speaker && <span className="text-muted">({ep.speaker})</span>}
        </h1>
        <p className="mt-1 text-[12px] text-faint">{dateTime(ep.occurred_at)}</p>
        <blockquote className="mt-6 rounded-card border border-line bg-panel p-5 text-[15px] leading-relaxed text-fg">{ep.text_redacted}</blockquote>
        {ep.pii_found.length > 0 && <p className="mt-3 text-[12px] text-muted">Redacted before storage: {ep.pii_found.join(", ")}</p>}
        <h2 className="mt-8 mb-3 text-sm font-semibold text-fg-strong">Facts from this turn</h2>
        {facts.length ? (
          <ul className="space-y-1.5">
            {facts.map((f) => (
              <FactRow key={f.id} f={f} onOpen={openId} />
            ))}
          </ul>
        ) : (
          <p className="text-[13px] text-faint">No facts were extracted from this turn.</p>
        )}
      </article>
    </div>
  );
}
