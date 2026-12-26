"""Out of a corner, and past what makes it (AI-624)."""

import math
from types import SimpleNamespace as NS

import pytest

from vibqa.play import aside, duel, skills


def _hall(monkeypatch, walls, *, edge=None, foe_after=None):
    """She stands at 0, 0 and wants to go north. `walls` are boxes: west, south, east, north."""
    s = NS(seq=1, trail=[], cur={"pos": [0.0, 0.0, 0.0], "rot": [0.0, 0.0], "mode": 1, "nearby": [],
                                 "cell_id": "0x000230ED", "cflags": 1, "frames_run": 10})
    monkeypatch.setattr(skills, "nav_for", lambda *a: None)
    monkeypatch.setattr(skills, "walk_step", lambda seq, turn, pitch=0.0: turn)
    monkeypatch.setattr(duel, "_ledges", lambda grid, pos, yaw: frozenset(
        {"forward"} if edge is not None and pos[0] + 60 * math.sin(math.radians(yaw)) > edge else ()))
    monkeypatch.setattr(skills, "_hostiles", lambda obs, near: (
        {"FF000001"} if foe_after is not None and len(s.trail) >= foe_after else set()))

    def step(turn, kind):
        (x, y, z), yaw = s.cur["pos"], s.cur["rot"][1] + math.radians(turn)
        if abs(turn) <= skills.WALK_MAX_BEARING:
            for _ in range(9):
                nx, ny = x + 5 * math.sin(yaw), y + 5 * math.cos(yaw)
                if any(w < nx < e and b < ny < t for w, b, e, t in walls):
                    break
                x, y = nx, ny
        s.cur = {**s.cur, "pos": [x, y, z], "rot": [0.0, yaw]}
        s.trail.append((round(x), round(y)))
        return s.cur

    s.step = step
    return s


CORNER = [(-300.0, 5.0, 40.0, 60.0), (-60.0, -100.0, -20.0, 60.0)]  # a wall ahead, and one to her left


@pytest.mark.parametrize("walls,right", [
    (CORNER, True),  # free 40 units to the right
    ([(-40.0, 5.0, 400.0, 60.0), (20.0, -20.0, 60.0, 60.0)], False),  # the same to the left
    ([(-200.0, 5.0, 200.0, 60.0)], True),  # a longer wall
])
def test_she_goes_aside_until_the_way_is_free(monkeypatch, walls, right):
    s = _hall(monkeypatch, walls)
    assert aside.past(s, [0.0, 900.0, 0.0])["outcome"] == "past"
    assert s.cur["pos"][1] >= aside.PAST and (s.cur["pos"][0] > 0) is right


def test_it_is_not_tried_for_ever_and_not_beside_an_enemy(monkeypatch):
    s = _hall(monkeypatch, [(-2000.0, 5.0, 2000.0, 60.0)])
    for _ in range(aside.SERIES):
        s.cur["pos"] = [0.0, 0.0, 0.0]
        assert aside.past(s, [0.0, 900.0, 0.0])["outcome"] == "no_way"
    assert len(s.trail) < 120
    s.cur["pos"] = [0.0, 0.0, 0.0]
    assert aside.past(s, [0.0, 900.0, 0.0]) is None
    s = _hall(monkeypatch, CORNER, foe_after=0)
    assert aside.past(s, [0.0, 900.0, 0.0]) is None and not s.trail
    s = _hall(monkeypatch, CORNER, foe_after=2)
    assert aside.past(s, [0.0, 900.0, 0.0])["outcome"] == "no_way" and len(s.trail) == 2


def test_not_over_an_edge(monkeypatch):
    s = _hall(monkeypatch, [(-2000.0, 5.0, 2000.0, 60.0)], edge=80.0)
    aside.past(s, [0.0, 900.0, 0.0])
    assert max(x for x, _ in s.trail) <= 80 and min(x for x, _ in s.trail) < -200
