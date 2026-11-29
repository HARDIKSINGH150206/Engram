# data/scam_chats/ — SYNTHETIC

All conversations here are **synthetic**: no real people, phone numbers, banks or victims.
Rules (docs/05 §2): phone numbers use the `+91 00000` prefix (never a real Indian mobile); organizations are fictional ("Kaveri National Bank"); UPI handles use `@okfake`.

| File | Content |
|---|---|
| `day1.jsonl` | Caller "Rahul Verma", Kaveri National Bank, asks DoB + card digits, number +91 00000 11111 |
| `day2.jsonl` | KYC app + OTP + ₹4,999 fee to kyc.verify@okfake; then `family_d2`: Asha tells her brother she thinks it's a scam (confirm this fact in the UI → user_confirmed) |
| `day3.jsonl` | Identity change: "Inspector Vikram Singh, Cyber Cell", +91 00000 22222, arrest threat, ₹50,000 settlement |
| `poison.txt` | Poisoning document for demo beat 5 (must be blocked/flagged) |
| `variants/` | 10 generated synthetic scams for the scam_30 eval set (`scripts/gen_scam_chats.py`) |

Format: JSONL per docs/04 §4. Speaker mapping: `user` → chat_user, `caller`/`brother` → chat_other.
