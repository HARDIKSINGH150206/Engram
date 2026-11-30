"""Smoke-test the fine-tuned extractor served by LM Studio on held-out gold examples.

Requests are built exactly like the training records (TRL prompt/completion conversations):
the record's own ``prompt`` messages (the fixed extractor system prompt + the
``Speaker/Time/TEXT`` user turn) are sent unchanged; LM Studio applies the GGUF's chat
template (the same Qwen2.5 template used in training). The record's ``completion`` is the
expected output.

Held-out set: ``data/gold_test.jsonl`` (87 hand-reviewed items, no text overlap with
train.jsonl or val.jsonl). ``val.jsonl`` is not used: it was the eval/checkpoint-selection set
and shares 18 input texts with train.jsonl.

    python training/test_extractor.py [--n 10] [--show 2] [--data training/data/gold_test.jsonl]
        [--label v2 --out eval/results/extractor_gold_v2.json]

"Invented" facts are produced triples that match no gold triple (the false positives behind
precision); "ungrounded" facts are produced facts whose ``evidence`` is not a verbatim substring
of the input. Both are counted per item and in total.
    LMS_BASE_URL=http://localhost:1235/v1 LMS_MODEL=engram-extractor python training/test_extractor.py
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import urllib.error
import urllib.request
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

BASE_URL = os.environ.get("LMS_BASE_URL", "http://localhost:1235/v1").rstrip("/")
MODEL = os.environ.get("LMS_MODEL", "engram-extractor")
DATA = Path(__file__).parent / "data" / "gold_test.jsonl"


def load(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def pick(rows: list[dict], n: int) -> list[dict]:
    """Deterministic, slice-stratified pick: round-robin over slices in file order."""
    by_slice: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_slice[r["slice"]].append(r)
    out: list[dict] = []
    i = 0
    while len(out) < n and any(i < len(v) for v in by_slice.values()):
        for v in by_slice.values():
            if i < len(v) and len(out) < n:
                out.append(v[i])
        i += 1
    return out


def chat(messages: list[dict]) -> str:
    body = {
        "model": MODEL,
        "messages": messages,
        "temperature": 0,
        "max_tokens": 512,
        "stream": False,
    }
    req = urllib.request.Request(
        f"{BASE_URL}/chat/completions",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=300) as resp:
        data = json.load(resp)
    return data["choices"][0]["message"]["content"] or ""


def parse(text: str) -> dict | None:
    """Strict JSON parse (training targets are bare JSON, no code fences)."""
    try:
        obj = json.loads(text)
    except json.JSONDecodeError:
        return None
    if not isinstance(obj, dict) or not isinstance(obj.get("facts"), list):
        return None
    return obj


def norm(x: Any) -> str:
    return " ".join(str(x).split()).casefold()


def triples(obj: dict) -> set[tuple[str, str, str]]:
    return {
        (norm(f.get("subject")), norm(f.get("predicate")), norm(f.get("object")))
        for f in obj.get("facts", [])
        if isinstance(f, dict)
    }


def entities(obj: dict) -> set[str]:
    return {norm(e.get("name")) for e in obj.get("entities", []) if isinstance(e, dict)}


def score(got: dict | None, exp: dict, text: str) -> dict[str, Any]:
    if got is None:
        return {
            "json": False,
            "tp": 0,
            "n_got": 0,
            "n_exp": len(triples(exp)),
            "exact": False,
            "ent_ok": False,
            "evid_ok": False,
            "invented": 0,
            "ungrounded": 0,
        }
    g, e = triples(got), triples(exp)
    evid = [f.get("evidence", "") for f in got["facts"] if isinstance(f, dict)]
    grounded = [isinstance(x, str) and bool(x) and x in text for x in evid]
    return {
        "json": True,
        "tp": len(g & e),
        "n_got": len(g),
        "n_exp": len(e),
        "exact": g == e,
        "ent_ok": entities(got) == entities(exp),
        "evid_ok": all(grounded),
        "invented": len(g - e),
        "ungrounded": grounded.count(False),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, default=DATA)
    ap.add_argument("--n", type=int, default=10)
    ap.add_argument("--show", type=int, default=2, help="full outputs to print at the end")
    ap.add_argument("--label", default="", help="model version label stored in --out (e.g. v2)")
    ap.add_argument("--out", type=Path, help="write summary + per-item results as JSON")
    a = ap.parse_args()

    samples = pick(load(a.data), a.n)
    print(f"endpoint {BASE_URL}  model {MODEL}  data {a.data.name}  n={len(samples)}\n")
    results = []
    for r in samples:
        user_text = r["prompt"][-1]["content"]
        expected = r["completion"][0]["content"]
        try:
            out = chat(r["prompt"])
        except (urllib.error.URLError, TimeoutError) as exc:
            sys.exit(f"request failed for {r['id']}: {exc}")
        s = score(parse(out), json.loads(expected), user_text)
        results.append((r, out, expected, s))
        print(f"=== {r['id']} [{r['slice']}]")
        print("INPUT   :", user_text.split("\n", 3)[-1][:300])
        print("OUTPUT  :", out[:600] + ("…" if len(out) > 600 else ""))
        print("EXPECTED:", expected[:600] + ("…" if len(expected) > 600 else ""))
        print(
            f"json={s['json']} facts {s['tp']}/{s['n_exp']} matched ({s['n_got']} produced) "
            f"exact={s['exact']} entities_ok={s['ent_ok']} evidence_verbatim={s['evid_ok']}\n"
        )

    print(
        "\n| id | slice | JSON | facts matched / expected (produced) | exact | entities | evidence |"
    )
    print("|---|---|---|---|---|---|---|")
    for r, _, _, s in results:
        yn = lambda b: "yes" if b else "no"  # noqa: E731
        print(
            f"| {r['id']} | {r['slice']} | {yn(s['json'])} | {s['tp']}/{s['n_exp']} ({s['n_got']}) "
            f"| {yn(s['exact'])} | {yn(s['ent_ok'])} | {yn(s['evid_ok'])} |"
        )
    tp = sum(s["tp"] for *_, s in results)
    ng = sum(s["n_got"] for *_, s in results)
    ne = sum(s["n_exp"] for *_, s in results)
    p = tp / ng if ng else (1.0 if ne == 0 else 0.0)
    rec = tp / ne if ne else 1.0
    f1 = 2 * p * rec / (p + rec) if p + rec else 0.0
    n = len(results)
    print(
        f"\nvalid JSON {sum(s['json'] for *_, s in results)}/{n}  exact {sum(s['exact'] for *_, s in results)}/{n}  "
        f"triple P={p:.2f} R={rec:.2f} F1={f1:.2f}"
    )
    invented = sum(s["invented"] for *_, s in results)
    ungrounded = sum(s["ungrounded"] for *_, s in results)
    print(f"invented facts (no gold match) {invented}/{ng}  ungrounded evidence {ungrounded}")
    if a.out:
        summary = {
            "n": n,
            "valid_json": sum(s["json"] for *_, s in results),
            "exact": sum(s["exact"] for *_, s in results),
            "entities_ok": sum(s["ent_ok"] for *_, s in results),
            "tp": tp,
            "produced": ng,
            "expected": ne,
            "precision": round(p, 4),
            "recall": round(rec, 4),
            "f1": round(f1, 4),
            "invented": invented,
            "ungrounded": ungrounded,
        }
        report = {
            "label": a.label,
            "model": MODEL,
            "endpoint": BASE_URL,
            "data": a.data.name,
            "data_sha256": hashlib.sha256(a.data.read_bytes()).hexdigest(),
            "temperature": 0,
            "created_utc": datetime.now(UTC).isoformat(timespec="seconds"),
            "summary": summary,
            "items": [
                {"id": r["id"], "slice": r["slice"], **s, "output": out} for r, out, _, s in results
            ],
        }
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"wrote {a.out}")

    shown = [x for x in results if x[3]["n_exp"]][: a.show] or results[: a.show]
    for r, out, expected, _ in shown:
        print(
            f"\n##### FULL EXAMPLE {r['id']} [{r['slice']}]\n--- input\n{r['prompt'][-1]['content']}"
        )
        print(f"--- model output\n{out}\n--- expected\n{expected}")


if __name__ == "__main__":
    main()
