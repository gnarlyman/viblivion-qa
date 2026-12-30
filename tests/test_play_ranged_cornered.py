"""Regression tests for cornered staff combat paralysis and wall-ray jam shadows."""

from __future__ import annotations

import math
from types import SimpleNamespace

from vibqa.play import duel, ranged, staffs

STAFF = staffs.Staff("000914B5", "Staff of Lightning", 40, "shock", 0, 24)
FOE = "0008C81A"


def test_ground_jam_ray_shadow_penalizes_behind_wall_but_not_escape_sides():
    ground = ranged._Ground(None)
    # Jammed walking north from (0, 0) toward wall at y=60.
    ground.jam(0.0, 60.0, 0, origin=(0.0, 0.0))

    # Lookahead points used by steer() far behind the jammed wall must stay penalized.
    assert ground.cost(0.0, 280.0, 0.0, 0.0) == 300.0
    assert ground.cost(0.0, 455.0, 0.0, 0.0) == 300.0
    # Lateral and reverse escape paths stay clear.
    assert ground.cost(280.0, 0.0, 0.0, 0.0) == 0.0
    assert ground.cost(-280.0, 0.0, 0.0, 0.0) == 0.0
    assert ground.cost(0.0, -280.0, 0.0, 0.0) == 0.0
    # Wall ray shadow expires after FORGET frames.
    ground.jam(900.0, 0.0, ranged.FORGET + 1, origin=(840.0, 0.0))
    assert ground.cost(0.0, 280.0, 0.0, 0.0) == 0.0


def test_cornered_staff_run_breaks_out_with_no_shot_instead_of_pinning(monkeypatch):
    monkeypatch.setattr(ranged.skills, "nav_for", lambda *_: None)
    monkeypatch.setattr(duel, "_trace_file", lambda *_: None)
    monkeypatch.setattr(duel, "_reach_memory", lambda *_: {})

    # Enemy standing north (yaw=0 faces north) within strike reach; wall pins player at (0, 0, 0).
    obs_base = {
        "mode": 1,
        "cell_id": "0x000160A4",
        "cflags": 1,
        "pos": [0.0, 0.0, 0.0],
        "yaw": 0.0,
        "pitch": 0.0,
        "hp": 400.0,
        "world_frame": 0,
        "body": {"weapon_out": 1, "action": 0},
        "possessions": {"max_hp": 400.0, "items": [{"id": "0x000914B5", "count": 1, "equipped": True}]},
        "nearby": [{
            "ref": f"0x{FOE}", "base": "0x00000111", "ft": 36, "pos": [0.0, 260.0, 0.0],
            "hostile": 1, "dead": 0, "hp": 250.0, "los": 1, "strat": 0,
        }],
    }
    kinds: list[str] = []

    class PinnedSession:
        def __init__(self):
            self.seq = 0
            self.cur = dict(obs_base)
            self.staffs = {STAFF.form: STAFF}
            self._stash = {}

        def step(self, tf, kind):
            kinds.append(kind)
            self.seq += 1
            self.cur = {
                **self.cur,
                "world_frame": self.cur["world_frame"] + tf.frames,
                "frames_run": tf.frames,
            }
            return self.cur

    s = PinnedSession()
    # Confirm steer() naturally starts fleeing south with positive score when slower foe closes in.
    foe_slow = [{"x": 0.0, "y": 260.0, "reach": 245.0, "speed": 150.0, "comes": 1.0}]
    way, worth = ranged.steer([0.0, 0.0, 0.0], 250.0, foe_slow, ranged._Ground(None))
    assert math.cos(way) < -0.5 and worth > 0.0

    result = ranged._shoot(s, FOE, STAFF, 24)
    assert result["outcome"] == "no_shot"
    assert result["outcome"] in ranged.TO_BLADE
    # Must exit promptly instead of running into the wall for 95+ turns.
    assert result["steps"] < 15
    assert result["frames"] <= 60
    assert "staff_aim" in kinds or result["steps"] <= 10
    assert SimpleNamespace(**result).outcome == "no_shot"
