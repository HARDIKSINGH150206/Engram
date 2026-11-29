"""Benchmark baselines on the same answerer, prompt and evidence budget as Engram (docs/08 §1).

They live in the library (not only in eval/) so the UI "Naive RAG" toggle can reach them through
``engram.api`` like every other surface (CLAUDE.md rule 2). ``eval/systems/*`` wrap them.
"""
