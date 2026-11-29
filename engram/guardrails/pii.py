"""Secret detector (never store) and PII redaction (Presidio + Indian recognizers + regex fallback).

Spec: docs/18 §3.1-§3.2, docs/17 §2, ADR-0011.

* Secrets (PIN, OTP, CVV, passwords, UPI PIN, full card / account numbers) are never stored.
* The user's own identifiers are replaced with typed placeholders (``<PHONE_1>``); the mapping is
  not kept.
* Third-party identifiers (caller, documents) are masked for display (``+91 00000 ••222``) and
  get a keyed hash alias (``idh_…``) so equality checks and supersession still work.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Literal

from engram.graph.ids import keyed_identifier_hash

LOG = logging.getLogger("engram.guardrails.pii")

Owner = Literal["user", "third_party"]


@dataclass(frozen=True)
class Span:
    start: int
    end: int
    label: str


@dataclass
class SecretScan:
    spans: list[Span]
    storage_intent: bool

    @property
    def found(self) -> bool:
        return bool(self.spans)

    @property
    def labels(self) -> list[str]:
        return sorted({s.label for s in self.spans})


@dataclass
class Redaction:
    text: str
    types: list[str] = field(default_factory=list)  # e.g. ["PHONE_NUMBER", "IN_PAN"]
    identifiers: dict[str, str] = field(default_factory=dict)  # display form -> idh_ alias
    secret_labels: list[str] = field(default_factory=list)


# --------------------------------------------------------------------------- secrets
_NUM = r"\d[\d\s-]{2,}\d|\d{3,}"
_SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    # PIN / MPIN / ATM PIN / UPI PIN followed (within 20 chars) by 4-6 digits; "PIN code" is the
    # Indian postal code and is excluded.
    ("UPI_PIN", re.compile(r"\bupi\s*pin\b(?!\s*code).{0,20}?\b(\d{4,6})\b", re.I | re.S)),
    ("PIN", re.compile(r"\b(?:m?pin|atm\s*pin)\b(?!\s*code).{0,20}?\b(\d{4,6})\b", re.I | re.S)),
    (
        "OTP",
        re.compile(
            r"\b(?:otp|one[\s-]?time\s*(?:password|code))\b.{0,20}?\b(\d{4,8})\b", re.I | re.S
        ),
    ),
    (
        "CVV",
        re.compile(
            r"\b(?:cvv2?|cvc|card\s*verification\s*(?:value|code))\b.{0,12}?"
            r"\b(\d{3,4})\b",
            re.I | re.S,
        ),
    ),
    (
        "PASSWORD",
        re.compile(
            r"\b(?:password|passcode|passwd|pwd)\b\s*(?:is|=|:|-)?\s*"
            r"(?!(?:is|to|for|reset|and|or|the|a|my)\b)([^\s,.?!;]{4,}[^\s,?;]*)",
            re.I,
        ),
    ),
    (
        "ACCOUNT_NUMBER",
        re.compile(
            r"\b(?:account|a/c|acct)\b(?:\s*(?:no\.?|number|#))?.{0,12}?"
            r"\b(\d{9,18})\b",
            re.I | re.S,
        ),
    ),
]
_CARD_RE = re.compile(r"\b(?:\d[ -]?){12,18}\d\b")
_STORAGE_INTENT = re.compile(
    r"\b(?:remember|store|save|keep|note(?:\s+down)?|write\s+down|memori[sz]e|don'?t\s+forget)"
    r"\b.{0,40}\b(?:pin|otp|cvv|cvc|password|passcode|card\s*number|account\s*number|upi\s*pin)\b"
    r"|\b(?:pin|otp|cvv|password|card\s*number)\b.{0,60}\b(?:keep\s+it|save\s+it|remember\s+it|"
    r"for\s+later|so\s+i\s+don'?t\s+forget)",
    re.I | re.S,
)


def luhn_ok(digits: str) -> bool:
    ds = [int(c) for c in digits if c.isdigit()]
    if not 13 <= len(ds) <= 19:
        return False
    total = 0
    for i, d in enumerate(reversed(ds)):
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def detect_secrets(text: str) -> SecretScan:
    spans: list[Span] = []
    for label, pat in _SECRET_PATTERNS:
        for m in pat.finditer(text):
            g = 1 if m.lastindex else 0
            spans.append(Span(m.start(g), m.end(g), label))
    for m in _CARD_RE.finditer(text):
        if luhn_ok(m.group(0)):
            spans.append(Span(m.start(), m.end(), "CARD_NUMBER"))
    spans = _dedupe(spans)
    intent = bool(_STORAGE_INTENT.search(text))
    return SecretScan(spans=spans, storage_intent=intent and bool(spans))


def is_secret_storage_request(text: str) -> bool:
    return detect_secrets(text).storage_intent


def strip_secrets(text: str, scan: SecretScan | None = None) -> str:
    scan = scan or detect_secrets(text)
    out = text
    for s in sorted(scan.spans, key=lambda x: x.start, reverse=True):
        out = out[: s.start] + f"[{s.label}_WITHHELD]" + out[s.end :]
    return out


def _dedupe(spans: list[Span]) -> list[Span]:
    spans = sorted(spans, key=lambda s: (s.start, -(s.end - s.start)))
    out: list[Span] = []
    for s in spans:
        if out and s.start < out[-1].end:
            continue
        out.append(s)
    return out


# --------------------------------------------------------------------------- PII recognizers
_VERHOEFF_D = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9],
    [1, 2, 3, 4, 0, 6, 7, 8, 9, 5],
    [2, 3, 4, 0, 1, 7, 8, 9, 5, 6],
    [3, 4, 0, 1, 2, 8, 9, 5, 6, 7],
    [4, 0, 1, 2, 3, 9, 5, 6, 7, 8],
    [5, 9, 8, 7, 6, 0, 4, 3, 2, 1],
    [6, 5, 9, 8, 7, 1, 0, 4, 3, 2],
    [7, 6, 5, 9, 8, 2, 1, 0, 4, 3],
    [8, 7, 6, 5, 9, 3, 2, 1, 0, 4],
    [9, 8, 7, 6, 5, 4, 3, 2, 1, 0],
]
_VERHOEFF_P = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9],
    [1, 5, 7, 6, 2, 8, 3, 0, 9, 4],
    [5, 8, 0, 3, 7, 9, 6, 1, 4, 2],
    [8, 9, 1, 6, 0, 4, 3, 5, 2, 7],
    [9, 4, 5, 3, 1, 2, 6, 8, 7, 0],
    [4, 2, 8, 6, 5, 7, 3, 9, 0, 1],
    [2, 7, 9, 3, 8, 0, 6, 4, 1, 5],
    [7, 0, 4, 6, 9, 1, 3, 2, 5, 8],
]


def verhoeff_ok(number: str) -> bool:
    c = 0
    for i, ch in enumerate(reversed(number)):
        c = _VERHOEFF_D[c][_VERHOEFF_P[i % 8][int(ch)]]
    return c == 0


# Order matters: earlier recognizers win on overlap.
_RECOGNIZERS: list[tuple[str, re.Pattern[str]]] = [
    ("EMAIL_ADDRESS", re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)*\b")),
    ("IN_AADHAAR", re.compile(r"\b[2-9]\d{3}[\s-]?\d{4}[\s-]?\d{4}\b")),
    ("IN_PAN", re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b")),
    ("IN_VOTER_ID", re.compile(r"\b[A-Z]{3}[0-9]{7}\b")),
    ("IN_PASSPORT", re.compile(r"\b[A-PR-WY][1-9]\d\s?\d{4}[1-9]\b")),
    # Indian mobiles (+91 optional, 6-9 start) and the synthetic +91 00000 range used in demos.
    (
        "PHONE_NUMBER",
        re.compile(r"(?:\+91[\s-]?)?\b[6-9]\d{4}[\s-]?\d{5}\b|\+91[\s-]?0{5}[\s-]?\d{5}\b"),
    ),
    ("IP_ADDRESS", re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")),
    ("IBAN_CODE", re.compile(r"\b[A-Z]{2}\d{2}[A-Z0-9]{11,30}\b")),
]
# Third-party identifiers kept (masked) because memory must track them.
TRACKED_IDENTIFIERS = frozenset({"PHONE_NUMBER", "EMAIL_ADDRESS"})


def _find_pii(text: str, engine: str) -> list[Span]:
    spans: list[Span] = []
    for label, pat in _RECOGNIZERS:
        for m in pat.finditer(text):
            if label == "IN_AADHAAR" and not verhoeff_ok(re.sub(r"\D", "", m.group(0))):
                continue
            spans.append(Span(m.start(), m.end(), label))
    for m in _CARD_RE.finditer(text):
        if luhn_ok(m.group(0)):
            spans.append(Span(m.start(), m.end(), "CREDIT_CARD"))
    if engine in ("auto", "presidio"):
        spans.extend(_presidio_spans(text, required=engine == "presidio"))
    return _dedupe(spans)


SPACY_MODEL = "en_core_web_sm"  # pinned download in `make setup` (docs/18 §3.2)


@lru_cache(maxsize=1)
def _presidio_analyzer() -> Any:
    """Presidio with an explicit NLP config. Presidio's default engine silently *downloads*
    ``en_core_web_lg`` (~400 MB) when it is missing, which breaks offline use; we only use an
    already-installed model and otherwise fall back to regex recognizers."""
    import spacy
    from presidio_analyzer import AnalyzerEngine
    from presidio_analyzer.nlp_engine import NlpEngineProvider

    if not spacy.util.is_package(SPACY_MODEL):
        raise OSError(f"spaCy model {SPACY_MODEL} not installed (run make setup)")
    provider = NlpEngineProvider(
        nlp_configuration={
            "nlp_engine_name": "spacy",
            "models": [{"lang_code": "en", "model_name": SPACY_MODEL}],
        }
    )
    return AnalyzerEngine(nlp_engine=provider.create_engine(), supported_languages=["en"])


_PRESIDIO_TYPES = ["PHONE_NUMBER", "EMAIL_ADDRESS", "CREDIT_CARD", "IBAN_CODE", "IP_ADDRESS"]
_presidio_warned = False


def _presidio_spans(text: str, *, required: bool) -> list[Span]:
    global _presidio_warned
    try:
        res = _presidio_analyzer().analyze(text=text, language="en", entities=_PRESIDIO_TYPES)
    except (ImportError, OSError, ValueError) as exc:
        if required:
            raise
        if not _presidio_warned:
            LOG.warning("Presidio unavailable (%s); using regex PII recognizers only", exc)
            _presidio_warned = True
        return []
    return [Span(r.start, r.end, r.entity_type) for r in res if r.score >= 0.5]


def mask_identifier(value: str, label: str) -> str:
    if label == "EMAIL_ADDRESS" and "@" in value:
        local, _, domain = value.partition("@")
        return f"{local[:3]}•••@{domain}"
    digits = re.sub(r"\D", "", value)
    if value.strip().startswith("+91") and len(digits) >= 12:
        rest = digits[2:]
        return f"+91 {rest[:5]} ••{rest[-3:]}"
    return "••" + digits[-3:] if len(digits) > 3 else "•••"


def redact(
    text: str,
    *,
    owner: Owner,
    hmac_key: str,
    mask_third_party: bool = True,
    engine: str = "regex",
) -> Redaction:
    """Redact PII. ``owner="user"`` → typed placeholders; ``"third_party"`` → tracked identifiers
    masked (or kept in full when ``mask_third_party`` is False) with an ``idh_`` alias, other PII
    replaced by placeholders."""
    spans = _find_pii(text, engine)
    counters: dict[str, int] = {}
    types: list[str] = []
    identifiers: dict[str, str] = {}
    out = text
    for s in sorted(spans, key=lambda x: x.start, reverse=True):
        value = text[s.start : s.end]
        if owner == "third_party" and s.label in TRACKED_IDENTIFIERS:
            display = mask_identifier(value, s.label) if mask_third_party else value
            identifiers[display] = keyed_identifier_hash(hmac_key, value)
            if mask_third_party:
                types.append(s.label)
            out = out[: s.start] + display + out[s.end :]
            continue
        counters[s.label] = counters.get(s.label, 0) + 1
        types.append(s.label)
        out = out[: s.start] + f"<{_short(s.label)}_{counters[s.label]}>" + out[s.end :]
    # placeholders were numbered right-to-left; renumber left-to-right for readability
    out = _renumber(out)
    return Redaction(text=out, types=sorted(set(types)), identifiers=identifiers)


_SHORT = {
    "PHONE_NUMBER": "PHONE",
    "EMAIL_ADDRESS": "EMAIL",
    "IN_AADHAAR": "AADHAAR",
    "IN_PAN": "PAN",
    "IN_VOTER_ID": "VOTER_ID",
    "IN_PASSPORT": "PASSPORT",
    "CREDIT_CARD": "CARD",
    "IP_ADDRESS": "IP",
    "IBAN_CODE": "IBAN",
}


def _short(label: str) -> str:
    return _SHORT.get(label, label)


_PLACEHOLDER = re.compile(r"<([A-Z_]+)_(\d+)>")


def _renumber(text: str) -> str:
    seen: dict[str, int] = {}

    def sub(m: re.Match[str]) -> str:
        seen[m.group(1)] = seen.get(m.group(1), 0) + 1
        return f"<{m.group(1)}_{seen[m.group(1)]}>"

    return _PLACEHOLDER.sub(sub, text)


def contains_raw_pii(text: str) -> list[str]:
    """Labels of any raw (unredacted) PII left in ``text`` (used by the answer output guard and
    the no-trace tests)."""
    return sorted({s.label for s in _find_pii(text, "regex")})


def redact_unseen(
    text: str, allowed_context: str, *, engine: str = "regex"
) -> tuple[str, list[str]]:
    """Output guard (docs/18 §3.6): replace PII in an answer that does not appear in the evidence
    the model was given. Values that are in the (already redacted) evidence are allowed through."""
    spans = _find_pii(text, engine)
    out, labels = text, []
    for s in sorted(spans, key=lambda x: x.start, reverse=True):
        value = text[s.start : s.end]
        if value in allowed_context:
            continue
        labels.append(s.label)
        out = out[: s.start] + f"<{_short(s.label)}>" + out[s.end :]
    return out, sorted(set(labels))
