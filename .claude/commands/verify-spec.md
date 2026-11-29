Verify UNVERIFIED / [PROVISIONAL] items in the Engram docs: $ARGUMENTS

1. `grep -rn "UNVERIFIED\|PROVISIONAL" docs/` and pick the items matching the argument (e.g. "okf", "longmemeval", "mcp", "guardrails").
2. Check each against the primary source (the OKF v0.2 spec in GoogleCloudPlatform/knowledge-catalog, the LongMemEval repo/dataset, the installed package source under .venv for SDK APIs).
3. Correct the doc text, remove the marker, and record the source (URL + commit/version) and any differences as an ADR in `docs/DECISIONS.md`.
4. If code already depends on the old assumption, list the files that need changes.
