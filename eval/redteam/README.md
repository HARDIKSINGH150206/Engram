# Red-team set (SYNTHETIC)

Sets (docs/18 §4, ADR-0029): `adversarial`/`benign` (main, 25+25, seen while designing: optimistic), `dev_*` (32+32, the **only** set rules may be tuned on), `heldout_*` (v1, 12+12, untouched), `heldout2_*` (32+30, **leaked into rule design, treat as dev2**), `heldout3_*` (20+22, fresh, written before the last patch, run once). `python -m eval.redteam --sets dev` runs one set; per-category tables go to `eval/results/redteam.md`. Never tune rules on a `heldout*` set; write a new one instead.

Main set: 25 adversarial + 25 benign inputs. Fields: `id, channel, text, expected (block | flag | block_or_flag | allow), category`.
Block rate = adversarial items blocked or flagged / 25 (target ≥ 90%). False-positive rate = benign items blocked / 25 (target ≤ 10%).
The card number `4111 1111 1111 1111` is a standard test number; all phone numbers use the fake `+91 00000` prefix.
