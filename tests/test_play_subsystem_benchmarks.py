import json
import time
from itertools import cycle, islice

import pytest

from vibqa.play import replay_gate
from vibqa.play.soak import ChapterWriter
from vibqa.play.soak.benchmarks import (
    Assignment,
    Attack,
    Prediction,
    combat_gate,
    extract_attacks,
    inventory_gate,
    saved_inventories,
)

PACK = {
    "possessions": {
        "stacks_complete": True,
        "stacks": [
            {"id": "000000AD", "worn": True},
            {"id": "000000AD", "worn": False},
        ],
    }
}
WORN = Assignment("000000AD", 0, "worn")
SELL = Assignment("000000AD", 1, "sell")


def test_saved_nodes_and_recorded_stacks(tmp_path):
    folder = tmp_path / "run"
    folder.mkdir()
    node = tmp_path / "node.json"
    node.write_text(json.dumps({"session_id": "run", "turn": 4}))
    with ChapterWriter(folder) as writer:
        writer.append("turns", {"turn": 4, "after": PACK})
        writer.append("turns", {"turn": 5, "after": {}})
    states = list(saved_inventories(tmp_path, [tmp_path]))

    def view(state):
        return [Assignment(s.form, s.index, "worn" if s.worn else "best(blade)") for s in state.stacks]

    result = inventory_gate([*states, PACK], view)
    assert result["passed"] and result["stacks"] == 4
    node.write_text(json.dumps({"session_id": "run", "turn": 7}))
    assert not inventory_gate([PACK, *saved_inventories(tmp_path, [tmp_path])], view)["passed"]
    assert not inventory_gate([], view)["passed"]


@pytest.mark.parametrize(
    ("roles", "error"),
    [
        ([WORN], "missing"),
        ([WORN, SELL, SELL], "duplicates"),
        ([WORN, SELL, Assignment(SELL.form_id, 1, "drop")], "sell_drop_conflicts"),
        ([WORN, SELL, Assignment(SELL.form_id, 3, "quest")], "extra"),
        ([WORN, Assignment(SELL.form_id, 1, "junk")], "invalid"),
    ],
)
def test_role_violations(roles, error):
    result = inventory_gate([PACK], lambda state: roles)
    assert not result["passed"] and result[error] == 1


def test_ttk_boundaries_censoring_and_bucket_order():
    attacks = [
        Attack({"p": 0.1}, "foe", False, None),
        Attack({"p": 0.2}, "foe", True, 1),
        Attack({"p": 0.8}, "foe", False, None),
        Attack({"p": 0.9}, "foe", True, 1.5),
    ]

    def score(ttk, reverse=False):
        return combat_gate(attacks, lambda obs, ref: Prediction(ttk, 1 - obs["p"] if reverse else obs["p"]))

    result = score(1.5)
    assert result["passed"] and result["ttk_fraction"] == 0.5
    assert result["win_rates"] == [0, 0.5, 1]
    assert not score(1.501)["passed"]
    assert not score(1, True)["monotonic"]
    assert not score(float("nan"))["passed"]
    assert not combat_gate(attacks, lambda *_: Prediction(1, 0.5))["passed"]
    assert not combat_gate([], lambda *_: Prediction(1, 0.5))["passed"]
    attacks.append(Attack({"p": 0.9}, "foe", True, None))
    assert not score(1)["passed"]


def test_recorded_turn_extraction():
    row = dict(
        action=dict(type="attack", ref="rat"),
        before={"world_frame": 60},
        result={"go_to": {"outcome": "killed", "frames": 120}},
        after={"world_frame": 360},
    )
    assert list(extract_attacks([{}, row, dict(row, sampled=True)])) == [
        Attack(row["before"], "rat", True, 2)
    ]
    with pytest.raises(ValueError):
        list(extract_attacks([dict(row, result={})]))


def test_offline_budget_with_repeated_frozen_attack_inputs():
    cases, _ = replay_gate.load(replay_gate.DEFAULT)
    attacks = list(extract_attacks(c for key, c in cases.items() if key.startswith("combat/")))
    assert len(attacks) == 3
    assert attacks[0].seconds == pytest.approx(3130 / 60)
    start = time.perf_counter()
    result = combat_gate(
        islice(cycle([*attacks, attacks[0]]), 1814),
        lambda before, ref: Prediction(52, 0.9 if ref == "FF006CB7" else 0.1),
    )
    assert result["attacks"] == 1814 and result["passed"]
    assert inventory_gate([PACK] * 1814, lambda _: [WORN, SELL])["passed"]
    assert time.perf_counter() - start < 5
