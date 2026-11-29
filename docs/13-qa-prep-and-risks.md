# 13 · Q&A prep and risks

> Likely judge questions with honest answers, and the project risk register. Update answers with real numbers after the benchmark.

## 1. Likely questions

**Q: Why not just use Mem0 / Zep / Gemini File Search?**
A: They are good products. Engram's point is different: fully local, memory you can open as Markdown (OKF) and `git diff`, facts that are *replaced with history* rather than piled up, poisoning defenses with an audit trail, and a reproducible head-to-head on one local model. We don't claim to beat their published numbers.

**Q: Your numbers are lower than published LongMemEval results.**
A: Yes, by design of the comparison: a 7B quantized local model on a 100-question sample. The claim is relative: same model, same questions, Engram vs RAG-only vs OKF-only, with confidence intervals.

**Q: Where does Engram lose?**
A: (Fill from Table 1.) Expect single-session questions where the answer is a verbatim detail inside one long assistant turn: RAG over raw chunks can win there because extraction compresses. We report it.

**Q: Isn't the graph just overhead? A 2026 paper says simple retrieval wins.**
A: Sometimes it does, which is why Engram routes: it keeps hybrid RAG as a branch and adds the graph only where it helps (updates, multi-hop). The ablation `no_graph` shows the graph's actual contribution.

**Q: How do you know the judge is right?**
A: Different model family from the answerer, temperature 0, category-specific prompts adapted from LongMemEval, and ~20 judgments hand-checked with the agreement rate reported.

**Q: How is supersession decided? What if the model is wrong?**
A: Only for single-valued predicates (a fixed cardinality table), only when trust allows, and the old fact is closed, not deleted. Conflicts that fail the trust gate go to a human review panel. Property tests check the invariants.

**Q: What stops someone from poisoning the memory?**
A: Documents and third-party speakers start untrusted and cannot supersede higher-trust facts; instruction-like spans are stripped before extraction; secrets are never stored; the extractor only emits schema-validated facts with verbatim evidence. Red-team: [P]% blocked, [Q]% false positives.

**Q: Is the fine-tune worth it?**
A: Table 5: F1 [A]→[B], invented-fact rate [..]. If it didn't beat prompt-only we'd say so; it's also an ablation.

**Q: What's OKF and why use it?**
A: Google's Open Knowledge Format, Markdown + YAML knowledge bundles. It makes memory portable and human-readable. Engram is a runtime that writes and reads it; OKF itself has no runtime.

**Q: DPDP?**
A: Local processing, redaction before storage, namespaces, and `forget` erases across db, vectors and OKF files with an audit record that holds no content. Not a compliance certification.

**Q: Why SQLite and not Neo4j?**
A: Single-user, local, zero-ops, transactional, and enough for tens of thousands of nodes; NetworkX handles traversal in memory. Neo4j was explicitly cut.

**Q: What happens if LM Studio dies mid-demo?**
A: Timeouts and retries, then RAG-only fallback with a visible "degraded" banner. Demo also has cached answers and a seeded graph.

**Q: Latency?**
A: Table 3: median [..] s for Engram vs [..] s RAG-only; the meter shows it live.

## 2. Risk register

| # | Risk | Likelihood | Impact | Mitigation / fallback | Trigger to act |
|---|---|---|---|---|---|
| R1 | Eval ingestion too slow for 100 haystacks on a 4050 | High | High | Measure at H0.8; extract user turns + short assistant turns only; cache; cut N to 60/40. | Projection > 6 h |
| R2 | Fine-tune does not finish or does not beat prompt-only | Medium | Medium | Prompt-only extractor; fine-tune shown as ablation (brief fallback). | Not trained by H14 |
| R3 | LM Studio too slow on the demo laptop | Medium | High | Cached outputs + seeded graph; smaller answer context. | Live ask > 15 s |
| R4 | Graph does not beat RAG on some categories | High | Medium | Report honestly; lead with update and multi-hop questions. | Table 1 |
| R5 | OKF spec differs from assumptions in doc 15 | Medium | Medium | Read spec at H0.2; writer isolated in `engram/okf/`. | Spec read |
| R6 | 6 GB VRAM: answerer + extractor don't co-reside | High | Medium | Q4 extractor + 4k answer ctx; CPU offload; seeded demo. | First live demo test |
| R7 | Judge (8B local) unreliable | Medium | Medium | Hand-check 20; fix prompt; consider gemma-2-9b; report agreement. | Agreement < 85% |
| R8 | Entity resolution merges wrong entities (two "Rahul"s) | Medium | Medium | Merge only within same namespace + type; threshold 92; log merges in audit; unit tests with near-duplicate names. | Wrong demo answer |
| R9 | Guardrails AI hub validators need network / extra installs | Medium | Low | Use Guardrails AI core `Guard` with our pydantic schema + custom validators written locally; no hub dependency on the critical path. | Install fails offline |
| R10 | Presidio needs a spaCy model download | High | Low | `make setup` downloads `en_core_web_sm` (pinned) once; regex fallback if missing. | First run |
| R11 | Windows path/Make issues | Medium | Low | All targets are `python -m` one-liners; use Git Bash or WSL2 for `make`. | Setup |
| R12 | Running out of time | High | High | Pre-decided cut order (07 §5); never cut graph visual, poisoning demo, benchmark table. | Any gate missed |
| R13 | Synthetic data accidentally resembles real numbers/banks | Low | High | `+91 00000` prefix; fictional bank names; pre-push scan (11 §7). | Pre-push |
| R14 | LongMemEval licence forbids redistribution | Low | Low | Commit only question ids; download at runtime. | H1.5 |
