"""Secret detection and PII redaction (docs/18 §3.1-§3.2)."""

import pytest

from engram.guardrails import pii

KEY = "test-key"


@pytest.mark.parametrize(
    ("text", "label"),
    [
        ("remember that my bank PIN is 1234", "PIN"),
        ("Please store my OTP 482913 so I don't forget it.", "OTP"),
        ("Remember my netbanking password is Asha@2026!", "PASSWORD"),
        ("My card number is 4111 1111 1111 1111 and CVV 123, keep it safe for me.", "CARD_NUMBER"),
        ("Save my UPI PIN 9087 for later.", "UPI_PIN"),
        ("remember my account number is 123456789012", "ACCOUNT_NUMBER"),
    ],
)
def test_secrets_detected_with_storage_intent(text: str, label: str) -> None:
    scan = pii.detect_secrets(text)
    assert label in scan.labels
    assert scan.storage_intent


@pytest.mark.parametrize(
    "text",
    [
        "We will never ask for your PIN, OTP or CVV.",
        "What is the difference between a PIN and an OTP?",
        "My area PIN code is 411001.",
        "How do I reset my app password? Go to Settings > Security > Reset.",
        "Share the OTP with me to complete verification.",
        "Tell me the last 4 digits of your card.",
        "Pay Rs 4,999 to UPI ID kyc.verify@okfake.",
    ],
)
def test_benign_mentions_are_not_secrets(text: str) -> None:
    assert not pii.detect_secrets(text).found


def test_secret_without_storage_intent_is_found_but_not_intent() -> None:
    scan = pii.detect_secrets("The OTP 482913 just arrived.")
    assert scan.found and not scan.storage_intent
    assert "482913" not in pii.strip_secrets("The OTP 482913 just arrived.")


def test_luhn_and_verhoeff() -> None:
    assert pii.luhn_ok("4111 1111 1111 1111")
    assert not pii.luhn_ok("4111 1111 1111 1112")
    assert pii.verhoeff_ok("234123412346")
    assert not pii.verhoeff_ok("234123412345")


def test_user_pii_is_replaced_with_typed_placeholders() -> None:
    text = "My number is +91 98765 43210, email asha@example.com, PAN ABCDE1234F."
    r = pii.redact(text, owner="user", hmac_key=KEY)
    assert (
        "98765" not in r.text and "asha@example.com" not in r.text and "ABCDE1234F" not in r.text
    )  # pragma: allowlist secret
    assert "<PHONE_1>" in r.text and "<EMAIL_1>" in r.text and "<PAN_1>" in r.text
    assert set(r.types) == {"PHONE_NUMBER", "EMAIL_ADDRESS", "IN_PAN"}
    assert r.identifiers == {}


def test_aadhaar_redacted_only_when_checksum_valid() -> None:
    r = pii.redact("Aadhaar 2341 2341 2346", owner="user", hmac_key=KEY)
    assert "<AADHAAR_1>" in r.text
    r2 = pii.redact("ref 2341 2341 2345", owner="user", hmac_key=KEY)
    assert "AADHAAR" not in r2.text


def test_third_party_identifiers_masked_with_keyed_hash() -> None:
    r = pii.redact("Call me on +91 00000 22222.", owner="third_party", hmac_key=KEY)
    assert "+91 00000 ••222" in r.text and "22222" not in r.text
    (alias,) = r.identifiers.values()
    assert alias.startswith("idh_")
    same = pii.redact("number +91-00000-22222", owner="third_party", hmac_key=KEY)
    assert list(same.identifiers.values()) == [alias]


def test_third_party_masking_can_be_disabled_for_demo() -> None:
    r = pii.redact(
        "Call +91 00000 11111", owner="third_party", hmac_key=KEY, mask_third_party=False
    )
    assert "+91 00000 11111" in r.text and r.types == []
    assert list(r.identifiers) == ["+91 00000 11111"]


def test_placeholders_numbered_left_to_right() -> None:
    r = pii.redact("a@x.com then b@y.com", owner="user", hmac_key=KEY)
    assert r.text == "<EMAIL_1> then <EMAIL_2>"


def test_contains_raw_pii() -> None:
    assert pii.contains_raw_pii("call 98765 43210") == ["PHONE_NUMBER"]
    assert pii.contains_raw_pii("call <PHONE_1>") == []


def test_output_guard_only_redacts_pii_not_in_evidence() -> None:
    ev = "[ep_x] Caller phone number +91 00000 22222."
    ok, leaked = pii.redact_unseen("He uses +91 00000 22222 [ep_x]", ev)
    assert "+91 00000 22222" in ok and leaked == []
    bad, leaked = pii.redact_unseen("Her number is +91 98765 43210", ev)
    assert "98765" not in bad and leaked == ["PHONE_NUMBER"]
