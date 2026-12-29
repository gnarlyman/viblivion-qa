"""AI-381: rooms under water. The well at the Mages Guild of Cheydinhal has no air in it, and an arch over the
opening between the shaft and the tunnel."""

import math
from types import SimpleNamespace

import numpy as np
import pytest
from test_play_solid import _box
from walk_world import SPEED, World, at, network

from vibqa.play import footing, skills, solid
from vibqa.play import protocol as P


class Flooded(World):
    """Water up to `level`, a roof, and walls that only reach from one height to another."""

    def __init__(self, *, level, roof=math.inf, arches=(), z=0.0, **kw):
        self.level, self.roof, self.floor = level, roof, -500.0
        self.arches = [(at(*a), at(*b), low, high) for a, b, low, high in arches]
        super().__init__(**kw)
        self.pos[2] = z
        self.body.update(in_water=1, swimming=1, breath_max=25.0, breath=25.0)
        self.each, self.lowest = self.breathe, z
        self.breathe(self)
        self.cur = self.obs(0)

    def solid(self):
        return super().solid() + [(a, b) for a, b, low, high in self.arches if low <= self.pos[2] <= high]

    def breathe(self, _):
        under = self.pos[2] < self.level - 25  # her head is above her feet
        self.body["underwater"] = int(under)
        self.body["breath"] = self.body["breath"] - 1 / P.SHIM_FPS if under else 25.0
        self.lowest = min(self.lowest, self.pos[2])

    def move(self, dx, dy):
        flat = math.cos(self.pitch)
        super().move(dx * flat, dy * flat)
        self.pos[2] = max(self.floor, min(self.level, self.roof, self.pos[2] - math.sin(self.pitch) * SPEED))


def _ladder(x, y, z, low):
    """A ladder high up on the wall, and where one stands who comes down it."""
    ref = dict(ref="0002E550", ft=24, pos=at(x, y, z), base="0x000000B1")
    return ref, (*at(x, y - 60, low), 0.0)


def _well(**kw):
    ladder, landing = _ladder(0, 900, -339, -418)
    s = Flooded(level=0, roof=-300, z=-360, refs=[ladder], grid=network([(0, 0, -432), (0, 500, -432)]), **kw)
    s.names_index = SimpleNamespace(
        load_doors={"0002E550"}, door_approach={"0002E550": landing}, lock_keys={}, door_rot={})
    s.name_of = lambda *_: "Ladder"
    return s


@pytest.mark.parametrize("edge", [-400, -429, -470])
def test_under_water_the_way_is_at_the_depth_of_the_opening(edge, monkeypatch) -> None:
    s = _well(arches=[((-400, 600), (400, 600), edge, 0)])
    # The path is 432 deep, and she fits below the arch from `edge` on.
    floor, arch = _box(-900, -900, 900, 1500, -600, -520), _box(-900, 624, 900, 656, edge + solid.BODY, 0)
    ground = solid.Surfaces(np.array([*floor, *arch], float), 0.0, 400.0, 900.0)
    monkeypatch.setattr(footing, "_surfaces", lambda *_, **__: ground)
    result = skills.go_to(s, "0002E550")
    assert s.pos[1] - at(0, 0)[1] > 620 and result["outcome"] in ("arrived", "arrived_no_target"), result
    assert s.body["breath"] > 15


@pytest.mark.parametrize("tunnel", [True, False])
def test_she_dives_only_where_the_way_on_runs_under_water(tunnel) -> None:
    chest = dict(ref="00000C01", ft=23, pos=at(0, 900, 0), base="0x000000B1")
    s = Flooded(level=0, refs=[chest], arches=[((-400, 400), (400, 400), -120, 50)] if tunnel else (),
                grid=network([(0, 0, -200), (0, 300, -200), (0, 600, -200), (0, 750, -90), (0, 850, -10)]))
    skills.go_to(s, "00000C01")
    assert s.pos[1] - at(0, 0)[1] > 700
    assert (s.lowest < -120) is tunnel


def test_surfacing_ends_at_a_ceiling_and_names_the_way_out() -> None:
    s = _well()
    result = skills.surface(s)
    assert result["outcome"] == "ceiling" and s.body["breath"] > 23
    assert result["way_out"]["ref"] == "0002E550" and "go_to" in result["hint"]
    # In a lake with open air above her she comes up from any depth.
    s = Flooded(level=0, z=-400)
    assert skills.surface(s)["outcome"] == "surfaced"


@pytest.mark.parametrize("floor,steps", [(-500, 2), (-230, 1)])
def test_a_door_below_a_swimmer_is_looked_for_from_its_own_height(floor, steps) -> None:
    # courage_lab_1 stopped 216 above a door in a shaft and looked for it from there (AI-494).
    s = Flooded(level=0, z=-200)
    s.floor = floor
    obs, n, frames = skills._to_depth(s, -330.0)
    assert obs["pos"][2] == pytest.approx(max(floor, -330), abs=46) and n >= steps and frames
    assert skills._to_depth(s, obs["pos"][2])[1:] == (0, 0)
    s = Flooded(level=0, z=0)  # her head is in the air
    assert skills._to_depth(s, -330.0)[1:] == (0, 0)


class Hatch(Flooded):
    """Her arm is as long as in the game, and starts at her eyes."""

    eye = 121.5

    def obs(self, frames):
        return {**super().obs(frames), "eye": self.eye}

    def target(self):
        if not self.refs:
            return None
        mid, eye = self.refs[0]["mid"], self.pos[2] + self.eye
        flat = math.dist(self.pos[:2], mid[:2])
        gap = math.hypot(flat, eye - mid[2])
        down = math.degrees(math.atan2(eye - mid[2], flat) - self.pitch)
        aside = P.bearing_deg(self.pos, math.degrees(self.yaw), mid) if flat > 20 else 0.0
        return (gap, self.refs[0]["ref"], 24) if gap <= 150 and max(abs(down), abs(aside)) < 25 else None


@pytest.mark.parametrize("floor,out", [(-2000, "arrived"), (0, "arrived_no_target")])
def test_she_swims_on_until_the_door_is_an_arm_from_her_eyes(floor, out) -> None:
    # rt_shara_26 hung 112 above the hatch, 220 from her eyes, and turned about until she drowned (AI-637).
    door = dict(ref="000706AF", ft=24, base="0x00003543", pos=at(-85, -26, -67), mid=at(-86, 77, -67),
                rad=163.8)
    s = Hatch(level=4700, refs=[door])
    s.floor = floor
    result = skills.go_to(s, "000706AF")
    assert result["outcome"] == out, (result, s.pos)
    assert s.body["breath"] > 17


def test_a_door_in_the_floor_is_looked_for_at_its_middle() -> None:
    # The door at the foot of the shaft of the Test of Courage, and upright doors of the same size (AI-494).
    flat = dict(type="DOOR", pos=[4005.9, 2287.7, 2738.6], mid=[4005.2, 2390.8, 2739.0], rad=163.8)
    assert skills.drawn_at(flat) == flat["mid"]
    assert skills.drawn_at({**flat, "mid": [4005.2, 2390.8, 2839.0]}) is None
    assert skills.drawn_at({**flat, "rad": 400.0}) is None
    assert skills.drawn_at({**flat, "type": "ACTI"}) is None
