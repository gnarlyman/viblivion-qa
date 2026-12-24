"""AI-381: rooms under water. The well at the Mages Guild of Cheydinhal has no air in it, and an arch over the
opening between the shaft and the tunnel."""

import math
from types import SimpleNamespace

import pytest
from walk_world import SPEED, World, at, network

from vibqa.play import protocol as P
from vibqa.play import skills


class Flooded(World):
    """Water up to `level`, a roof, and walls that only reach from one height to another."""

    def __init__(self, *, level, roof=math.inf, arches=(), z=0.0, **kw):
        self.level, self.roof = level, roof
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
        self.pos[2] = max(-500.0, min(self.level, self.roof, self.pos[2] - math.sin(self.pitch) * SPEED))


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


def test_under_water_the_way_is_at_the_depth_of_the_path() -> None:
    s = _well(arches=[((-400, 600), (400, 600), -400, 0)])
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
