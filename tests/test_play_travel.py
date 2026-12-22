"""Position travel uses physical input and never needs compass data."""

from __future__ import annotations

import math
from types import SimpleNamespace
from typing import Any

import pytest

from vibqa.play import protocol as P
from vibqa.play import skills


class NoCompass(dict):
    def get(self, key: Any, default: Any = None) -> Any:
        if key in ("markers", "marker", "compass"):
            raise AssertionError("travel read compass data")
        return super().get(key, default)


class Room:
    def __init__(self, nav: Any = None) -> None:
        self.cur = NoCompass(
            pos=[0.0, 0.0, 0.0], rot=[0.0, 0.0, 0.0], cell_id="0x00012345",
            cflags=1, mode=1, nearby=[], hp=100,
        )
        self.seq = 1
        self.nav = nav
        self.kinds: list[str] = []
        self.path: list[list[float]] = [list(self.cur["pos"])]
        self.event: dict[str, Any] = {}
        self.blocked = False

    def step(self, tf: P.TurnFile, kind: str) -> dict[str, Any]:
        self.kinds.append(kind)
        self.seq += 1
        assert all("mouse_button" not in line for line in tf.lines)
        assert kind == "walk" or kind.startswith("unstuck")
        obs = NoCompass(self.cur)
        dx = sum(int(line.split()[2]) for line in tf.lines if line.split()[1] == "mouse_move")
        yaw = obs["rot"][1] + dx / P.COUNTS_PER_RAD
        obs["rot"] = [0.0, yaw, 0.0]
        fwd = f"key_down 0x{P.KEY_DIK['forward']:02X}"
        if not self.blocked and any(fwd in line for line in tf.lines):
            p = obs["pos"]
            obs["pos"] = [p[0] + 30 * math.sin(yaw), p[1] + 30 * math.cos(yaw), p[2]]
        self.path.append(list(obs["pos"]))
        obs.update(self.event)
        obs["frames_run"] = tf.frames
        self.cur = obs
        return obs


def test_travel_routes_using_position_without_compass() -> None:
    class Grid:
        def route(self, start: Any, goal: Any, **kwargs: Any) -> list[list[float]]:
            assert goal == [0.0, 600.0, 0.0]
            return [[-200.0, 0.0, 0.0], [-200.0, 600.0, 0.0], list(goal)]

    room = Room(Grid())
    result = skills.travel(room, [0.0, 600.0, 0.0])
    assert result["outcome"] == "arrived", result
    assert result["dist"] <= skills.ARRIVE_DIST
    assert result["steps"] == len(room.kinds) and result["frames"] > 0
    assert min(p[0] for p in room.path) < -100


def test_steep_door_below_bridge_needs_a_connected_descent(monkeypatch):
    # sig_c09 went off the bridge at a live portal far below. A plain route
    # may jump between path components even when both have nearby nodes.
    monkeypatch.setenv("VIBQA_DUEL_ENGAGEMENT", "1")
    low = [0, 3315, -2068]
    high = [0, 3139, 3]
    grid = SimpleNamespace(anchored_route=lambda a, b, **kw: [b] if b == high else [],
                           route=lambda a, b, **kw: [[0, 500, -700], b])
    s = Room(grid)
    s.cur.update(cflags=16, nearby=[dict(ref="000220A0", ft=24, pos=[0, 3315, -1845])])
    s.goal = {"finish_targets": ["Sigil Stone"]}
    s.names_index = SimpleNamespace(door_approach={"000220A0": low})
    assert skills.go_to(s, "000220A0")["outcome"] == "no_safe_route"
    assert skills.travel(s, low)["outcome"] == "no_safe_route"
    assert not s.kinds
    assert skills.steep_route(s, s.cur, high) is None
    grid.anchored_route = lambda a, b, **kw: [[0, 1500, -900], b]
    assert skills.steep_route(s, s.cur, low) == [[0, 1500, -900], low]
    grid.anchored_route = lambda a, b, **kw: []
    s.cur["cflags"] = 1
    assert skills.steep_route(s, s.cur, low) is None


def test_disconnected_lower_tower_door_requires_the_portal(monkeypatch):
    monkeypatch.setenv("VIBQA_DUEL_ENGAGEMENT", "1")
    top, low = [-395, -605, 4272], [160, 860, 2356]
    ref = "0001D4F0"
    grid = SimpleNamespace(pts=[top, low], adj=[[], []])
    s = Room(SimpleNamespace(for_cell=lambda cell: grid))
    s.cur.update(pos=top, nearby=[dict(ref=ref, ft=24, pos=[176, 915, 2466])])
    s.goal = {"finish_targets": ["Sigil Stone"]}
    s.names_index = SimpleNamespace(door_approach={ref: low})
    monkeypatch.setattr(skills.floorroute, "for_target", lambda *_: {"via_ref": "000C6C2F"})
    for result in (skills.go_to(s, ref), skills.travel(s, low, door=ref)):
        assert result["outcome"] == "wrong_floor" and result["via_ref"] == "000C6C2F"
    assert not s.kinds
    # A connected staircase still goes through the ordinary interior planner.
    linked = SimpleNamespace(pts=[top, low], adj=[[1], [0]])
    s.nav = SimpleNamespace(for_cell=lambda cell: linked)
    assert skills.steep_route(s, s.cur, low) is None


def test_travel_stops_at_door_approach_without_activating() -> None:
    room = Room()
    room.names_index = SimpleNamespace(door_approach={"000123AB": [0.0, 300.0, 0.0]})
    result = skills.travel(room, [0.0, 900.0, 0.0], door="000123AB")
    assert result["outcome"] == "at_door" and result["door"] == "000123AB"
    assert result["dist"] <= skills.ARRIVE_DIST
    assert room.path[-1][1] < 400


def test_travel_refuses_stacked_floor_and_invalid_goal() -> None:
    room = Room()
    assert skills.travel(room, [0.0, 0.0, 250.0])["outcome"] == "wrong_floor"
    assert skills.travel(room, [float("nan"), 0.0, 0.0])["outcome"] == "invalid_goal"
    assert room.kinds == []


@pytest.mark.parametrize(
    ("event", "outcome"),
    [
        ({"stop_reason": "menu_opened"}, "menu_opened"),
        ({"stop_reason": "invalid_sample"}, "invalid_sample"),
        ({"cell_id": "0x00099999"}, "cell_changed"),
        ({"hp": 60}, "hp_drop"),
        ({"nearby": [{"ref": "0x12345678", "pos": [0, 20, 0], "ft": 35, "hostile": 1}]},
         "hostile_near"),
    ],
)
def test_travel_stops_on_observation_changes(event: dict[str, Any], outcome: str) -> None:
    room = Room()
    room.event = event
    result = skills.travel(room, [0.0, 1000.0, 0.0])
    assert result["outcome"] == outcome, result
    assert result["steps"] == 1


def test_travel_is_bounded_when_blocked() -> None:
    room = Room()
    room.blocked = True
    result = skills.travel(room, [0.0, 1000.0, 0.0])
    assert result["outcome"] == "stuck", result
    assert result["steps"] < 50


def test_travel_stops_on_a_new_attack_outside_near_range():
    from vibqa.play import attackers

    class ObservedRoom(Room):
        def step(self, tf, kind):
            obs = super().step(tf, kind)
            attackers.observe(self, obs)
            return obs

    room = ObservedRoom()
    room.goal = {"finish_targets": ["Sigil Stone"]}
    room.cur["cflags"] = 0
    caster = {"ref": "0xFF002039", "ft": 36, "hostile": 1, "dead": 0, "los": 1, "act": 2,
              "pos": [0, 1200, 0], "mp": 60, "yaw": math.pi}
    room.cur["nearby"] = [caster]
    attackers.observe(room, room.cur)
    room.event = {"nearby": [{**caster, "mp": 45, "act": 3}]}
    result = skills.travel(room, [0.0, 550.0, 0.0])
    assert result["outcome"] == "hostile_near" and result["hostile"] == "FF002039"
    assert result["steps"] == 1
    # A known attacker must not pin the next deliberate move.
    assert skills.travel(room, [0.0, 550.0, 0.0])["outcome"] == "arrived"


@pytest.mark.parametrize(("los", "z", "expected"), [(1, 10, "hostile_near"), (0, 0, "arrived"),
                                                      (1, 850, "arrived")])
def test_interior_travel_warns_of_a_new_foe_on_this_floor(monkeypatch, los, z, expected):
    monkeypatch.setenv("VIBQA_DUEL_ENGAGEMENT", "1")
    room = Room()
    room.goal = {"finish_targets": ["Sigil Stone"]}
    actor = {"ref": "0xFF0020DB", "ft": 35, "hostile": 1, "dead": 0, "los": los, "pos": [0, 1200, z]}
    room.event = {"nearby": [actor]}
    result = skills.travel(room, [0.0, 550.0, 0.0])
    assert result["outcome"] == expected
    if expected == "hostile_near":
        assert result["steps"] == 1 and result["hostile"] == "FF0020DB"
        assert skills.travel(room, [0.0, 550.0, 0.0])["outcome"] == "arrived"



@pytest.mark.parametrize("paired", [True, False])
def test_live_indoor_door_routes_to_landing_then_aims_at_ref(monkeypatch, paired):
    ref = "000123AB"
    landing = [0, 240, 0]
    pivot = [0, 320, 160]
    destinations = []

    class Grid:
        def route(self, start, goal, **kwargs):
            destinations.append(goal)
            # Even the nearest node on this floor looks like a substantial detour.
            return [[800, 0, 0], [800, 240, 0], goal]

    room = Room(Grid())
    room.names_index = SimpleNamespace(door_approach={ref: landing + [0]} if paired else {})
    room.cur["nearby"] = [dict(ref=ref, ft=24, pos=pivot)]

    def aim(session, target, obs, steps, frames, done):
        assert target == ref
        return done("aimed")

    monkeypatch.setattr(skills, "_aim", aim)
    result = skills.go_to(room, ref)
    assert destinations[0] == (landing if paired else pivot)
    if paired:
        assert result["outcome"] == "aimed"
        assert max(abs(p[0]) for p in room.path) < 10
    else:
        assert max(p[0] for p in room.path) > 500
