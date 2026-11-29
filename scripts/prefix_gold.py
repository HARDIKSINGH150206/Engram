"""Bulk template-level corrections of the gold drafts before hand review (ADR-0023).

Reads ``training/data/gold_test_raw.jsonl``, writes ``training/data/gold_test_prefixed.jsonl``
(never the input). Each rule fires only on its exact template, so the drafts it touches are the
repeated mistakes found while reviewing the teacher's drafts:

    hi_im          "Hi, I'm X. I live in C and I work at O as a J."  → User name/lives_in/works_at/
                   job_title (subject User, not X)
    user_case      subject/entity "user" → "User"
    relationship   "My <rel> X is visiting next week."  → User has_relationship X, qualifier <rel>
    scam_payment   "There is a <kind> fee of Rs N. Pay to UPI ID u."  → caller requested_payment
                   "Rs N" (qualifier "<kind> fee") + caller uses_payment_id u
    drop_none      "<none>" facts that are invented: a new value is given for the same subject and
                   predicate, or the text states no ending ("anymore", "no longer", ...)
    amounts        amount objects ("7800 INR", "2,200 INR", "Rs 2000") → as written in the text

Every changed item is re-validated with ``scripts/review_gold.validate``; if a correction does
not validate, the item keeps its original draft and is reported. Changed records get
``"prefixed": [rules]`` so the reviewer sees what was touched. Review still decides.

    python scripts/prefix_gold.py [--raw ...] [--out ...]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from engram.graph.schema import NONE_OBJECT
from scripts.review_gold import RAW, draft_content, input_text, read_jsonl, validate

OUT = Path("training/data/gold_test_prefixed.jsonl")
CONF = 0.9
USER = "User"

Draft = dict[str, Any]  # {"entities": [...], "facts": [...]}
Rule = Callable[[str, Draft], bool]


# ---- helpers ---------------------------------------------------------------------------------


def _entity(d: Draft, name: str, etype: str) -> None:
    if not any(e["name"].casefold() == name.casefold() for e in d["entities"]):
        d["entities"].append({"name": name, "type": etype, "aliases": []})


def _fact(subject: str, predicate: str, obj: str, entity: bool, evidence: str, **kw: Any) -> dict:
    return {
        "subject": subject,
        "predicate": predicate,
        "object": obj,
        "object_is_entity": entity,
        "qualifier": kw.get("qualifier"),
        "valid_from": None,
        "confidence": CONF,
        "evidence": evidence,
    }


def _prune_entities(d: Draft) -> None:
    """Keep entities that a fact still refers to."""
    used = {f["subject"].casefold() for f in d["facts"]}
    used |= {f["object"].casefold() for f in d["facts"] if f["object_is_entity"]}
    d["entities"] = [e for e in d["entities"] if e["name"].casefold() in used]


# ---- rules -----------------------------------------------------------------------------------

_HI_IM = re.compile(
    r"^Hi, I'm (?P<name>[\w ]+?)\. (?P<live>I live in (?P<city>[\w ]+?)) and "
    r"(?P<work>I work at (?P<org>[\w ]+?) as an? (?P<job>[\w ]+?))\.$"
)


def hi_im(text: str, d: Draft) -> bool:
    m = _HI_IM.match(text)
    if not m:
        return False
    new = {
        "entities": [
            {"name": USER, "type": "person", "aliases": []},
            {"name": m["city"], "type": "place", "aliases": []},
            {"name": m["org"], "type": "org", "aliases": []},
        ],
        "facts": [
            _fact(USER, "name", m["name"], False, f"Hi, I'm {m['name']}."),
            _fact(USER, "lives_in", m["city"], True, m["live"]),
            _fact(USER, "works_at", m["org"], True, f"I work at {m['org']}"),
            _fact(USER, "job_title", m["job"], False, m["work"]),
        ],
    }
    changed = _canon(new) != _canon(d)
    d.clear()
    d.update(new)
    return changed


def user_case(text: str, d: Draft) -> bool:
    def is_user(s: str) -> bool:
        return s != USER and s.casefold() == "user"

    changed = False
    for e in d["entities"]:
        if is_user(e["name"]):
            e["name"], changed = USER, True
    for f in d["facts"]:
        if is_user(f["subject"]):
            f["subject"], changed = USER, True
        if f["object_is_entity"] and is_user(f["object"]):
            f["object"], changed = USER, True
    if changed:  # renaming can leave two "User" entities: keep the first
        unique: list[dict[str, Any]] = []
        for e in d["entities"]:
            if all(u["name"] != e["name"] for u in unique):
                unique.append(e)
        d["entities"] = unique
    return changed


_REL = re.compile(r"^My (?P<rel>[a-z]+) (?P<name>[A-Z][\w]*) is visiting next week\.$")


def relationship(text: str, d: Draft) -> bool:
    m = _REL.match(text)
    if not m:
        return False
    before = _canon(d)
    name, rel = m["name"], m["rel"]
    evidence = f"My {rel} {name}"
    # replace any User→name fact (e.g. claims_affiliation for "my manager") with the relationship
    d["facts"] = [
        f
        for f in d["facts"]
        if not (f["subject"].casefold() == "user" and f["object"].casefold() == name.casefold())
    ]
    d["facts"].insert(0, _fact(USER, "has_relationship", name, True, evidence, qualifier=rel))
    _entity(d, USER, "person")
    _entity(d, name, "person")
    return _canon(d) != before


_SCAM_FEE = re.compile(
    r"^(?P<fee_ev>There is an? (?P<kind>[\w ]+?) fee of (?P<amt>Rs [\d,]+))\. "
    r"(?P<upi_ev>Pay to UPI ID (?P<upi>[\w.\-]+@[\w.\-]+?))\.$"
)


def scam_payment(text: str, d: Draft) -> bool:
    m = _SCAM_FEE.match(text)
    if not m:
        return False
    before = _canon(d)
    keep = [
        f
        for f in d["facts"]
        if not (
            f["subject"].casefold() == "caller"
            and f["predicate"] in ("requested_payment", "uses_payment_id")
        )
    ]
    d["facts"] = [
        _fact(
            "caller",
            "requested_payment",
            m["amt"],
            False,
            m["fee_ev"],
            qualifier=f"{m['kind']} fee",
        ),
        _fact("caller", "uses_payment_id", m["upi"], True, m["upi_ev"]),
        *keep,
    ]
    _entity(d, "caller", "person")
    _entity(d, m["upi"], "identifier")
    return _canon(d) != before


_ENDED = re.compile(r"\b(anymore|any more|no longer|not anymore|left|quit|stopped|used to)\b", re.I)


def drop_none(text: str, d: Draft) -> bool:
    facts = d["facts"]
    has_value = {
        (f["subject"].casefold(), f["predicate"]) for f in facts if f["object"] != NONE_OBJECT
    }
    keep = []
    for f in facts:
        if f["object"] == NONE_OBJECT and (
            (f["subject"].casefold(), f["predicate"]) in has_value or not _ENDED.search(text)
        ):
            continue  # a new value is given, or nothing in the text ended
        keep.append(f)
    if len(keep) == len(facts):
        return False
    d["facts"] = keep
    _prune_entities(d)
    return True


_AMOUNT_OBJ = re.compile(r"^(?:(?:Rs\.?|INR|₹)\s*)?(?P<n>\d[\d,]*)(?:\s*(?:INR|rupees))?$", re.I)
_AMOUNT_TXT = re.compile(r"(?:Rs\.?|INR|₹)\s*\d[\d,]*", re.I)


def amounts(text: str, d: Draft) -> bool:
    written = {re.sub(r"\D", "", a): a for a in _AMOUNT_TXT.findall(text)}
    changed = False
    for f in d["facts"]:
        m = _AMOUNT_OBJ.match(f["object"].strip())
        if not m or f["object_is_entity"]:
            continue
        target = written.get(m["n"].replace(",", ""))
        if target and f["object"] != target:
            f["object"], changed = target, True
    return changed


RULES: dict[str, Rule] = {
    "hi_im": hi_im,
    "user_case": user_case,
    "relationship": relationship,
    "scam_payment": scam_payment,
    "drop_none": drop_none,
    "amounts": amounts,
}


# ---- driver ----------------------------------------------------------------------------------


def _canon(d: Draft) -> str:
    return json.dumps(d, sort_keys=True)


def correct(item: dict[str, Any]) -> tuple[dict[str, Any], list[str], list[str]]:
    """(record, rules that changed it, validation errors). On errors the original is kept."""
    text = input_text(item)
    d: Draft = json.loads(draft_content(item))
    d.setdefault("entities", [])
    d.setdefault("facts", [])
    fired = [name for name, rule in RULES.items() if rule(text, d)]
    if not fired:
        return item, [], []
    result, errors, _ = validate(json.dumps(d), text)
    if result is None:
        return item, fired, errors
    rec = {**item, "completion": [{"role": "assistant", "content": result.model_dump_json()}]}
    rec["prefixed"] = fired
    return rec, fired, []


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--raw", type=Path, default=RAW)
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args()
    if a.out.resolve() == a.raw.resolve():
        print("refusing to overwrite the input; pass a different --out", file=sys.stderr)
        return 2
    items = read_jsonl(a.raw)
    if not items:
        print(f"no drafts in {a.raw}", file=sys.stderr)
        return 1
    per_rule: Counter[str] = Counter()
    out, changed, failed = [], 0, []
    for it in items:
        rec, fired, errors = correct(it)
        if errors:
            failed.append((it["id"], fired, errors))
        elif fired:
            changed += 1
            per_rule.update(fired)
        out.append(rec)
    a.out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in out), "utf-8")
    print(f"{len(items)} drafts, {changed} changed → {a.out}")
    for name in RULES:
        print(f"  {name:13s} {per_rule[name]:3d} items")
    for iid, fired, errors in failed:
        print(f"  KEPT ORIGINAL {iid} ({', '.join(fired)}): {errors[0]}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
