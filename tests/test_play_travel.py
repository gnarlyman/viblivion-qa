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
