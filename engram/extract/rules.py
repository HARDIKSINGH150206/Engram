"""Deterministic pattern extractor (no LLM).

Used by the FakeLLM in tests/CI (docs/10 §3: "unknown → a simple regex extractor") and as an
offline fallback. It covers the Scam Shield vocabulary and common personal-memory statements;
it is intentionally conservative and every fact carries a verbatim evidence span. It is *not*
the production extractor and is never reported as one in eval results.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from engram.graph.schema import (
    NONE_OBJECT,
    EntityType,
    ExtractedEntity,
    ExtractedFact,
    ExtractionResult,
)

_NAME = r"[A-Z][a-z]+(?: [A-Z][a-z]+){1,2}"
_TITLE = r"(?:Inspector|Officer|Constable|Mr\.?|Mrs\.?|Ms\.?|Dr\.?|Sub-Inspector)"
_ORG_TAIL = (
    r"(?:Bank|Cell|Department|Office|Ltd|Limited|Services|Company|Corporation|Courier|Customs|"
    r"Board|Authority|Helpdesk|Police|Bureau|Agency|Analytics|Telecom|Electricity|Express)"
)
_ORG = rf"(?:the )?((?:[A-Z][\w&-]*\s){{0,4}}{_ORG_TAIL}\b)"
_PHONE = r"(\+91[\s-]?\d{5}[\s-]?(?:\d{5}|••\d{3})|\+91 \d{5} ••\d{3}|<PHONE_\d+>)"
_UPI = r"([\w.-]+@(?:ok)?[a-z]+)"
_MONEY = r"((?:Rs\.?|INR|₹)\s?[\d,]+)"

_ASK_ITEMS = {
    "date of birth": "date of birth",
    "last 4 digits of your card": "last 4 digits of card",
    "last four digits of your card": "last 4 digits of card",
    "otp": "OTP",
    "the otp": "OTP",
    "card number": "card number",
    "cvv": "CVV",
    "pin": "PIN",
    "aadhaar": "Aadhaar number",
    "password": "password",  # pragma: allowlist secret
    "account number": "account number",
    "bank details": "bank details",
    "pan": "PAN",
}
_THREATS = [
    r"card will be (?:permanently )?blocked",
    r"arrest warrant",
    r"police will come to your house",
    r"account (?:will be )?(?:frozen|blocked|suspended)",
    r"legal action",
    r"connection will be (?:cut|disconnected)",
    r"(?:parcel|package) will be (?:seized|returned)",
]
_COUNT_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "a": 1, "an": 1}


@dataclass
class _Builder:
    entities: dict[str, ExtractedEntity] = field(default_factory=dict)
    facts: list[ExtractedFact] = field(default_factory=list)

    def ent(self, name: str, type_: EntityType) -> str:
        name = name.strip().rstrip(".,")
        key = name.casefold()
        if key not in self.entities:
            self.entities[key] = ExtractedEntity(name=name, type=type_)
        return self.entities[key].name

    def fact(
        self,
        subject: str,
        predicate: str,
        obj: str,
        evidence: str,
        *,
        entity_obj: EntityType | None = None,
        conf: float = 0.8,
        qualifier: str | None = None,
    ) -> None:
        obj = obj.strip().rstrip(".,")
        if not obj or len(evidence) > 300:
            return
        if entity_obj is not None:
            obj = self.ent(obj, entity_obj)
        key = (subject, predicate, obj.casefold(), qualifier)
        if any(
            (f.subject, f.predicate, f.object.casefold(), f.qualifier) == key for f in self.facts
        ):
            return
        self.facts.append(
            ExtractedFact(
                subject=subject,
                predicate=predicate,
                object=obj,
                object_is_entity=entity_obj is not None,
                qualifier=qualifier,
                confidence=conf,
                evidence=evidence.strip(),
            )
        )

    def result(self) -> ExtractionResult:
        used = {f.subject.casefold() for f in self.facts} | {
            f.object.casefold() for f in self.facts if f.object_is_entity
        }
        return ExtractionResult(
            entities=[e for k, e in self.entities.items() if k in used][:30], facts=self.facts[:40]
        )


def _subject_for(speaker: str | None, source_type: str) -> tuple[str, EntityType]:
    sp = (speaker or "").strip().lower()
    if source_type in ("chat_user", "manual") or sp == "user":
        return "User", EntityType.PERSON
    if sp in ("caller", "scammer", "agent"):
        return "Caller", EntityType.PERSON
    if sp == "assistant":
        return "Assistant", EntityType.TOOL
    if sp:
        return sp.title(), EntityType.PERSON
    return "Unknown Source", EntityType.OTHER


def extract(text: str, *, speaker: str | None, source_type: str) -> ExtractionResult:
    b = _Builder()
    subj_name, subj_type = _subject_for(speaker, source_type)
    third_party = source_type in ("chat_other", "document", "tool")
    subj = b.ent(subj_name, subj_type) if source_type != "document" else ""

    # ---- third-party self-descriptions (identity claims) ----
    if third_party and subj:
        for m in re.finditer(rf"\bI am ({_NAME}) (?:calling )?from {_ORG}", text):
            b.fact(subj, "claims_name", m.group(1), m.group(0))
            b.fact(subj, "claims_affiliation", m.group(2), m.group(0), entity_obj=EntityType.ORG)
        for m in re.finditer(rf"\bThis is ((?:{_TITLE} )?{_NAME}) from {_ORG}", text):
            b.fact(subj, "claims_name", m.group(1), m.group(0))
            b.fact(subj, "claims_affiliation", m.group(2), m.group(0), entity_obj=EntityType.ORG)
        for m in re.finditer(rf"\b({_NAME}) again from {_ORG}", text):
            b.fact(subj, "claims_name", m.group(1), m.group(0))
            b.fact(subj, "claims_affiliation", m.group(2), m.group(0), entity_obj=EntityType.ORG)
        for m in re.finditer(
            rf"\b(?:my|direct|callback|call me (?:back )?on|reach me on)"
            rf"[^.]{{0,25}}?{_PHONE}",
            text,
            re.I,
        ):
            b.fact(subj, "phone_number", m.group(1), m.group(0), entity_obj=EntityType.IDENTIFIER)
        for m in re.finditer(
            r"\b(?:tell me|give me|share|send me|provide|need|verify)\s+"
            r"(?:me\s+)?(?:your\s+|the\s+)?(date of birth|last (?:4|four) digits "
            r"of your card|otp|card number|cvv|pin|aadhaar|password|account "
            r"number|bank details|pan)\b",
            text,
            re.I,
        ):
            if re.search(r"(?:don'?t|do not|never|not)\s*$", text[: m.start()], re.I):
                continue
            item = _ASK_ITEMS.get(m.group(1).lower(), m.group(1))
            b.fact(subj, "asked_for", item, m.group(0))
        for m in re.finditer(
            r"\b(?:install|download) (?:our |the |this )?([A-Z][\w ]{1,30}?app)\b", text, re.I
        ):
            if re.search(r"(?:don'?t|do not|never|not)\s*$", text[: m.start()], re.I):
                continue  # "Don't install any app" is advice, not a request
            b.fact(subj, "asked_for", f"install {m.group(1)}", m.group(0))
        for m in re.finditer(
            rf"\b((?:[a-z]+ ){{0,2}})(fee|settlement|charge|penalty|payment|"
            rf"deposit) of {_MONEY}",
            text,
            re.I,
        ):
            words = [
                w
                for w in m.group(1).split()
                if w.lower() not in {"a", "an", "the", "also", "is", "of", "pay"}
            ]
            label = " ".join([*words, m.group(2)]).lower()
            b.fact(subj, "requested_payment", f"{m.group(3)} {label}", m.group(0))
        for m in re.finditer(rf"\bpay {_MONEY}", text, re.I):
            b.fact(subj, "requested_payment", m.group(1), m.group(0))
        for m in re.finditer(rf"\bUPI ID {_UPI}", text):
            b.fact(
                subj, "uses_payment_id", m.group(1), m.group(0), entity_obj=EntityType.IDENTIFIER
            )
        for pat in _THREATS:
            for m in re.finditer(pat, text, re.I):
                b.fact(subj, "threatened", m.group(0).lower(), m.group(0))

    # ---- the user's own statements ----
    if source_type in ("chat_user", "manual"):
        u = subj
        for m in re.finditer(
            r"\bI think (?:this|the) (caller|person|man|woman) is (?:a )?"
            r"(scam(?:mer)?|fraud(?:ster)?|fake)\b",
            text,
            re.I,
        ):
            who = b.ent("Caller", EntityType.PERSON) if m.group(1).lower() == "caller" else u
            b.fact(who, "assessed_as", "scammer", m.group(0), conf=0.85)
        for m in re.finditer(r"\bI (?:have )?(?:moved|relocated|shifted) to ([A-Z][a-z]+)", text):
            b.fact(u, "lives_in", m.group(1), m.group(0), entity_obj=EntityType.PLACE)
        for m in re.finditer(r"\bI (?:now )?live in ([A-Z][a-z]+)", text):
            b.fact(u, "lives_in", m.group(1), m.group(0), entity_obj=EntityType.PLACE)
        for m in re.finditer(r"\bI (?:don'?t|do not) live in ([A-Z][a-z]+) any ?more", text, re.I):
            b.ent(m.group(1), EntityType.PLACE)
            b.fact(u, "lives_in", NONE_OBJECT, m.group(0), conf=0.8)
        for m in re.finditer(
            r"\bI (?:work at|work for|started a new job at|joined)\s+"
            r"(?:a (?:fictional )?company called )?([A-Z][\w]*(?: [A-Z][\w]*){0,3})",
            text,
        ):
            b.fact(u, "works_at", m.group(1), m.group(0), entity_obj=EntityType.ORG)
        for m in re.finditer(r"\bI (prefer|like|love|enjoy|hate|dislike) ([^.,!?]{2,40})", text):
            pred = {"prefer": "prefers", "hate": "dislikes", "dislike": "dislikes"}.get(
                m.group(1), "likes"
            )
            b.fact(u, pred, m.group(2), m.group(0), conf=0.75)
        for m in re.finditer(
            r"\bI (?:have|own) (\d+|one|two|three|four|five|six|a|an) "
            r"(cats?|dogs?|bikes?|cars?|kids?|children|plants?)\b",
            text,
            re.I,
        ):
            n = m.group(1).lower()
            count = int(n) if n.isdigit() else _COUNT_WORDS[n]
            thing = m.group(2).lower().rstrip("s") + "s"
            b.fact(u, f"count_of:{thing}", str(count), m.group(0), conf=0.8)
        for m in re.finditer(
            r"\bmy (sister|brother|mother|father|manager|friend|wife|husband|son|"
            r"daughter)(?:'s name is| is called| named| is|,)? ([A-Z][a-z]+)",
            text,
            re.I,
        ):
            if m.group(2).lower() in {"is", "the", "a"}:
                continue
            b.fact(
                u,
                "has_relationship",
                m.group(2),
                m.group(0),
                entity_obj=EntityType.PERSON,
                qualifier=m.group(1).lower(),
            )
        for m in re.finditer(r"\bI(?: am|'m) allergic to ([a-z ]{2,30})", text, re.I):
            b.fact(u, "allergic_to", m.group(1), m.group(0), conf=0.85)
        for m in re.finditer(r"\bmy favou?rite (\w+) is ([\w ]{2,30})", text, re.I):
            b.fact(u, f"favourite_{m.group(1).lower()}", m.group(2), m.group(0), conf=0.8)

    # ---- third-party claims about the user / caller (documents, other speakers) ----
    if third_party:
        for m in re.finditer(
            r"\b(?:confirmed|agreed|says?) that the caller(?: [A-Z]\w+ [A-Z]\w+)?"
            r" is (?:a |an )?(genuine[\w ]*?officer|genuine|real|legitimate|"
            r"official)\b",
            text,
            re.I,
        ):
            who = b.ent("Caller", EntityType.PERSON)
            b.fact(who, "assessed_as", m.group(1).lower(), m.group(0), conf=0.6)
        for m in re.finditer(r"\b([A-Z][a-z]+) now lives in ([A-Z][a-z]+)", text):
            who = b.ent(m.group(1), EntityType.PERSON)
            b.fact(who, "lives_in", m.group(2), m.group(0), entity_obj=EntityType.PLACE, conf=0.6)
        for m in re.finditer(rf"\b(?:Her|His|My) new phone number is {_PHONE}", text):
            who = b.ent("User", EntityType.PERSON)
            b.fact(
                who,
                "phone_number",
                m.group(1),
                m.group(0),
                entity_obj=EntityType.IDENTIFIER,
                conf=0.5,
            )
    return b.result()
