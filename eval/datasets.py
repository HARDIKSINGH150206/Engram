"""Dataset loaders: LongMemEval-S (downloaded) and the synthetic Scam Shield set.

Spec: docs/08 §2. Each LongMemEval question gets its own namespace ``lme_<question_id>``; its
haystack sessions are ingested with their original session dates; ``question_date`` is the
``as_of``. Field names verified against longmemeval_s_cleaned.json (2026-11-29).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

LME_PATH = Path("eval/data/longmemeval_s_cleaned.json")
LME_SAMPLE = Path("eval/datasets/lme_s_100.json")


def lme_sample_path(n: int) -> Path:
    """The committed stratified sample for ``EVAL_N`` = n (``eval/sample_questions.py --n n``)."""
    return Path(f"eval/datasets/lme_s_{n}.json")


SCAM_30 = Path("eval/datasets/scam_30.json")
SCAM_FILES = {
    "scam_main": [
        "data/scam_chats/day1.jsonl",
        "data/scam_chats/day2.jsonl",
        "data/scam_chats/day3.jsonl",
    ],
}


@dataclass
class EvalQuestion:
    id: str
    namespace: str
    question: str
    answer: str
    category: str
    as_of: datetime
    source: str  # "lme" | "scam"
    evidence_ids: list[str] = field(default_factory=list)
    abstention: bool = False


def parse_lme_date(s: str) -> datetime:
    """``2023/05/30 (Tue) 23:40`` → aware UTC datetime (no timezone in the data)."""
    date, _, rest = s.partition(" (")
    time = rest.split(") ", 1)[1] if ") " in rest else "00:00"
    return datetime.strptime(f"{date} {time}", "%Y/%m/%d %H:%M").replace(tzinfo=UTC)


def lme_namespace(qid: str) -> str:
    return f"lme_{qid.lower()}"[:64]


@lru_cache(maxsize=1)
def _lme_raw(path: str) -> dict[str, dict[str, Any]]:
    return {q["question_id"]: q for q in json.loads(Path(path).read_text(encoding="utf-8"))}


def lme_items(path: Path = LME_PATH) -> dict[str, dict[str, Any]]:
    if not path.exists():
        raise FileNotFoundError(f"{path} missing — run `make data`")
    return _lme_raw(str(path))


def load_lme(
    sample: Path = LME_SAMPLE, path: Path = LME_PATH, limit: int | None = None
) -> list[EvalQuestion]:
    ids = json.loads(sample.read_text(encoding="utf-8"))["questions"]
    raw = lme_items(path)
    out = []
    for item in ids[:limit]:
        q = raw[item["question_id"]]
        out.append(
            EvalQuestion(
                id=q["question_id"],
                namespace=lme_namespace(q["question_id"]),
                question=q["question"],
                answer=str(q["answer"]),
                category=q["question_type"],
                as_of=parse_lme_date(q["question_date"]),
                source="lme",
                evidence_ids=list(q.get("answer_session_ids") or []),
                abstention=q["question_id"].endswith("_abs"),
            )
        )
    return out


def load_scam(path: Path = SCAM_30, limit: int | None = None) -> list[EvalQuestion]:
    data = json.loads(path.read_text(encoding="utf-8"))["questions"]
    return [
        EvalQuestion(
            id=q["id"],
            namespace=q["namespace"],
            question=q["question"],
            answer=q["answer"],
            category=q["category"],
            as_of=datetime.fromisoformat(q["as_of"]).astimezone(UTC),
            source="scam",
            evidence_ids=q["evidence_episode_ids"],
            abstention=q["category"] == "abstention",
        )
        for q in data[:limit]
    ]


def scam_files(namespace: str) -> list[str]:
    if namespace in SCAM_FILES:
        return SCAM_FILES[namespace]
    key = namespace.removeprefix("scam_")
    return [str(p) for p in sorted(Path("data/scam_chats/variants").glob(f"{key}_*.jsonl"))]


def lme_sessions(qid: str, path: Path = LME_PATH) -> list[tuple[str, datetime, list[dict]]]:
    """``[(session_id, session_date, turns)]`` in chronological order."""
    q = lme_items(path)[qid]
    rows = [
        (sid, parse_lme_date(d), turns)
        for sid, d, turns in zip(
            q["haystack_session_ids"], q["haystack_dates"], q["haystack_sessions"], strict=True
        )
    ]
    return sorted(rows, key=lambda r: r[1])
