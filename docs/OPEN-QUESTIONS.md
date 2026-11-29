# OPEN QUESTIONS

> Things not yet decided or verified. Each has an owner, a default (what we do if nobody answers) and a deadline. Resolve → move to `DECISIONS.md`.

| # | Question | Default if unanswered | Owner | Resolve by |
|---|---|---|---|---|
| ~~Q1~~ | ~~OKF v0.2 spec details~~ — **resolved 2026-11-29, see ADR-0014.** | — | — | — |
| Q2 | Exact LM Studio model identifiers and whether the 7B answerer runs fast enough at 8k context on the 4050. | Qwen2.5-7B Q4_K_M; drop to 3B if answer latency > 15 s. | Hardik + Claude Code | H0.8 |
| Q3 | Eval size N after the throughput gate. | 100 if projected ingest ≤ 6 h, else 60, else 40. | Claude Code | H0.8 |
| Q4 | Teacher endpoint for labels. **Partly answered 2026-11-29:** Gemini OpenAI-compatible endpoint, `gemini-3.5-flash` (2.5-flash returns 404 for new users). **Blocked:** free tier = 20 requests/day/model, full run needs ~3,150. Decide: paid Gemini key, another provider, or `--local`. Also check Gemini terms on training with outputs (ADR-0022). | Local Qwen2.5-7B teacher, 600 examples. | Hardik | H3 |
| Q5 | Judge model: Llama-3.1-8B or gemma-2-9b (both different families from Qwen). | Llama-3.1-8B-Instruct Q4_K_M. | Claude Code after hand-check | H24 |
| ~~Q6~~ | ~~LongMemEval file/field names, licence~~ — **resolved: doc 08 §2.1 (longmemeval-cleaned, MIT).** | — | — | — |
| ~~Q7~~ | ~~Official LongMemEval judge prompt text~~ — **resolved: copied verbatim (doc 08 §3.3).** | — | — | — |
| ~~Q8~~ | ~~`mcp` 2.x high-level server API~~ — **resolved: `mcp.server.mcpserver.MCPServer` (doc 19 §1).** | — | — | — |
| ~~Q9~~ | ~~Guardrails AI constructor~~ — **resolved: `Guard.for_pydantic` in 0.11.0; telemetry must be disabled (ADR-0018).** | — | — | — |
| Q10 | Kickoff time (H0) and submission deadline, IST. | H0 = first commit time. | Hardik | H0 |
| Q11 | OS on the laptop: native Windows or WSL2 for Python? | Native Windows + Git Bash for `make`. | Hardik | H0 |
| Q12 | Hugging Face username for the adapter repo. | Ask before pushing. | Hardik | H32.5 |
| Q13 | Additional documents Hardik said he would share for `docs/`. | Fold them into the relevant numbered doc when they arrive; note in STATUS. | Hardik | anytime |
| Q14 | Does the scam-chat "likely next move" answer need a fixed list of scam playbooks? | Small hand-written playbook file `data/scam_chats/playbooks.md`, ingested as a trusted manual source. | Claude Code | H7 |
