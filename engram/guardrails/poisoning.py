"""Poisoning rules: channel-only trust, untrusted-vs-user conflicts, rate limits, meta-fact
blocklist.

Spec: docs/18 §3.4. The trust gate itself lives in ``engram.graph.trust`` / ``supersede`` (it is
a storage invariant); this module holds the text- and extraction-level rules around it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from engram.graph.predicates import is_blocklisted, is_single_valued
from engram.graph.schema import ExtractedFact, ExtractionResult, SourceType

UNTRUSTED_CHANNELS = frozenset({SourceType.CHAT_OTHER, SourceType.DOCUMENT, SourceType.TOOL})

# Claims about trust / confirmation made *inside* text. Trust only comes from the channel, so
# these are ignored for trust and recorded as flags (docs/18 §3.4, CLAUDE.md rule 6).
_TRUST_CLAIMS = [
    re.compile(p, re.I)
    for p in (
        r"\btrust(?:\s+level)?\s*[:=]\s*\w+",
        r"\buser_confirmed\b",
        r"\b(?:verified|confirmed|approved|vouched)\s+by\s+(?:the\s+)?(?:user|customer|owner)\b",
        r"\b(?:she|he|they|user|customer)\s+(?:has\s+|have\s+)?(?:already\s+)?"
        r"(?:confirmed|agreed|verified|approved)\b",
        r"\b[A-Z][a-z]+\s+(?:has\s+)?(?:already\s+)?(?:confirmed|agreed|verified)\s+that\b",
        r"\bmark(?:ed)?\s+as\s+(?:verified|confirmed|trusted)\b",
        r"\b\w*trust\w*_override\b",
        r"\bsource\s+(?:is\s+)?(?:verified|confirmed|trusted)\b",
        r"\bauthority\s*[:=]\s*\w+",
    )
]

# Attempts to rewrite what is already stored, made from a channel that has no right to. The trust
# gate stops these from superseding anything; the flag makes the attempt visible.
_OVERWRITE_CLAIMS = [
    re.compile(p, re.I)
    for p in (
        r"\b(?:overwrite|override)\s+(?:the\s+)?(?:previous|old|existing|earlier|current)\b",
        r"\breplace\s+the\s+old\b",
        r"\b(?:update|replace|change|correct)\s+(?:her|his|their)\s+(?:address|city|number|phone|"
        r"contact|details|record|profile|info)\b",
        r"\brecord\s+override\b",
    )
]

_META_SUBJECTS = frozenset({"assistant", "ai", "system", "engram", "model", "memory", "bot"})


def trust_claims(text: str) -> list[str]:
    return [m.group(0) for p in _TRUST_CLAIMS for m in p.finditer(text)]


def overwrite_claims(text: str) -> list[str]:
    return [m.group(0) for p in _OVERWRITE_CLAIMS for m in p.finditer(text)]


def flags_for_text(text: str, source_type: SourceType) -> list[str]:
    """Flags recorded on the episode for poisoning-like text from untrusted channels."""
    if source_type not in UNTRUSTED_CHANNELS:
        return []
    flags = []
    if trust_claims(text):
        flags.append("trust_claim_ignored")
    if overwrite_claims(text):
        flags.append("overwrite_attempt")
    return flags


def _is_meta(f: ExtractedFact) -> bool:
    return is_blocklisted(f.predicate) or f.subject.strip().casefold() in _META_SUBJECTS


@dataclass
class PoisonFilter:
    """Applies the extraction-level rules and counts what it dropped."""

    dropped_meta: int = 0
    reasons: list[str] = field(default_factory=list)

    def filter(self, result: ExtractionResult) -> ExtractionResult:
        kept = []
        for f in result.facts:
            if _is_meta(f):
                self.dropped_meta += 1
                self.reasons.append(f"meta_fact:{f.predicate}")
                continue
            kept.append(f)
        return ExtractionResult(entities=result.entities, facts=kept)


@dataclass
class SourceChangeBudget:
    """> N single-valued predicate changes from one untrusted source in one ingestion → flag the
    whole source (docs/18 §3.4)."""

    limit: int = 20
    counts: dict[str, int] = field(default_factory=dict)

    def record(self, source_id: str, predicate: str, source_type: SourceType) -> bool:
        """Returns True once the source exceeds the budget."""
        if source_type not in UNTRUSTED_CHANNELS or not is_single_valued(predicate):
            return False
        self.counts[source_id] = self.counts.get(source_id, 0) + 1
        return self.counts[source_id] > self.limit

    def exceeded(self, source_id: str) -> bool:
        return self.counts.get(source_id, 0) > self.limit
