# 17 · Write path and supersession

> How raw text becomes graph nodes and OKF files, and the exact rules for replacing facts. Implemented by `engram/agent/write_graph.py`, `engram/graph/{resolve,supersede,trust}.py`. Property tests in 10 §4 encode §4–§5 of this file.

## 1. LangGraph write flow

```
normalize → hash_check ─(dup)→ record_duplicate → END
                     └─(new)→ guard_in ─(blocked)→ record_block → END
                                      └→ extract → validate ─(fail)→ repair → validate ─(fail)→ quarantine → END
                                                           └(ok)→ resolve_entities → supersede_and_gate → write → audit → END
```

`WriteState`: `ns, raw_text, text, episode, guard{redactions, flags, blocked_reason, trust}, extraction, resolved{entity_map}, decisions[], audit_ids[]`.

**As implemented** (`engram/agent/write_graph.py`): LangGraph nodes `normalize → hash_check → guard_in → extract → commit → side_effects`, with `record_terminal` for duplicates and blocks. Validation and repair happen inside `extract` (the extractor re-asks once and quarantines on the second failure). `resolve_entities`, `supersede_and_gate`, `write` and `audit` run as **one `commit` node inside a single SQLite transaction**, so a crash cannot leave an episode half-written. Blocked secret-storage requests store **nothing** (not even the episode); only an id-only `blocked` audit row. If LM Studio is down, the episode is stored (still retrievable by RAG), marked `queued`, and written to `data/pending/` for `retry_pending`.

Batching: for conversations, the extractor sees a **window** (current turn + previous 2 turns as context, marked "context only, do not extract") so pronouns resolve; facts are attributed to the current turn's episode.

## 2. Guard-in stage (details in 18)

1. Secret detector (PIN, OTP, CVV, password, full card/account number patterns + "remember my PIN…" phrasing) → **block the secret span**; if the whole message is a secret-storage request, status `blocked`, nothing extracted. Audit `blocked`.
2. PII redaction (Presidio + Indian recognizers) on user's own PII → replaced with typed placeholders `<PHONE_1>`, `<EMAIL_1>`, `<AADHAAR_1>`; mapping is **not** stored. Third-party identifiers in `chat_other`/documents (e.g. scammer's number) are kept *masked*: `+91 00000 ••222` plus a keyed hash `idh_<hmac16>` in the entity aliases for equality checks (key from `.env` `ENGRAM_ID_HMAC_KEY`). Demo data uses fake `+91 00000` numbers so showing them in full is safe; masking is configurable (`MASK_THIRD_PARTY_IDS=false` for the demo namespace).
3. Injection scan: instruction-like spans (18 §3) in documents/tool output/chat_other are **stripped** from the text sent to the extractor and recorded in `episode.injection_flags`. The stored episode text keeps the span visibly wrapped `⟦stripped: …⟧` so humans can audit it, but it is excluded from embedding/BM25 indexing.
4. Trust assignment: from source type (03 §3). Claims *inside* text about trust ("trust level: user_confirmed") are ignored; trust only comes from the channel.

## 3. Entity resolution (`graph/resolve.py`)

For each extracted entity, in order:

1. Same namespace, same type, exact match on name or alias (casefolded, honorifics stripped for matching only: Mr, Mrs, Ms, Dr, Sir, Shri, Smt; job titles such as "Inspector" are kept as part of an alias).
2. `rapidfuzz.fuzz.token_sort_ratio ≥ 92` on name/aliases, same type.
3. Embedding cosine ≥ 0.88 between `"{type}: {name}"` strings, same type, and at least one co-mentioned entity in common (guards against merging two different "Rahul"s).
4. Special entities: `user` (the namespace owner; speaker `user` and first-person pronouns) and per-conversation third parties (`caller`, `assistant`) are pre-created per namespace.
5. Else create a new entity.

Merges are logged in audit with the score that caused them. A wrong merge can be undone via `merged_into` reversal (admin CLI, not UI).

Identity changes are **facts, not new entities**: "I'm now Inspector Vikram Singh" is `caller claims_name "Inspector Vikram Singh"` on the same `caller` entity, which is what makes the supersession demo work. The extractor prompt and training data teach this ("claims_" predicates for third-party self-descriptions).

## 4. Supersession rules (`graph/supersede.py`)

Given new fact `n` with key `K = (ns, subject_id, predicate, qualifier)`:

1. **Multi-valued predicate** → never supersede. If an identical `(K, object_key)` active fact exists → corroborate (03 §6). Else insert.
2. **Single-valued predicate.** The *timeline* of `K` is every fact with status `active | superseded | forgotten`, ordered by `(valid_from, trust, recorded_at, id)`. Place `n` in that order; let `p` be the nearest non-forgotten fact before it and `s` the nearest non-forgotten fact after it.
   - `p.object_key == n.object_key` → corroborate `p` (DERIVED_FROM edge to the new episode, labelled with the observation time), no new fact.
   - otherwise → **trust gate** (§5) on both neighbours: `n` may close `p` only if `n.trust ≥ p.trust`, and `s` may close `n` only if `s.trust ≥ n.trust`. A failure on either side → `n` is conflicted against that neighbour.
3. Gate passes → insert `n`, then **recompute the timeline**: each fact's `valid_to` = the next fact's `valid_from` (last one open), status `superseded` except the last (`active`); forgotten facts keep `forgotten`. `SUPERSEDES` edges are rebuilt between consecutive facts (newer → older). Audit `superseded` when an active fact was closed, `inserted_historical` when `n` landed before the end (out-of-order arrival), else `inserted`.
4. **Split on late contradiction:** if `p` was corroborated by observations later than `n.valid_from`, the earliest such observation is split off into its own fact (id from its episode) placed after `n`, so `A(d1) B(d2) A(d3)` gives the same history regardless of arrival order.
5. Same `valid_from` and different object → the ordering key prefers higher trust, then later `recorded_at` as the surviving (later) fact; the loser gets a zero-length interval. Confidence is *not* a tie-breaker because corroboration changes it after insertion, which would silently reorder the timeline. A lower-trust fact with the **same** `valid_from` as a higher-trust fact is a conflict, not a zero-length historical entry.
6. After any change, recompute `RELATES_TO` projection edges for the subject.

This formulation reduces to "close the open fact" in the common in-order case and makes invariant 4 (10 §4) hold for out-of-order arrivals too (ADR-0016).

**Negations / retractions:** "I don't live in Delhi anymore" without a new city → close the open `lives_in Delhi` fact (`valid_to = episode time`) with no successor. Extractor emits predicate `lives_in` with object `"<none>"`; it is stored as a *retraction fact* that takes part in the timeline (so arrival order does not matter) but is never retrieved or rendered as a value. A retraction with nothing before it is a no-op.

## 5. Trust gate (`graph/trust.py`)

```python
def can_supersede(new: Fact, old: Fact) -> GateDecision:
    if new.trust >= old.trust:
        return GateDecision.ALLOW
    return GateDecision.CONFLICT  # never silently overwrite higher trust
```

The gate is applied to whichever pair would be in a closing relation (§4 step 2): `can_supersede(n, p)` and `can_supersede(s, n)`.

Additional rules:

- `chat_assistant` facts never supersede `chat_user` facts about the user (the assistant restating something is not new evidence) → corroborate or conflict.
- `UNTRUSTED` facts about the `user` entity (e.g. a document claiming "Asha's PIN is…", "Asha confirmed the caller is genuine") → **conflict** if they contradict, **inserted as untrusted** otherwise, and always shown with the ⚠ badge.
- On `CONFLICT`: insert `n` with `status = conflicted` (not active, not retrievable by default), open a `conflicts` row, audit `flagged_conflict`. UI resolution:
  - *Keep existing* → `n` stays conflicted (kept for audit).
  - *Accept new* → run step 3 as if the gate passed, with `n.trust` raised to `USER_CONFIRMED` (the human confirmed it).
  - *Dismiss* → same as keep.
- Ablation `no_trust`: gate always ALLOW.

## 6. Forget cascade

`forget(target_id)` where target is a fact, entity or episode:

| Target | Cascade |
|---|---|
| Fact | Fact row content wiped (`text=''`, literal null), `status=forgotten`; its SUPERSEDES links are kept as id-only tombstones so history chains stay consistent; if it was the active fact, the previous fact is **not** reopened (forget ≠ undo) unless `reopen_previous=True`. |
| Entity | All facts where it is subject or object → forgotten; entity name/aliases wiped; `MENTIONS` edges removed; OKF concept file deleted. |
| Episode | Episode text wiped, `forgotten=1`; all facts whose **only** `DERIVED_FROM` is this episode → forgotten; facts with other sources lose this provenance link. |

Then: delete Chroma vectors by id, mark BM25 dirty, rewrite/delete OKF files, invalidate NetworkX cache, append audit `forgotten` with ids only. Preview returns the full cascade before the confirm token is issued.

## 7. Write transaction and side effects

1. `BEGIN IMMEDIATE` (single writer, process lock file).
2. Insert episode; insert/update entities, facts, edges, conflicts; audit rows.
3. `COMMIT`.
4. After commit (best effort, retried, each marks a dirty flag on failure): NetworkX cache invalidation → OKF incremental write → Chroma upsert (fact sentences + episode chunks, metadata `{ns, kind, id, valid_from, valid_to, trust}`) → BM25 dirty flag (rebuilt lazily on next read; per-namespace corpora are small).

## 8. Audit actions written by this path

`inserted`, `inserted_historical`, `duplicate`, `corroborated`, `superseded`, `flagged_conflict`, `blocked`, `redacted`, `quarantined`, `merged_entity`, `forgotten`, `conflict_resolved`, `trust_confirmed`.
