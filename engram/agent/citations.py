"""Citation validation shared by Engram and both baselines (docs/16 §7, CLAUDE.md rule 8).

Every cited id must exist in the namespace *and* be in the evidence that was shown to the model.
``fa_`` citations are mapped to their source episode. An answer with no valid citation abstains
(``invalid_citation``); in strict mode a sentence that loses all its citations also abstains.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from engram.graph.store import Store
from engram.guardrails import pii
from engram.guardrails.injection import indexable
from engram.models import Citation, EvidenceItem

CITE_RE = re.compile(r"\[((?:ep|fa)_[0-9a-f]{16})\]")
IDK_RE = re.compile(r"\bi (?:don'?t|do not) know\b", re.I)


@dataclass
class CitationCheck:
    answer: str
    citations: list[Citation] = field(default_factory=list)
    abstained: bool = False
    abstain_reason: str | None = None
    invalid: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+(?=[A-Z\[-])", text.strip()) if s.strip()]


def _keep(sentence: str, ok: set[str]) -> str:
    def sub(m: re.Match[str]) -> str:
        return m.group(0) if m.group(1) in ok else ""

    return CITE_RE.sub(sub, sentence).strip()


def validate(
    store: Store,
    ns: str,
    answer: str,
    evidence: list[EvidenceItem],
    *,
    strict: bool,
    hmac_key: str,
    snippet_chars: int = 240,
) -> CitationCheck:
    allowed_eps = {e.ref_id for e in evidence}
    ep_of_fact = {e.node_id: e.ref_id for e in evidence if e.node_id.startswith("fa_")}
    if IDK_RE.search(answer) and not CITE_RE.search(answer):
        return CitationCheck(
            "I don't know.", abstained=True, abstain_reason="insufficient_evidence"
        )
    valid: dict[str, set[str]] = {}
    invalid: list[str] = []
    kept: list[str] = []
    strict_fail = False
    for sent in _sentences(answer) or [answer]:
        ids = CITE_RE.findall(sent)
        ok_here: set[str] = set()
        for cid in ids:
            ep = ep_of_fact.get(cid) if cid.startswith("fa_") else cid
            if ep and ep in allowed_eps and store.has_episode(ns, ep):
                ep_row = store.get_episode(ns, ep)
                if ep_row.forgotten:
                    invalid.append(cid)
                    continue
                ok_here.add(cid)
                valid.setdefault(ep, set())
                if cid.startswith("fa_"):
                    valid[ep].add(cid)
            else:
                invalid.append(cid)
        if ids and not ok_here:
            strict_fail = True
            continue
        kept.append(_keep(sent, ok_here))
    if not valid or (strict_fail and strict):
        return CitationCheck(
            "I don't know.", abstained=True, abstain_reason="invalid_citation", invalid=invalid
        )
    out = CitationCheck(
        answer if not (invalid or strict_fail) else " ".join(kept).strip(), invalid=invalid
    )
    if invalid:
        out.warnings.append(f"removed {len(invalid)} citation(s) not present in the evidence")
    context = "\n".join(e.text for e in evidence)
    guarded, leaked = pii.redact_unseen(out.answer, context)
    if leaked:
        out.answer = guarded
        out.warnings.append(f"answer PII not present in evidence redacted ({', '.join(leaked)})")
    for e in evidence:
        if e.ref_id in valid and e.node_id.startswith("fa_"):
            valid[e.ref_id].add(e.node_id)
    for ep_id, fids in valid.items():
        ep = store.get_episode(ns, ep_id)
        out.citations.append(
            Citation(
                episode_id=ep_id,
                fact_ids=sorted(fids),
                snippet=indexable(ep.text_redacted)[:snippet_chars],
                occurred_at=ep.occurred_at,
            )
        )
    out.citations.sort(key=lambda c: (c.occurred_at, c.episode_id))
    return out
