"""ablation_noise: ablation deltas are read against the same-question run-to-run noise."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from engram.config import Settings
from eval import ablation_noise as an
from eval.run_eval import judgment_key

S = Settings(_env_file=None, judge_model="meta-llama-3.1-8b-instruct")


def _row(qid: str, system: str, ablation: str, answer: str, source: str = "scam") -> dict[str, Any]:
    return {
        "key": f"{system}{ablation}{qid}{answer}",
        "system": system,
        "ablation": ablation,
        "qid": qid,
        "source": source,
        "category": "multi-hop",
        "abstention_q": False,
        "abstained": False,
        "question": f"Q {qid}?",
        "answer": answer,
        "gold": "42",
    }


def _write(path: Path, rows: list[dict[str, Any]], good: set[str]) -> None:
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


def test_effect_is_compared_with_noise(tmp_path: Path) -> None:
    qs = [f"s{i}" for i in range(6)]
    wrong, right = "nope", "It is 42."
    full1 = [_row(q, "engram", "full", right if i < 4 else wrong) for i, q in enumerate(qs)]
    full2 = [
        _row(q, "engram", "full", right if i in (0, 1, 2, 4) else wrong) for i, q in enumerate(qs)
    ]
    # no_graph loses 3 more questions than the noise flips (1 lost, 1 gained)
    abl = [_row(q, "engram", "no_graph", right if i == 0 else wrong) for i, q in enumerate(qs)]
    for other in ("no_rerank", "no_supersession", "no_trust"):
        abl += [_row(q, "engram", other, right) for q in qs]
    rag = [_row(q, "rag", "full", right) for q in qs]
    files = {"f1": full1, "f2": full2, "ab": abl, "r1": rag, "r2": rag}
    for name, rows in files.items():
        _write(tmp_path / f"{name}.jsonl", rows, set())
    cache = {}
    for rows in files.values():
        for r in rows:
            k = judgment_key(r, S)
            cache[k] = {"key": k, "parsed": True, "correct": r["answer"] == right}
    jp = tmp_path / "j.jsonl"
    jp.write_text("".join(json.dumps(v) + "\n" for v in cache.values()), encoding="utf-8")
    rc = an.main(
        ["--out", str(tmp_path / "out"), "--full1", str(tmp_path / "f1.jsonl"),
         "--full2", str(tmp_path / "f2.jsonl"), "--ablations", str(tmp_path / "ab.jsonl"),
         "--rag1", str(tmp_path / "r1.jsonl"), "--rag2", str(tmp_path / "r2.jsonl"),
         "--judgments", str(jp)]
    )  # fmt: skip
    assert rc == 0
    data = json.loads((tmp_path / "out" / "ablation_noise.json").read_text())
    ng = data["ablations"]["no_graph"]
    assert ng["effect"]["gained"] == 0 and ng["effect"]["lost"] == 3  # 4 correct -> 1
    assert ng["noise_same_questions"]["gained"] == 1 and ng["noise_same_questions"]["lost"] == 1
    assert ng["reading"].startswith("beyond noise")
    assert data["runs"]["rag:all"]["noise"]["diff"] == 0.0
    assert "Noise: Engram run 2 vs run 1" in (tmp_path / "out" / "ablation_noise.md").read_text()


def test_missing_ablation_is_an_error(tmp_path: Path) -> None:
    import pytest

    rows = [_row("s0", "engram", "full", "x")]
    for n in ("f1", "f2", "ab", "r1", "r2"):
        _write(tmp_path / f"{n}.jsonl", rows, set())
    jp = tmp_path / "j.jsonl"
    jp.write_text("", encoding="utf-8")
    with pytest.raises(SystemExit):
        an.main(["--out", str(tmp_path / "o"), "--full1", str(tmp_path / "f1.jsonl"),
                 "--full2", str(tmp_path / "f2.jsonl"), "--ablations", str(tmp_path / "ab.jsonl"),
                 "--rag1", str(tmp_path / "r1.jsonl"), "--rag2", str(tmp_path / "r2.jsonl"),
                 "--judgments", str(jp)])  # fmt: skip
