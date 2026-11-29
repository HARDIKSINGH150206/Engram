"""Download LongMemEval-S into eval/data/ (gitignored).

Spec: docs/08 §2.1. Verified 2026-11-29: the maintained dataset is the HF dataset
``xiaowu0162/longmemeval-cleaned`` (MIT licence; it replaces ``xiaowu0162/longmemeval`` by removing
noisy history sessions), file ``longmemeval_s_cleaned.json`` (~277 MB, 500 questions). Only
question ids are committed (eval/datasets/lme_s_100.json); the data is downloaded at runtime.
"""

from __future__ import annotations

import sys
import urllib.request
from pathlib import Path

REPO = "xiaowu0162/longmemeval-cleaned"
FILE = "longmemeval_s_cleaned.json"
URL = f"https://huggingface.co/datasets/{REPO}/resolve/main/{FILE}"
OUT = Path("eval/data") / FILE


def download(out: Path = OUT) -> Path:
    if out.exists() and out.stat().st_size > 100_000_000:
        print(f"already present: {out}")
        return out
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".part")
    print(f"downloading {URL} → {out}")
    urllib.request.urlretrieve(URL, tmp)
    tmp.replace(out)
    return out


if __name__ == "__main__":
    try:
        download()
    except OSError as exc:
        print(f"download failed: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
