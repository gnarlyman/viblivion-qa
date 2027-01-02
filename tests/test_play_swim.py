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
from vibqa.play.nav.walker import Walker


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


def test_she_swims_straight_down_a_shaft() -> None:
    # vanilla_new_knight_021 in the Test of Courage: 340 down and 40 along from one point of the path to the
    # next. The walk went by the 40: steps of four frames, a view of 60 degrees, and "stuck" on the way down.
    hatch = dict(ref="0002E551", ft=24, pos=at(-150, 300, -2300), base="0x000000B1")
    s = Flooded(level=0, z=-300, refs=[hatch], grid=network(
        [(0, 0, -300), (0, 300, -340), (-10, 306, -640), (-20, 266, -960), (-50, 240, -1290),
         (-70, 220, -1650), (-110, 260, -2000), (-150, 300, -2300)]))
    s.floor = -2400
    result = skills.travel(s, at(-150, 300, -2300))
    assert result["outcome"] == "arrived" and result.get("unstuck", 0) == 0, (result, s.pos)
    assert s.body["breath"] > 25 - 1.35 * (300 + 2000) / SPEED / P.SHIM_FPS  # near what the way itself takes


@pytest.mark.parametrize("roof, dives", [(119, True), (400, False)])
def test_she_dives_under_an_arch_that_just_clears_her_head(roof, dives, monkeypatch) -> None:
    # vanilla_new_good_024 in The Hunter's Run: a pool 86 deep, and the arch 119 above a floating one's feet.
    chest = dict(ref="00000C01", ft=23, pos=at(0, 900, 0), base="0x000000B1")
    s = Flooded(level=0, refs=[chest], arches=[((-400, 400), (400, 400), -20, 400)] if dives else (),
                grid=network([(0, 0, -86), (0, 300, -86), (0, 600, -86), (0, 850, -86)]))
    s.floor = -86
    floor, arch = _box(-900, -900, 900, 1500, -120, -86), _box(-900, 420, 900, 500, roof, 500)
    ground = solid.Surfaces(np.array([*floor, *arch], float), 0.0, 400.0, 900.0)
    monkeypatch.setattr(footing, "_surfaces", lambda *_, **__: ground)
    skills.go_to(s, "00000C01")
    assert s.pos[1] - at(0, 0)[1] > 700
    assert (s.lowest < -20) is dives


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
    # From the same spot it is no use again, and takes no air. Elsewhere it may be open.
    left, again = s.body["breath"], skills.surface(s)
    assert again == {**result, "steps": 0, "frames": 0} and s.body["breath"] == left
    s.cur = {**s.cur, "pos": [s.pos[0], s.pos[1] - 60, s.pos[2] - 40]}
    assert skills.surface(s)["steps"] > 0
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


@pytest.mark.parametrize("floor,out", [(-2000, {"arrived"}), (-300, {"wrong_floor", "arrived_no_target"})])
@pytest.mark.parametrize("walk", ["go_to", "travel"])
def test_she_dives_from_the_surface_to_a_sunken_door(walk, floor, out) -> None:
    # batch1_good_163 swam to the spot over the door of Deepscorn Hollow, 600 down, and called it a floor.
    door = dict(ref="0A001319", ft=24, base="0x00003543", pos=at(0, 60, -636), mid=at(0, 60, -641), rad=80.0)
    s = Hatch(level=0, z=-104, refs=[door])
    s.floor = floor
    result = skills.go_to(s, "0A001319") if walk == "go_to" else skills.travel(s, at(0, 60, -684))
    assert result["outcome"] in out, (result, s.pos)
    assert s.lowest <= max(floor, -550) and result["frames"] >= 50


@pytest.mark.parametrize("goal,worn,off", [(-636, True, 1), (-40, True, 0), (-636, False, 0)])
def test_what_holds_her_on_the_water_comes_off_for_a_place_below_it(goal, worn, off, monkeypatch) -> None:
    from vibqa.play import breath, loot

    s = Flooded(level=0, z=0)
    s.world = SimpleNamespace(water=lambda cell: 0.0)
    s.name_of = lambda _, fid: {"00098444": "Necklace of Seawalking"}.get(fid)
    s.cur["possessions"] = {
        "items": [dict(id="0x00098444", equipped=worn)],
        "effects": [dict(code="WAWA", active=True, source_id="00098444")]}
    asked = []
    monkeypatch.setattr(loot._Search, "take_off", lambda self, names: asked.append(names) or names)
    assert breath.sink(s, [0, 0, goal]) == bool(off)
    assert asked == [["Necklace of Seawalking"]] * off


def _tunnel(roofed: bool = True):
    """A sea 700 deep, with a tunnel in it that opens 400 to the south of its closed end."""
    x, y = at(0, 0)[:2]
    blocks = [_box(-900, -900, 900, 1300, -760, -700)]
    if roofed:
        blocks += [_box(-300, -400, -100, 100, -700, -450), _box(100, -400, 300, 100, -700, -450),
                   _box(-300, 60, 300, 100, -700, -450), _box(-300, -400, 300, 100, -500, -450)]
    faces = np.array([t for b in blocks for t in b], float)
    faces[:, :, 0] += x
    faces[:, :, 1] += y
    return solid.Surfaces(faces, x, y, 900.0, swim=-102.0)


def test_the_way_to_a_place_under_a_roof_goes_in_at_the_mouth() -> None:
    # batch1_good_163: the door of Deepscorn Hollow. Straight down she lands on the roof of the tunnel.
    from vibqa.play.nav import dive

    start, goal = at(0, 0, -102), at(0, -40, -684)
    water = dive.Water(_tunnel(), 2)
    way = water.way(start, goal)
    assert way[-1] == pytest.approx([*goal[:2], -684], abs=1)
    assert min(p[1] for p in way) < at(0, -400)[1] and not water.clear(start, goal)
    assert all(water.clear(a, b) for a, b in zip(way, way[1:], strict=False))
    assert len(dive.Water(_tunnel(False), 2).way(start, goal)) == 1
    assert water.way(start, at(200, 0, -600)) is None  # inside the rock


def test_a_wall_under_water_is_swum_round(monkeypatch) -> None:
    # batch1_good_183 swam at an Ayleid Cask 700 away from the last point of the paths, and into a wall. The
    # open water led round it, and both walks ended there.
    ground = _tunnel()
    monkeypatch.setattr(footing, "_surfaces", lambda *_, **__: ground)
    s = Flooded(level=0, z=-650, arches=[((-300, 100), (300, 100), -700, -450)])
    s.floor, s.pos = -695, at(0, 400, -650)
    s.cur = s.obs(0)
    result = skills.travel(s, at(0, -40, -684))
    assert result["outcome"] == "arrived", (result, s.pos)


def test_she_swims_in_at_the_mouth(monkeypatch) -> None:
    ground = _tunnel()
    monkeypatch.setattr(footing, "_surfaces", lambda *_, **__: ground)
    s = Flooded(level=0, z=-102)
    s.floor = -695
    seen = []
    each = s.each
    s.each = lambda o: (seen.append(list(s.pos)), each(o))
    result = skills.travel(s, at(0, -40, -684))
    assert result["outcome"] == "arrived", (result, s.pos)
    assert min(p[1] for p in seen) < at(0, -400)[1]
    assert not [p for p in seen if p[1] > at(0, -390)[1] and -600 < p[2] < -455]  # never through the roof


def test_the_nearest_air_is_out_at_the_mouth_of_a_tunnel() -> None:
    from vibqa.play.nav import dive

    water = dive.Water(_tunnel(), 2)
    way = water.air(at(0, -40, -684))
    assert way[-1][1] < at(0, -400)[1] and way[-1][2] == -102.0
    assert way[-1][1] > at(0, -500)[1]  # and no farther than that
    assert len(water.air(at(0, -600, -650))) == 1  # nothing over her: straight up
    assert dive.Water(solid.Surfaces(np.array([*_box(-900, -900, 900, 900, -760, -700)], float), 0.0, 0.0,
                                     900.0), 2).air([0.0, 0.0, -650.0]) is None  # no water there


@pytest.mark.parametrize("known", [True, False])
def test_from_under_a_ledge_she_comes_up_beside_it(known, monkeypatch) -> None:
    # vanilla_new_evil_025 pushed against a ledge of Fort Nikel, with the open water 45 beside her.
    x, y = at(0, 0)[:2]

    class Ledge(Flooded):
        roof = property(lambda self: -300 if self.pos[1] > y - 60 else math.inf, lambda self, value: None)

    bed, ledge = _box(-900, -900, 900, 900, -760, -700), _box(-900, -60, 900, 900, solid.BODY - 300, 50)
    faces = np.array([*bed, *ledge], float)
    faces[:, :, 0] += x
    faces[:, :, 1] += y
    ground = solid.Surfaces(faces, x, y, 900.0, swim=0.0)
    monkeypatch.setattr(footing, "_surfaces", lambda *_, **__: ground if known else None)
    s = Ledge(level=0, z=-360)
    result = skills.surface(s)
    assert result["outcome"] == ("surfaced" if known else "ceiling"), (result, s.pos)
    if known:
        assert s.pos[1] < y - 60 and s.body["breath"] == 25.0


@pytest.mark.parametrize("house", [(0, 900, 60), (0, 2600, 60)])
def test_from_the_bed_of_a_lake_she_comes_up_before_she_makes_for_the_land(house) -> None:
    """batch1_good_232 swam from the bed of a lake at a house on an island, and into the rock under it. Jumps
    and steps aside did not help, and the next three walks began under that rock."""
    s = Flooded(level=0, z=-480, interior=False, arches=[((-900, 300), (900, 300), -math.inf, -60)])
    s.world.water = lambda cell: 0.0
    w = Walker(s, None, SimpleNamespace(
        waited=(0, 0), events=[], steer=lambda pos, aim, *_: aim, in_front=lambda *_: False,
        attempt=lambda *_, **__: None))
    goal, kinds, step = at(*house), set(), s.step
    s.step = lambda turn, kind: kinds.add(kind) or step(turn, kind)
    assert w.plan(s.cur, goal)
    for _ in range(300):
        if math.dist(s.cur["pos"][:2], goal[:2]) < 60:
            break
        w.advance(s.cur)
        assert not w.go_on(s.cur, w.aim(s.cur, goal), goal)
        if w.goal is None:
            assert w.plan(s.cur, goal)
    assert math.dist(s.cur["pos"][:2], goal[:2]) < 60 and kinds == {"walk"}
