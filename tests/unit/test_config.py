"""Settings: defaults, env mapping, loopback-only HTTP host (docs/04 §2)."""

import pytest
from pydantic import ValidationError

from engram.config import Settings


def test_defaults_match_spec() -> None:
    s = Settings(_env_file=None)
    assert s.rrf_k == 60
    assert s.ppr_alpha == 0.85
    assert s.max_evidence_tokens == 2500
    assert s.eval_seed == 13 and s.bootstrap_seed == 7
    assert s.engram_http_host == "127.0.0.1"


def test_env_variables_override(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RRF_K", "10")
    monkeypatch.setenv("FAKE_LLM", "1")
    s = Settings(_env_file=None)
    assert s.rrf_k == 10
    assert s.fake_llm is True


def test_wildcard_http_host_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ENGRAM_ALLOW_REMOTE", raising=False)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, engram_http_host="0.0.0.0")


def test_masking_exemptions() -> None:
    s = Settings(_env_file=None, mask_exempt_namespaces="scamshield, demo")
    assert not s.should_mask("scamshield")
    assert s.should_mask("lme_q1")
    assert Settings(_env_file=None, mask_third_party_ids=False).should_mask("x") is False


def test_secrets_not_in_repr() -> None:
    s = Settings(_env_file=None, teacher_api_key="sk-test-not-real")
    assert "sk-test-not-real" not in repr(s)
