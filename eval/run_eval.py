"""Benchmark orchestrator: ingest | answer | judge | report | smoke.

Spec: docs/08 §3. Caches extraction, answers and judgments.
"""

import sys

if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "smoke":
        # Placeholder so CI stays green until the pipeline exists (docs/10 §6).
        print("run_eval smoke: pipeline not implemented yet; skipping")
        raise SystemExit(0)
    print(f"run_eval {cmd}: not implemented yet; see docs/08 §3", file=sys.stderr)
    raise SystemExit(1)
