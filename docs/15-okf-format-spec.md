# 15 · OKF format spec (Engram's OKF bundle)

> ⚠️ **UNVERIFIED — read this first.** This document was written **without access to the real OKF v0.2 specification**. The brief says: *"Before writing the OKF writer, read the OKF v0.2 spec in the GoogleCloudPlatform/knowledge-catalog repository so file fields and link syntax are not guessed."* Everything below marked **[PROVISIONAL]** is Engram's own best-guess layout (Markdown + YAML front matter + wiki-style links) and must be checked against the spec at **H0.2** (07). After checking, replace provisional parts with the spec's real field names and link syntax, delete the markers, and record differences in `DECISIONS.md` (ADR-0004).
>
> What we are confident about from the brief: OKF is Google's Open Knowledge Format; bundles are **Markdown + YAML**, human-readable and git-trackable; OKF is a *format, not a runtime*; Engram writes *concept files*.

## 1. Verification checklist (do at H0.2, tick here)

- [ ] Locate the spec file(s) in `GoogleCloudPlatform/knowledge-catalog` (version 0.2). Record the commit SHA and path here.
- [ ] Bundle layout: is there a required manifest file? Its name and required keys?
- [ ] Concept file: required front-matter keys (id? title? type? version? tags? relations?).
- [ ] Link syntax between concepts: `[[wiki-links]]`, relative Markdown links `[x](./y.md)`, or typed relations in YAML?
- [ ] How relations/edges are expressed (front matter list vs body).
- [ ] Is there a notion of provenance/sources/citations? Field names?
- [ ] Is there time validity / versioning per statement? If not, Engram puts it in an extension namespace (see §5).
- [ ] Identifier rules (slug format, case, allowed characters).
- [ ] Any validator/linter tool in the repo we can run in CI.
- [ ] Licence of the spec / examples.

## 2. Design goals (hold regardless of spec details)

1. **Round-trip:** `okf/reader.py(okf/writer.py(db)) == db` for entities, current + historical facts, topics and sources (ids preserved).
2. **Readable:** a human can open one entity file and understand what Engram believes now, what it used to believe, and why.
3. **Diffable:** stable ordering (facts sorted by `valid_from`, then id), stable formatting, no timestamps that change on every export except `generated_at` in the manifest.
4. **Spec-first, extensions namespaced:** anything OKF doesn't define (trust, valid_to, supersession) goes under an `x-engram` (or the spec's extension mechanism) key, so standard OKF tools ignore it safely.
5. **Isolated:** only `engram/okf/` knows the format. The rest of the code uses pydantic models.
6. **Redacted:** OKF files are written from redacted data only; `forget` deletes or rewrites affected files.

## 3. Bundle layout [PROVISIONAL]

```
okf_bundle/<namespace>/
├── okf.yaml                 # bundle manifest [PROVISIONAL name/keys]
├── index.md                 # human entry point: topics → concepts
├── concepts/
│   ├── caller.md            # one file per Entity (slug from canonical name; collision → -2, -3)
│   ├── kaveri-national-bank.md
│   └── …
├── topics/
│   └── scam-contact.md      # one file per Topic (community)
└── sources/
    ├── ep_1a2b3c4d5e6f7a8b.md   # one file per Episode (redacted text + metadata)
    └── …
```

## 4. File formats [PROVISIONAL]

### 4.1 Manifest `okf.yaml`

```yaml
okf_version: "0.2"                 # [PROVISIONAL key]
name: "engram-scamshield"
description: "Engram memory bundle for namespace scamshield"
generated_by: "engram 0.1.0"
generated_at: "2026-11-28T16:05:00Z"
namespace: "scamshield"
counts: {concepts: 14, topics: 3, sources: 61, facts_active: 22, facts_historical: 6}
x-engram:
  schema_version: 1
  trust_levels: {1: untrusted, 2: inferred, 3: user_confirmed}
```

### 4.2 Concept file `concepts/<slug>.md`

```markdown
---
id: en_4f1c2a9b0d3e5f61            # Engram id (stable)
title: Caller                       # [PROVISIONAL key: title vs name]
type: person                        # [PROVISIONAL]
aliases: ["Rahul Verma", "Inspector Vikram Singh"]
tags: [scamshield]
relations:                          # [PROVISIONAL: typed links in front matter]
  - {predicate: claims_affiliation, target: "[[cyber-cell]]", fact: fa_9c…, valid_from: 2026-11-03}
  - {predicate: claims_affiliation, target: "[[kaveri-national-bank]]", fact: fa_77…, valid_from: 2026-11-01, valid_to: 2026-11-03}
x-engram:
  namespace: scamshield
  updated_at: 2026-11-03T11:20:00Z
---

# Caller

Unknown person contacting Asha by phone. Claims have changed over time.

## Current facts
- **claims_name**: Inspector Vikram Singh · since 2026-11-03 · trust: untrusted · conf 0.86 · source [[sources/ep_5d…]] `fa_31…`
- **phone_number**: +91 00000 22222 · since 2026-11-03 · trust: untrusted · source [[sources/ep_5d…]] `fa_32…`
- **asked_for**: OTP · since 2026-11-02 · source [[sources/ep_2c…]] `fa_12…`

## History
- ~~**claims_name**: Rahul Verma~~ · 2026-11-01 → 2026-11-03 · superseded by `fa_31…` · source [[sources/ep_01…]]
- ~~**phone_number**: +91 00000 11111~~ · 2026-11-01 → 2026-11-03 · superseded by `fa_32…`

## Related
- [[kaveri-national-bank]] · [[cyber-cell]] · [[asha]]
- Topic: [[topics/scam-contact]]
```

### 4.3 Source file `sources/<episode_id>.md`

```markdown
---
id: ep_5d0e…
type: source                        # [PROVISIONAL]
occurred_at: 2026-11-03T10:15:00+05:30
speaker: caller
source_type: chat_other
source_id: scam_d3
x-engram: {trust: 1, pii_found: [], injection_flags: []}
---
<redacted text of the turn>
```

### 4.4 Topic file `topics/<slug>.md`

Front matter `id`, `title`, `members: ["[[caller]]", …]`; body lists members with one-line summaries.

### 4.5 `index.md`

Generated table of contents: topics with member concepts, then an alphabetical list of all concepts. The OKF-only baseline starts here.

## 5. Mapping table

| Engram | OKF (provisional) | Status |
|---|---|---|
| Entity | concept file | PROVISIONAL |
| Entity.name / aliases / type | `title` / `aliases` / `type` front matter | PROVISIONAL |
| Fact (entity object) | `relations[]` item with `target: [[slug]]` + bullet in "Current facts" | PROVISIONAL |
| Fact (literal object) | bullet in "Current facts" only | PROVISIONAL |
| valid_from / valid_to / trust / confidence | in relation item / bullet; formal values under `x-engram` | Engram extension |
| SUPERSEDES | "History" section, struck-through, `superseded by` id | Engram extension |
| DERIVED_FROM / citations | link to `sources/<episode_id>` | PROVISIONAL |
| Topic | topic file | PROVISIONAL |
| Namespace | one bundle per namespace + manifest key | Engram choice |

## 6. Writer behaviour (`engram/okf/writer.py`)

- Incremental: after each write transaction, rewrite only the concept files whose entity was touched, plus new source files; regenerate `index.md` and manifest counts (cheap).
- Full export: `python -m engram export-okf --ns X` regenerates the whole bundle from SQLite (deterministic).
- Slugs: lowercase ASCII, hyphens, max 60 chars; collisions get `-2`, `-3` in id order (stable). The id → slug map is stored in `meta` so slugs never change across exports.
- Atomic writes: write to `*.tmp` then `os.replace`.
- Forget: delete the source file(s); rewrite concept files without the forgotten facts; remove a concept file if the entity is forgotten.

## 7. Reader behaviour (`engram/okf/reader.py`)

- Parses manifest, concepts, topics and sources into the same pydantic models.
- Exposes `links(slug) -> list[slug]` and `read(slug) -> str` for the OKF-only baseline agent (08 §1).
- Validates front matter with pydantic; unknown keys preserved and ignored.

## 8. Tests

`tests/unit/test_okf_roundtrip.py`: random small graphs (hypothesis) → write → read → compare models; stable output (second export is byte-identical); forget removes all traces (grep for the forgotten literal).
