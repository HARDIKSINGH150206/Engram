# OPEN QUESTIONS

> Things not yet decided or verified. Each has an owner, a default (what we do if nobody answers) and a deadline. Resolve → move to `DECISIONS.md`.

| # | Question | Default if unanswered | Owner | Resolve by |
|---|---|---|---|---|
| Q1 | **OKF v0.2 spec details** (manifest, front-matter keys, link syntax, provenance) — doc 15 is provisional. | Keep provisional layout with an `x-engram` extension key. | Claude Code (read the spec) | H0.2 |
| Q2 | Exact LM Studio model identifiers and whether the 7B answerer runs fast enough at 8k context on the 4050. | Qwen2.5-7B Q4_K_M; drop to 3B if answer latency > 15 s. | Hardik + Claude Code | H0.8 |
| Q3 | Eval size N after the throughput gate. | 100 if projected ingest ≤ 6 h, else 60, else 40. | Claude Code | H0.8 |
| Q4 | Teacher endpoint for labels (which hosted provider/model, API key available?). | Local Qwen2.5-7B teacher, 600 examples. | Hardik | H3 |
| Q5 | Judge model: Llama-3.1-8B or gemma-2-9b (both different families from Qwen). | Llama-3.1-8B-Instruct Q4_K_M. | Claude Code after hand-check | H24 |
| Q6 | LongMemEval file names, field names (evidence session ids, question_date) and licence. | As in doc 08 §2.1; commit only question ids. | Claude Code | H1.5 |
| Q7 | Official LongMemEval judge prompt text. | Our adapted prompt (08 §3.3), clearly labelled as adapted. | Claude Code | H14 |
| Q8 | `mcp` 2.x high-level server API (FastMCP equivalent). | Pin last 1.x if 2.x differs and time is short. | Claude Code | H26 |
| Q9 | Guardrails AI pydantic constructor name in the pinned version. | Read installed package docs; wrap pydantic validation ourselves if unclear. | Claude Code | H22.5 |
| Q10 | Kickoff time (H0) and submission deadline, IST. | H0 = first commit time. | Hardik | H0 |
| Q11 | OS on the laptop: native Windows or WSL2 for Python? | Native Windows + Git Bash for `make`. | Hardik | H0 |
| Q12 | Hugging Face username for the adapter repo. | Ask before pushing. | Hardik | H32.5 |
| Q13 | Additional documents Hardik said he would share for `docs/`. | Fold them into the relevant numbered doc when they arrive; note in STATUS. | Hardik | anytime |
| Q14 | Does the scam-chat "likely next move" answer need a fixed list of scam playbooks? | Small hand-written playbook file `data/scam_chats/playbooks.md`, ingested as a trusted manual source. | Claude Code | H7 |
