"""Fail if any training input overlaps any eval episode (hash comparison).

Spec: docs/08 §2.3. Runs in CI; exits 0 while training data is absent.
"""

import sys
from pathlib import Path

if __name__ == "__main__":
    if not any(Path("training/data").glob("*.jsonl")):
        print("check_disjoint: no training data yet; skipping")
        raise SystemExit(0)
    print("check_disjoint: not implemented yet; see docs/08 §2.3", file=sys.stderr)
    raise SystemExit(1)
