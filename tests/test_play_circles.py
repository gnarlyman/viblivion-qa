"""Decisions without a gain: she is told, then the session ends (AI-378)."""

import pytest

from vibqa.play import circles

HALL, KEEP = "0x00085E4F", "0x00021072"


def decision(cell=HALL, *, turn=1, kind="activate", name="Door", actor="model", **after):
    return {"actor": actor, "turn": turn, "action": {"type": kind},
            "model_obs": {"target": {"ref": "00000001", "name": name}},
            "after": {"cell_id": cell, "active_quest": "0x1", "active_quest_stage": 20, **after}}


def spent(n, **more):
    g = circles.Gains()
    g.see(decision(turn=0))
    g.see(decision(KEEP, turn=1))
    for i in range(n):
        g.see(decision((HALL, KEEP)[i % 2], turn=2 + i, **more))
    return g


def test_two_doors_back_and_forth_are_no_gain():
    g = spent(circles.TELL - 1)
    assert g.told() is None
    g.see(decision(turn=99))
    said = g.told()
    assert f"{circles.TELL} decisions" in said and f"activate Door ({circles.TELL} times)" in said
    assert g.since == 1 and not g.stuck


def test_a_long_circle_ends_the_session():
    assert not spent(circles.STOP - 1).stuck
    assert spent(circles.STOP).stuck


@pytest.mark.parametrize("gain", [
    {"cell": "0x00000077"},
    {"active_quest_stage": 30},
    {"nearby": [{"ref": "0x5", "dead": True, "hostile": True}]},
    {"hud_since": ["Block skill increased!"]},
])
def test_a_gain_starts_the_count_again(gain):
    g = spent(circles.TELL)
    g.see(decision(turn=200, **gain))
    assert g.dry == 0 and g.told() is None and g.since == 200


def test_a_gain_between_two_decisions_counts():
    g = spent(circles.TELL)
    g.see(decision("0x00000077", actor="harness", turn=150))
    g.see(decision(turn=151))
    assert g.dry == 0


def test_a_corpse_seen_again_and_a_thing_taken_back_are_no_gains():
    def bag(n):
        return {"possessions": {"items_complete": True, "items": [{"id": "0x9", "count": n}]}}

    body = {"nearby": [{"ref": "0x5", "dead": True, "hostile": True}]}
    g = spent(0)
    g.see(decision(turn=3, **bag(3), **body))
    for turn, n in enumerate((1, 3, 2, 3), 4):
        g.see(decision(turn=turn, **bag(n), **body))
    assert g.dry == 4
    g.see(decision(turn=9, **bag(4), **body))
    assert g.dry == 0
