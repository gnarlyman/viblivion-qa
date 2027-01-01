"""AI-616: lava is no water. Nobody walks into it, and who is in it gets out."""

import math
from types import SimpleNamespace

import numpy as np
import pytest

from tests.walk_world import Rocks, network
from vibqa.play import edges, lava, navguide, onward, skills, solid
from vibqa.play import ground as G
from vibqa.play import protocol as P
from vibqa.play.nav import near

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


def _walks(s, bearing=0.0, frames=12, kind=None):
    turn = skills.walk_step(0, bearing, frames=frames)
    return any(f"key_down 0x{P.KEY_DIK['forward']:02X}" in line
               for line in lava.mind(s, s.cur, turn, kind).lines)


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


@pytest.mark.parametrize("y,jumps", [(1500, True), (2080, False)])
def test_a_runner_does_not_jump_where_the_way_ahead_is_shut(y, jumps):
    """batch1_good_065 fell off the end of a broken bridge like that, 850 units down (AI-854)."""
    s = _session([2000, y, 300 if jumps else -40])
    turn = P.compile_move({"dir": "forward", "stop_on_target": False}, 0, frames=10)
    turn.lines += [f"0 key_down 0x{P.KEY_DIK['jump']:02X}", f"4 key_up 0x{P.KEY_DIK['jump']:02X}"]
    assert any(f"0x{P.KEY_DIK['jump']:02X}" in line for line in lava.mind(s, s.cur, turn).lines) is jumps


def test_a_bridge_is_no_lava_and_from_high_up_the_edge_is_too_late():
    assert _walks(_session([3000, 2500, 300]))  # on the bridge
    assert not _walks(_session([3000, 2500, 300], yaw=90.0), frames=30)  # over its side
    # rt_shara_17 stood on a rock 550 above the land and ran after a Dremora: 312 units on there was lava.
    assert not _walks(_session([2000, 1750, 700])) and _walks(_session([2000, 1750, 150]))


def test_a_floor_over_the_lava_is_dry_as_far_as_it_goes(monkeypatch):
    # vanilla_new_good_052 and 053: a blade lay across the path of a wide bridge. Free were 40 units at
    # its rim, 160 from the path. The floor search led there, and every step to it lost its key.
    rim = 3250.0

    class Floors:
        def column(self, x, y):
            return 0, 0

        def heights(self, x, y):
            return [300.0] if abs(x - 3000) <= rim - 3000 else [-400.0]

    monkeypatch.setattr(edges, "_map", lambda session, obs: Floors())
    at = [3180, 2500, 300]
    east = _session(at, yaw=90.0)
    assert not _walks(east, frames=10)  # a run that way would not stop at the rim
    assert _walks(east, frames=10, kind="footing") and not _walks(east, frames=18, kind="footing")
    assert _walks(_session(at), frames=10)  # along the rim
    assert not lava.between(east, east.cur, [3240.0, 2900.0, 300.0])
    assert lava.between(east, east.cur, [3600.0, 2500.0, 300.0])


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
    for deep in (-40, -69, -84):  # she wades: at the shore, and in the pit of the Anguish Keep
        s.cur["pos"][2] = deep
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
    way = near._over_land(s, None, s.cur, [], [2000.0, 3500.0, 100.0], [])[0]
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


# --- Out of it by the shapes of the rocks (AI-671) ---


class _Sea(Rocks):
    """Lava with its surface at 0. A shore 100 high runs along y = 200, a wall but for a ramp in the east.
    Where the wall leans over (x around 0) it pushes a swimmer under."""

    def __init__(self, pos, leans=True):
        def quad(a, b, c, d):
            return [[a, b, c], [a, c, d]]

        faces = [*quad((-900, -900, -400), (900, -900, -400), (900, 900, -400), (-900, 900, -400)),
                 *quad((-900, 200, 100), (400, 200, 100), (400, 900, 100), (-900, 900, 100)),
                 *quad((400, 460, 100), (900, 460, 100), (900, 900, 100), (400, 900, 100)),
                 *quad((-900, 200, -400), (400, 200, -400), (400, 200, 100), (-900, 200, 100)),
                 *quad((400, 200, -160), (900, 200, -160), (900, 460, 100), (400, 460, 100))]
        self.shapes, self.leans = np.array(faces, float), leans
        super().__init__(solid.Surfaces(self.shapes, 0.0, 0.0, 800.0), pos, interior=False, grid=network(
            [(-600, 600, 100), (600, 600, 100)]))
        self.world.lava, self._solid = lambda cell: 0.0, "read"

    def _under(self, x, y):
        there = super()._under(x, y)
        return (-lava.AFLOAT, True) if there and there[0] < -lava.AFLOAT else there

    def fall(self):
        x, y = self.pos[:2]
        if self.leans and abs(x) < 150 and y > 120:
            self.pos[1], self.pos[2] = min(y, 190.0), self.pos[2] - 4.0
            self.hp -= 0.7 if self.pos[2] < -lava.UNDER else 0.0
        else:
            super().fall()

    def obs(self, frames):
        wet = int(self.pos[2] < G.DEEP)
        self.body = dict(in_water=wet, swimming=wet, underwater=int(self.pos[2] < -lava.UNDER), weapon_out=0)
        out = super().obs(frames)
        lava.observe(self, out)
        return out


@pytest.fixture
def rocks(monkeypatch):
    monkeypatch.setattr(solid, "surfaces", lambda placed, ground, space, cell, pos, reach, dry, swim:
                        solid.Surfaces(world.shapes, 0.0, 0.0, 800.0, dry_above=dry, swim=swim))
    world = _Sea([0.0, 0.0, -lava.AFLOAT])
    return world


def test_she_swims_to_where_the_rocks_let_her_out(rocks):
    out = lava.leave(rocks)
    assert out["outcome"] == "arrived" and rocks.pos[2] == pytest.approx(100, abs=2) and rocks.pos[0] > 380


def test_pushed_under_a_leaning_rock_she_turns_back_at_once(rocks):
    rocks.pos = [0.0, 100.0, -lava.AFLOAT]
    rocks.cur = rocks.obs(0)
    out = lava._swim(rocks, [[0.0, 400.0, -lava.AFLOAT]], seen := {"steps": 0, "frames": 0})
    assert out and not lava.under(rocks, rocks.cur) and rocks.hp > 170 and seen["steps"] < 12


def test_a_walk_that_begins_in_it_begins_with_the_way_out(rocks, monkeypatch):
    assert lava.first(rocks) is None and rocks.pos[2] > 50  # and now the walk
    rocks.pos = [0.0, 0.0, -lava.AFLOAT]
    rocks.cur = rocks.obs(0)
    monkeypatch.setattr(lava, "leave", lambda s: {"outcome": "stuck", "in_lava": True})
    for _ in range(lava.TRIES):
        assert skills.travel(rocks, [600.0, 600.0, 100.0])["in_lava"]
    assert lava.first(rocks) is None  # it does not work: somebody has to think


@pytest.mark.parametrize("deep,outcome,kind,does", [
    (90, "arrived", 24, "activate"),  # afloat, at the door she came for
    (90, "stuck", 24, "rejoin_path"),
    (90, "arrived", 27, "rejoin_path"),  # a chest leads nowhere
    (120, "arrived", 24, "rejoin_path"),  # her head is under: up first
])
def test_the_door_she_swam_to_is_a_way_out(deep, outcome, kind, does):
    s = _session([600, 2500, -deep], wet=1, _onward=None, _onward_told={})
    s.cur["target"] = {"ref": "0x00026C41", "form_type": kind}
    ended = {"mode": "game", "last": {"result": {"outcome": outcome}}}
    assert onward._off_it(s, ended)["action"] == {"type": does}


def test_nobody_jumps_out_of_it():
    world = _Sea([0.0, 0.0, -lava.AFLOAT])
    low = np.concatenate([world.shapes, [[[-300, -300, -50], [-200, -300, -50], [-200, -200, -50]],
                                         [[-300, -300, -50], [-200, -200, -50], [-300, -200, -50]]]])
    at, ledge = [-250.0, -100.0, -lava.AFLOAT], [([-250.0, -250.0, -50.0], 0.0)]
    swims = solid.Surfaces(low, 0.0, 0.0, 800.0, swim=-lava.AFLOAT)
    stands = solid.Surfaces(low, 0.0, 0.0, 800.0)
    assert swims.way(at, ledge) is None and stands.way([-250.0, -100.0, -400.0], ledge) is None


def test_the_last_dry_place_is_none_that_she_fell_through():
    """Veyra fell from -210 to -617. The last dry place was the one above her in the air, and the way back
    to it was over before it began (AI-894)."""
    s = _session([2000, 1500, 300])
    for at in ([2000, 1500, 300], [2025, 1500, 280], [2030, 1501, 240], [2031, 1501, 160], [2031, 1501, 60]):
        s.cur["pos"] = [float(v) for v in at]
        lava.observe(s, s.cur)
    assert s._dry == [2025.0, 1500.0, 280.0]  # down a slope is no fall
    s.cur["pos"] = [2040.0, 1501.0, 60.0]
    lava.observe(s, s.cur)
    assert s._dry == [2040.0, 1501.0, 60.0]
