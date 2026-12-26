"""AI-616: lava is no water. Nobody walks into it, and who is in it gets out."""

import math
from types import SimpleNamespace

import numpy as np

from vibqa.play import ground as G
from vibqa.play import lava, navguide, onward, skills
from vibqa.play import protocol as P

PLANE = 0x2C4F8
N = G.SIDE


def _land(height, cells=((0, 0), (1, 0), (0, 1), (1, 1))):
    rows = [[[round(height((cx * (N - 1) + i) * G.STEP, (cy * (N - 1) + j) * G.STEP) / G.HEIGHT)
              for i in range(N)] for j in range(N)] for cx, cy in cells]
    return G.Ground(np.array([(PLANE, *c) for c in cells]), np.array(rows, np.int16))


def _basin(x, y):
    """Land to the south, a slope, and lava beyond y = 2,000. In the west its shore is a wall."""
    if x < 1000:
        return 300.0 if y < 2000 else -400.0
    return max(-400.0, min(300.0, (2000 - y) * 0.6))


class _Paths:
    """One path along y = 1,000 and a bridge over the lava at x = 3,000."""

    pts = [[500.0, 1000.0, 300.0], [3000.0, 1000.0, 300.0], [3000.0, 4000.0, 300.0]]
    adj = [[1], [0, 2], [1]]

    def near(self, x, y, r):
        far = [(math.hypot(p[0] - x, p[1] - y), i) for i, p in enumerate(self.pts)]
        return [row for row in far if row[0] <= r or r < 1000]  # the bridge is one long piece

    def for_world(self, world):
        return self


def _session(pos, yaw=0.0, wet=0, **more):
    world = SimpleNamespace(worldspace=lambda cell: "0002C4F8", lava=lambda cell: 0.0)
    cur = dict(mode=1, cell_id="0x00039D6E", cflags=2, pos=list(pos), rot=[0.0, math.radians(yaw)],
               body=dict(in_water=wet, swimming=wet, underwater=0), nearby=[], nearby_ok=1, hp=200.0,
               world_frame=100)
    return SimpleNamespace(world=world, ground=_land(_basin), nav=_Paths(), cur=cur, seq=0, survey=[],
                           survey_query="", _trail=[], names_index=None, **more)


def _walks(s, bearing=0.0, frames=12):
    turn = skills.walk_step(0, bearing, frames=frames)
    return any(f"key_down 0x{P.KEY_DIK['forward']:02X}" in line for line in lava.mind(s, s.cur, turn).lines)


def test_no_key_leads_into_it():
    assert _walks(_session([2000, 1500, 300]))  # far enough
    s = _session([2000, 2080, -40])
    assert not _walks(s) and lava.stopped(s)
    s.cur["world_frame"] += lava.RECENT + 1
    assert not lava.stopped(s)
    assert _walks(_session([2000, 2080, -40]), bearing=170.0) is False  # too far round: she only turns
    assert _walks(_session([2000, 2080, -40], yaw=180.0))  # away from it
    assert not _walks(_session([2000, 2080, -40], yaw=90.0), bearing=-80.0)  # she turns towards it
    # A step aside or back is no better.
    s = _session([2000, 2080, -40], yaw=90.0)
    turn = P.compile_move({"dir": "left", "stop_on_target": False}, 0, frames=30)
    assert not [line for line in lava.mind(s, s.cur, turn).lines if "key_" in line]
    turn = P.compile_move({"dir": "right", "stop_on_target": False}, 0, frames=30)
    assert [line for line in lava.mind(s, s.cur, turn).lines if "key_" in line]


def test_a_bridge_is_no_lava_and_from_high_up_the_edge_is_too_late():
    assert _walks(_session([3000, 2500, 300]))  # on the bridge
    assert not _walks(_session([3000, 2500, 300], yaw=90.0), frames=30)  # over its side
    # rt_shara_17 stood on a rock 550 above the land and ran after a Dremora: 312 units on there was lava.
    assert not _walks(_session([2000, 1750, 700])) and _walks(_session([2000, 1750, 150]))


def test_water_and_rooms_are_left_alone():
    s = _session([2000, 2080, -40])
    s.world.lava = lambda cell: None
    assert _walks(s) and not lava.inside(s, {**s.cur, "body": {"in_water": 1}, "pos": [0, 0, -200]})
    s = _session([2000, 2080, -40])
    s.cur["cflags"] = 1
    assert _walks(s)  # indoors the land has no height
    assert _walks(SimpleNamespace(cur=s.cur, seq=0))


def test_only_who_has_the_head_under_burns():
    s = _session([2000, 2600, -102], wet=1)
    assert lava.inside(s, s.cur) and not lava.under(s, s.cur)
    s.cur["pos"][2] = -150
    assert lava.under(s, s.cur)
    s.cur["pos"][2] = -40  # she wades at the shore
    assert not lava.inside(s, s.cur)


def test_the_line_to_an_enemy():
    s = _session([2000, 1000, 300])
    assert lava.between(s, s.cur, [2000, 3000, 0]) and not lava.between(s, s.cur, [3500, 1000, 300])
    assert lava.swims(s, s.cur, {"pos": [2000, 3000, -99]}) and not lava.swims(s, s.cur, {"pos": [0, 0, 90]})


def test_out_of_it_to_a_shore_that_she_can_climb(monkeypatch):
    s = _session([600, 2500, -150], wet=1)
    way = lava.shores(s, s.cur)[0]
    assert way[-1][1] == 1000.0 and max(p[0] for p in way) >= 1000  # not up the wall next to her
    done = []

    def surface(session):
        done.append("up")
        session.cur["pos"][2] = -102
        return {"outcome": "surfaced", "steps": 2, "frames": 24}

    def walk(session, grid, points, through):
        done.append(points)
        session.cur = {**session.cur, "pos": points[-1], "hp": 180.0, "body": {"in_water": 0}}
        return {"outcome": "arrived", "steps": 9, "frames": 108}

    monkeypatch.setattr(skills, "surface", surface)
    monkeypatch.setattr(navguide, "_walk_points", walk)
    out = navguide.rejoin_path(s)
    assert out["outcome"] == "arrived" and out["hp_lost"] == 20 and out["steps"] == 11
    assert done == ["up", way]


def test_out_of_it_comes_before_anything_else():
    s = _session([600, 2500, -150], wet=1, _onward={"to": {"query": "Sigil Stone"}}, _onward_told={})
    ended = {"mode": "game", "last": {"result": {"outcome": "killed"}}}
    for _ in range(3):
        assert onward._off_it(s, ended)["action"] == {"type": "rejoin_path"} and s._onward is None
    assert onward._off_it(s, ended) is None  # it does not work: somebody has to think
    s.cur = {**s.cur, "pos": [2000, 1500, 300], "body": {"in_water": 0}}
    lava.observe(s, s.cur)
    assert s._lava_tries == 0 and s._dry == [2000.0, 1500.0, 300.0]


def test_a_walk_over_land_goes_round_it():
    s = _session([2000, 1900, 60])
    s.ground = _land(lambda x, y: -300.0 if 1500 < y < 2500 and x < 5000 else 100.0)
    s.cur["pos"] = [2000.0, 1000.0, 100.0]
    way = G.round_cliffs(s, s.cur, [], [2000.0, 3500.0, 100.0])
    assert way and max(p[0] for p in way) > 4900


def test_what_has_fallen_into_it_is_out_of_reach(monkeypatch):
    """rt_life_23: Farwil Indarys lay in the lava below the bridge."""
    s, body = _session([500, 1000, 300]), [3000.0, 3000.0, -37.0]
    s.cur["nearby"] = [dict(ref="0x00031BC6", ft=35, pos=body, dead=1)]
    assert lava.sunk(s, s.cur, body)
    assert not lava.sunk(s, s.cur, [3000.0, 3000.0, 300.0])  # on the bridge above it
    assert not lava.sunk(s, s.cur, [500.0, 1000.0, -37.0])  # under a hill, no lava there
    assert skills.travel(s, body)["outcome"] == "out_of_reach"
    out = skills.go_to(s, "00031BC6")
    assert out["outcome"] == "out_of_reach" and "do without it" in out["hint"]
    s.world.lava = lambda cell: None
    assert not lava.sunk(s, s.cur, body)
