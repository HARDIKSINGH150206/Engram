"""Teacher labelling with validation + self-consistency filter -> SFT chat records.

Spec: docs/09 §4.2, ADR-0005, ADR-0022. The teacher is any OpenAI-compatible endpoint
(``TEACHER_*`` in .env; inputs are synthetic so nothing private leaves the laptop). Fallback: the
local LM Studio answerer (``--local``). Each input is labelled twice (temperature 0 and 0.3); only
facts present in both survive, and examples with < 50 % agreement are dropped. Predicates are
normalized to the core vocabulary. Output is prompt/completion chat records for TRL:

    {"prompt": [system, user], "completion": [{"role": "assistant", "content": <json>}]}

Free-tier friendly: calls are paced (``TEACHER_RPM``), 429/5xx/timeouts back off exponentially
(``TEACHER_BACKOFF_MAX_S``, ``TEACHER_MAX_WAIT_S``), and every finished input is appended to a
checkpoint (``training/data/*_checkpoint.jsonl``) so an interrupted run resumes where it stopped.
Smoke-test first:

    python training/make_labels.py --limit 5        # then the full run reuses those 5
    python training/make_labels.py [--local] [--limit N] [--gold] [--fresh]
"""

from __future__ import annotations

import argparse
import json
import logging
import random
import re
import sys
import time
from collections.abc import Callable, Iterable
from datetime import datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from engram.config import Settings, get_settings
from engram.errors import LMUnavailable
from engram.extract import prompts
from engram.extract.lmstudio import LLM, LLMResponse, LMStudioClient
from engram.graph.predicates import normalize_predicate
from engram.graph.schema import ExtractionResult, SourceType, normalize_text
from engram.guardrails.injection import scan
from engram.guardrails.rails import SchemaGuard

LOG = logging.getLogger("engram.labels")
DATA = Path(__file__).parent / "data"
SCHEMA = ExtractionResult.model_json_schema()
# A 429 that names a daily quota will not clear by waiting minutes: stop and resume tomorrow.
_DAILY_QUOTA = re.compile(r"per[ _-]?day|PerDay|daily", re.IGNORECASE)
_RETRY_IN = re.compile(r"retry in (\d+(?:\.\d+)?)s|retryDelay'?\"?:\s*'?\"?(\d+)s", re.IGNORECASE)


def _full_text(exc: BaseException) -> str:
    """The un-truncated provider message (the LMUnavailable text is capped for logs)."""
    return f"{exc} {exc.__cause__}" if exc.__cause__ is not None else str(exc)


def _retry_after(text: str) -> float | None:
    m = _RETRY_IN.search(text)
    return float(m.group(1) or m.group(2)) if m else None


class TeacherError(Exception):
    """The teacher failed in a way the run cannot wait out. Progress is checkpointed."""


def teacher(settings: Settings, local: bool) -> tuple[LLM, str, Settings]:
    """Pick the teacher client. Never silently falls back when ``TEACHER_*`` is half-configured."""
    if local:
        return LMStudioClient(settings, label="LM Studio"), settings.answer_model, settings
    fields = {
        "TEACHER_BASE_URL": settings.teacher_base_url,
        "TEACHER_API_KEY": settings.teacher_api_key,
        "TEACHER_MODEL": settings.teacher_model,
    }
    missing = [k for k, v in fields.items() if not v]
    if missing:
        raise TeacherError(
            f"hosted teacher not configured ({', '.join(missing)} empty in .env); "
            "set them or pass --local to use the LM Studio answerer"
        )
    s = settings.model_copy(
        update={
            "lmstudio_base_url": settings.teacher_base_url,
            "lmstudio_api_key": settings.teacher_api_key,
            "llm_response_format": settings.teacher_response_format,
            "llm_max_retries": 0,  # PacedTeacher owns waiting, so backoff is long and visible
        }
    )
    return LMStudioClient(s, label="teacher"), settings.teacher_model, s


class PacedTeacher:
    """Wraps an :class:`LLM` with request pacing and long exponential backoff on retryable errors.

    Retryable = 429, 5xx, timeouts, connection errors (``LMUnavailable.retryable``). A 429 for a
    *daily* quota, and any non-retryable error (401/403 auth, 404 model, 400), raise
    :class:`TeacherError` at once. ``sleep``/``clock`` are injectable for tests.
    """

    def __init__(
        self,
        llm: LLM,
        *,
        rpm: float,
        backoff_max_s: float,
        max_wait_s: float,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.llm = llm
        self.name = llm.name
        self.min_interval = 60.0 / rpm if rpm > 0 else 0.0
        self.backoff_max_s = backoff_max_s
        self.max_wait_s = max_wait_s
        self._sleep = sleep
        self._clock = clock
        self._last: float | None = None
        self.calls = 0
        self.retries = 0

    def _pace(self) -> None:
        if self._last is not None and self.min_interval:
            gap = self.min_interval - (self._clock() - self._last)
            if gap > 0:
                self._sleep(gap)
        self._last = self._clock()

    def chat(self, messages: list[dict[str, str]], **kw: Any) -> LLMResponse:
        waited, attempt = 0.0, 0
        while True:
            self._pace()
            self.calls += 1
            try:
                return self.llm.chat(messages, **kw)
            except LMUnavailable as exc:
                if not exc.retryable:
                    raise TeacherError(str(exc)) from exc
                full = _full_text(exc)
                if exc.status_code == 429 and _DAILY_QUOTA.search(full):
                    hint = _retry_after(full)
                    when = f" (provider says retry in {hint / 3600:.1f} h)" if hint else ""
                    raise TeacherError(f"daily quota exhausted{when}: {exc}") from exc
                delay = 5.0 * 2**attempt
                hint = _retry_after(full)
                if hint is not None:
                    delay = max(delay, hint + 1.0)
                delay = min(self.backoff_max_s, delay)
                if waited + delay > self.max_wait_s:
                    raise TeacherError(f"still failing after waiting {waited:.0f}s: {exc}") from exc
                LOG.warning(
                    "teacher %s; retry %d in %.0fs",
                    f"HTTP {exc.status_code}" if exc.status_code else "unreachable",
                    attempt + 1,
                    delay,
                )
                self._sleep(delay)
                waited += delay
                attempt += 1
                self.retries += 1

    def list_models(self) -> list[str]:
        return self.llm.list_models()


def messages_for(item: dict[str, Any]) -> tuple[list[dict[str, str]], str]:
    """The student sees exactly what the production extractor sees: injection-stripped text."""
    st = SourceType(item["source_type"])
    clean = scan(item["text"], source_type=st).clean_text or item["text"]
    msgs = prompts.extractor_messages(
        clean,
        speaker=item.get("speaker"),
        source_type=st.value,
        occurred_at=datetime.fromisoformat(item["occurred_at"]),
    )
    return msgs, clean


def _key(f: Any) -> tuple[str, str, str]:
    return (
        normalize_text(f.subject).casefold(),
        normalize_predicate(f.predicate),
        normalize_text(f.object).casefold(),
    )


def label(
    llm: LLM,
    model: str,
    guard: SchemaGuard,
    item: dict[str, Any],
    temperature: float,
    max_tokens: int = 1024,
) -> tuple[ExtractionResult | None, str]:
    """One teacher labelling, validated: (result or ``None`` if invalid, raw text).

    Endpoint errors propagate."""
    msgs, clean = messages_for(item)
    r = llm.chat(
        msgs,
        task="extract",
        model=model,
        max_tokens=max_tokens,
        temperature=temperature,
        json_schema=SCHEMA,
    )
    out = guard.validate(r.text, clean)
    return (out.result if out.ok else None), r.text


def consistent(a: ExtractionResult, b: ExtractionResult) -> tuple[ExtractionResult, float]:
    """Facts present in both labellings (normalized key); agreement = |A and B| / |A or B|."""
    kb = {_key(f) for f in b.facts}
    kept = [
        f.model_copy(update={"predicate": normalize_predicate(f.predicate)})
        for f in a.facts
        if _key(f) in kb
    ]
    total = len({_key(f) for f in a.facts} | kb)
    agreement = 1.0 if total == 0 else len(kept) / total
    names = {f.subject.casefold() for f in kept} | {
        f.object.casefold() for f in kept if f.object_is_entity
    }
    ents = [e for e in a.entities if e.name.casefold() in names]
    return ExtractionResult(entities=ents, facts=kept), agreement


def record(item: dict[str, Any], result: ExtractionResult) -> dict[str, Any]:
    msgs, _ = messages_for(item)
    return {
        "id": item["id"],
        "slice": item["slice"],
        "prompt": msgs,
        "completion": [{"role": "assistant", "content": result.model_dump_json()}],
    }


# ---- checkpoint -------------------------------------------------------------------------------


def load_checkpoint(path: Path, model: str) -> dict[str, dict[str, Any]]:
    """Finished rows by input id. Refuses to mix teachers (use ``--fresh`` to start over)."""
    if not path.exists():
        return {}
    rows: dict[str, dict[str, Any]] = {}
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:  # torn last line from a hard kill: redo that item
            LOG.warning("%s:%d unreadable, ignoring", path.name, n)
            continue
        if row.get("teacher") != model:
            raise TeacherError(
                f"{path.name} was made with teacher {row.get('teacher')!r}, not {model!r}; "
                "pass --fresh to discard it"
            )
        rows[row["id"]] = row
    return rows


def _dump(r: ExtractionResult | None) -> str | None:
    return None if r is None else r.model_dump_json()


def _load(s: str | None) -> ExtractionResult | None:
    return None if s is None else ExtractionResult.model_validate_json(s)


def run_labels(
    llm: LLM,
    model: str,
    guard: SchemaGuard,
    items: Iterable[dict[str, Any]],
    checkpoint: Path,
    *,
    temperatures: tuple[float, ...],
    max_tokens: int,
) -> dict[str, dict[str, Any]]:
    """Label every item not already in ``checkpoint``; append each finished item immediately."""
    items = list(items)
    done = load_checkpoint(checkpoint, model)
    todo = [it for it in items if it["id"] not in done]
    LOG.info(
        "%d inputs: %d done in checkpoint, %d to label",
        len(items),
        len(items) - len(todo),
        len(todo),
    )
    checkpoint.parent.mkdir(parents=True, exist_ok=True)
    with checkpoint.open("a", encoding="utf-8") as fh:
        for i, it in enumerate(todo, 1):
            pairs = [label(llm, model, guard, it, t, max_tokens) for t in temperatures]
            row = {
                "id": it["id"],
                "teacher": model,
                "results": [_dump(r) for r, _ in pairs],
                # raw text of invalid outputs only, so failures can be diagnosed later
                "invalid_raw": [None if r is not None else raw[:2000] for r, raw in pairs],
            }
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            fh.flush()
            done[it["id"]] = row
            if i % 25 == 0 or i == len(todo):
                LOG.info("%d/%d labelled this run", i, len(todo))
    return done


def build_dataset(
    items: list[dict[str, Any]], done: dict[str, dict[str, Any]]
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    kept: list[dict[str, Any]] = []
    counts = {"dropped_invalid": 0, "dropped_low_agreement": 0}
    for it in items:
        r0, r1 = (_load(x) for x in done[it["id"]]["results"])
        if r0 is None or r1 is None:
            counts["dropped_invalid"] += 1
            continue
        res, agree = consistent(r0, r1)
        if agree < 0.5:
            counts["dropped_low_agreement"] += 1
            continue
        kept.append(record(it, res))
    return kept, counts


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8"
    )


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--local", action="store_true", help="use the LM Studio answerer as teacher")
    ap.add_argument("--limit", type=int, default=None, help="only the first N inputs (smoke test)")
    ap.add_argument(
        "--gold",
        action="store_true",
        help="label gold_inputs once (temp 0) for hand correction → gold_test_raw.jsonl",
    )
    ap.add_argument("--fresh", action="store_true", help="discard the checkpoint and start over")
    a = ap.parse_args()
    logging.basicConfig(
        level=logging.INFO, stream=sys.stderr, format="%(asctime)s %(levelname)s %(message)s"
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)
    s = get_settings()
    try:
        raw, model, ts = teacher(s, a.local)
    except TeacherError as exc:
        print(f"teacher unavailable: {exc}", file=sys.stderr)
        return 2
    llm = PacedTeacher(
        raw,
        rpm=0 if a.local else s.teacher_rpm,
        backoff_max_s=s.teacher_backoff_max_s,
        max_wait_s=s.teacher_max_wait_s,
    )
    LOG.info(
        "teacher=%s (%s) model=%s format=%s rpm=%s",
        "local" if a.local else "hosted",
        ts.lmstudio_base_url,
        model,
        ts.llm_response_format,
        "-" if a.local else s.teacher_rpm,
    )
    guard = SchemaGuard(use_guardrails_ai=s.use_guardrails_ai)
    src = DATA / ("gold_inputs.jsonl" if a.gold else "inputs.jsonl")
    ckpt = DATA / ("gold_checkpoint.jsonl" if a.gold else "labels_checkpoint.jsonl")
    if a.fresh and ckpt.exists():
        ckpt.unlink()
    items = [json.loads(x) for x in src.read_text(encoding="utf-8").splitlines() if x.strip()]
    items = items[: a.limit]
    temps = (0.0,) if a.gold else (0.0, 0.3)
    max_tokens = s.teacher_max_tokens if not a.local else 1024
    try:
        done = run_labels(llm, model, guard, items, ckpt, temperatures=temps, max_tokens=max_tokens)
    except TeacherError as exc:
        print(
            f"teacher unavailable: {exc}\nProgress is saved in {ckpt.relative_to(DATA.parents[1])};"
            " rerun the same command to resume.",
            file=sys.stderr,
        )
        return 2
    except KeyboardInterrupt:
        print(f"interrupted; rerun to resume from {ckpt.name}", file=sys.stderr)
        return 130
    if a.gold:
        drafts = [
            {
                **record(it, _load(done[it["id"]]["results"][0]) or ExtractionResult()),
                "needs_review": True,
            }
            for it in items
        ]
        _write_jsonl(DATA / "gold_test_raw.jsonl", drafts)
        print(
            f"{len(drafts)} gold drafts → training/data/gold_test_raw.jsonl (hand-correct, "
            "save as gold_test.jsonl)"
        )
        return 0
    kept, counts = build_dataset(items, done)
    random.Random(42).shuffle(kept)
    n_val = max(1, len(kept) // 10)
    _write_jsonl(DATA / "val.jsonl", kept[:n_val])
    _write_jsonl(DATA / "train.jsonl", kept[n_val:])
    stats = {
        "teacher": model,
        "inputs": len(items),
        "kept": len(kept),
        **counts,
        "teacher_calls_this_run": llm.calls,
        "retries_this_run": llm.retries,
    }
    (DATA / "label_stats.json").write_text(json.dumps(stats, indent=1), encoding="utf-8")
    print(json.dumps(stats))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
