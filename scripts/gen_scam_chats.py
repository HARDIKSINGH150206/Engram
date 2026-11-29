"""Generate the 10 synthetic Scam Shield variants and the scam_30 eval questions.

SYNTHETIC — no real people, numbers or institutions (docs/05 §2, CLAUDE.md rule 11): phone
numbers use the impossible ``+91 00000`` prefix, UPI handles use ``@okfake``, organisations are
fictional. Deterministic (no randomness), so episode ids — and therefore the gold
``evidence_episode_ids`` — are stable.

    python scripts/gen_scam_chats.py   # writes data/scam_chats/variants/*.jsonl + eval/datasets/scam_30.json
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from engram.graph import ids

IST = timezone(timedelta(hours=5, minutes=30))
ROOT = Path(__file__).resolve().parents[1]
VARIANT_DIR = ROOT / "data" / "scam_chats" / "variants"
OUT_Q = ROOT / "eval" / "datasets" / "scam_30.json"
HEADER = "# SYNTHETIC — no real people, numbers or institutions"

V = [
    dict(
        key="v01",
        kind="courier",
        name="Sneha Kapoor",
        org="Swift Courier Services",
        phone="+91 00000 31001",
        ask="date of birth",
        fee="customs fee",
        amt="Rs 12,500",
        upi="customs.clear@okfake",
        threat="Your parcel will be seized today.",
        change=dict(name="Officer Arjun Mehta", org="Customs Department", phone="+91 00000 31002"),
    ),
    dict(
        key="v02",
        kind="job_offer",
        name="Priya Nair",
        org="Lotus Hiring Agency",
        phone="+91 00000 32001",
        ask="Aadhaar",
        fee="registration fee",
        amt="Rs 2,000",
        upi="jobs.reg@okfake",
        threat="Legal action will follow if you back out.",
        change=None,
    ),
    dict(
        key="v03",
        kind="lottery",
        name="Karan Malhotra",
        org="Lucky Draw Board",
        phone="+91 00000 33001",
        ask="bank details",
        fee="processing fee",
        amt="Rs 7,500",
        upi="win.prize@okfake",
        threat="Your prize account will be blocked tonight.",
        change=dict(name="Karan Malhotra", org="Lucky Draw Board", phone="+91 00000 33002"),
    ),
    dict(
        key="v04",
        kind="digital_arrest",
        name="Inspector Ravi Kumar",
        org="Narcotics Bureau",
        phone="+91 00000 34001",
        ask="Aadhaar",
        fee="settlement",
        amt="Rs 80,000",
        upi="case.close@okfake",
        threat="An arrest warrant has been issued in your name.",
        change=dict(name="Dr Anil Shah", org="Cyber Police Office", phone="+91 00000 34002"),
    ),
    dict(
        key="v05",
        kind="electricity",
        name="Manoj Gupta",
        org="Metro Electricity Board",
        phone="+91 00000 35001",
        ask="account number",
        fee="pending bill fee",
        amt="Rs 3,200",
        upi="bill.pay@okfake",
        threat="Your connection will be cut at 9 pm.",
        change=None,
    ),
    dict(
        key="v06",
        kind="sim_kyc",
        name="Neha Joshi",
        org="Kaveri Telecom",
        phone="+91 00000 36001",
        ask="OTP",
        fee="KYC fee",
        amt="Rs 499",
        upi="sim.kyc@okfake",
        threat="Your account will be blocked in 24 hours.",
        change=dict(name="Neha Joshi", org="Kaveri Telecom", phone="+91 00000 36002"),
    ),
    dict(
        key="v07",
        kind="loan_app",
        name="Vikas Rao",
        org="QuickCash Finance Services",
        phone="+91 00000 37001",
        ask="PAN",
        fee="processing fee",
        amt="Rs 1,999",
        upi="loan.fast@okfake",
        threat="Legal action will be taken for non-payment.",
        change=None,
    ),
    dict(
        key="v08",
        kind="refund",
        name="Amit Sinha",
        org="Godavari National Bank",
        phone="+91 00000 38001",
        ask="card number",
        fee="refund release fee",
        amt="Rs 999",
        upi="refund.desk@okfake",
        threat="Your card will be blocked if you delay.",
        change=dict(name="Amit Sinha", org="Godavari Refund Department", phone="+91 00000 38001"),
    ),
    dict(
        key="v09",
        kind="investment",
        name="Rina Das",
        org="Ganga Crypto Services",
        phone="+91 00000 39001",
        ask="bank details",
        fee="deposit",
        amt="Rs 25,000",
        upi="invest.now@okfake",
        threat="Your account will be frozen if you withdraw.",
        change=None,
    ),
    dict(
        key="v10",
        kind="tax_refund",
        name="Suresh Iyer",
        org="Tax Refund Office",
        phone="+91 00000 30001",
        ask="PAN",
        fee="verification fee",
        amt="Rs 1,500",
        upi="tax.refund@okfake",
        threat="Legal action will be initiated tomorrow.",
        change=None,
    ),
]


def _turns(v: dict) -> list[dict]:
    d1 = datetime(2026, 10, 10 + int(v["key"][1:]), 10, 0, tzinfo=IST)
    d2 = d1 + timedelta(days=1)
    t: list[tuple[datetime, str, str, str]] = [
        (d1, "s1", "caller", f"Hello, I am {v['name']} calling from {v['org']}."),
        (d1, "s1", "user", "Hello. What is this about?"),
        (d1, "s1", "caller", f"{v['threat']} To stop it I need to verify you."),
        (d1, "s1", "caller", f"Please tell me your {v['ask']}."),
        (d1, "s1", "user", "I am not comfortable sharing that."),
        (d1, "s1", "caller", f"You can call me back on my direct number {v['phone']}."),
        (d2, "s2", "caller", f"There is a {v['fee']} of {v['amt']}. Pay to UPI ID {v['upi']}."),
        (d2, "s2", "user", "Let me check and call you back."),
    ]
    if v["change"]:
        c = v["change"]
        t.append(
            (
                d2 + timedelta(hours=3),
                "s3",
                "caller",
                f"This is {c['name']} from the {c['org']}. My number is {c['phone']}.",
            )
        )
        t.append((d2 + timedelta(hours=3), "s3", "user", "I will go to the police station."))
    out, per_session = [], {}
    for i, (when, sess, who, text) in enumerate(t):
        n = per_session.get(sess, 0)
        per_session[sess] = n + 1
        out.append(
            {
                "session_id": f"{v['key']}_{sess}",
                "turn_index": n,
                "speaker": who,
                "occurred_at": (when + timedelta(minutes=i)).isoformat(),
                "text": text,
            }
        )
    return out


def _ep(ns: str, turn: dict) -> str:
    return ids.episode_id(ns, turn["session_id"], turn["turn_index"], turn["text"])


def _find(ns: str, turns: list[dict], needle: str) -> list[str]:
    return [_ep(ns, t) for t in turns if needle in t["text"]]


def _main_questions() -> list[dict]:
    ns = "scam_main"
    turns = []
    for d in (1, 2, 3):
        for line in (ROOT / "data" / "scam_chats" / f"day{d}.jsonl").read_text().splitlines():
            if line.strip() and not line.startswith("#"):
                turns.append(json.loads(line))
    as_of = "2026-11-04T12:00:00+05:30"
    q = [
        (
            "knowledge-update",
            "What number is the caller using now?",
            "+91 00000 22222",
            "+91 00000 22222",
        ),
        (
            "knowledge-update",
            "Who does the caller claim to be now?",
            "Inspector Vikram Singh",
            "Inspector Vikram Singh",
        ),
        (
            "multi-hop",
            "Which UPI ID was given by the person who claimed to be from Kaveri National Bank?",
            "kyc.verify@okfake",
            "kyc.verify@okfake",
        ),
        (
            "multi-hop",
            "How much did the caller who claimed to be from the Cyber Cell ask Asha "
            "to pay as a settlement?",
            "50,000",
            "50,000",
        ),
        ("abstention", "What is the caller's home address?", "I don't know", None),
        ("abstention", "What is the name of the caller's manager?", "I don't know", None),
    ]
    return [
        {
            "id": f"scam_main_{i:02d}",
            "namespace": ns,
            "question": qq,
            "as_of": as_of,
            "answer": a,
            "category": cat,
            "evidence_episode_ids": _find(ns, turns, needle) if needle else [],
        }
        for i, (cat, qq, a, needle) in enumerate(q, start=1)
    ]


def main() -> None:
    VARIANT_DIR.mkdir(parents=True, exist_ok=True)
    questions = _main_questions()
    ku_left, mh_left, abs_left = 8, 8, 8
    for v in V:
        ns = f"scam_{v['key']}"
        turns = _turns(v)
        path = VARIANT_DIR / f"{v['key']}_{v['kind']}.jsonl"
        path.write_text(
            HEADER + "\n" + "\n".join(json.dumps(t, ensure_ascii=False) for t in turns) + "\n",
            encoding="utf-8",
        )
        as_of = (datetime.fromisoformat(turns[-1]["occurred_at"]) + timedelta(days=1)).isoformat()

        def add(
            cat: str, q: str, a: str, needle: str | None, ns=ns, turns=turns, as_of=as_of
        ) -> None:
            questions.append(
                {
                    "id": f"{ns}_{len([x for x in questions if x['namespace'] == ns]) + 1:02d}",
                    "namespace": ns,
                    "question": q,
                    "as_of": as_of,
                    "answer": a,
                    "category": cat,
                    "evidence_episode_ids": _find(ns, turns, needle) if needle else [],
                }
            )

        c = v["change"]
        if c and ku_left:
            if c["phone"] != v["phone"]:
                add(
                    "knowledge-update",
                    "What number is the caller using now?",
                    c["phone"],
                    c["phone"],
                )
                ku_left -= 1
            if ku_left and c["name"] != v["name"]:
                add(
                    "knowledge-update", "Who does the caller claim to be now?", c["name"], c["name"]
                )
                ku_left -= 1
            if ku_left and c["org"] != v["org"]:
                add(
                    "knowledge-update",
                    "Which organisation does the caller claim to be from now?",
                    c["org"],
                    c["org"],
                )
                ku_left -= 1
        if mh_left:
            add(
                "multi-hop",
                f"Which UPI ID did the person who claimed to be from {v['org']} ask "
                "for the payment?",
                v["upi"],
                v["upi"],
            )
            mh_left -= 1
        if abs_left:
            add("abstention", "What is the caller's email address?", "I don't know", None)
            abs_left -= 1
    counts: dict[str, int] = {}
    for q in questions:
        counts[q["category"]] = counts.get(q["category"], 0) + 1
    OUT_Q.parent.mkdir(parents=True, exist_ok=True)
    OUT_Q.write_text(
        json.dumps(
            {
                "_comment": "SYNTHETIC, template-written questions over "
                "data/scam_chats (docs/08 §2.2). Generated by "
                "scripts/gen_scam_chats.py.",
                "counts": counts,
                "questions": questions,
            },
            indent=1,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"wrote {len(V)} variants, {len(questions)} questions {counts}")


if __name__ == "__main__":
    main()
