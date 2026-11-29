"""CLI (Typer): health, ingest, ask, facts, forget, export-okf, reindex, topics, seed-demo.

Spec: docs/04-api-spec.md §3. Thin layer over ``engram.api.Engram`` (CLAUDE.md rule 2).
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Annotated, Any

import typer
from rich.console import Console
from rich.table import Table

from engram.config import Settings, configure_logging, get_settings
from engram.errors import EngramError
from engram.graph.schema import SourceType, parse_dt
from engram.models import AblationFlags

app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    help="Engram — local, auditable graph memory for AI agents.",
)
console = Console()

NsOpt = Annotated[str, typer.Option("--ns", help="namespace")]
SCAM_FILES = [
    "data/scam_chats/day1.jsonl",
    "data/scam_chats/day2.jsonl",
    "data/scam_chats/day3.jsonl",
]


def _engram(settings: Settings | None = None, fake: bool | None = None) -> Any:
    from engram.api import Engram

    s = settings or get_settings()
    if fake is not None:
        s = s.model_copy(update={"fake_llm": fake})
    configure_logging(s)
    return Engram(s)


def _dt(value: str | None) -> datetime | None:
    if not value:
        return None
    dt = parse_dt(value if "T" in value else value + "T23:59:59Z")
    return dt


def _fail(exc: Exception) -> None:
    console.print(f"[red]error:[/red] {exc}")
    raise typer.Exit(code=2)


@app.command()
def health() -> None:
    """LM Studio reachable? models listed? database ok?"""
    h = _engram().health()
    console.print_json(h.model_dump_json())
    raise typer.Exit(code=0 if h.ok else 1)


@app.command()
def ingest(
    ns: NsOpt,
    file: Annotated[Path, typer.Option("--file", exists=True, readable=True)],
    source_type: Annotated[str | None, typer.Option("--source-type")] = None,
    no_trust: Annotated[bool, typer.Option("--no-trust", help="ablation: trust gate off")] = False,
) -> None:
    """Ingest a JSONL conversation (docs/04 §4) or a .txt/.md/.pdf document."""
    e = _engram()
    try:
        if file.suffix == ".jsonl":
            st = SourceType(source_type) if source_type else None
            results = e.ingest_jsonl(file, namespace=ns, source_type=st, no_trust=no_trust)
        else:
            results = e.add_document(file, namespace=ns, actor="cli")
    except EngramError as exc:
        _fail(exc)
    counts: dict[str, int] = {}
    for r in results:
        counts[r.status] = counts.get(r.status, 0) + 1
    facts = sum(len(r.facts_inserted) for r in results)
    sup = sum(len(r.facts_superseded) for r in results)
    conf = sum(len(r.conflicts_opened) for r in results)
    console.print(
        f"{len(results)} episodes {counts} · {facts} facts inserted · "
        f"{sup} superseded · {conf} conflicts"
    )
    for r in results:
        if r.blocked_reason:
            console.print(f"[yellow]{r.episode_id}[/yellow] {r.blocked_reason}")


@app.command()
def ask(
    question: str,
    ns: NsOpt,
    as_of: Annotated[str | None, typer.Option("--as-of")] = None,
    mode: Annotated[str, typer.Option("--mode")] = "auto",
    naive: Annotated[bool, typer.Option("--naive", help="RAG-only baseline")] = False,
    ablate: Annotated[str | None, typer.Option("--ablate")] = None,
    as_json: Annotated[bool, typer.Option("--json")] = False,
) -> None:
    """Ask a question; prints the cited answer and the meter."""
    e = _engram()
    try:
        if naive:
            res = e.ask_baseline(question, namespace=ns, system="rag", as_of=_dt(as_of))
        else:
            res = e.ask(
                question,
                namespace=ns,
                as_of=_dt(as_of),
                mode=mode,
                ablate=AblationFlags.parse(ablate),
                actor="cli",
            )
    except EngramError as exc:
        _fail(exc)
    if as_json:
        console.print_json(res.model_dump_json())
        return
    style = "grey50" if res.abstained else "bold"
    console.print(f"[{style}]{res.answer}[/{style}]")
    if res.abstained:
        console.print(f"[grey50](abstained: {res.abstain_reason})[/grey50]")
    for c in res.citations:
        console.print(f"  [cyan]{c.episode_id}[/cyan] {c.occurred_at.date()} {c.snippet[:100]}")
    m = res.meter
    console.print(
        f"[grey50]plan={res.plan.mode} hops={res.plan.hops} temporal={res.plan.temporal}"
        f" · tokens {m.tokens_in}/{m.tokens_out} · {m.latency_ms} ms · retries "
        f"{m.retries}{' · DEGRADED' if m.degraded else ''} · ask_id {res.ask_id}"
        "[/grey50]"
    )
    for w in res.warnings:
        console.print(f"[yellow]warning:[/yellow] {w}")


@app.command()
def facts(
    ns: NsOpt,
    entity: Annotated[str | None, typer.Option("--entity")] = None,
    predicate: Annotated[str | None, typer.Option("--predicate")] = None,
    history: Annotated[bool, typer.Option("--history")] = False,
    as_of: Annotated[str | None, typer.Option("--as-of")] = None,
    limit: Annotated[int, typer.Option("--limit")] = 100,
    plain: Annotated[bool, typer.Option("--plain", help="tab-separated output")] = False,
) -> None:
    """List facts (current by default)."""
    try:
        rows = _engram().list_facts(
            namespace=ns,
            entity=entity,
            predicate=predicate,
            include_history=history,
            as_of=_dt(as_of),
            limit=limit,
        )
    except EngramError as exc:
        _fail(exc)
    if plain:
        for f in rows:
            until = f.valid_to.isoformat() if f.valid_to else ""
            typer.echo(
                "\t".join(
                    [
                        f.id,
                        f.subject,
                        f.predicate,
                        f.object,
                        f.valid_from.isoformat(),
                        until,
                        f.trust.name.lower(),
                        f.status.value,
                    ]
                )
            )
        return
    t = Table("id", "subject", "predicate", "object", "valid", "trust", "status")
    for f in rows:
        until = f.valid_to.date().isoformat() if f.valid_to else "now"
        t.add_row(
            f.id,
            f.subject,
            f.predicate,
            f.object[:40],
            f"{f.valid_from.date()} → {until}",
            f.trust.name.lower(),
            f.status.value,
        )
    console.print(t)


@app.command()
def forget(
    target_id: str,
    ns: NsOpt,
    yes: Annotated[bool, typer.Option("--yes", help="skip the interactive confirmation")] = False,
) -> None:
    """Forget a fact / entity / episode with cascade (preview first)."""
    e = _engram()
    try:
        preview = e.forget(target_id, namespace=ns, actor="cli")
        console.print_json(json.dumps(preview.cascade))
        if not yes and not typer.confirm("Erase all of the above?"):
            raise typer.Exit(code=1)
        res = e.forget(target_id, namespace=ns, confirm_token=preview.token, actor="cli")
    except EngramError as exc:
        _fail(exc)
    console.print(f"forgotten: {json.dumps(res.forgotten)}")


@app.command("export-okf")
def export_okf(ns: NsOpt, out: Annotated[Path | None, typer.Option("--out")] = None) -> None:
    """Regenerate the OKF bundle for a namespace from SQLite."""
    path = _engram().export_okf(namespace=ns, out_dir=out)
    console.print(f"OKF bundle written to {path}")


@app.command()
def reindex(ns: NsOpt) -> None:
    """Rebuild Chroma + BM25 from SQLite."""
    console.print(f"indexed {_engram().reindex(namespace=ns)} documents")


@app.command()
def topics(ns: NsOpt) -> None:
    """Recompute community detection (Louvain) topics."""
    console.print(f"{_engram().compute_topics(namespace=ns)} topics")


@app.command()
def conflicts(ns: NsOpt, status: Annotated[str, typer.Option("--status")] = "open") -> None:
    """List conflicts waiting for review."""
    for c in _engram().conflicts(namespace=ns, status=status):
        console.print(
            f"#{c.id} [{c.status}] {c.reason}\n  existing: {c.existing.text} "
            f"({c.existing.trust.name.lower()})\n  proposed: {c.proposed.text} "
            f"({c.proposed.trust.name.lower()})"
        )


@app.command()
def resolve(
    conflict_id: int,
    ns: NsOpt,
    decision: Annotated[str, typer.Option("--decision")] = "kept_existing",
) -> None:
    """Resolve a conflict: kept_existing | accepted_new | dismissed."""
    try:
        c = _engram().resolve_conflict(
            conflict_id,
            namespace=ns,
            decision=decision,
            actor="cli",
        )
    except EngramError as exc:
        _fail(exc)
    console.print(f"conflict #{c.id} → {c.status}")


@app.command()
def confirm(fact_id: str, ns: NsOpt) -> None:
    """Raise a fact to user_confirmed trust."""
    try:
        f = _engram().confirm_fact(fact_id, namespace=ns, actor="cli")
    except EngramError as exc:
        _fail(exc)
    console.print(f"{f.id} is now {f.trust.name.lower()}")


@app.command()
def stats(ns: NsOpt) -> None:
    console.print_json(_engram().stats(namespace=ns).model_dump_json())


@app.command("retry-pending")
def retry_pending() -> None:
    """Re-extract episodes queued while LM Studio was down."""
    res = _engram().retry_pending()
    console.print(f"retried {len(res)} episodes")


@app.command("seed-demo")
def seed_demo(
    ns: Annotated[str, typer.Option("--ns")] = "scamshield",
    live: Annotated[bool, typer.Option("--live", help="extract with LM Studio")] = False,
) -> None:
    """Build the seeded Scam Shield namespace (docs/05 beat 2 fallback).

    Default uses the deterministic rule extractor so the seed is identical on every machine;
    ``--live`` uses the configured LM Studio extractor instead. Days 1-2 only (day 3 and the
    poison document are ingested live on stage); the user's "scammer" judgement is confirmed,
    as the presenter does before the demo (docs/05 §3)."""
    s = get_settings().model_copy(update={"user_aliases": "Asha"})
    e = _engram(s, fake=not live)
    for f in SCAM_FILES[:2]:
        e.ingest_jsonl(f, namespace=ns, actor="cli")
    for fact in e.list_facts(namespace=ns, predicate="assessed_as"):
        if fact.object == "scammer" and fact.trust.name != "USER_CONFIRMED":
            e.confirm_fact(fact.id, namespace=ns, actor="cli")
    e.compute_topics(namespace=ns)
    path = e.export_okf(namespace=ns)
    console.print(f"seeded {ns}: {e.stats(namespace=ns).model_dump_json()} · OKF at {path}")


def main() -> None:
    app()


if __name__ == "__main__":
    main()
