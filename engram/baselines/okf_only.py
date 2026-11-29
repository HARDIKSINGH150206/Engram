"""OKF-only baseline: a link-following agent over the OKF bundle, no vector search (docs/08 §1).

Starts at the bundle index, lets the answerer pick concept files to open (max 6 reads), follows
markdown links between them and answers from what it read (≤ 2,500 evidence tokens). If the
model's pick cannot be parsed, a deterministic title/description word-overlap pick is used.
Evidence lines carry the ``[ep_…]`` id from each fact's footnote so citations resolve.
"""

from __future__ import annotations

import json
import re
import time
from datetime import datetime
from typing import TYPE_CHECKING

from engram.baselines.common import answer_with_evidence
from engram.errors import LMUnavailable
from engram.extract.lmstudio import count_tokens
from engram.models import AskResult, EvidenceItem, Meter
from engram.okf.format import split_front_matter
from engram.okf.reader import Bundle, load_bundle

if TYPE_CHECKING:
    from engram.api import Engram

MAX_READS = 6
_FOOT = re.compile(r"\[\^(ep_[0-9a-f]{16})\]")
_W = re.compile(r"\w+")
_STOP = set(
    [
        "a",
        "an",
        "the",
        "is",
        "are",
        "was",
        "were",
        "of",
        "to",
        "in",
        "on",
        "for",
        "and",
        "or",
        "what",
        "who",
        "which",
        "when",
        "how",
        "did",
        "does",
        "do",
        "has",
        "have",
        "i",
        "me",
        "my",
        "you",
        "your",
        "it",
        "this",
        "that",
        "so",
        "far",
        "now",
    ]
)

SELECT = """You are browsing a knowledge bundle to answer a question. Pick up to {n} files to
open next, most useful first. Reply JSON {{"open": ["<id>", ...]}} using ids from the list.
Question: {question}
Files:
{files}"""


def _overlap(question: str, text: str) -> float:
    q = {w for w in _W.findall(question.lower()) if w not in _STOP}
    t = {w for w in _W.findall(text.lower()) if w not in _STOP}
    return len(q & t) / (len(q) or 1)


def _pick(
    engram: Engram, question: str, options: list[tuple[str, str]], n: int, meter: Meter
) -> list[str]:
    if not options:
        return []
    listing = "\n".join(f"- {cid}: {desc}" for cid, desc in options[:60])
    try:
        r = engram.llm.chat(
            [{"role": "user", "content": SELECT.format(n=n, question=question, files=listing)}],
            task="okf_select",
            model=engram.settings.answer_model,
            max_tokens=80,
            temperature=0.0,
        )
        meter.tokens_in += r.tokens_in
        meter.tokens_out += r.tokens_out
        meter.llm_calls += 1
        m = re.search(r"\{.*\}", r.text, re.S)
        ids = [str(x) for x in (json.loads(m.group(0)).get("open", []) if m else [])]
        valid = [i for i in ids if i in dict(options)]
        if valid:
            return valid[:n]
    except (LMUnavailable, json.JSONDecodeError, AttributeError):
        pass
    ranked = sorted(options, key=lambda o: (-_overlap(question, o[0] + " " + o[1]), o[0]))
    return [cid for cid, _ in ranked[:n] if _overlap(question, cid + " " + _) > 0] or [ranked[0][0]]


def _describe(b: Bundle, cid: str) -> str:
    c = b.concepts.get(cid)
    return f"{c.title} — {c.description}" if c else cid


def _evidence_lines(cid: str, body: str) -> list[tuple[str, str]]:
    out = []
    for line in body.splitlines():
        m = _FOOT.search(line)
        if line.startswith("- ") and m:
            clean = _FOOT.sub("", line[2:]).replace("~~", "").strip()
            out.append((m.group(1), f"[{m.group(1)}] ({cid}) {clean}"))
    return out


def answer(engram: Engram, ns: str, question: str, *, as_of: datetime) -> AskResult:
    t0 = time.perf_counter()
    meter = Meter()
    d = engram.okf.bundle_dir(ns)
    if not (d / "index.md").exists() or engram.store.get_meta(ns, "okf_dirty"):
        engram.okf.export(ns)
    b = load_bundle(d)
    frontier = [c for c in b.links("index")]
    expanded: list[str] = []
    for idx in [c for c in frontier if c.endswith("/index")]:
        expanded += [c for c in b.links(idx) if not c.endswith("/index")]
    reads: list[str] = []
    evidence: list[EvidenceItem] = []
    used = 0
    candidates = [c for c in expanded if c.startswith("concepts/")]
    while len(reads) < MAX_READS and candidates:
        opts = [(c, _describe(b, c)) for c in candidates if c not in reads]
        picks = _pick(engram, question, opts, min(3, MAX_READS - len(reads)), meter)
        if not picks:
            break
        new_links: list[str] = []
        for cid in picks:
            reads.append(cid)
            _, body = split_front_matter(b.read(cid))
            for ep, line in _evidence_lines(cid, body):
                t = count_tokens(line)
                if used + t > engram.settings.max_evidence_tokens:
                    break
                evidence.append(EvidenceItem(ref_id=ep, node_id=ep, text=line, tokens=t, score=1.0))
                used += t
            new_links += [x for x in b.links(cid) if x.startswith("concepts/")]
        candidates = [c for c in dict.fromkeys(new_links + candidates) if c not in reads]
    meter.stages["browse"] = int((time.perf_counter() - t0) * 1000)
    return answer_with_evidence(engram, ns, question, evidence, as_of, meter, t0, "okf_only")
