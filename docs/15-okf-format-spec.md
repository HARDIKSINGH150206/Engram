# 15 · OKF format spec (Engram's OKF bundle)

> **Verified against the primary source.** OKF v0.2 spec: `okf/SPEC.md` in [`GoogleCloudPlatform/knowledge-catalog`](https://github.com/GoogleCloudPlatform/knowledge-catalog) at commit `c7947f60eb8acedbf1b3a264d35ca8ef9edec5f2` (read 2026-11-29; licence Apache-2.0). Example bundles under `okf/bundles/` (e.g. `acme_retail`) were also read. Differences from the earlier provisional layout are recorded in ADR-0014.

## 1. Verification checklist (done)

- [x] Spec located: `okf/SPEC.md` ("Version 0.2"), commit `c7947f6…`.
- [x] Bundle layout: **no manifest file.** A bundle is a directory tree of `.md` files. Reserved filenames `index.md` (directory listing, §8 of the spec) and `log.md` (update history, §9). The bundle-root `index.md` MAY carry front matter with `okf_version: "0.2"` — the only place an index may have front matter.
- [x] Concept front matter: `type` is the **only required key**. Recommended: `title`, `description`, `resource`, `tags`. Optional families: provenance (`sources`, `usage_window`), trust (`generated`, `verified`), lifecycle (`status`, `stale_after`). Producers MAY add any keys; consumers MUST preserve unknown keys and MUST NOT reject them.
- [x] Link syntax: **standard markdown links**, not wiki-links. Bundle-relative absolute form `/concepts/caller.md` is recommended; relative `./x.md` is allowed. Links are untyped; the relationship kind lives in the surrounding prose. Broken links must be tolerated.
- [x] Relations: expressed as body links (no typed relation list in front matter). Engram's typed relations therefore live under its extension key (§5) and are mirrored as links in the body.
- [x] Provenance: `sources: [{id, resource, title, author, usage_count, last_modified}]`, `resource` required per entry. Per-claim attribution uses **markdown footnotes keyed by `sources[].id`** (`claim.[^ep_…]`).
- [x] Time validity per statement: **not defined** by OKF. Concept-level only: `generated.at`, `verified[].at`, `status: draft|stable|deprecated`, `stale_after`. Engram puts per-fact validity under `x-engram`.
- [x] Identifiers: a **Concept ID is the file path inside the bundle without `.md`** (e.g. `concepts/caller`). No other slug rules; Engram's slug rules are in §6.
- [x] Validator: no standalone validator in the repo (it ships a reference agent). Conformance (§11 of the spec) is simple enough that Engram checks it in `tests/unit/test_okf_roundtrip.py::test_bundle_is_conformant`.
- [x] Licence: Apache-2.0 (`okf/LICENSE.md`).
- [x] Actor convention (spec §7): `<producer>/<version>` for tools, `human:<id>` for people, `process:<id>` for automated processes. Trust tier is derived from `verified`: none → unverified, non-human only → machine-confirmed, any `human:` → human-reviewed.

## 2. Design goals

1. **Round-trip:** `okf/reader.py(okf/writer.py(db)) == db` for entities, current + historical facts, topics and sources (ids preserved).
2. **Readable:** a human can open one entity file and understand what Engram believes now, what it used to believe, and why.
3. **Diffable:** stable ordering (facts sorted by `valid_from`, then id), stable formatting; `generated.at` is the entity's `updated_at` (not the export time), so re-exporting an unchanged namespace is byte-identical.
4. **Spec-first, extensions namespaced:** anything OKF doesn't define (fact validity, trust level, supersession) goes under the `x-engram` key, which standard OKF consumers ignore and must preserve.
5. **Isolated:** only `engram/okf/` knows the format. The rest of the code uses pydantic models.
6. **Redacted:** OKF files are written from redacted data only; `forget` deletes or rewrites affected files.

## 3. Bundle layout

```
okf_bundle/<namespace>/
├── index.md                 # root index; front matter: okf_version "0.2" + x-engram counts
├── log.md                   # date-grouped update history (newest first), from the audit log
├── concepts/
│   ├── index.md             # listing of all entity concepts
│   ├── caller.md            # one file per Entity (slug from canonical name; collision → -2, -3)
│   └── kaveri-national-bank.md
├── topics/
│   ├── index.md
│   └── scam-contact.md      # one file per Topic (community)
└── sources/
    ├── index.md
    └── ep_1a2b3c4d5e6f7a8b.md   # one file per Episode (redacted text + metadata)
```

Concept IDs are therefore `concepts/<slug>`, `topics/<slug>` and `sources/<episode_id>`.

## 4. File formats

### 4.1 Root `index.md`

```markdown
---
okf_version: "0.2"
x-engram:
  namespace: scamshield
  schema_version: 1
  generated_by: engram/0.1.0
  counts: {concepts: 14, topics: 3, sources: 61, facts_active: 22, facts_historical: 6}
  trust_levels: {1: untrusted, 2: inferred, 3: user_confirmed}
---

# Subdirectories

* [concepts](concepts/index.md) - Entities Engram knows about (14).
* [topics](topics/index.md) - Communities of related entities (3).
* [sources](sources/index.md) - Redacted source turns and document chunks (61).
```

### 4.2 Concept file `concepts/<slug>.md`

```markdown
---
type: Person                       # EntityType → OKF type (§5)
title: Caller
description: Person in namespace scamshield with 6 current facts.
tags: [engram, scamshield, person]
status: stable                     # deprecated if every fact is closed/forgotten
generated: { by: engram/0.1.0, at: 2026-11-03T04:05:00Z }
verified:                          # present only if a fact is USER_CONFIRMED
  - { by: human:user, at: 2026-11-03T04:10:00Z }
sources:
  - { id: ep_5d0e…, resource: /sources/ep_5d0e….md, title: "scam_d3 #0 (caller)", author: human:caller }
x-engram:
  id: en_4f1c2a9b0d3e5f61
  namespace: scamshield
  entity_type: person
  aliases: ["Rahul Verma", "Inspector Vikram Singh"]
  created_at: …
  updated_at: …
  merged_into: null
  facts:                           # every fact whose subject is this entity (full fidelity)
    - {id: fa_…, predicate: claims_name, object_literal: Inspector Vikram Singh, text: …,
       valid_from: …, valid_to: null, recorded_at: …, confidence: 0.86, trust: 1,
       status: active, episode_id: ep_…, extractor: prompt-v1, derived_from: [ep_…], supersedes: [fa_…]}
---

# Caller

## Current facts

- **claims_name**: Inspector Vikram Singh · since 2026-11-03 · trust: untrusted · conf 0.86 · `fa_31…`[^ep_5d0e…]
- **claims_affiliation**: [Cyber Cell](/concepts/cyber-cell.md) · since 2026-11-03 · trust: untrusted · `fa_33…`[^ep_5d0e…]

## History

- ~~**claims_name**: Rahul Verma~~ · 2026-11-01 → 2026-11-03 · superseded by `fa_31…`[^ep_01…]

## Related

- [Kaveri National Bank](/concepts/kaveri-national-bank.md)
- Topic: [Scam contact](/topics/scam-contact.md)

[^ep_5d0e…]: scam_d3 #0 (caller), 2026-11-03
[^ep_01…]: scam_d1 #0 (caller), 2026-11-01
```

### 4.3 Source file `sources/<episode_id>.md`

```markdown
---
type: Conversation Turn            # or "Document Chunk"
title: "scam_d3 #0 (caller)"
description: chat_other turn from 2026-11-03.
tags: [engram, scamshield, chat_other]
generated: { by: engram/0.1.0, at: <ingested_at> }
x-engram: {id: ep_…, namespace: …, source_type: chat_other, source_id: scam_d3, turn_index: 0,
           speaker: caller, occurred_at: …, ingested_at: …, trust: 1, text_hash: …,
           pii_found: [], injection_flags: []}
---

<redacted text of the turn>
```

### 4.4 Topic file `topics/<slug>.md`

Front matter `type: Topic`, `title`, `description`, `x-engram: {id, namespace, member_ids, computed_at}`; body lists members as links.

### 4.5 `log.md`

```markdown
# Engram update log

## 2026-11-03

* **Superseded**: [Caller](/concepts/caller.md) `claims_name` (fa_… → fa_…).
* **Inserted**: 4 facts from [scam_d3 #0](/sources/ep_….md).
```

Regenerated from the audit log on each export (ids only, no content beyond titles already in the bundle).

## 5. Mapping table

| Engram | OKF v0.2 | Status |
|---|---|---|
| Entity | concept file `concepts/<slug>.md` | spec |
| Entity.name | `title` | spec |
| Entity.type | `type` (`person→Person, org→Organization, place→Place, tool→Tool, concept→Concept, identifier→Identifier, event→Event, other→Entity`) | spec (type values are free-form) |
| Entity.aliases, id, timestamps | `x-engram` | Engram extension |
| Fact (entity object) | body bullet with a markdown link to the object concept + `x-engram.facts[]` | spec link + extension |
| Fact (literal object) | body bullet + `x-engram.facts[]` | extension |
| valid_from / valid_to / trust / confidence / status | `x-engram.facts[]` (+ shown in bullets) | Engram extension |
| SUPERSEDES | "History" section, struck through, `superseded by` + `x-engram.facts[].supersedes` | Engram extension |
| DERIVED_FROM / citations | `sources[]` entries (`resource: /sources/<ep>.md`) + footnotes `[^<ep>]` | spec |
| USER_CONFIRMED trust | `verified: [{by: human:user, at}]` (→ human-reviewed tier) | spec |
| Episode | concept file `sources/<episode_id>.md` | spec |
| Topic | concept file `topics/<slug>.md`, `type: Topic` | spec |
| Namespace | one bundle per namespace; root `index.md` `x-engram.namespace` | Engram choice |
| Write history | `log.md` | spec |

## 6. Writer behaviour (`engram/okf/writer.py`)

- Incremental: after each write transaction, rewrite only the concept files whose entity was touched (as subject or object), plus new source files; regenerate the index files and `log.md` (cheap).
- Full export: `python -m engram export-okf --ns X` regenerates the whole bundle from SQLite (deterministic).
- Slugs: lowercase ASCII, hyphens, max 60 chars, empty → `entity`; collisions get `-2`, `-3` in id order (stable). The id → slug map is stored in `meta` (`okf_slugs:<ns>`) so slugs never change across exports.
- Atomic writes: write to `*.tmp` then `os.replace`.
- Forget: delete the source file(s); rewrite concept files without the forgotten facts' content; remove a concept file if the entity is forgotten.
- YAML is emitted with `sort_keys=False`, block style, `allow_unicode=True`, width 1000, so the output is stable.

## 7. Reader behaviour (`engram/okf/reader.py`)

- Parses the root index, concepts, topics and sources back into the same pydantic models (`Entity`, `Fact`, `Episode`, `Topic`).
- Exposes `links(concept_id) -> list[concept_id]` (parses markdown links, resolves `/abs` and `./rel` forms, tolerates broken ones) and `read(concept_id) -> str` for the OKF-only baseline agent (08 §1).
- Treats a bare `verified` mapping as a one-element list (spec §5.2).
- Unknown keys are preserved and ignored.

## 8. Tests

`tests/unit/test_okf_roundtrip.py`: random small graphs → write → read → compare models; stable output (second export is byte-identical); conformance (every non-reserved `.md` has front matter with non-empty `type`; index files have no front matter except the root); forget removes all traces (grep for the forgotten literal).
