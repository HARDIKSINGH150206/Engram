"""Pre-commit hook: block files larger than 1 MB (docs/11 §4)."""

import sys
from pathlib import Path

LIMIT = 1_000_000

if __name__ == "__main__":
    big = [p for p in sys.argv[1:] if Path(p).is_file() and Path(p).stat().st_size > LIMIT]
    for p in big:
        print(f"file too large (>1 MB): {p}", file=sys.stderr)
    raise SystemExit(1 if big else 0)
