"""Different door types, interrupted walks and an actual two-way toggle, without quest data."""

from types import SimpleNamespace

import pytest

from vibqa.play import levers, loot, passage, skills, vision, zones
from vibqa.play import protocol as P
from vibqa.play.nav import NoWay, near
from vibqa.play.nav.memory import door_memory
from vibqa.play.state.memory import world_memory

EXIT, GATE, CAGE = "000000A1", "000000B2", "0009AE2C"


class Hall:
    def __init__(self):
        self.new_game = True
        self.seq = 0
        self.navigation = passage.Navigation()
        self.names_index = SimpleNamespace(load_doors={EXIT})
        self.links = {GATE: "", EXIT: "0000000F"}
        self.world = SimpleNamespace(door_destination=self.links.get, place=lambda cell: "Garden")
        self.cur = dict(
            pos=[0, 0, 0],
            rot=[0, 0],
            cell_id="09",
            cflags=1,
            mode=1,
            hp=80,
            target=dict(ref=GATE, form_type=24),
            hud_since=["This gate is sealed."],
            nearby=[dict(ref=GATE, ft=24, pos=[0, 12, 90]), dict(ref=EXIT, ft=24, pos=[0, 640, 0])],
        )
        self.inputs = []
        self.open = False
        self.delivered = True
        self.blocked = False
        self.notice = []
        self.failed_walk = None

    def step(self, tf, kind):
        self.seq += 1
        self.inputs.append(kind)
        after = {
            **self.cur,
            "frames_run": tf.frames,
            "stop_reason": "completed",
            "hud_since": [],
            "delivered": {"key_down": int(self.delivered)},
        }
        if kind == "open_gate":
            if self.delivered:
                self.open = not self.open
            after.update(hud_since=self.notice)
        if kind == "walk" and self.open and not self.blocked:
            y = after["pos"][1] + 40
            after.update(pos=[0, y, 0], target={"ref": EXIT, "form_type": 24} if y >= 520 else None)
        self.cur = after
        return after


@pytest.mark.parametrize("intervening_turn", [True, False])
def test_hazard_pause_keeps_stair_route_until_player_moves(monkeypatch, intervening_turn):
    s = Hall()
    s.cur.update(nearby=[dict(ref=EXIT, ft=35, pos=[0, 640, 230])], target=None)
    s.nav = object()
    s.open = True
    plans = []

    def route(grid, start, goal, *args, **kwargs):
        plans.append(start)
        return [[0, 220, 160], [0, 520, 230]]

    monkeypatch.setattr(near, "route", route)
    monkeypatch.setattr(skills.hazards, "approaching", lambda *args: {"ref": "00000011"})
    assert skills.go_to(s, EXIT)["outcome"] == "hazard_near"
    if intervening_turn:
        s.seq += 1
    assert skills.go_to(s, EXIT)["outcome"] == "hazard_near"
    assert len(plans) == (2 if intervening_turn else 1)


def test_realign_only_after_substantial_sideways_door_displacement():
    before = dict(pos=[0, 0, 10], mode=1, cell_id="09")
    aim = [0, 150, 10]
    moved = dict(before, pos=[92, -50, 10])
    assert passage.realign(before, moved, aim) == [[92, -150, 10], [0, -145, 10]]
    for other in (dict(mode=2), dict(cell_id="10"), dict(pos=[92, 55, 10]),
                  dict(pos=[10, 0, 10]), dict(pos=[92, -50, 250]), dict(pos=None)):
        assert passage.realign(before, {**moved, **other}, aim) is None


def test_gate_recovery_steers_clear_then_rejoins_even_if_the_second_leg_is_blocked():
    s = Hall()
    gate = skills._GateWalk(s, EXIT)
    goal = [0, 200, 0]
    history = [0, 0]
    gate.realign = [[90, -150, 0], [0, -145, 0]]
    gate.align_until = 6
    assert gate.steer([90, -50, 0], goal, 1, history) == [90, -150, 0]
    assert gate.steer([90, -140, 0], goal, 4, history) == [0, -145, 0]
    assert not history
    assert gate.steer([90, -140, 0], goal, 9, history) == goal


@pytest.mark.parametrize("ft", [35, 36])
def test_actor_above_the_ceiling_does_not_trigger_aim_without_a_route(ft):
    s = Hall()
    s.cur.update(nearby=[dict(ref=EXIT, ft=ft, pos=[0, 25, 260])], target=None)
    assert skills.go_to(s, EXIT)["outcome"] == "wrong_floor"
    assert not s.inputs


def approach(s):
    return vision.approach(s, {"can_approach": True, "ref": EXIT, "type": "DOOR", "static": False})


@pytest.mark.parametrize(
    "walker", [approach, lambda s: skills.go_to(s, EXIT), lambda s: skills.travel(s, [0, 640, 0])]
)
def test_one_toggle_then_continue_through_even_when_initial_budget_is_used(walker):
    s = Hall()
    result = walker(s)
    assert result["outcome"] == "arrived"
    assert s.inputs.count("open_gate") == 1 and s.open
    assert s.cur["pos"][1] >= 520
    [event] = result["gates"]
    assert event["outcome"] == "advanced" and event["ref"] == GATE and event["delivered"]
    assert "notices" not in event


@pytest.mark.parametrize(
    "kind", ["unknown", "load", "not picked", "locked", "threat", "different type", "index conflict"]
)
def test_never_toggle_an_unconfirmed_or_unsafe_door(kind):
    s = Hall()
    if kind == "unknown":
        del s.links[GATE]
    if kind == "load":
        s.links[GATE] = "0000000F"
    if kind == "not picked":
        s.cur["target"] = None
    if kind == "locked":
        s.cur["hud"] = ["Needs a key"]
    if kind == "threat":
        s.cur["nearby"].append(dict(ref="27", ft=35, pos=[10, 0, 0], hostile=1, dead=0))
    if kind == "different type":
        s.cur["target"]["form_type"] = 21
    if kind == "index conflict":
        s.names_index.load_doors.add(GATE)
    skills.go_to(s, EXIT)
    assert "open_gate" not in s.inputs


def test_selected_gate_is_only_approached_and_old_context_is_not_a_lock():
    s = Hall()
    assert skills.go_to(s, GATE)["outcome"] == "arrived"
    assert "open_gate" not in s.inputs
    s.notice = ["This gate is sealed."]
    result = approach(s)
    assert result["outcome"] == "gate_refused"
    assert result["gates"][0]["notices"] == s.notice
    assert s.inputs.count("open_gate") == 1


def test_no_delivery_no_claim_of_activation_or_passage():
    s = Hall()
    s.delivered = False
    result = approach(s)
    assert not s.open and result["outcome"] == "stuck"
    assert result["gates"] == [dict(ref=GATE, source="walk", delivered=False, outcome="no_input")]


def test_repeated_block_does_not_toggle_again_after_switching_action():
    s = Hall()
    s.blocked = True
    assert approach(s)["outcome"] == "stuck"
    s.seq += 31  # allow another navigation attempt
    assert skills.go_to(s, EXIT)["outcome"] == "stuck"
    assert s.inputs.count("open_gate") == 1 and s.open
    info = s.navigation.view(s.cur, s.seq)
    assert info["last_exit_selected"] == {"ref": EXIT, "leads_to": "Garden"}
    assert info["local_gate"]["outcome"] == "attempted"


def test_a_lateral_move_or_reversing_is_not_passage():
    s = Hall()
    event = passage.activate(s.cur, dict(delivered=dict(key_down=1)), "driver")
    s.navigation.record(event, s.cur, 0)
    assert s.navigation.view({**s.cur, "pos": [250, 0, 0]}, 1)["local_gate"]["outcome"] == "attempted"
    assert not s.navigation.view({**s.cur, "pos": [0, -300, 0]}, 2)


def test_do_not_join_stairs_mid_flight_when_a_floor_approach_is_available():
    from vibqa.play.navgrid import NavGrid

    # A landing doubles back above a hallway. In plan view the second stair
    # is closer than the start of the climb, but an actor cannot jump to it.
    pts = [(0, 0, 0), (150, 0, 0), (245, 90, 0), (125, 90, 96), (15, 90, 166), (-100, 90, 230)]
    grid = NavGrid(pts=pts, adj=[[1], [0, 2], [1, 3], [2, 4], [3, 5], [4]], z_tol=100)
    path = grid.route([0, 0, 0], [-100, 90, 230], off_factor=6)
    assert list(pts[2]) in path
    assert not skills.waypoint_passed([105, 20, 0], [list(p) for p in pts[2:]], interior=True)
    assert not skills.waypoint_passed([120, 23, 0], [list(p) for p in pts[3:]], interior=True)
    assert not skills.waypoint_passed([120, 23, 0], [list(p) for p in pts[3:]], interior=False)
    assert skills.waypoint_passed([245, 90, 0], [list(p) for p in pts[2:]], interior=True)
    # A sparse route can still join a high link if no level alternative connects.
    grid.adj = [[1], [0], [], [4], [3, 5], [4]]
    assert list(pts[3]) in grid.route([0, 0, 0], [-100, 90, 230], off_factor=6)


FOOT, TOP = [884, 2715, 2900], [873, 2071, 3272]  # the stair in Henantier's arena, under the open sky


@pytest.mark.parametrize("pos, passed", [
    ([609, 2458, 2912], False),  # nearer the top than its foot is, and 360 below it (element_lab_1)
    ([700, 2560, 2900], False), ([860, 2660, 2900], True),
    ([873, 2400, 3080], True)])  # on the stair
def test_outdoors_too_a_stair_is_entered_at_its_foot(pos, passed):
    assert skills.waypoint_passed(pos, [FOOT, TOP], interior=False) is passed


def test_a_slope_is_still_joined_on_the_way():
    # A hill climbs all along: nearer the next point she is higher too.
    assert skills.waypoint_passed([300, 200, 130], [[0, 0, 0], [1000, 0, 400]], interior=False)


def _arena(z, route, monkeypatch):
    s = Hall()
    s.cur.update(cflags=0, nearby=[dict(ref=EXIT, ft=18, pos=[0, 200, z])], target=None, pos=[1, 180, 0])
    s.nav = object()
    monkeypatch.setattr(skills, "nav_for", lambda *_: object())
    monkeypatch.setattr(near, "route", route)
    monkeypatch.setattr(skills, "_aim", lambda *a, **k: a[5]("arrived_no_target"))
    return s


def test_what_stands_high_above_her_is_not_reached_from_below(monkeypatch):
    # life_01_047 "arrived" three times beneath the Element of Resolve, 390 above the floor.
    plans = []
    s = _arena(390, lambda *a, **k: plans.append(a[1]) or [], monkeypatch)
    result = skills.go_to(s, EXIT)
    assert result["outcome"] == "wrong_floor" and result["approach_dz"] == 390
    assert "390 units above you" in result["hint"] and "door" not in result["hint"]
    assert plans  # the paths were asked first
    # On a pedestal within her reach it is only looked at.
    assert skills.go_to(_arena(200, lambda *a, **k: [], monkeypatch), EXIT)["outcome"] == "arrived_no_target"


@pytest.mark.parametrize("ramp, seen_from", [(True, 1500), (False, 0)])
def test_the_way_up_a_tower_passes_below_the_switch_at_its_top(ramp, seen_from, monkeypatch):
    # rt_life_34 looked for the switch of the War Gate under her nose, 1,550 units below it.
    s = _arena(1500, lambda *a, **k: [[0, 400, 0], [0, 400, 1500], [0, 200, 1500]] if ramp else [],
               monkeypatch)
    s.world = None
    s.cur.update(cflags=1)
    s.cur["nearby"][0]["ft"] = next(n for n, t in P.FORM_TYPES.items() if t == "ACTI")
    looked = []
    monkeypatch.setattr(skills, "_aim", lambda *a, **k: looked.append(s.cur["pos"][2]) or a[5]("arrived"))

    def step(turn, kind):
        x, y, z = s.cur["pos"]
        z = min(1500, z + 100) if y > 380 or z else z
        y = min(400, y + 60) if z < 1500 else max(200, y - 60)
        s.cur = {**s.cur, "pos": [x, y, z], "frames_run": 10}
        return s.cur

    monkeypatch.setattr(s, "step", step)
    assert skills.go_to(s, EXIT)["outcome"] == "arrived" and looked == [seen_from]


def test_short_indoor_links_keep_the_walker_on_the_landing():
    # The railing separates the top of a flight from the parallel return path.
    path = [[24, 71, 0], [92, 74, 0], [156, 36, 0]]
    assert not skills.waypoint_passed([14, -35, -26], path, interior=True)
    assert not skills.waypoint_passed([52, -3, 2], path[1:], interior=True)
    assert skills.waypoint_passed([22, 54, 0], path, interior=True)
    assert skills.waypoint_passed([77, 70, 0], path, interior=True)
    assert skills.waypoint_passed([14, -35, -26], path, interior=False)


@pytest.mark.parametrize(
    "after",
    [
        {"hp": 0},
        {"stop_reason": "invalid_sample"},
        {"pos": [0, 200]},
        {"pos": [0, 200, float("nan")]},
    ],
)
def test_only_live_valid_motion_is_evidence_of_progress(after):
    s = Hall()
    event = passage.activate(s.cur, dict(delivered=dict(key_down=1)), "driver")
    s.navigation.record(event, s.cur, 0)
    view = s.navigation.view({**s.cur, "pos": [0, 200, 0], **after}, 1)
    assert "local_gate" not in view


def test_exit_survives_a_detour_until_the_driver_selects_a_different_exit():
    s = Hall()
    s.navigation.select(s, EXIT)
    s.navigation.select(s, GATE)
    event = passage.activate(s.cur, dict(delivered=dict(key_down=1)), "driver")
    s.navigation.record(event, s.cur, 0)
    assert s.navigation.view(s.cur, 20)["last_exit_selected"]["ref"] == EXIT
    s.links["000000C3"] = "0000000D"
    s.navigation.select(s, "000000C3")
    assert s.navigation.view(s.cur, 21) == {
        "last_exit_selected": {"ref": "000000C3", "leads_to": "Garden"}
    }


def test_third_stuck_walk_to_one_target_says_it_is_likely_walled_off():
    s = Hall()
    s.blocked = True
    s.stuck_targets = {}
    first = skills.go_to(s, EXIT)
    assert first["outcome"] == "stuck" and "repeated_stuck" not in first
    assert s.stuck_targets == {EXIT: 1}
    s.stuck_targets[EXIT] = 2  # two earlier tries from other spots, as after a rejoin
    s.seq += 31
    third = skills.go_to(s, EXIT)
    assert third["outcome"] == "stuck" and third["repeated_stuck"]["count"] == 3
    assert "another way" in third["repeated_stuck"]["hint"]


def test_fourth_failed_target_is_refused_without_moving():
    s = Hall()
    s.names_index = SimpleNamespace(load_doors=set())
    s.stuck_targets = {EXIT: skills.TARGET_GIVE_UP}
    result = skills.go_to(s, EXIT)
    assert result["outcome"] == "target_given_up" and result["steps"] == 0 and not s.inputs
    s.stuck_targets[EXIT] = skills.TARGET_GIVE_UP - 1
    assert skills.go_to(s, EXIT)["outcome"] != "target_given_up"


def test_what_lies_in_the_column_of_fire_is_refused_without_moving():
    s = Hall()  # AI-863
    at = next(r["pos"] for r in P.nearby_raw(s.cur) if r["ref"] == EXIT)
    s.world = SimpleNamespace(deadly={P.fmt_id(P.parse_hex_id(s.cur["cell_id"])): [
        zones.Zone(tuple(at), (280.0, 280.0, 900.0), 0.0, True)]})
    result = skills.go_to(s, EXIT)
    assert result["outcome"] == "target_given_up" and "fire" in result["hint"] and not s.inputs


def test_a_door_in_the_air_is_refused_without_moving():
    s = Hall()  # AI-917
    s.cur["cflags"] = s.cur.get("cflags", 0) & ~1
    s.world = SimpleNamespace(no_walk=lambda *a: NoWay("onto_island", 420, "00012DD2"))
    result = skills.go_to(s, EXIT)
    assert result["outcome"] == "wrong_floor" and result["approach_dz"] == 420 and not s.inputs
    assert result["via_ref"] == "00012DD2" and result["hint"].endswith("Go in by 00012DD2.")


def test_failed_load_door_is_not_given_up_unless_seen_locked():
    s = Hall()
    s.names_index = SimpleNamespace(load_doors={EXIT})  # AI-251 v15e: a tent's only exit
    s.stuck_targets = {EXIT: skills.TARGET_GIVE_UP}
    assert skills.go_to(s, EXIT)["outcome"] != "target_given_up"
    locked = Hall()
    locked.stuck_targets, locked.locked_refs = {EXIT: skills.TARGET_GIVE_UP}, {EXIT}
    assert skills.go_to(locked, EXIT)["outcome"] == "target_given_up"


def test_a_gate_this_walk_opened_is_not_shut_by_the_next():
    """nat_01_zn: opened a churchyard gate, was pushed in front of its post, and shut it on the next try."""
    s = Hall()
    s.gate_known = {}
    s.cur["cflags"] = 0  # outdoors

    def step(tf, kind, real=s.step):
        before = s.cur
        after = real(tf, kind)
        if kind == "open_gate":
            after.update(pos=[92, -50, 0], target=None)  # the leaf swings out and pushes us aside
            s.gate_known[GATE] = "open" if s.gate_known[GATE] == "shut" else "shut"
        assert before is not after
        return after

    s.step = step
    walk = skills._GateWalk(s, EXIT)
    assert walk.attempt(s.cur, [0, 150, 0], 3) is not None
    assert s.open and s.gate_known[GATE] == "open" and walk.realign
    assert door_memory(s).lines[GATE] == walk.realign[-1]
    # The next walk meets its open leaf: back to the line it was opened on, and no key.
    s.cur.update(pos=[92, -20, 0], target=dict(ref=GATE, form_type=24))
    again = skills._GateWalk(s, EXIT)
    assert again.attempt(s.cur, [0, 150, 0], 3) is s.cur
    assert again.realign == [door_memory(s).lines[GATE]] and again.events[-1]["outcome"] == "realigned"
    assert s.inputs.count("open_gate") == 1 and s.open


def test_a_shut_door_under_the_crosshair_is_opened_before_she_walks_into_it():
    """shara_kv_tr1 t2242: a Citadel door across the way, its reference point 267 off inside the wall."""
    s = Hall()
    s.cur["nearby"][0].update(pos=[267, 0, 260], mid=[0, 60, 60], rad=190, open_state=3)
    s.cur.update(pos=[0, -40, 0], target=dict(ref=GATE, form_type=24))
    walk = skills._GateWalk(s, EXIT)
    assert walk.in_front(s.cur, [0, 150, 0]) and not walk.in_front(s.cur, [0, -300, 0])
    assert walk.attempt(s.cur, [0, 150, 0], 3) is not None and s.inputs.count("open_gate") == 1
    assert not walk.in_front(s.cur, [0, 150, 0])  # once


def test_a_cage_that_opens_to_the_hand_is_used_once_by_who_is_stuck_at_it():
    # batch1_good_221 and 222 pushed at the cage they arrive in, and used it in neither session
    s = Hall()
    s.cur.update(pos=[0, -40, 0], target=dict(ref=CAGE, form_type=21))
    s.levers = levers.Levers({}, {}, by_hand=frozenset({CAGE}))
    walk = skills._GateWalk(s, EXIT)
    assert walk.attempt(s.cur, [0, 150, 0], 3) is None  # she walks still
    assert walk.attempt(s.cur, [0, 150, 0], 4, blocked=True) is not None
    s.cur.update(target=dict(ref=CAGE, form_type=21))
    assert walk.attempt(s.cur, [0, 150, 0], 5, blocked=True) is None  # used again it would shut
    assert s.inputs.count("open_gate") == 1 and walk.events[-1]["outcome"] == "opened"
    s.levers = levers.Levers({}, {})
    assert skills._GateWalk(s, EXIT).attempt(s.cur, [0, 150, 0], 3, blocked=True) is None


def test_she_watches_the_door_open_instead_of_standing_there_blind(monkeypatch):
    s, real = Hall(), Hall.step
    s.cur["nearby"][0].update(mid=[0, 60, 60], rad=190, open_state=3)
    s.cur.update(pos=[0, -40, 0], target=dict(ref=GATE, form_type=24))
    states = iter([2, 2, 2, 1])

    def step(tf, kind):
        after = real(s, tf, kind)
        after["frames_run"] = tf.frames
        after["nearby"] = [dict(after["nearby"][0], open_state=next(states)), *after["nearby"][1:]]
        return after

    s.step = step
    walk = skills._GateWalk(s, EXIT)
    after = walk.attempt(s.cur, [0, 150, 0], 3)
    looks = skills.DOOR_LOOK
    assert after["frames_run"] == looks and walk.waited == [3, 3 * looks] and s.inputs.count("open_gate") == 1
    # And no longer when an enemy comes up behind it.
    s = Hall()
    s.cur["nearby"][0].update(mid=[0, 60, 60], rad=190, open_state=3)
    s.cur.update(pos=[0, -40, 0], target=dict(ref=GATE, form_type=24))
    s.step, states = step, iter([2, 2, 2, 1])
    monkeypatch.setattr(skills.trip, "met", lambda session, obs: "FF00186E")
    walk = skills._GateWalk(s, EXIT)
    assert walk.attempt(s.cur, [0, 150, 0], 3) is not None and walk.waited == [0, 0]


@pytest.mark.parametrize("state,expected", [(1, "open"), (2, "open"), (3, "shut"), (4, "shut"), (0, None)])
def test_the_game_tells_whether_a_gate_is_open(state, expected):
    s = Hall()
    s.gate_known = {GATE: "shut" if expected == "open" else "open"}  # an old belief gives way
    s.cur["nearby"][0]["open_state"] = state
    assert skills.gate_state(s, GATE) == (expected or "open")
    if expected:
        assert skills.swing_note(s, GATE).startswith(expected)
    if expected == "open":
        walk = skills._GateWalk(s, EXIT)
        assert walk.attempt(s.cur, [0, 150, 0], 3) is None and "open_gate" not in s.inputs
    s.names_index.load_doors.add(GATE)
    assert skills.gate_state(s, GATE) is None


@pytest.mark.parametrize("reached", [True, False])
def test_out_of_the_corner_behind_an_open_door_she_shuts_it(monkeypatch, reached):
    s = Hall()
    s.gate_known, s.open = {GATE: "open"}, True
    s.cur["nearby"][0].update(pos=[0, 0, 60], mid=[0, 50, 60], rad=90, open_state=1)
    s.cur.update(pos=[25, 30, 0], target=None)

    def aim(session, ref, obs, steps, frames, done):
        session.cur["target"] = dict(ref=ref, form_type=24) if reached else None
        return done("arrived" if reached else "arrived_no_target", steps=2, frames=20)

    monkeypatch.setattr(skills, "_aim", aim)
    walk = skills._GateWalk(s, EXIT)
    walk.tried.add(GATE)  # opened on this very walk
    assert walk.attempt(s.cur, [-150, 40, 0], 3) is not None
    if reached:
        assert s.inputs.count("open_gate") == 1 and not s.open and s.gate_known[GATE] == "shut"
        assert walk.waited == [2, 20] and GATE not in walk.tried and walk.events[-1]["outcome"] == "shut"
    else:
        assert "open_gate" not in s.inputs and walk.events[-1]["outcome"] == "out_of_reach"
    s.cur["target"] = None
    assert walk.attempt(s.cur, [-150, 40, 0], 9) is None  # once


@pytest.mark.parametrize("blocked, foe, shuts", [
    (True, None, True), (False, None, False),  # it only stands beside the way
    (True, 560, True), (True, 100, False)])  # one who shoots from afar is no reason to stay there
def test_the_wing_of_a_gate_that_holds_her_up_is_shut(monkeypatch, blocked, foe, shuts):
    """AI-667: the game drew the middle of both wings, so nothing told her that this one was in the way."""
    s = Hall()
    s.gate_known, s.open = {GATE: "open"}, True
    s.cur["nearby"][0].update(pos=[0, 0, 60], mid=[0, -46, 60], rad=170, open_state=1)
    s.cur.update(pos=[-99, -32, 0], target=dict(ref=GATE, form_type=24))
    if foe:
        s.cur["nearby"].append(dict(ref="0xFF00334F", ft=36, dead=0, hostile=1, pos=[-99, foe, 0]))
    monkeypatch.setattr(skills, "_aim", lambda session, ref, obs, steps, frames, done: done("arrived"))
    walk = skills._GateWalk(s, EXIT)
    walk.tried.add(GATE)
    out = walk.attempt(s.cur, [100, 500, 0], 3, blocked=blocked)
    assert (out is not None) is shuts is (s.inputs.count("open_gate") == 1)


@pytest.mark.parametrize("pos,aim,lines_up", [
    ([192, 401], [900, -210], True), ([105, 392], [900, -210], False),  # beside its middle, and before it
    ([192, 401], [900, 800], False), ([192, 240], [900, -210], False)])  # not through it, and behind it
def test_beside_an_open_gate_she_goes_before_its_middle_first(monkeypatch, pos, aim, lines_up):
    """batch1_good_043 at the gate of the Arcane University, its numbers less (38000, 48000) (AI-842)."""
    s = Hall()
    s.gate_known, s.open, s._doorways = {GATE: "open"}, True, {GATE: [146, 323, 170]}
    s.cur["nearby"][0].update(pos=[146, 323, 242], mid=[171, 281, 170], rad=252, open_state=1)
    s.cur.update(pos=[*pos, 0], target=dict(ref=GATE, form_type=24))
    monkeypatch.setattr(skills, "_aim", lambda session, ref, obs, steps, frames, done: done("arrived"))
    walk = skills._GateWalk(s, EXIT)
    walk.tried.add(GATE)
    out = walk.attempt(s.cur, [*aim, 0], 3, blocked=True)
    assert (out is s.cur and "open_gate" not in s.inputs) is lines_up
    if lines_up:
        assert [[round(v) for v in p] for p in walk.realign] == [[105, 392, 0], [187, 254, 0]]
        walk.realign = []
        assert walk.attempt(s.cur, [*aim, 0], 9, blocked=True) is not None  # that did not help: shut it
        assert "open_gate" in s.inputs


@pytest.mark.parametrize("pos,mid,way", [
    ([278, 329], [171, 281], [[314, 269], [214, 209], [105, 392]]),  # beside a wing: back past its end first
    ([210, 310], [171, 281], [[187, 254], [105, 392]]),  # between the two
    ([165, 300], [171, 281], []),  # in the middle already
    ([290, 300], [98, 367], [])])  # the way does not lead through it
def test_a_wing_that_swung_toward_her_is_passed_at_its_free_end(monkeypatch, pos, mid, way):
    """batch1_good_234 at the same gate, from the other side: pushed at the wing, shut it, opened it again."""
    s = Hall()
    s.gate_known, s.open, s._doorways = {GATE: "open"}, True, {GATE: [146, 323, 170]}
    s.cur["nearby"][0].update(pos=[146, 323, 242], mid=[*mid, 170], rad=252, open_state=1)
    s.cur.update(pos=[*pos, 0], target=dict(ref=GATE, form_type=24))
    found = skills._GateWalk(s, EXIT)._in_line(GATE, s.cur, [196, 503, 0] if mid[0] > 146 else [320, 200, 0])
    assert [[round(v) for v in p[:2]] for p in found] == way


def test_a_box_that_comes_up_ends_the_aiming():
    s = Hall()
    s.cur["target"] = None

    def step(tf, kind):
        s.inputs.append(kind)
        s.cur = {**s.cur, "mode": 2, "frames_run": 5}
        return s.cur

    s.step = step
    out = skills._aim(s, GATE, s.cur, 0, 0, lambda outcome, **more: {"outcome": outcome, **more})
    assert out["outcome"] == "menu_opened" and s.inputs == ["aim"] and out["frames"] == 5


def test_a_wall_before_the_thing_sends_her_to_the_door(monkeypatch):
    """`arrived_no_target` did not ask for the doors, and `stuck` did (AI-821)."""
    s = _arena(200, lambda *a, **k: [], monkeypatch)
    s.cur["cflags"] = 1
    monkeypatch.setattr(skills, "_behind_the_wall", lambda *a: {"via_ref": "00000F95", "door_chain": []})
    s.stuck_targets = {}
    out = skills.go_to(s, EXIT)
    assert (out["outcome"], out["via_ref"]) == ("wrong_floor", "00000F95") and not s.stuck_targets


def _refusing(monkeypatch, answers=1, opens=False):
    """A gate that brings up a message when it is used, and stays shut."""
    from vibqa.play import care

    s = Hall()
    s.cur["nearby"][0].update(pos=[0, 60, 0], mid=[0, 60, 60], rad=190, open_state=3)
    s.cur.update(pos=[0, -40, 0], target=dict(ref=GATE, form_type=24), game_hour=10.0)

    def step(tf, kind, real=s.step):
        after = real(tf, kind)
        if kind == "open_gate":
            after["mode"] = 2
            after["nearby"] = [dict(after["nearby"][0], open_state=2 if opens else 3), *after["nearby"][1:]]
        return after

    def close(session):
        if answers != 1:
            return 0  # a question, which is not for the walk to answer
        session.cur["mode"] = 1
        return 1

    s.step = step
    monkeypatch.setattr(care, "_close_message", close)
    return s


def test_a_gate_that_answers_with_a_message_has_refused(monkeypatch):
    """AI-841: "No matter how hard you try, the gate will not move." 21 walks went to it again."""
    s = _refusing(monkeypatch)
    walk = skills._GateWalk(s, EXIT)
    after = walk.attempt(s.cur, [0, 150, 0], 3)
    assert walk.events[-1]["outcome"] == "refused" and after["mode"] == 1
    assert GATE in door_memory(s).refused and s.inputs.count("open_gate") == 1
    # The next walk does not try it.
    again = skills._GateWalk(s, EXIT)
    assert again.attempt(s.cur, [0, 150, 0], 3) is s.cur
    assert again.events[-1]["outcome"] == "refused" and s.inputs.count("open_gate") == 1
    # Once it stands open, that is over.
    s.cur["nearby"] = [dict(s.cur["nearby"][0], open_state=1), *s.cur["nearby"][1:]]
    assert not skills._turned_away(s, GATE) and not door_memory(s).refused


def test_routes_go_round_a_gate_that_refused(monkeypatch):
    s = _refusing(monkeypatch)
    skills._GateWalk(s, EXIT).attempt(s.cur, [0, 150, 0], 3)
    asked = []
    grid = SimpleNamespace(detour=lambda here, goal, avoid, gates: asked.append(gates) or [[1.0, 2.0, 3.0]],
                           route=lambda here, goal, **kw: [goal])
    s.new_game = True

    def goes_round(goal):
        return near.path(s, grid, s.cur, goal, shut=skills.shut_gates(s)).round

    assert goes_round([0, 900, 0]) == {GATE} and [g[:2] for g in asked[0]] == [[0, 60]]
    assert not goes_round([0, -900, 0])  # on this side of it
    later = door_memory(s).refused[GATE][2] + skills.REFUSED_FOR
    monkeypatch.setattr(loot, "_hours", lambda session: later)
    assert not goes_round([0, 900, 0])  # she may be let in by now


@pytest.mark.parametrize("how", [dict(answers=2), dict(opens=True)])
def test_a_question_or_a_gate_that_moves_is_no_refusal(monkeypatch, how):
    s = _refusing(monkeypatch, **how)
    walk = skills._GateWalk(s, EXIT)
    walk.attempt(s.cur, [0, 150, 0], 3)
    assert walk.events[-1]["outcome"] != "refused" and not door_memory(s).refused


@pytest.mark.parametrize("state, own, locked, opened", [
    (3, EXIT, False, True), (1, EXIT, False, False), (3, GATE, False, False), (3, EXIT, True, False)])
def test_a_shut_door_that_the_floors_lead_through_is_opened_once(monkeypatch, state, own, locked, opened):
    """The crawlspace door of Baenlin's House: her way over the floor ended 29 units before its middle."""
    s, used = Hall(), []
    row = dict(ref=GATE, ft=24, pos=[0, 40, 90], mid=[0, 29, 60], rad=90.0, open_state=state)
    s.cur.update(nearby=[row], target=None)
    s.gate_known = {}

    def open_door(session, ref):
        used.append(ref)
        row["open_state"] = 1
        return {"outcome": "opened", "steps": 2, "frames": 40}

    monkeypatch.setattr(skills, "open_door", open_door)
    monkeypatch.setattr(skills, "seen_locked", lambda *a: locked)
    walk = skills._GateWalk(s, own)
    assert walk.opens([0, 24, 0]) is opened and used == [GATE] * opened
    assert walk.waited == ([2, 40] if opened else [0, 0])
    row["open_state"] = 3
    assert walk.opens([0, 24, 0]) is (state == 1)  # once on one walk
    assert not skills._GateWalk(s, own, enabled=False).opens([0, 24, 0])


def test_after_a_door_has_opened_a_place_may_be_tried_again():
    s = Hall()
    walks = world_memory(s)
    walks.footings += [("09", [0, 0, 0]), ("10", [0, 0, 0])]
    walks.held_up += [(3, "09", [0, 5, 0])]
    walks.strayed += [("09", [0, 0, 0])]
    s.stuck_targets, s.stuck_where = {EXIT: 4}, {EXIT: []}
    skills.place_changed(s, s.cur)
    assert walks.footings == [("10", [0, 0, 0])] and not walks.held_up and not walks.strayed
    assert not s.stuck_targets
