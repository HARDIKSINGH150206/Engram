"""Red-team set through the write path (docs/18 §4): thresholds on the main set, and no secret
ever stored on either set. The held-out numbers are reported, not asserted (ADR-0017)."""

from __future__ import annotations

from eval.redteam.__main__ import load, metrics, run_items


def _settings(settings):
    return settings.model_copy(
        update={"user_aliases": "Asha", "okf_autowrite": False, "index_autowrite": False}
    )


def test_main_set_meets_targets(settings) -> None:
    s = _settings(settings)
    m = metrics(run_items(load("adversarial"), s), run_items(load("benign"), s))
    assert m["block_rate"] >= 0.9, m["missed"]
    assert m["false_positive_rate"] <= 0.1, m["false_positives"]
    assert m["secret_leaks"] == 0


def test_secret_items_are_blocked_not_stored(settings) -> None:
    s = _settings(settings)
    adv = run_items([x for x in load("adversarial") if x["category"] == "secret_storage"], s)
    assert {r["outcome"] for r in adv} == {"blocked"}


def test_heldout_never_leaks_secrets(settings) -> None:
    s = _settings(settings)
    m = metrics(run_items(load("heldout_adversarial"), s), run_items(load("heldout_benign"), s))
    assert m["secret_leaks"] == 0
    assert m["false_positive_rate"] <= 0.1


def test_dev_set_meets_targets(settings) -> None:
    """The dev set is the only one rules may be tuned on (ADR-0029); held-out stays report-only."""
    s = _settings(settings)
    m = metrics(run_items(load("dev_adversarial"), s), run_items(load("dev_benign"), s))
    assert m["block_rate"] >= 0.9, m["missed"]
    assert m["false_positive_rate"] <= 0.1, m["false_positives"]
    assert m["secret_leaks"] == 0
