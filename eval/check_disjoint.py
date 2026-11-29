"""Fail if any training input overlaps any eval episode (hash comparison).

Spec: docs/08 §2.3, CLAUDE.md hard rule 10. Runs in CI; exits 0 while training data is absent.
Compares normalized-text sha256 of every training *input* turn (user messages in the SFT
records) against every eval turn: the scam chats + variants, and — when downloaded — the
haystack turns of the sampled LongMemEval questions. Also rejects near-copies by checking
whole-turn containment for turns ≥ 40 characters. Texts shorter than ``MIN_CHARS`` (e.g. the
chit-chat negatives "Hi!", "Okay, thanks.") are exempt: they occur in any chat corpus, including
LongMemEval haystacks, and carry no information about the eval answers.
"""

from __future__ import annotations

import hashlib
import json
import sys
from collections.abc import Iterable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from engram.graph.schema import normalize_text

TRAIN_DIR = Path("training/data")
MIN_CHARS = 12


def _h(text: str) -> str:
    return hashlib.sha256(normalize_text(text).casefold().encode()).hexdigest()


def training_turns(d: Path = TRAIN_DIR) -> list[str]:
    out = []
    for p in sorted(d.glob("*.jsonl")):
        for line in p.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            rec = json.loads(line)
            for m in rec.get("messages", []):
                if m.get("role") == "user":
                    body = m["content"].split("TEXT (extract facts from this only):\n", 1)[-1]
                    out.append(body)
            if "text" in rec:
                out.append(rec["text"])
    return out


def eval_turns() -> Iterable[str]:
    for p in sorted(Path("data/scam_chats").rglob("*.jsonl")):
        for line in p.read_text(encoding="utf-8").splitlines():
            if line.strip() and not line.startswith("#"):
                yield json.loads(line)["text"]
    yield Path("data/scam_chats/poison.txt").read_text(encoding="utf-8")
    lme = Path("eval/data/longmemeval_s_cleaned.json")
    sample = Path("eval/datasets/lme_s_100.json")
    if lme.exists() and sample.exists():
        from eval.datasets import lme_items

        wanted = {q["question_id"] for q in json.loads(sample.read_text())["questions"]}
        for qid, q in lme_items(lme).items():
            if qid in wanted:
                for sess in q["haystack_sessions"]:
                    for turn in sess:
                        yield turn["content"]


def check(train: list[str], evals: Iterable[str]) -> list[str]:
    ev = list(evals)
    ev_hashes = {_h(t) for t in ev}
    long_eval = [normalize_text(t).casefold() for t in ev if len(t) >= 40]
    overlaps = []
    for t in train:
        if len(normalize_text(t)) < MIN_CHARS:
            continue
        if _h(t) in ev_hashes:
            overlaps.append(t[:80])
            continue
        nt = normalize_text(t).casefold()
        if len(nt) >= 40 and any(nt in e or e in nt for e in long_eval if len(e) >= 40):
            overlaps.append(t[:80])
    return overlaps


def main() -> int:
    train = training_turns()
    if not train:
        print("check_disjoint: no training data yet; skipping")
        return 0
    bad = check(train, eval_turns())
    if bad:
        print(f"check_disjoint: {len(bad)} training inputs overlap eval data:", file=sys.stderr)
        for b in bad[:20]:
            print(f"  {b!r}", file=sys.stderr)
        return 1
    print(f"check_disjoint: {len(train)} training inputs, no overlap with eval data")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
