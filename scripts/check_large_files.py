"""Pre-commit hook: block files larger than 1 MB (docs/11 §4).

Exception (ADR-0023, ADR-0026): the synthetic SFT splits (raw and `_fixed`) may be up to 5 MB so
Colab can clone them.
"""

import sys
from pathlib import Path

LIMIT = 1_000_000
ALLOW = {
    "training/data/train.jsonl": 5_000_000,
    "training/data/val.jsonl": 5_000_000,
    "training/data/train_fixed.jsonl": 5_000_000,  # ADR-0026
    "training/data/val_fixed.jsonl": 5_000_000,
}


def too_large(path: str) -> bool:
    p = Path(path)
    return p.is_file() and p.stat().st_size > ALLOW.get(p.as_posix(), LIMIT)


if __name__ == "__main__":
    big = [p for p in sys.argv[1:] if too_large(p)]
    for p in big:
        print(
            f"file too large: {p} (limit {ALLOW.get(Path(p).as_posix(), LIMIT):,} bytes)",
            file=sys.stderr,
        )
    raise SystemExit(1 if big else 0)
