"""Pre-compute demo answers → data/seed/cached_answers.json (docs/05 beats 3 and 6, docs/06 §4).

Keyed by ``namespace|normalized question|as_of date (or now)``. Run once with the real models
loaded before going on stage (``make demo-cache``); the UI "Use cached answers" toggle reads it.

    python scripts/cache_demo_answers.py [--ns scamshield]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.components.state import CACHED, norm_q
from engram.api import Engram
from engram.config import get_settings

QUESTIONS = [
    "What has the caller asked so far, and what is likely next?",
    "Who is the caller and what number is he using?",
    "What number is the caller using now?",
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ns", default="scamshield")
    a = ap.parse_args()
    cfg = get_settings()
    e = Engram(cfg)
    data = json.loads(CACHED.read_text(encoding="utf-8")) if CACHED.exists() else {}
    for q in QUESTIONS:
        res = e.ask(q, namespace=a.ns, actor="cli")
        naive = e.ask_baseline(q, namespace=a.ns, system="rag")
        key = f"{a.ns}|{norm_q(q)}|now"
        if cfg.fake_llm and data.get(key, {}).get("generated_by", "fake") != "fake":
            print(f"kept real-model entry: {q}")  # never overwrite real answers with FakeLLM
            continue
        data[key] = {
            # "fake" = deterministic offline answerer (plumbing check, not model quality)
            "generated_by": "fake" if cfg.fake_llm else cfg.answer_model,
            "engram": res.model_dump(mode="json"),
            "naive": naive.model_dump(mode="json"),
        }
        print(f"cached: {q}\n  → {res.answer[:120]}")
    CACHED.parent.mkdir(parents=True, exist_ok=True)
    CACHED.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
