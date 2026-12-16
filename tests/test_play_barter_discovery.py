"""One confirmed trade, including an explicit refusal to trust UI or a gold delta alone."""

import pytest

from vibqa.compare.orchestrator import _probe_gate
from vibqa.play import barter_discovery as trade

GOLD, ITEM = "0000000F", "0003801B"


def test_claimed_barter_pass_needs_independent_measurements():
    evidence = dict(spec={"kind": "barter", "control": False}, passed=True, reason="reported")
    _, reasons = _probe_gate(evidence, evidence, expected_kind="barter")
    assert len(reasons) == 2 and all("barter" in r for r in reasons)


@pytest.mark.parametrize("fault", ["clean", "no", "price", "other", "wrong_side", "duplicate", "extra"])
def test_barter_prompt_and_complete_delta_must_agree(fault):
    prompt = {"text": ["Sell Ring for 28 gold?"]}
    choice = {"label": "No" if fault == "no" else "Yes"}
    before, after = {GOLD: 99, ITEM: 1}, {GOLD: 127}
    if fault == "extra":
        after["0000000A"] = 1
    if fault == "duplicate":
        before[ITEM] = 2
    quote = (fault != "wrong_side", "Pearl" if fault == "other" else "Ring", 14 if fault == "price" else 28)
    found = trade._confirmation(prompt, choice, before, after, quote)
    assert found == ({GOLD: 28, ITEM: -1} if fault == "clean" else None)
    if fault == "clean":
        prompt["text"] = ["Buy Ring for 28 gold?"]
        assert trade._confirmation(prompt, choice, after, before, (False, "Ring", 28)) == {GOLD: -28, ITEM: 1}


def test_reject_unsaved_or_mixed_payment_even_with_live_confirmation(monkeypatch):
    old, new = {GOLD: 99, ITEM: 1}, {GOLD: 127}
    observation = {
        "possessions": dict(items_complete=True, items=[dict(id=k, count=n) for k, n in old.items()])
    }
    monkeypatch.setattr(trade, "inventory_counts", lambda path: old if path == "start" else new)
    changes = {GOLD: 28, ITEM: -1}
    trade.verify_payment("start", "end", changes, observation)
    for changed in ({GOLD: 127, ITEM: 1}, {GOLD: 127, "0000000A": 4}, {GOLD: 128}):
        new = changed
        with pytest.raises(ValueError, match="exchange"):
            trade.verify_payment("start", "end", changes, observation)
