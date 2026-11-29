"""Teacher labelling with validation + self-consistency filter -> SFT chat records.

Spec: docs/09 §4.2, ADR-0005. The teacher is any OpenAI-compatible endpoint (``TEACHER_*`` in
.env; inputs are synthetic so nothing private leaves the laptop). Fallback: the local LM Studio
answerer (``--local``). Each input is labelled twice (temperature 0 and 0.3); only facts present
in both survive, and examples with < 50 % agreement are dropped. Predicates are normalized to
the core vocabulary. Output is prompt/completion chat records for TRL:

    {"prompt": [system, user], "completion": [{"role": "assistant", "content": <json>}]}

    python training/make_labels.py [--local] [--limit N] [--gold]
"""

from __future__ import annotations

import argparse
import json
import logging
import random
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from engram.config import Settings, get_settings
from engram.errors import LMUnavailable
from engram.extract import prompts
from engram.extract.lmstudio import LLM, LMStudioClient
from engram.graph.predicates import normalize_predicate
from engram.graph.schema import ExtractionResult, SourceType, normalize_text
from engram.guardrails.injection import scan
from engram.guardrails.rails import SchemaGuard

LOG = logging.getLogger("engram.labels")
DATA = Path(__file__).parent / "data"
SCHEMA = ExtractionResult.model_json_schema()


def teacher(settings: Settings, local: bool) -> tuple[LLM, str]:
    if local or not settings.teacher_base_url or not settings.teacher_api_key:
        return LMStudioClient(settings), settings.answer_model
    s = settings.model_copy(
        update={
            "lmstudio_base_url": settings.teacher_base_url,
            "lmstudio_api_key": settings.teacher_api_key,
        }
    )
    return LMStudioClient(s), settings.teacher_model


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
    llm: LLM, model: str, guard: SchemaGuard, item: dict[str, Any], temperature: float
) -> ExtractionResult | None:
    msgs, clean = messages_for(item)
    try:
        r = llm.chat(
            msgs,
            task="extract",
            model=model,
            max_tokens=1024,
            temperature=temperature,
            json_schema=SCHEMA,
        )
    except LMUnavailable as exc:
        raise SystemExit(f"teacher unavailable: {exc}") from exc
    out = guard.validate(r.text, clean)
    return out.result if out.ok else None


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


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--local", action="store_true", help="use the LM Studio answerer as teacher")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument(
        "--gold",
        action="store_true",
        help="label gold_inputs once (temp 0) for hand correction → gold_test_raw.jsonl",
    )
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, stream=sys.stderr)
    s = get_settings()
    llm, model = teacher(s, a.local)
    guard = SchemaGuard(use_guardrails_ai=s.use_guardrails_ai)
    src = DATA / ("gold_inputs.jsonl" if a.gold else "inputs.jsonl")
    items = [json.loads(x) for x in src.read_text(encoding="utf-8").splitlines() if x.strip()]
    items = items[: a.limit]
    if a.gold:
        drafts = [
            {
                **record(it, label(llm, model, guard, it, 0.0) or ExtractionResult()),
                "needs_review": True,
            }
            for it in items
        ]
        (DATA / "gold_test_raw.jsonl").write_text(
            "\n".join(json.dumps(r, ensure_ascii=False) for r in drafts) + "\n", encoding="utf-8"
        )
        print(
            f"{len(drafts)} gold drafts → training/data/gold_test_raw.jsonl (hand-correct, "
            "save as gold_test.jsonl)"
        )
        return 0
    kept, dropped_invalid, dropped_agree = [], 0, 0
    for i, it in enumerate(items):
        r0 = label(llm, model, guard, it, 0.0)
        r1 = label(llm, model, guard, it, 0.3)
        if r0 is None or r1 is None:
            dropped_invalid += 1
            continue
        res, agree = consistent(r0, r1)
        if agree < 0.5:
            dropped_agree += 1
            continue
        kept.append(record(it, res))
        if i % 50 == 0:
            LOG.info("%d/%d labelled, %d kept", i, len(items), len(kept))
    random.Random(42).shuffle(kept)
    n_val = max(1, len(kept) // 10)
    for name, rows in (("val.jsonl", kept[:n_val]), ("train.jsonl", kept[n_val:])):
        (DATA / name).write_text(
            "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8"
        )
    stats = {
        "teacher": model,
        "inputs": len(items),
        "kept": len(kept),
        "dropped_invalid": dropped_invalid,
        "dropped_low_agreement": dropped_agree,
    }
    (DATA / "label_stats.json").write_text(json.dumps(stats, indent=1), encoding="utf-8")
    print(json.dumps(stats))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
