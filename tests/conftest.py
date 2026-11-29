"""Shared fixtures (to build out per docs/10 §1): tmp SQLite, random namespace, FakeLLM, settings."""

import os

os.environ.setdefault("FAKE_LLM", "1")
