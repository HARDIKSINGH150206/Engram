"""Settings loaded from .env via pydantic-settings. The only place for model names, paths and
thresholds.

Spec: .env.example, docs/02 §2, docs/16 (retrieval knobs), docs/18 (guardrail settings).

Every field maps to an upper-case environment variable of the same name (``rrf_k`` ↔
``RRF_K``). The env file is ``$ENGRAM_ENV_FILE`` if set, else ``.env`` in the working directory.
"""

from __future__ import annotations

import json
import logging
import os
import sys
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

LOG = logging.getLogger("engram.config")


def _env_file() -> str:
    return os.environ.get("ENGRAM_ENV_FILE", ".env")


class Settings(BaseSettings):
    """All runtime configuration. Construct directly in tests: ``Settings(engram_db_path=...)``."""

    model_config = SettingsConfigDict(
        env_file=_env_file(), env_file_encoding="utf-8", extra="ignore", case_sensitive=False
    )

    # ---- LM Studio (OpenAI-compatible server) ----
    lmstudio_base_url: str = "http://localhost:1234/v1"
    lmstudio_api_key: str = "lm-studio"
    llm_timeout_s: float = 60.0
    llm_max_retries: int = 2

    extractor_model: str = "qwen2.5-1.5b-instruct"
    extractor_mode: Literal["prompt", "finetuned"] = "prompt"
    answer_model: str = "qwen2.5-7b-instruct"
    judge_model: str = "meta-llama-3.1-8b-instruct"
    answer_max_tokens: int = 300
    extractor_max_tokens: int = 1024
    # Structured output: "json_schema" (LM Studio structured output) or "json_object".
    llm_response_format: Literal["json_schema", "json_object", "none"] = "json_schema"

    # ---- Local models (CPU, in-process) ----
    embed_model: str = "BAAI/bge-small-en-v1.5"
    rerank_model: str = "BAAI/bge-reranker-base"
    torch_device: str = "cpu"
    # "st" = sentence-transformers model; "hash" = deterministic hashing embedder (tests/CI/offline)
    embed_backend: Literal["st", "hash"] = "st"
    # "cross_encoder" = bge-reranker; "lexical" = token-overlap scorer (tests/CI/offline)
    rerank_backend: Literal["cross_encoder", "lexical"] = "cross_encoder"
    # True = a missing local model raises instead of silently using the hash/lexical stand-in
    # (set by eval/run_eval.py so a benchmark can never run on fallback backends)
    strict_backends: bool = False
    embed_query_prefix: str = "Represent this sentence for searching relevant passages: "

    # ---- Storage ----
    engram_db_path: Path = Path("data/engram.db")
    chroma_dir: Path = Path("data/chroma")
    okf_dir: Path = Path("okf_bundle")
    log_dir: Path = Path("data/logs")
    okf_autowrite: bool = True  # incremental OKF write after each commit (docs/17 §7)
    index_autowrite: bool = True  # Chroma upsert after each commit

    # ---- Write path (docs/17) ----
    extract_context_turns: int = 2
    # Extra names for the namespace owner (e.g. "Asha" in the Scam Shield demo), comma-separated.
    user_aliases: str = ""
    extract_assistant_max_tokens: int = 300
    resolve_fuzzy_min: float = 92.0
    resolve_embed_min: float = 0.88
    corroboration_cap: float = 0.99

    # ---- Retrieval knobs (docs/16) ----
    rrf_k: int = 60
    bm25_top_k: int = 30
    dense_top_k: int = 30
    ppr_alpha: float = 0.85
    ppr_max_iter: int = 100
    ppr_tol: float = 1e-6
    graph_max_nodes: int = 2000
    candidate_facts: int = 40
    candidate_episodes: int = 10
    rerank_top_n: int = 40
    rerank_batch: int = 16
    max_evidence_tokens: int = 2500
    suff_min_score: float = 0.35
    link_fuzzy_min: float = 88.0
    link_embed_min: float = 0.85
    blend_rerank: float = 0.7
    blend_ppr: float = 0.2
    blend_rrf: float = 0.1
    snippet_chars: int = 240
    router_llm: bool = False  # one cheap LLM call when no routing rule fires (docs/16 §2)
    query_entities_llm: bool = False  # extractor "query mode" for entity linking (docs/16 §3)
    sufficiency_llm: bool = True  # LLM yes/no when the rule gate says insufficient (docs/16 §6)
    # rule_only (default, ADR-0034) = skip the LLM check when the rule gate passes.
    # llm_check = the original docs/16 §6 flow (LLM check when the rule fails or the plan is
    # multi-hop; "no" twice = abstain). fail_open = llm_check, but after the one rewrite answer
    # anyway if there is evidence (ADR-0032).
    sufficiency_mode: Literal["rule_only", "llm_check", "fail_open"] = "rule_only"
    strict_citations: bool = True  # abstain if a cited sentence loses all its citations

    # ---- Guardrails (docs/18) ----
    engram_id_hmac_key: str = "change-me-to-a-random-string"
    mask_third_party_ids: bool = True
    # Namespaces whose data uses fake +91 00000 numbers, so third-party ids are shown in full.
    mask_exempt_namespaces: str = "scamshield"
    pii_engine: Literal["auto", "presidio", "regex"] = "auto"
    injection_threshold: int = 2
    poisoning_max_changes_per_source: int = 20
    use_guardrails_ai: bool = True

    # ---- MCP (docs/19) ----
    mcp_allowed_namespaces: str = "default,scamshield"
    mcp_rate_per_minute: int = 30
    mcp_max_text_chars: int = 4000
    mcp_max_question_chars: int = 1000
    forget_token_ttl_s: int = 300

    # ---- HTTP API (local only) ----
    engram_http_host: str = "127.0.0.1"
    engram_http_port: int = 8000
    engram_allow_remote: bool = False

    # ---- Eval (docs/08) ----
    eval_seed: int = 13
    bootstrap_seed: int = 7
    bootstrap_resamples: int = 10_000
    eval_n: int = 40  # decided at G0 (eval/results/bench.json); picks lme_s_<n>.json
    longmemeval_path: Path = Path("eval/data/longmemeval_s.json")

    # ---- Testing ----
    fake_llm: bool = False
    engram_live: bool = False
    engram_trace: bool = False

    # ---- Training only (docs/09) ----
    teacher_base_url: str = ""
    teacher_api_key: str = Field(default="", repr=False)
    teacher_model: str = ""
    teacher_response_format: Literal["json_schema", "json_object", "none"] = "json_object"
    teacher_rpm: float = 8.0
    teacher_max_tokens: int = 2048
    teacher_backoff_max_s: float = 120.0
    teacher_max_wait_s: float = 900.0
    hf_token: str = Field(default="", repr=False)
    hf_repo_id: str = ""

    @field_validator("engram_http_host")
    @classmethod
    def _no_wildcard_host(cls, v: str) -> str:
        if v in {"0.0.0.0", "::"} and os.environ.get("ENGRAM_ALLOW_REMOTE") != "1":
            raise ValueError("ENGRAM_HTTP_HOST must be a loopback address (docs/04 §2)")
        return v

    # ---- derived helpers ----
    @property
    def mcp_namespaces(self) -> set[str]:
        return {n.strip() for n in self.mcp_allowed_namespaces.split(",") if n.strip()}

    @property
    def mask_exempt(self) -> set[str]:
        return {n.strip() for n in self.mask_exempt_namespaces.split(",") if n.strip()}

    def should_mask(self, namespace: str) -> bool:
        return self.mask_third_party_ids and namespace not in self.mask_exempt

    @property
    def user_alias_list(self) -> list[str]:
        return [a.strip() for a in self.user_aliases.split(",") if a.strip()]

    @property
    def extractor_id(self) -> str:
        return "qlora-v1" if self.extractor_mode == "finetuned" else "prompt-v1"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Process-wide settings (cached). Tests construct ``Settings`` directly instead."""
    return Settings()


class _JsonLineFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S"),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


_LOGGING_DONE = False


def configure_logging(settings: Settings | None = None, level: int = logging.INFO) -> None:
    """stderr + JSON lines in ``log_dir/engram.jsonl``. Never stdout (MCP uses stdout)."""
    global _LOGGING_DONE
    if _LOGGING_DONE:
        return
    s = settings or get_settings()
    root = logging.getLogger("engram")
    root.setLevel(level)
    err = logging.StreamHandler(sys.stderr)
    err.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
    root.addHandler(err)
    try:
        s.log_dir.mkdir(parents=True, exist_ok=True)
        fh = logging.FileHandler(s.log_dir / "engram.jsonl", encoding="utf-8")
        fh.setFormatter(_JsonLineFormatter())
        root.addHandler(fh)
    except OSError as exc:  # read-only checkout etc.
        LOG.warning("file logging disabled: %s", exc)
    _LOGGING_DONE = True
