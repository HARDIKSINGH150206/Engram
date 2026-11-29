"""Terminal review of the gold drafts → training/data/gold_test.jsonl (docs/09 §4.3, ADR-0023).

One item at a time: input text + draft facts in readable form. Keys:

    Enter  accept the draft (validated first)
    e      edit the draft JSON in $EDITOR (validated on save; invalid edits are rejected)
    d      delete the item from the gold set
    s      skip for now (shown again next run)
    q      save and quit

Every decision is appended to ``gold_review_progress.jsonl`` at once, so a rerun resumes where
you left off. ``gold_test.jsonl`` is rewritten from the decisions on every quit / finish.

    python scripts/review_gold.py
    python scripts/review_gold.py --only 003,018,026     # re-review just these ids

``--only`` takes id numbers (``003`` = ``s4242_00003``; the number after the last ``_``),
reopens those items whatever their earlier decision, and leaves every other decision as it is.
A reopened item that is skipped (or not reached before ``q``) keeps its earlier decision.
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pydantic import ValidationError

from engram.graph.predicates import (
    CORE,
    COUNT_PREFIX,
    SYNONYMS,
    is_blocklisted,
    normalize_predicate,
)
from engram.graph.schema import NONE_OBJECT, ExtractionResult, evidence_in_source
from engram.guardrails.rails import extract_json, rule_errors

DATA = Path("training/data")
RAW = DATA / "gold_test_raw.jsonl"
OUT = DATA / "gold_test.jsonl"
PROGRESS = DATA / "gold_review_progress.jsonl"
MARKER = "TEXT (extract facts from this only):\n"
TEXT_KEY = "_input_text_read_only"  # shown in the editor for reference, stripped on save
ACTIONS = ("accepted", "edited", "deleted")


# ---- data ------------------------------------------------------------------------------------


def input_text(item: dict[str, Any]) -> str:
    user = [m["content"] for m in item["prompt"] if m["role"] == "user"][-1]
    return user.split(MARKER, 1)[-1]


def draft_content(item: dict[str, Any]) -> str:
    return str(item["completion"][0]["content"])


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def load_progress(path: Path) -> dict[str, dict[str, Any]]:
    """Latest decision per id (the file is append-only; later lines win)."""
    return {row["id"]: row for row in read_jsonl(path)}


def append_progress(path: Path, row: dict[str, Any]) -> None:
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        fh.flush()


# ---- validation ------------------------------------------------------------------------------


def validate(content: str, source: str) -> tuple[ExtractionResult | None, list[str], list[str]]:
    """(result, errors, warnings). ``result`` is None when there are errors.

    Errors: not JSON, schema violations, secrets, bad/synonym/blocklisted predicates, a subject
    or entity object that is not a declared entity, evidence not verbatim in the input.
    Warnings: predicates outside the core vocabulary (allowed by docs/03, but check first).
    """
    try:
        data = json.loads(extract_json(content))
    except json.JSONDecodeError as exc:
        return None, [f"not valid JSON: {exc}"], []
    if isinstance(data, dict):
        data.pop(TEXT_KEY, None)
    try:
        result = ExtractionResult.model_validate(data)
    except ValidationError as exc:
        errs = [f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()]
        return None, errs, []
    errors = rule_errors(result.model_dump())
    warnings: list[str] = []
    names = {e.name.casefold() for e in result.entities}
    for e in result.entities:
        names.update(a.casefold() for a in e.aliases)
    for i, f in enumerate(result.facts):
        p = f.predicate
        norm = normalize_predicate(p)
        if p in SYNONYMS:
            errors.append(f"facts[{i}].predicate {p!r}: use the core predicate {SYNONYMS[p]!r}")
        elif norm != p:
            errors.append(f"facts[{i}].predicate {p!r}: write it as {norm!r}")
        elif is_blocklisted(p):
            errors.append(f"facts[{i}].predicate {p!r} is a blocked meta predicate")
        elif p not in CORE and not p.startswith(COUNT_PREFIX):
            warnings.append(f"facts[{i}].predicate {p!r} is not a core predicate (allowed)")
        if f.subject.casefold() not in names:
            errors.append(f"facts[{i}].subject {f.subject!r} is not a declared entity")
        if f.object_is_entity and f.object.casefold() not in names:
            errors.append(f"facts[{i}].object {f.object!r} has object_is_entity but no entity")
        if not evidence_in_source(f.evidence, source):
            errors.append(f"facts[{i}].evidence is not a verbatim span of the input text")
    return (None if errors else result), errors, warnings


# ---- display ---------------------------------------------------------------------------------


def render(item: dict[str, Any], content: str, pos: str) -> str:
    lines = [f"\n{'=' * 78}", f"{pos}  {item['id']}  slice={item.get('slice', '?')}", ""]
    if item.get("prefixed"):
        lines.insert(2, f"auto-corrected by scripts/prefix_gold.py: {', '.join(item['prefixed'])}")
    lines += ["TEXT:", *[f"  {ln}" for ln in input_text(item).splitlines()], ""]
    try:
        r = ExtractionResult.model_validate_json(extract_json(content))
    except ValidationError:
        return "\n".join([*lines, "DRAFT (unparseable):", content])
    ents = ", ".join(f"{e.name} ({e.type})" for e in r.entities) or "—"
    lines.append(f"ENTITIES: {ents}")
    lines.append("FACTS:" if r.facts else "FACTS: — none —")
    for n, f in enumerate(r.facts, 1):
        obj = f.object if f.object != NONE_OBJECT else "<none>"
        kind = "entity" if f.object_is_entity else "literal"
        lines.append(
            f"  {n}. {f.subject} —{f.predicate}→ {obj}   [{kind}, conf {f.confidence:.2f}]"
        )
        extra = [f"qualifier: {f.qualifier}"] if f.qualifier else []
        extra += [f"valid_from: {f.valid_from}"] if f.valid_from else []
        lines.append(
            f'     evidence: "{f.evidence}"' + (f"   ({'; '.join(extra)})" if extra else "")
        )
    _, errors, warnings = validate(content, input_text(item))
    lines += [f"  ✗ {e}" for e in errors] + [f"  ! {w}" for w in warnings]
    return "\n".join(lines)


# ---- editing ---------------------------------------------------------------------------------


def editor_command() -> list[str]:
    cmd = os.environ.get("VISUAL") or os.environ.get("EDITOR")
    if not cmd:
        cmd = next((c for c in ("nano", "vim", "vi") if shutil.which(c)), "vi")
    return shlex.split(cmd)


def edit_in_editor(content: str, source: str) -> str:
    """Open the draft (plus the input text for reference) in $EDITOR; return the saved text."""
    try:
        data = json.loads(extract_json(content))
        shown = json.dumps({TEXT_KEY: source, **data}, indent=2, ensure_ascii=False)
    except json.JSONDecodeError:
        shown = content
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as fh:
        fh.write(shown + "\n")
        path = fh.name
    try:
        subprocess.run([*editor_command(), path], check=False)
        return Path(path).read_text(encoding="utf-8")
    finally:
        Path(path).unlink(missing_ok=True)


# ---- review loop -----------------------------------------------------------------------------


def build_gold(items: list[dict[str, Any]], progress: dict[str, dict[str, Any]]) -> list[dict]:
    out = []
    for it in items:
        row = progress.get(it["id"])
        if not row or row["action"] not in ("accepted", "edited"):
            continue
        rec = {k: v for k, v in it.items() if k not in ("needs_review", "completion", "prefixed")}
        rec["completion"] = [{"role": "assistant", "content": row["content"]}]
        rec["review"] = row["action"]
        out.append(rec)
    return out


def counts(items: list[dict[str, Any]], progress: dict[str, dict[str, Any]]) -> dict[str, int]:
    c = dict.fromkeys(ACTIONS, 0)
    for it in items:
        row = progress.get(it["id"])
        if row and row["action"] in c:
            c[row["action"]] += 1
    c["skipped"] = len(items) - sum(c.values())
    return c


def id_number(item_id: str) -> int | None:
    tail = item_id.rsplit("_", 1)[-1]
    return int(tail) if tail.isdigit() else None


def select_only(items: list[dict[str, Any]], spec: str) -> tuple[set[str], list[str]]:
    """Ids matching the comma-separated numbers in ``spec``, and the numbers with no item."""
    by_num = {id_number(it["id"]): it["id"] for it in items}
    ids, missing = set(), []
    for raw in (x.strip() for x in spec.split(",")):
        if not raw:
            continue
        iid = by_num.get(int(raw)) if raw.isdigit() else None
        if iid is None:
            missing.append(raw)
        else:
            ids.add(iid)
    return ids, missing


def review(
    items: list[dict[str, Any]],
    progress_path: Path,
    out_path: Path,
    *,
    only: set[str] | None = None,
    ask: Callable[[str], str] = input,
    edit: Callable[[str, str], str] = edit_in_editor,
    say: Callable[[str], None] = print,
) -> dict[str, int]:
    progress = load_progress(progress_path)
    if only is not None:
        todo = [it for it in items if it["id"] in only]
        say(f"re-reviewing {len(todo)} of {len(items)} gold drafts (--only); others unchanged")
    else:
        todo = [it for it in items if it["id"] not in progress]
        reviewed = len(items) - len(todo)
        say(f"{len(items)} gold drafts: {reviewed} already reviewed, {len(todo)} to go")
    for n, it in enumerate(todo, 1):
        source, content = input_text(it), draft_content(it)
        pending: str | None = None  # last (invalid) edit, reopened by the next 'e'
        done = n if only is not None else len(items) - len(todo) + n
        prev = progress.get(it["id"], {}).get("action")
        pos = f"[{done}/{len(todo) if only is not None else len(items)}]"
        say(render(it, content, pos + (f" (was {prev})" if prev else "")))
        while True:
            key = ask("[Enter]=accept  e=edit  d=delete  s=skip  q=save+quit > ").strip().lower()
            if key == "q":
                return finish(items, progress_path, out_path, say)
            if key == "s":
                break
            if key == "d":
                append_progress(progress_path, {"id": it["id"], "action": "deleted"})
                break
            if key == "":
                result, errors, _ = validate(content, source)
                if result is None:
                    say(
                        "Cannot accept as is — fix with 'e':\n"
                        + "\n".join(f"  ✗ {e}" for e in errors)
                    )
                    continue
                row = {"id": it["id"], "action": "accepted", "content": result.model_dump_json()}
                append_progress(progress_path, row)
                break
            if key == "e":
                edited = edit(pending or content, source)
                result, errors, warnings = validate(edited, source)
                if result is None:
                    pending = edited
                    say("Edit rejected (nothing saved; 'e' reopens your edit):")
                    say("\n".join(f"  ✗ {e}" for e in errors))
                    continue
                for w in warnings:
                    say(f"  ! {w}")
                row = {"id": it["id"], "action": "edited", "content": result.model_dump_json()}
                append_progress(progress_path, row)
                say(render(it, row["content"], "  saved →"))
                break
            say("Unknown key.")
    return finish(items, progress_path, out_path, say)


def finish(
    items: list[dict[str, Any]], progress_path: Path, out_path: Path, say: Callable[[str], None]
) -> dict[str, int]:
    progress = load_progress(progress_path)
    gold = build_gold(items, progress)
    out_path.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in gold), encoding="utf-8"
    )
    c = counts(items, progress)
    say(
        f"\nwrote {len(gold)} items → {out_path}\n"
        f"accepted {c['accepted']}, edited {c['edited']}, deleted {c['deleted']}, "
        f"skipped/unreviewed {c['skipped']}"
        + ("  (rerun to review the rest)" if c["skipped"] else "")
    )
    return c


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--raw", type=Path, default=RAW)
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--progress", type=Path, default=PROGRESS)
    ap.add_argument("--only", help="comma-separated id numbers to re-review, e.g. 003,018,026")
    a = ap.parse_args()
    items = read_jsonl(a.raw)
    if not items:
        print(f"no drafts in {a.raw}; run: python training/make_labels.py --gold --local")
        return 1
    only = None
    if a.only is not None:
        only, missing = select_only(items, a.only)
        if missing:
            print(f"no item with id number: {', '.join(missing)} (ids in {a.raw.name} have gaps)")
        if not only:
            return 1
    try:
        review(items, a.progress, a.out, only=only)
    except (KeyboardInterrupt, EOFError):
        print("\ninterrupted; progress is saved. Rerun to resume.")
        finish(items, a.progress, a.out, print)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
