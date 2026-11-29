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
2. **Single-valued predicate**, find the open fact `o` with key `K` (at most one, invariant):
   - none → insert `n` as active.
   - `o.object_key == n.object_key` → corroborate `o`, no new active fact.
   - different object → go to the **trust gate** (§5).
3. Gate passes and `n.valid_from ≥ o.valid_from` → set `o.valid_to = n.valid_from`, `o.status = superseded`, insert `n` active, add edge `n -SUPERSEDES-> o`. Audit `superseded`.
4. Gate passes and `n.valid_from < o.valid_from` (out-of-order, older info arrived late) → insert `n` with `valid_to = o.valid_from`, `status = superseded`, add `o -SUPERSEDES-> n`. If there is an older closed fact whose interval contains `n.valid_from`, split intervals so they tile (see property 2). Audit `inserted_historical`.
5. Same `valid_from` (same timestamp) and different object → prefer higher trust, then higher confidence, then later `recorded_at`.
6. After any change, recompute `RELATES_TO` projection edges for the subject.

**Negations / retractions:** "I don't live in Delhi anymore" without a new city → close the open `lives_in Delhi` fact (`valid_to = episode time`) with no successor. Extractor emits predicate `lives_in` with object `"<none>"` and `confidence`; supersede treats `<none>` as a closing marker and does not create an active fact.

## 5. Trust gate (`graph/trust.py`)

```python
def can_supersede(new: Fact, old: Fact) -> GateDecision:
    if new.trust >= old.trust:
        return GateDecision.ALLOW
    return GateDecision.CONFLICT  # never silently overwrite higher trust
```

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
