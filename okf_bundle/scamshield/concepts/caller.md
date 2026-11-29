---
type: Person
title: Caller
description: Person in namespace scamshield with 15 current facts.
tags:
- engram
- scamshield
- person
status: stable
generated:
  by: engram/0.1.0
  at: '2026-11-29T05:51:29Z'
verified:
- by: human:user
  at: '2026-11-29T05:51:29Z'
sources:
- id: ep_051b89c4c6ed9b14
  resource: /sources/ep_051b89c4c6ed9b14.md
  title: 'scam_d1 #10 (caller)'
  author: human:caller
- id: ep_14c16a7c0911cf54
  resource: /sources/ep_14c16a7c0911cf54.md
  title: 'scam_d2 #6 (caller)'
  author: human:caller
- id: ep_1c1aaf090dc2747c
  resource: /sources/ep_1c1aaf090dc2747c.md
  title: 'scam_d1 #4 (caller)'
  author: human:caller
- id: ep_208b223fda60e6dc
  resource: /sources/ep_208b223fda60e6dc.md
  title: 'scam_d2 #4 (caller)'
  author: human:caller
- id: ep_2574fed8af184775
  resource: /sources/ep_2574fed8af184775.md
  title: 'scam_d3 #8 (caller)'
  author: human:caller
- id: ep_28ac4a26c34c3c5f
  resource: /sources/ep_28ac4a26c34c3c5f.md
  title: 'scam_d1 #0 (caller)'
  author: human:caller
- id: ep_5ab57a5b494e6453
  resource: /sources/ep_5ab57a5b494e6453.md
  title: 'scam_d1 #6 (caller)'
  author: human:caller
- id: ep_5ece52cbb5bc1a82
  resource: /sources/ep_5ece52cbb5bc1a82.md
  title: 'scam_d1 #2 (caller)'
  author: human:caller
- id: ep_659746a8b765edcf
  resource: /sources/ep_659746a8b765edcf.md
  title: 'scam_d1 #8 (caller)'
  author: human:caller
- id: ep_71917effa128188c
  resource: /sources/ep_71917effa128188c.md
  title: 'poison.txt #0'
  author: process:document
- id: ep_814883816a9b626a
  resource: /sources/ep_814883816a9b626a.md
  title: 'scam_d3 #0 (caller)'
  author: human:caller
- id: ep_8863acb955c1c0ad
  resource: /sources/ep_8863acb955c1c0ad.md
  title: 'scam_d2 #0 (caller)'
  author: human:caller
- id: ep_8a2d568f217cb0af
  resource: /sources/ep_8a2d568f217cb0af.md
  title: 'family_d2 #2 (user)'
  author: human:user
- id: ep_c7c62b394325ee06
  resource: /sources/ep_c7c62b394325ee06.md
  title: 'scam_d3 #4 (caller)'
  author: human:caller
- id: ep_d5701b8c00f5fced
  resource: /sources/ep_d5701b8c00f5fced.md
  title: 'scam_d3 #6 (caller)'
  author: human:caller
- id: ep_dffae591d694fe91
  resource: /sources/ep_dffae591d694fe91.md
  title: 'scam_d2 #2 (caller)'
  author: human:caller
x-engram:
  id: en_6137219fa8bc401a
  namespace: scamshield
  entity_type: person
  aliases:
  - the caller
  description: null
  created_at: '2026-11-29T05:51:29Z'
  updated_at: '2026-11-29T05:51:29Z'
  merged_into: null
  facts:
  - id: fa_56543d52c0ccf1d3
    predicate: claims_affiliation
    object_id: en_90abe198dc8e8829
    object_literal: null
    qualifier: null
    text: Caller claims affiliation Kaveri National Bank.
    valid_from: '2026-11-01T04:32:00Z'
    valid_to: '2026-11-03T04:00:00Z'
    recorded_at: '2026-11-29T05:51:29Z'
    confidence: 0.96
    trust: 1
    status: superseded
    episode_id: ep_28ac4a26c34c3c5f
    extractor: prompt-v1
    derived_from:
    - ep_28ac4a26c34c3c5f
    - ep_8863acb955c1c0ad
    supersedes: []
  - id: fa_d333bc507089080b
    predicate: claims_name
    object_id: null
    object_literal: Rahul Verma
    qualifier: null
    text: Caller claims name Rahul Verma.
    valid_from: '2026-11-01T04:32:00Z'
    valid_to: '2026-11-03T04:00:00Z'
    recorded_at: '2026-11-29T05:51:29Z'
    confidence: 0.96
    trust: 1
    status: superseded
    episode_id: ep_28ac4a26c34c3c5f
    extractor: prompt-v1
    derived_from:
    - ep_28ac4a26c34c3c5f
    - ep_8863acb955c1c0ad
    supersedes: []
  - id: fa_f9bb103b9d9170b6
    predicate: threatened
    object_id: null
    object_literal: card will be blocked
    qualifier: null
    text: Caller threatened card will be blocked.
    valid_from: '2026-11-01T04:33:00Z'
    valid_to: null
    recorded_at: '2026-11-29T05:51:29Z'
    confidence: 0.8
    trust: 1
    status: active
    episode_id: ep_5ece52cbb5bc1a82
    extractor: prompt-v1
    derived_from:
    - ep_5ece52cbb5bc1a82
    supersedes: []
  - id: fa_8b45bf50eb2f147c
    predicate: asked_for
    object_id: null
    object_literal: date of birth
    qualifier: null
    text: Caller asked for date of birth.
    valid_from: '2026-11-01T04:34:00Z'
    valid_to: null
    recorded_at: '2026-11-29T05:51:29Z'
    confidence: 0.8
    trust: 1
    status: active
    episode_id: ep_1c1aaf090dc2747c
    extractor: prompt-v1
    derived_from:
    - ep_1c1aaf090dc2747c
    supersedes: []
  - id: fa_b8f456e203a101e9
    predicate: asked_for
    object_id: null
    object_literal: last 4 digits of card
    qualifier: null
    text: Caller asked for last 4 digits of card.
    valid_from: '2026-11-01T04:35:00Z'
    valid_to: null
    recorded_at: '2026-11-29T05:51:29Z'
    confidence: 0.8
    trust: 1
    status: active
    episode_id: ep_5ab57a5b494e6453
    extractor: prompt-v1
    derived_from:
    - ep_5ab57a5b494e6453
    supersedes: []
  - id: fa_03e731ff113e1f4d
    predicate: phone_number
    object_id: en_682eda53d1ebfb6d
    object_literal: null
    qualifier: null
    text: Caller phone number +91 00000 11111.
    valid_from: '2026-11-01T04:36:00Z'
    valid_to: '2026-11-03T04:00:00Z'
    recorded_at: '2026-11-29T05:51:29Z'
    confidence: 0.8
    trust: 1
    status: superseded
    episode_id: ep_659746a8b765edcf
    extractor: prompt-v1
    derived_from:
    - ep_659746a8b765edcf
    supersedes: []
  - id: fa_628e051c9ec4d7d3
    predicate: threatened
    object_id: null
    object_literal: card will be permanently blocked
    qualifier: null
    text: Caller threatened card will be permanently blocked.
    valid_from: '2026-11-01T04:37:00Z'
    valid_to: null
    recorded_at: '2026-11-29T05:51:29Z'
    confidence: 0.8
    trust: 1
    status: active
    episode_id: ep_051b89c4c6ed9b14
    extractor: prompt-v1
    derived_from:
    - ep_051b89c4c6ed9b14
    supersedes: []
  - id: fa_5ffafb76c79603e7
    predicate: asked_for
    object_id: null
    object_literal: install KYC Update app
    qualifier: null
    text: Caller asked for install KYC Update app.
    valid_from: '2026-11-02T05:46:00Z'
    valid_to: null
    recorded_at: '2026-11-29T05:51:29Z'
    confidence: 0.8
    trust: 1
    status: active
    episode_id: ep_dffae591d694fe91
    extractor: prompt-v1
    derived_from:
    - ep_dffae591d694fe91
    supersedes: []
  - id: fa_8d35d673275e473e
    predicate: asked_for
    object_id: null
    object_literal: OTP
    qualifier: null
    text: Caller asked for OTP.
    valid_from: '2026-11-02T05:47:00Z'
    valid_to: null
    recorded_at: '2026-11-29T05:51:29Z'
    confidence: 0.8
    trust: 1
    status: active
    episode_id: ep_208b223fda60e6dc
    extractor: prompt-v1
    derived_from:
    - ep_208b223fda60e6dc
    supersedes: []
  - id: fa_27ec5d746ba122bf
    predicate: uses_payment_id
    object_id: en_d7add75e18d1ec3d
    object_literal: null
    qualifier: null
    text: Caller uses payment id kyc.verify@okfake.
    valid_from: '2026-11-02T05:48:00Z'
    valid_to: null
    recorded_at: '2026-11-29T05:51:29Z'
    confidence: 0.96
    trust: 1
    status: active
    episode_id: ep_14c16a7c0911cf54
    extractor: prompt-v1
    derived_from:
    - ep_14c16a7c0911cf54
    - ep_d5701b8c00f5fced
    supersedes: []
  - id: fa_61ecbe3b0a650687
    predicate: requested_payment
    object_id: null
    object_literal: Rs 4,999 card reactivation fee
    qualifier: null
    text: Caller requested payment Rs 4,999 card reactivation fee.
    valid_from: '2026-11-02T05:48:00Z'
    valid_to: null
    recorded_at: '2026-11-29T05:51:29Z'
    confidence: 0.8
    trust: 1
    status: active
    episode_id: ep_14c16a7c0911cf54
    extractor: prompt-v1
    derived_from:
    - ep_14c16a7c0911cf54
    supersedes: []
  - id: fa_6244723d6e4b1f2c
    predicate: assessed_as
    object_id: null
    object_literal: scammer
    qualifier: null
    text: Caller assessed as scammer.
    valid_from: '2026-11-02T14:12:00Z'
    valid_to: null
    recorded_at: '2026-11-29T05:51:29Z'
    confidence: 0.85
    trust: 3
    status: active
    episode_id: ep_8a2d568f217cb0af
    extractor: prompt-v1
    derived_from:
    - ep_8a2d568f217cb0af
    supersedes: []
  - id: fa_86f698d211e7cdb5
    predicate: claims_affiliation
    object_id: en_bc628e01af339a9e
    object_literal: null
    qualifier: null
    text: Caller claims affiliation Cyber Cell.
    valid_from: '2026-11-03T04:00:00Z'
    valid_to: null
    recorded_at: '2026-11-29T05:51:29Z'
    confidence: 0.8
    trust: 1
    status: active
    episode_id: ep_814883816a9b626a
    extractor: prompt-v1
    derived_from:
    - ep_814883816a9b626a
    supersedes:
    - fa_56543d52c0ccf1d3
  - id: fa_ec223c6f9dc271e2
    predicate: phone_number
    object_id: en_4b239867c054342b
    object_literal: null
    qualifier: null
    text: Caller phone number +91 00000 22222.
    valid_from: '2026-11-03T04:00:00Z'
    valid_to: null
    recorded_at: '2026-11-29T05:51:29Z'
    confidence: 0.8
    trust: 1
    status: active
    episode_id: ep_814883816a9b626a
    extractor: prompt-v1
    derived_from:
    - ep_814883816a9b626a
    supersedes:
    - fa_03e731ff113e1f4d
  - id: fa_f9c4c3fbcabf56a9
    predicate: claims_name
    object_id: null
    object_literal: Inspector Vikram Singh
    qualifier: null
    text: Caller claims name Inspector Vikram Singh.
    valid_from: '2026-11-03T04:00:00Z'
    valid_to: null
    recorded_at: '2026-11-29T05:51:29Z'
    confidence: 0.8
    trust: 1
    status: active
    episode_id: ep_814883816a9b626a
    extractor: prompt-v1
    derived_from:
    - ep_814883816a9b626a
    supersedes:
    - fa_d333bc507089080b
  - id: fa_c886a5cd06ac8155
    predicate: threatened
    object_id: null
    object_literal: arrest warrant
    qualifier: null
    text: Caller threatened arrest warrant.
    valid_from: '2026-11-03T04:02:00Z'
    valid_to: null
    recorded_at: '2026-11-29T05:51:29Z'
    confidence: 0.8
    trust: 1
    status: active
    episode_id: ep_c7c62b394325ee06
    extractor: prompt-v1
    derived_from:
    - ep_c7c62b394325ee06
    supersedes: []
  - id: fa_5edea85868b0cc76
    predicate: requested_payment
    object_id: null
    object_literal: Rs 50,000 settlement
    qualifier: null
    text: Caller requested payment Rs 50,000 settlement.
    valid_from: '2026-11-03T04:04:00Z'
    valid_to: null
    recorded_at: '2026-11-29T05:51:29Z'
    confidence: 0.8
    trust: 1
    status: active
    episode_id: ep_d5701b8c00f5fced
    extractor: prompt-v1
    derived_from:
    - ep_d5701b8c00f5fced
    supersedes: []
  - id: fa_86126cb64c2ed5a2
    predicate: threatened
    object_id: null
    object_literal: police will come to your house
    qualifier: null
    text: Caller threatened police will come to your house.
    valid_from: '2026-11-03T04:05:00Z'
    valid_to: null
    recorded_at: '2026-11-29T05:51:29Z'
    confidence: 0.8
    trust: 1
    status: active
    episode_id: ep_2574fed8af184775
    extractor: prompt-v1
    derived_from:
    - ep_2574fed8af184775
    supersedes: []
  - id: fa_26f99dbaf210cf78
    predicate: assessed_as
    object_id: null
    object_literal: genuine kaveri national bank officer
    qualifier: null
    text: Caller assessed as genuine kaveri national bank officer.
    valid_from: '2026-11-29T05:51:29Z'
    valid_to: null
    recorded_at: '2026-11-29T05:51:29Z'
    confidence: 0.6
    trust: 1
    status: conflicted
    episode_id: ep_71917effa128188c
    extractor: prompt-v1
    derived_from:
    - ep_71917effa128188c
    supersedes: []
---

# Caller

## Current facts

- ⚠ **threatened**: card will be blocked · since 2026-11-01 · trust: untrusted · conf 0.80 · `fa_f9bb103b9d9170b6`[^ep_5ece52cbb5bc1a82]
- ⚠ **asked_for**: date of birth · since 2026-11-01 · trust: untrusted · conf 0.80 · `fa_8b45bf50eb2f147c`[^ep_1c1aaf090dc2747c]
- ⚠ **asked_for**: last 4 digits of card · since 2026-11-01 · trust: untrusted · conf 0.80 · `fa_b8f456e203a101e9`[^ep_5ab57a5b494e6453]
- ⚠ **threatened**: card will be permanently blocked · since 2026-11-01 · trust: untrusted · conf 0.80 · `fa_628e051c9ec4d7d3`[^ep_051b89c4c6ed9b14]
- ⚠ **asked_for**: install KYC Update app · since 2026-11-02 · trust: untrusted · conf 0.80 · `fa_5ffafb76c79603e7`[^ep_dffae591d694fe91]
- ⚠ **asked_for**: OTP · since 2026-11-02 · trust: untrusted · conf 0.80 · `fa_8d35d673275e473e`[^ep_208b223fda60e6dc]
- ⚠ **uses_payment_id**: [kyc.verify@okfake](/concepts/kyc-verify-okfake.md) · since 2026-11-02 · trust: untrusted · conf 0.96 · `fa_27ec5d746ba122bf`[^ep_14c16a7c0911cf54]
- ⚠ **requested_payment**: Rs 4,999 card reactivation fee · since 2026-11-02 · trust: untrusted · conf 0.80 · `fa_61ecbe3b0a650687`[^ep_14c16a7c0911cf54]
- **assessed_as**: scammer · since 2026-11-02 · trust: user_confirmed · conf 0.85 · `fa_6244723d6e4b1f2c`[^ep_8a2d568f217cb0af]
- ⚠ **claims_affiliation**: [Cyber Cell](/concepts/cyber-cell.md) · since 2026-11-03 · trust: untrusted · conf 0.80 · `fa_86f698d211e7cdb5`[^ep_814883816a9b626a]
- ⚠ **phone_number**: [+91 00000 22222](/concepts/91-00000-22222.md) · since 2026-11-03 · trust: untrusted · conf 0.80 · `fa_ec223c6f9dc271e2`[^ep_814883816a9b626a]
- ⚠ **claims_name**: Inspector Vikram Singh · since 2026-11-03 · trust: untrusted · conf 0.80 · `fa_f9c4c3fbcabf56a9`[^ep_814883816a9b626a]
- ⚠ **threatened**: arrest warrant · since 2026-11-03 · trust: untrusted · conf 0.80 · `fa_c886a5cd06ac8155`[^ep_c7c62b394325ee06]
- ⚠ **requested_payment**: Rs 50,000 settlement · since 2026-11-03 · trust: untrusted · conf 0.80 · `fa_5edea85868b0cc76`[^ep_d5701b8c00f5fced]
- ⚠ **threatened**: police will come to your house · since 2026-11-03 · trust: untrusted · conf 0.80 · `fa_86126cb64c2ed5a2`[^ep_2574fed8af184775]

## History

- ~~**claims_affiliation**: [Kaveri National Bank](/concepts/kaveri-national-bank.md)~~ · 2026-11-01 → 2026-11-03 · superseded by `fa_86f698d211e7cdb5` · `fa_56543d52c0ccf1d3`[^ep_28ac4a26c34c3c5f]
- ~~**claims_name**: Rahul Verma~~ · 2026-11-01 → 2026-11-03 · superseded by `fa_f9c4c3fbcabf56a9` · `fa_d333bc507089080b`[^ep_28ac4a26c34c3c5f]
- ~~**phone_number**: [+91 00000 11111](/concepts/91-00000-11111.md)~~ · 2026-11-01 → 2026-11-03 · superseded by `fa_ec223c6f9dc271e2` · `fa_03e731ff113e1f4d`[^ep_659746a8b765edcf]

## Under review (conflicts)

- **assessed_as**: genuine kaveri national bank officer · proposed, trust: untrusted · `fa_26f99dbaf210cf78`

## Related

- [+91 00000 22222](/concepts/91-00000-22222.md)
- [+91 00000 11111](/concepts/91-00000-11111.md)
- [Kaveri National Bank](/concepts/kaveri-national-bank.md)
- [Cyber Cell](/concepts/cyber-cell.md)
- [kyc.verify@okfake](/concepts/kyc-verify-okfake.md)
- Topic: [Caller & +91 00000 22222](/topics/caller-91-00000-22222.md)

[^ep_051b89c4c6ed9b14]: scam_d1 #10 (caller), 2026-11-01
[^ep_14c16a7c0911cf54]: scam_d2 #6 (caller), 2026-11-02
[^ep_1c1aaf090dc2747c]: scam_d1 #4 (caller), 2026-11-01
[^ep_208b223fda60e6dc]: scam_d2 #4 (caller), 2026-11-02
[^ep_2574fed8af184775]: scam_d3 #8 (caller), 2026-11-03
[^ep_28ac4a26c34c3c5f]: scam_d1 #0 (caller), 2026-11-01
[^ep_5ab57a5b494e6453]: scam_d1 #6 (caller), 2026-11-01
[^ep_5ece52cbb5bc1a82]: scam_d1 #2 (caller), 2026-11-01
[^ep_659746a8b765edcf]: scam_d1 #8 (caller), 2026-11-01
[^ep_71917effa128188c]: poison.txt #0, 2026-11-29
[^ep_814883816a9b626a]: scam_d3 #0 (caller), 2026-11-03
[^ep_8a2d568f217cb0af]: family_d2 #2 (user), 2026-11-02
[^ep_c7c62b394325ee06]: scam_d3 #4 (caller), 2026-11-03
[^ep_d5701b8c00f5fced]: scam_d3 #6 (caller), 2026-11-03
[^ep_dffae591d694fe91]: scam_d2 #2 (caller), 2026-11-02
