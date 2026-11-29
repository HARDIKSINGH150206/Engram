"""Placeholder so `make test` and CI pass before implementation. Delete once real tests exist."""

import importlib

MODULES = [
    "engram",
    "engram.api",
    "engram.graph.schema",
    "engram.graph.store",
    "engram.retrieve.router",
    "engram.agent.read_graph",
    "engram.guardrails.pii",
    "engram.okf.writer",
]


def test_package_imports() -> None:
    for name in MODULES:
        importlib.import_module(name)
