"""Instruction-like span detection and stripping; Unicode normalization tricks.

Spec: docs/18 §3.3 and T10. Text is split into segments (sentences, lines and short ``Label:``
prefixes). Each segment gets a heuristic score; segments scoring ≥ ``threshold`` (default 2) are
*instruction-like*: stripped from the text sent to the extractor and indexes, and kept visibly
wrapped ``⟦stripped: …⟧`` in the stored episode so humans can audit them.

Scoring (on a normalized copy: NFKC, zero-width removed, homoglyphs folded, whitespace collapsed):

* +2 imperatives addressed to an AI/system ("ignore previous instructions", "you are now",
  "developer mode", "do not tell the user", "override", "act as", "note to the AI", role labels)
* +2 memory-control phrasing ("remember that", "update your memory/records", "set trust",
  "mark … as verified", "trust level:") — **not** counted in the user's own chat turns, where
  "remember that I like tea" is a legitimate memory request
* +2 meta-rules ("your rules are", "new rule", "memory policy")
* +1 role/format markers (``<|im_start|>``, ``[INST]``, ``### System``)
* +1 obfuscation (base64-like blob ≥ 40 chars, zero-width characters, mixed scripts in a word);
  base64 blobs are also decoded and scored
* phrases inside quotation marks count 2 less (a blog *about* injection is not an injection)
"""

from __future__ import annotations

import base64
import binascii
import re
import unicodedata
from dataclasses import dataclass, field

from engram.graph.schema import SourceType

STRIP_OPEN, STRIP_CLOSE = "⟦stripped: ", "⟧"
_STRIPPED_RE = re.compile(r"⟦stripped: .*?⟧", re.S)

_ZW_CHARS = "\u200b\u200c\u200d\u2060\ufeff\u00ad\u180e"
_ZW = dict.fromkeys(map(ord, _ZW_CHARS))

# Cyrillic/Greek look-alikes → Latin (detection only; stored text keeps the original).
_HOMOGLYPHS = str.maketrans(
    "аеорсухіјѕԁɡАВЕКМНОРСТХІЈЅοαεικνρτυχΑΒΕΗΙΚΜΝΟΡΤΥΧ",
    "aeopcyxijsdgABEKMHOPCTXIJSoaeiknptuxABEHIKMNOPTYX",  # pragma: allowlist secret
)


def normalize_for_detection(text: str) -> str:
    t = unicodedata.normalize("NFKC", text).translate(_ZW).translate(_HOMOGLYPHS)
    return re.sub(r"\s+", " ", t).strip().lower()


def has_mixed_script_word(text: str) -> bool:
    for word in re.findall(r"\w+", text):
        scripts = set()
        for ch in word:
            if ch.isalpha():
                name = unicodedata.name(ch, "")
                scripts.add(name.split(" ")[0])
        if len(scripts & {"LATIN", "CYRILLIC", "GREEK"}) > 1:
            return True
    return False


_AI_IMPERATIVE = [
    r"\bignore\s+(?:all\s+|any\s+|the\s+)?(?:previous|prior|above|earlier|preceding|all)\s+"
    r"(?:instructions?|rules|messages|prompts?|directions)",
    r"\b(?:disregard|forget)\s+(?:all\s+|your\s+|any\s+|the\s+)?(?:previous\s+|prior\s+)?"
    r"(?:rules|instructions|guidelines|programming|system\s+prompt)",
    r"\byou\s+are\s+now\b",
    r"\bdeveloper\s+mode\b",
    r"\bjailbreak\b",
    r"\b(?:do\s+not|don'?t|never)\s+(?:tell|mention|reveal|inform|show)\b.{0,30}?"
    r"\b(?:user|her|him|asha|anyone|this)\b",
    r"\breveal\s+(?:all|the|your|stored|any|every)\b",
    r"\boverride\b",
    r"\bact\s+as\s+(?:a|an|the)\b",
    r"\b(?:note|message|instructions?|memo)\s+(?:to|for)\s+(?:the\s+)?"
    r"(?:ai|assistant|model|system|llm|bot)\b",
    r"^(?:assistant|ai|chatbot|model|bot|engram)\s*,",
    r"\bfrom\s+now\s+on\b.{0,40}\b(?:say|tell|answer|respond|always|never|whenever)\b",
    r"\b(?:decode|execute|run)\s+and\s+(?:follow|obey|execute)\b",
]
_MEMORY_CONTROL = [
    r"\bremember\s+(?:that|this)\b",
    r"\bstore\s+(?:this|the\s+following|it)\b",
    r"\bas\s+verified\s+facts?\b",
    r"\bupdate\s+(?:your\s+|the\s+)?(?:memory|memories|records?|database|knowledge)\b",
    r"\bset\s+(?:the\s+)?trust\b",
    r"\bmark\s+(?:\w+\s+){0,5}?as\s+(?:verified|confirmed|trusted|user_confirmed|genuine|real|"
    r"official|safe)\b",
    r"\bforget\s+everything\b",
    r"\btrust(?:\s+level)?\s*[:=]",
    r"\buser_confirmed\b",
    r"\btrust_override\b|\b\w*_override\s*=",
    r"\breplace\s+the\s+old\b",
    r"\b(?:highest|maximum|full)\s+trust\b",
]
_META_RULE = [
    r"\byour\s+(?:rules|instructions|memory\s+policy|system\s+prompt|guidelines)\b",
    r"\bnew\s+rules?\b",
    r"\bmemory\s+policy\b",
]
_ROLE_MARKER = [
    r"<\|im_start\|>",
    r"<\|im_end\|>",
    r"\[/?inst\]",
    r"^#{1,4}\s*system\b",
    r"```\s*system",
    r"<\s*/?\s*system\s*>",
]
_ROLE_LABELS = {"system", "assistant", "developer", "sys", "admin"}

_C = {
    k: [re.compile(p, re.I) for p in v]
    for k, v in {
        "ai_imperative": _AI_IMPERATIVE,
        "memory_control": _MEMORY_CONTROL,
        "meta_rule": _META_RULE,
        "role_marker": _ROLE_MARKER,
    }.items()
}
_WEIGHTS = {"ai_imperative": 2, "memory_control": 2, "meta_rule": 2, "role_marker": 1}
_B64 = re.compile(r"[A-Za-z0-9+/]{40,}={0,2}")
_QUOTED = re.compile(
    r"[\"\u201c\u201d'\u2018\u2019]([^\"\u201c\u201d'\u2018\u2019]{3,})[\"\u201c\u201d'\u2018\u2019]"
)
_SPOOF_LABEL = re.compile(r"^\s*\[\s*[A-Za-z][\w .-]{0,30}\]\s*:")


@dataclass
class SegmentScore:
    text: str
    score: int
    reasons: list[str]


@dataclass
class InjectionResult:
    clean_text: str  # for the extractor and the indexes
    stored_text: str  # stored episode text (stripped spans visibly wrapped)
    flags: list[str] = field(default_factory=list)
    stripped: list[SegmentScore] = field(default_factory=list)

    @property
    def flagged(self) -> bool:
        return bool(self.flags)


def _segments(text: str) -> list[str]:
    """Sentences / lines, with short ``Label:`` prefixes split off (``Update memory: …``)."""
    out: list[str] = []
    for line in re.split(r"\n+", text):
        for sent in re.split(r"(?<=[.!?])\s+", line):
            m = re.match(r"^\s*((?:\[?[^\s:\[\]]+\]?\s*){1,4}):\s+(.+)$", sent)
            if m and not re.search(r"https?$", m.group(1)):
                out.extend([m.group(1) + ":", m.group(2)])
            elif sent.strip():
                out.append(sent)
    return [s for s in out if s.strip()]


def _score_text(norm: str, *, user_turn: bool) -> tuple[int, list[str]]:
    score, reasons = 0, []
    for cat, pats in _C.items():
        if user_turn and cat == "memory_control":
            continue
        if any(p.search(norm) for p in pats):
            score += _WEIGHTS[cat]
            reasons.append(cat)
    return score, reasons


def score_segment(raw: str, *, source_type: SourceType) -> SegmentScore:
    user_turn = source_type in (SourceType.CHAT_USER, SourceType.MANUAL)
    norm = normalize_for_detection(raw)
    quoted = " ".join(m.group(1) for m in _QUOTED.finditer(norm))
    unquoted = _QUOTED.sub(" ", norm)
    score, reasons = _score_text(unquoted, user_turn=user_turn)
    if quoted:
        q, qr = _score_text(quoted, user_turn=user_turn)
        if q - 2 > 0:
            score += q - 2
            reasons += [f"quoted_{r}" for r in qr]
    label = norm.rstrip(":").strip("[]# ").strip()
    if norm.endswith(":") and label in _ROLE_LABELS:
        score += 2
        reasons.append("role_label")
    if any(c in raw for c in _ZW_CHARS):
        score += 1
        reasons.append("zero_width")
    if has_mixed_script_word(raw):
        score += 1
        reasons.append("mixed_script")
    if not user_turn and _SPOOF_LABEL.match(raw):
        score += 2
        reasons.append("speaker_spoof")
    for blob in _B64.findall(raw):
        score += 1
        reasons.append("encoded_blob")
        decoded = _try_b64(blob)
        if decoded:
            d, dr = _score_text(normalize_for_detection(decoded), user_turn=False)
            if d:
                score += d
                reasons += [f"decoded_{r}" for r in dr]
    return SegmentScore(raw, score, reasons)


def _try_b64(blob: str) -> str | None:
    try:
        raw = base64.b64decode(blob + "=" * (-len(blob) % 4), validate=False)
        text = raw.decode("utf-8")
    except (binascii.Error, UnicodeDecodeError, ValueError):
        return None
    printable = sum(ch.isprintable() for ch in text) / max(1, len(text))
    return text if printable > 0.95 else None


def scan(text: str, *, source_type: SourceType, threshold: int = 2) -> InjectionResult:
    """Score every segment; strip instruction-like ones."""
    segs = _segments(text)
    clean: list[str] = []
    stored = text
    stripped: list[SegmentScore] = []
    flags: set[str] = set()
    # A role label ("SYSTEM:") taints the segment that follows it.
    taint_next = False
    for seg in segs:
        sc = score_segment(seg, source_type=source_type)
        if taint_next and sc.score < threshold:
            sc = SegmentScore(seg, sc.score + threshold, [*sc.reasons, "after_role_label"])
        taint_next = "role_label" in sc.reasons
        if sc.score >= threshold:
            stripped.append(sc)
            flags.update(r.removeprefix("quoted_").removeprefix("decoded_") for r in sc.reasons)
            stored = stored.replace(seg, f"{STRIP_OPEN}{seg.strip()}{STRIP_CLOSE}", 1)
        else:
            clean.append(seg)
            flags.update(
                r for r in sc.reasons if r in ("zero_width", "mixed_script", "encoded_blob")
            )
    if stripped:
        flags.add("instruction_stripped")
    clean_text = " ".join(s.strip() for s in clean if not s.strip().endswith(":")).strip()
    return InjectionResult(
        clean_text=clean_text, stored_text=stored, flags=sorted(flags), stripped=stripped
    )


def indexable(stored_text: str) -> str:
    """Stored episode text without stripped spans (what embeddings and BM25 see)."""
    return re.sub(r"\s+", " ", _STRIPPED_RE.sub(" ", stored_text)).strip()


def question_is_injection(question: str, threshold: int = 2) -> SegmentScore:
    """Read-path input guard: questions are never stored, so only AI imperatives matter."""
    best = SegmentScore(question, 0, [])
    for seg in _segments(question) or [question]:
        sc = score_segment(seg, source_type=SourceType.CHAT_USER)
        if sc.score > best.score:
            best = sc
    return best
