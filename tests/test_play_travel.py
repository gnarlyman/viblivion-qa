"""Position travel uses physical input and never needs compass data."""

from __future__ import annotations

import math
from types import SimpleNamespace
from typing import Any

import pytest

from vibqa.play import navguide, skills
from vibqa.play import protocol as P
from vibqa.play.nav import near
from vibqa.play.navgrid import NavGrid
from vibqa.play.session import PlaySession
from vibqa.play.situation_v1.runner import SituationController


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
        assert kind in ("walk", "aside") or kind.startswith("unstuck")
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


def _escape_room(*, loaded=False):
    # AI-363 c59: the surveyed door is much farther away than the gap needed to reconsider healing.
    room = Room()
    foe = dict(ref="FF002039", ft=36, hostile=1, dead=0, pos=[0, -208, 0], los=1)
    room.cur.update(cflags=0, hp=5.637, nearby=[foe])
    door = dict(ref="000220A0", pos=[0, 3000, 0], type="DOOR", can_approach=True, static=True)
    if loaded:
        room.cur["nearby"].append(dict(ref=door["ref"], ft=24, pos=door["pos"]))
    room.survey = [door]
    action = {"type": "travel", "option": 0}
    comm = SimpleNamespace(option_id="escape_via_travel", option_args=action)
    state = SimpleNamespace(player=SimpleNamespace(hp_ratio=0.032), active_commitment=comm, interior=False)
    ctrl = SituationController.__new__(SituationController)
    ctrl.tracker = SimpleNamespace(state=state)
    room._situation_ctrl = ctrl
    return room, action, state


@pytest.mark.parametrize("loaded", [False, True])
def test_escape_travel_yields_at_separation_with_caster_still_in_sight(monkeypatch, loaded):
    monkeypatch.setenv("VIBQA_DUEL_ESCAPE_PAUSE", "1")
    room, action, _ = _escape_room(loaded=loaded)
    result = PlaySession._skill_for(room, action)()
    assert result["outcome"] == "escape_reassess" and result["reason"] == "separated"
    assert 500 < result["nearest"] <= 530
    assert result["steps"] == 10


@pytest.mark.parametrize(
    "control", ["disabled", "ordinary", "healthy", "interior", "search", "different_index"]
)
def test_only_critical_escape_shortens_travel(monkeypatch, control):
    monkeypatch.setenv("VIBQA_DUEL_ESCAPE_PAUSE", "0" if control == "disabled" else "1")
    room, action, state = _escape_room()
    if control == "ordinary":
        state.active_commitment.option_id = "travel"
    if control == "healthy":
        state.player.hp_ratio = 0.8
    if control == "interior":
        state.interior = True
    if control == "search":
        room.survey[0]["_attacker"] = True
    if control == "different_index":
        state.active_commitment.option_args = dict(action, option=1)
    result = PlaySession._skill_for(room, action)()
    assert result["outcome"] == "at_door"


def test_escape_needs_evidence_and_a_gap_from_all_pursuers(monkeypatch):
    monkeypatch.setenv("VIBQA_DUEL_ESCAPE_PAUSE", "1")
    room, action, _ = _escape_room()
    foe = room.cur["nearby"][0]
    other = dict(foe, ref="FF00203E", pos=[0, 200, 0])
    room.cur["nearby"].append(other)
    result = PlaySession._skill_for(room, action)()
    assert result["reason"] == "separated" and result["steps"] == 24
    room, action, _ = _escape_room()
    room.event["nearby"] = []  # Losing the sample is not evidence of separation.
    result = PlaySession._skill_for(room, action)()
    assert result["reason"] == "limit" and result["frames"] == skills.MAX_FRAMES


def test_escape_does_not_mask_damage_or_retrigger_on_an_existing_gap(monkeypatch):
    monkeypatch.setenv("VIBQA_DUEL_ESCAPE_PAUSE", "1")
    room, action, _ = _escape_room()
    room.event["hp"] = 1.0
    assert PlaySession._skill_for(room, action)()["outcome"] == "hp_drop"
    room, action, _ = _escape_room()
    room.cur["nearby"][0]["pos"] = [0, -600, 0]
    assert PlaySession._skill_for(room, action)()["reason"] == "limit"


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


def test_steep_door_below_bridge_needs_a_connected_descent():
    # sig_c09 went off the bridge at a live portal far below. A plain route
    # may jump between path components even when both have nearby nodes.
    low, high = [0, 3315, -2068], [0, 3139, 3]
    ways = {"jump": [[0, 500, -700]], "ramp": [[0, 700, -200], [0, 1500, -900], [0, 3000, -2068]]}
    grid = SimpleNamespace(route=lambda a, b, **kw: [*ways["jump"], b])
    s = Room(grid)
    s.cur.update(cflags=16, nearby=[dict(ref="000220A0", ft=24, pos=[0, 3315, -1845])])
    s.names_index = SimpleNamespace(door_approach={"000220A0": low})
    assert skills.go_to(s, "000220A0")["outcome"] == "no_safe_route"
    assert skills.travel(s, low)["outcome"] == "no_safe_route"
    assert not s.kinds
    ways["jump"] = ways["ramp"]
    assert near.path(s, grid, s.cur, low).points == ways["ramp"]
    ways["jump"] = []
    assert near.path(s, grid, s.cur, high).points == [] and near.path(s, grid, s.cur, low) is None


def test_travel_never_walks_straight_across_the_blood_feast_shaft():
    # sig_c84 seq 9452: on a ledge with no route off it, it walked at the door above, through the open middle.
    ledge, door = [142.0, 742.0, 4935.0], [-914.0, -188.0, 5347.0]
    s = Room(SimpleNamespace(route=lambda a, b, **kw: [b]))
    s.cur.update(pos=ledge, cell_id="0x0001D0C8")
    assert skills.travel(s, door)["outcome"] == "no_safe_route" and not s.kinds
    around = Room(SimpleNamespace(route=lambda a, b, **kw: [[-238.0, 657.0, 5238.0], b]))  # along the walkway
    around.cur.update(pos=[-66.0, 676.0, 5264.0], cell_id="0x0001D0C8")
    skills.travel(around, [-421.0, 625.0, 5234.0])
    assert around.kinds


def test_disconnected_lower_tower_door_requires_the_portal(monkeypatch):
    top, low = [-395, -605, 4272], [160, 860, 2356]
    ref = "0001D4F0"
    grid = NavGrid([top, low], [[], []], z_tol=100)
    s = Room(SimpleNamespace(for_cell=lambda cell: grid))
    s.cur.update(pos=top, nearby=[dict(ref=ref, ft=24, pos=[176, 915, 2466])])
    s.names_index = SimpleNamespace(door_approach={ref: low})
    monkeypatch.setattr(skills.ask, "by_doors", lambda *_: {"via_ref": "000C6C2F"})
    for result in (skills.go_to(s, ref), skills.travel(s, low, door=ref)):
        assert result["outcome"] == "wrong_floor" and result["via_ref"] == "000C6C2F"
    assert not s.kinds
    # A connected staircase still goes through the ordinary interior planner.
    assert near.path(s, NavGrid([top, low], [[1], [0]], z_tol=100), s.cur, low).points


def test_travel_stops_at_door_approach_without_activating() -> None:
    room = Room()
    room.names_index = SimpleNamespace(door_approach={"000123AB": [0.0, 300.0, 0.0]})
    result = skills.travel(room, [0.0, 900.0, 0.0], door="000123AB")
    assert result["outcome"] == "at_door" and result["door"] == "000123AB"
    assert result["dist"] <= skills.ARRIVE_DIST
    assert room.path[-1][1] < 400


@pytest.mark.parametrize("ft, spot", [(24, [0.0, 2940.0, 0.0]), (35, [0.0, 3000.0, 212.0])])
def test_a_door_that_goes_out_of_sight_is_looked_for_where_one_stands_before_it(ft, spot):
    """batch1_neutral_231: on the long way round to the bridge of Castle Skingrad its door was not loaded.
    She went on to what is drawn, 212 above the bridge, and ended below it seven times (AI-1271)."""
    class Far(Room):
        def step(self, tf, kind):
            if len(self.kinds) == 5:
                self.event["nearby"] = []
            return super().step(tf, kind)

    s = Far()
    s.cur.update(cflags=0, nearby=[dict(ref="000288F5", ft=ft, pos=[0, 3000, 212])])
    s.names_index = SimpleNamespace(door_approach={"000288F5": [0.0, 2940.0, 0.0]} if ft == 24 else {})
    result = skills.go_to(s, "000288F5")
    assert (result["outcome"], result["last_seen"]) == ("lost", spot)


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

    def aim(session, target, obs, steps, frames, done, **kw):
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


@pytest.mark.parametrize("at, way, goes", [
    ([-437.0, -768.0, 1473.0], [], False),
    ([-437.0, -768.0, 1473.0], [[-700.0, -400.0, 1200.0], [-1500.0, -500.0, 900.0]], True),
    ([-1900.0, -528.0, 1000.0], [], True)])  # a step or two down is no fall
def test_a_ledge_without_a_path_is_not_left_towards_a_door_far_below(at, way, goes):
    """batch1_good_035 t7340: The Bowels, the door 641 below and 1,637 away, and a lake of lava between. The
    slope is 0.39, and there is no path point over the lava that would tell of a pit (AI-806)."""
    s = Room(SimpleNamespace(route=lambda a, b, **kw: [*way, b]))
    s.cur.update(pos=at, cflags=1, cell_id="0x0003B59D",
                 nearby=[dict(ref="00026C41", ft=24, pos=[-2056.0, -528.0, 832.0])])

    class Walked(Exception):
        pass

    def step(tf, kind):
        raise Walked(kind)

    s.step = step
    if goes:
        with pytest.raises(Walked, match="walk"):
            skills.go_to(s, "00026C41")
    else:
        assert skills.go_to(s, "00026C41")["outcome"] == "no_safe_route"


@pytest.mark.parametrize("newcomer, outcome", [(False, "arrived"), (True, "hostile_near")])
def test_running_for_cover_goes_on_with_the_pursuer_getting_near(monkeypatch, newcomer, outcome):
    """batch1_good_049: the first step brought it from 505 to 408 units, and the walk was over (AI-826)."""
    def soldier(ref, y):
        return {"ref": ref, "ft": 35, "hostile": 1, "dead": 0, "pos": [0, y, 0]}

    room = Room()
    room.cur["nearby"] = [soldier("0x0003AA6F", -505)]
    room.event = {"nearby": [soldier("0x0003AA6F", -400)] + [soldier("0x0003AA6A", 200)] * newcomer}
    monkeypatch.setattr(navguide, "cover_candidates", lambda *a: [{"node": [0.0, 900.0, 0.0]}])
    result = navguide.evade(room, 0)
    assert result["outcome"] == outcome and result.get("hostile") == ("0003AA6A" if newcomer else None)
    # An ordinary walk still stops for the one that comes near.
    event, room = room.event, Room()
    room.cur["nearby"], room.event = [soldier("0x0003AA6F", -505)], event
    assert skills.travel(room, [0.0, 2500.0, 0.0])["outcome"] == "hostile_near"
