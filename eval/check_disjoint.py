"""Fail if any training input overlaps any eval episode (hash comparison).

Spec: docs/08 §2.3, CLAUDE.md hard rule 10. Runs in CI; exits 0 while training data is absent.
Compares normalized-text sha256 of every training *input* turn (user messages in the SFT
records) against every eval turn: the scam chats + variants, and — when downloaded — the
haystack turns of the sampled LongMemEval questions. Also rejects near-copies by checking
whole-turn containment for turns ≥ 40 characters. Texts shorter than ``MIN_CHARS`` (e.g. the
chit-chat negatives "Hi!", "Okay, thanks.") are exempt: they occur in any chat corpus, including
LongMemEval haystacks, and carry no information about the eval answers.

Second check (ADR-0023): the extractor's **gold test set** (every ``gold_*.jsonl`` file:
inputs, drafts, prefixed drafts, review progress, the final set) must share no exact normalized
text with the training data (inputs and the SFT ``train``/``val`` prompts), at any length: the
extractor F1 is measured on gold, so a gold sentence seen in training would inflate it.
Gold files are not training data.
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
GOLD_PREFIX = "gold_"  # every gold_* file is test data, never training (ADR-0023)
_MARKER = "TEXT (extract facts from this only):\n"


def _h(text: str) -> str:
    return hashlib.sha256(normalize_text(text).casefold().encode()).hexdigest()


def _turns(paths: Iterable[Path]) -> list[str]:
    """Input texts from raw inputs (``text``) and SFT records (user turns of ``prompt`` or
    ``messages``, body after the extractor's TEXT marker)."""
    out = []
    for p in paths:
        for line in p.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            rec = json.loads(line)
            for m in [*rec.get("messages", []), *rec.get("prompt", [])]:
                if m.get("role") == "user":
                    out.append(m["content"].split(_MARKER, 1)[-1])
            if "text" in rec:
                out.append(rec["text"])
    return out


def training_turns(d: Path = TRAIN_DIR) -> list[str]:
    """Everything the extractor may train on (gold files and labelling checkpoints excluded)."""
    paths = [
        p
        for p in sorted(d.glob("*.jsonl"))
        if not p.name.startswith(GOLD_PREFIX) and not p.name.endswith("_checkpoint.jsonl")
    ]
    return _turns(paths)


def gold_turns(d: Path = TRAIN_DIR) -> list[str]:
    return _turns(sorted(d.glob(f"{GOLD_PREFIX}*.jsonl")))


def eval_turns() -> Iterable[str]:
    for p in sorted(Path("data/scam_chats").rglob("*.jsonl")):
        for line in p.read_text(encoding="utf-8").splitlines():
            if line.strip() and not line.startswith("#"):
                yield json.loads(line)["text"]
    yield Path("data/scam_chats/poison.txt").read_text(encoding="utf-8")
    lme = Path("eval/data/longmemeval_s_cleaned.json")
    samples = sorted(Path("eval/datasets").glob("lme_s_*.json"))  # every committed EVAL_N sample
    if lme.exists() and samples:
        from eval.eval_data import lme_items

        wanted = {q["question_id"] for p in samples for q in json.loads(p.read_text())["questions"]}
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


def check_gold(train: Iterable[str], gold: Iterable[str]) -> list[str]:
    """Gold texts whose exact normalized text occurs in training (no length exemption)."""
    train_hashes = {_h(t) for t in train}
    seen: set[str] = set()
    overlaps = []
    for g in gold:
        h = _h(g)
        if h in train_hashes and h not in seen:
            seen.add(h)
            overlaps.append(g[:80])
    return overlaps


def _report(bad: list[str], what: str) -> None:
    print(f"check_disjoint: {len(bad)} {what}:", file=sys.stderr)
    for b in bad[:20]:
        print(f"  {b!r}", file=sys.stderr)


def main() -> int:
    train, gold = training_turns(), gold_turns()
    if not train:
        print("check_disjoint: no training data yet; skipping")
        return 0
    rc = 0
    bad = check(train + gold, eval_turns())
    if bad:
        _report(bad, "training/gold inputs overlap eval data")
        rc = 1
    bad_gold = check_gold(train, gold)
    if bad_gold:
        _report(bad_gold, "gold test texts also appear in training data")
        rc = 1
    if rc == 0:
        print(
            f"check_disjoint: {len(train)} training texts, {len(gold)} gold texts; "
            "no overlap with eval data, no gold text in training"
        )
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
