"""Text -> ExtractionResult. Prompt-only and fine-tuned modes share one interface; pydantic
validation, one repair retry, evidence-substring check, quarantine on failure.

Spec: docs/09 §3, docs/03 §5, docs/17 §1.
"""
