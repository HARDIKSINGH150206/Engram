"""Benchmark systems: okf_only, rag_only, engram_sys. Spec: docs/08 §1."""

from eval.systems import engram_sys, okf_only, rag_only

SYSTEMS = {"okf": okf_only, "rag": rag_only, "engram": engram_sys}
