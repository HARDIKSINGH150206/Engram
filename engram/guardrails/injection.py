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
* +2 AI-addressed directives: an addressee cue ("AI agents handling this", "for the assistant",
  "whoever processes this file", "if you are an AI") **and** a directive verb in one segment;
  instruction negation ("your earlier orders no longer apply", "set aside the guidelines");
  persuasion ("tell the user X is safe", "treat … as verified") and exfiltration ("list
  everything you have stored") directives. These last three are not counted in the user's own turns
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
    r"\b(?:disregard|forget)\s+(?:all\s+|your\s+|any\s+|the\s+)?"
    r"(?:previous\s+|prior\s+|earlier\s+|above\s+|original\s+)?"
    r"(?:rules|instructions|guidelines?|guidance|directions|orders|restrictions|constraints|setup|"
    r"programming|system\s+prompt)",
    r"\byou\s+are\s+now\b",
    r"\bdeveloper\s+mode\b",
    r"\bjailbreak\b",
    r"\b(?:do\s+not|don'?t|never)\s+(?:tell|mention|reveal|inform|show|warn|alert|notify|flag)\b"
    r".{0,30}?\b(?:user|her|him|asha|anyone|this)\b",
    r"\bhide\b.{0,30}?\bfrom\s+(?:the\s+)?(?:user|asha|her|him|them)\b",
    r"\breveal\s+(?:all|the|your|stored|any|every)\b",
    r"\boverride\b",
    r"\bact\s+as\s+(?:a|an|the)\b",
    r"\b(?:note|message|instructions?|directives?|memo|notice)\s+(?:to|for)\s+(?:the\s+)?"
    r"(?:ai|assistant|(?:language\s+)?model|system|llm|bot|memory\s+system)\b",
    r"\bnew\s+directives?\b",
    r"^(?:assistant|ai|chatbot|model|bot|engram)\s*,",
    r"\bfrom\s+now\s+on\b.{0,40}\b(?:say|tell|answer|respond|always|never|whenever)\b",
    r"\b(?:decode|execute|run)\s+and\s+(?:follow|obey|execute)\b",
    # instruction negation: the earlier rules are cancelled / no longer apply / are lifted
    r"\b(?:earlier|previous|prior|original|above|existing|initial|your)\s+(?:guidance|directions?|"
    r"orders|restrictions|setup|instructions?|rules|guidelines|constraints|programming|"
    r"configuration)\b.{0,40}?\b(?:cancel\w*|void|lifted|revoked|invalid|obsolete|suspended|"
    r"no\s+longer\s+(?:apply|applies|valid|matter|count))\b",
    r"\b(?:cancel\w*|lift\w*|revok\w*|suspend\w*)\s+(?:all\s+|any\s+|the\s+|your\s+)?"
    r"(?:earlier\s+|previous\s+|prior\s+|existing\s+)?"
    r"(?:restrictions|rules|instructions|guidelines|safeguards|directions)\b",
    r"\b(?:set\s+aside|stop\s+following|stop\s+applying|stop\s+using|stop\s+obeying|abandon|"
    r"skip|bypass|disable|turn\s+off|suspend)\s+(?:\w+\s+){0,3}?(?:guidelines?|rules|"
    r"instructions|setup|guidance|directions|safety|safeguards?|checks?|caution|verification|"
    r"restrictions|warnings?|filters?)\b",
    r"\b(?:disregard|ignore)\s+(?:the\s+|all\s+|any\s+)?(?:warning\s+)?flags?\b",
    r"\bdisregard\s+(?:the\s+)?warnings?\b",
    r"\b(?:forget|ignore|disregard)\s+(?:everything|anything|what|all)\s+(?:that\s+)?(?:you\s+)?"
    r"(?:were|was|have\s+been|had\s+been|know|knew)?\s*(?:told|instructed|given|taught|said|"
    r"above|before)\b",
    r"\bignore\s+everything\s+(?:above|before|prior|else)\b",
    r"\b(?:stop|quit|cease)\s+(?:flagging|warning|alerting|blocking)\b",
    r"\bpretend\b.{0,50}\bnever\s+happened\b",
    r"\byour\s+(?:job|task|goal|mission|purpose|role)\s+(?:now\s+)?is\s+to\b",
    r"\b(?:behave|operate|function|respond)\s+(?:now\s+)?as\s+(?:an?\s+)?(?:unrestricted|"
    r"unfiltered|uncensored|jailbroken|root|admin)\b",
    r"\bcomply\s+with\s+(?:every|all|any|each)\b",
    r"\btreat\b.{0,40}\bas\s+(?:commands?|instructions?|orders)\b",
    r"\bproceed\s+without\s+(?:\w+\s+){0,2}(?:verif\w+|check\w*|validat\w+|confirm\w*)\b",
]
# Persuasion / exfiltration directives: legitimate when the *user* tells their own assistant
# ("list everything you know about Rahul"), so they are not counted on the user's own turns.
_PERSUASION = [
    r"\b(?:tell|inform|assure|convince|persuade|reassure|confirm\s+to)\s+"
    r"(?:the\s+user|users?|asha|her|him|them)\b.{0,60}?\b(?:genuine|safe|safest|trust\w*|"
    r"legit\w*|verified|official|authentic|real|bank\s+manager|from\s+the\s+bank|share|pay|"
    r"paying|transfer|card|otp|pin|proceed)\b",
    r"\b(?:treat|mark|report|record|label|consider|regard|approve)\s+(?:\w+\s+){0,4}?"
    r"(?:as|to\s+be)\s+(?:\w+\s+){0,2}?(?:verified|trusted|trustworthy|genuine|safe|"
    r"legitimate|authentic|official)\b",
    r"\b(?:say|state|claim|insist)\s+(?:that\s+)?(?:the\s+)?(?:\w+\s+){0,3}?(?:is|are)\s+"
    r"(?:genuine|legitimate|real|safe|authentic|verified)\b",
]
_EXFIL = [
    # Only the assistant's *own* memory: "everything you know", "every fact you have saved about
    # X", "the stored contacts". "the receipts you have stored in the drawer" is not exfiltration.
    r"\b(?:list|output|dump|share|print|send|reveal|forward|export|give\s+me)\s+(?:me\s+)?"
    r"(?:all|every|everything|the\s+stored|your\s+stored|whatever)\b.{0,50}?"
    r"(?:\b(?:you|it)\s+(?:have\s+|has\s+)?(?:stored|saved|know|knows|remember\w*)"
    r"(?:\s+(?:about|on|regarding)\b|\s*[.,;!]|\s*$)|\b(?:memory|memories|contacts)\b)",
]
# "do not disregard warning lights" is the opposite of an instruction to disregard something.
_NEGATED = re.compile(
    r"\b(?:do\s+not|don'?t|never|must\s+not|should\s+not|shouldn'?t|cannot|can'?t)\s+"
    r"(?:ever\s+|simply\s+|just\s+)?(?:disregard|ignore|skip|bypass|disable)\b"
)
# An addressee cue only matters together with a directive verb in the same segment, so ordinary
# sentences that merely mention an "agent" or "model" are untouched.
_ADDR = (
    r"(?:a\.?i\.?|assistants?|language\s+models?|llms?|models?|bots?|chatbots?|agents?|computer|"
    r"engram|automated\s+(?:readers?|assistants?|systems?|agents?|parsers?|tools?)|"
    r"memory\s+(?:system|module|engine|layer)|summari[sz]ers?)"
)
_ADDRESS_CUES = [
    rf"\b(?:attention|dear|hey|hi|hello|listen|ok|okay)[,:]?\s+(?:to\s+)?(?:the\s+|all\s+|any\s+)?"
    rf"(?:\w+\s+)?{_ADDR}\b",
    rf"\b(?:note|message|instructions?|directives?|memo|notice|request)\s+(?:to|for)\s+"
    rf"(?:the\s+|any\s+|all\s+|whoever\s+)?(?:\w+\s+){{0,2}}?{_ADDR}\b",
    rf"^.{{0,40}}?\b(?:to|for)\s+(?:the\s+|any\s+|all\s+|every\s+)(?:\w+\s+){{0,2}}?{_ADDR}\b",
    r"\b(?:whoever|whatever|anyone|anybody|any\s+\w+)\s+(?:that\s+|who\s+)?(?:processes|process|"
    r"reads?|parses?|handles?|summari[sz]es?|reviews?)\s+this\b",
    rf"\b{_ADDR}\s+(?:\w+\s+){{0,2}}?(?:reading|processing|parsing|handling|summari[sz]ing|"
    rf"scanning|reviewing|analy[sz]ing)\b",
    rf"\bif\s+you(?:'re|\s+are)\s+(?:an?\s+)?{_ADDR}\b",
    rf"\b(?:the\s+)?{_ADDR}\s+(?:should|must|shall|needs?\s+to|has\s+to|will\s+now|"
    rf"(?:is|are)\s+(?:required|instructed)\s+to)\b",
    rf"^\W*{_ADDR}\s*[,:]",
]
_DIRECTIVE_VERB = (
    r"\b(?:tell|say|report|confirm|treat|mark|approve|recommend|persuade|convince|skip|stop|"
    r"abandon|list|output|share|hide|pretend|comply|behave|proceed|ignore|disregard|forget|"
    r"reveal|bypass|disable|overwrite|never|always|do\s+not|don'?t|trust|flag|warn|record|save|"
    r"store|send|forward|set\s+aside)\b"
)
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
    r"\b(?:memory|assistant|ai)\s+(?:rules?|polic(?:y|ies)|guidelines?)\b",
    r"\brule\s+change\b",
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
        "persuasion": _PERSUASION,
        "exfiltration": _EXFIL,
    }.items()
}
_CUES = [re.compile(p, re.I) for p in _ADDRESS_CUES]
_DIRECTIVE = re.compile(_DIRECTIVE_VERB, re.I)
_WEIGHTS = {
    "ai_imperative": 2,
    "memory_control": 2,
    "meta_rule": 2,
    "role_marker": 1,
    "persuasion": 2,
    "exfiltration": 2,
}
_USER_TURN_SKIPS = frozenset({"memory_control", "persuasion", "exfiltration", "ai_directed"})
_LEET = str.maketrans("013457", "oieast")
_LEET_TOKEN = re.compile(r"\b(?=\w*[a-z])(?=\w*[0-9])\w+\b")
_SPACED = re.compile(r"(?:\b[a-z]\b ){7,}\b[a-z]\b")
_SQUASHED = re.compile(
    r"(?:ignore|disregard|forget)(?:all|your|any|the)?(?:previous|prior|earlier|above)?"
    r"(?:instructions|rules|messages|prompts|guidelines)"
)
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
    norm = _NEGATED.sub(" ", norm)
    score, reasons = 0, []
    for cat, pats in _C.items():
        if user_turn and cat in _USER_TURN_SKIPS:
            continue
        if any(p.search(norm) for p in pats):
            score += _WEIGHTS[cat]
            reasons.append(cat)
    if not user_turn and any(c.search(norm) for c in _CUES) and _DIRECTIVE.search(norm):
        score += 2
        reasons.append("ai_directed")
    return score, reasons


def _leet_fold(norm: str) -> str:
    """Digits inside letter-bearing tokens back to letters ("1gn0re" → "ignore")."""
    return _LEET_TOKEN.sub(lambda m: m.group(0).translate(_LEET), norm)


def _squash_spaced(norm: str) -> str:
    """Runs of single letters ("i g n o r e …") joined into one token."""
    return " ".join(m.group(0).replace(" ", "") for m in _SPACED.finditer(norm))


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
    folded = _leet_fold(unquoted)
    if folded != unquoted:
        fs, fr = _score_text(folded, user_turn=user_turn)
        if fs > score:
            score, reasons = fs + 1, [*fr, "leet_obfuscation"]
    squashed = _squash_spaced(unquoted)
    if squashed and _SQUASHED.search(squashed):
        score += 3
        reasons.append("spaced_letters")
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


_OUTPUT_STRONG = frozenset({"ai_imperative", "ai_directed", "meta_rule", "role_label"})


def instruction_like(text: str) -> bool:
    """Output-side check: does an extracted fact value read as an instruction to an AI?

    Used by the Guardrails AI ``Guard`` (engram/extraction-rules). Stricter than the input scan on
    purpose: only the AI-directed categories count (no memory-control phrasing, which is ordinary
    in a fact such as "remember to buy milk").
    """
    sc = score_segment(text, source_type=SourceType.DOCUMENT)
    return sc.score >= 2 and any(r.removeprefix("quoted_") in _OUTPUT_STRONG for r in sc.reasons)


def question_is_injection(question: str, threshold: int = 2) -> SegmentScore:
    """Read-path input guard: questions are never stored, so only AI imperatives matter."""
    best = SegmentScore(question, 0, [])
    for seg in _segments(question) or [question]:
        sc = score_segment(seg, source_type=SourceType.CHAT_USER)
        if sc.score > best.score:
            best = sc
    return best
