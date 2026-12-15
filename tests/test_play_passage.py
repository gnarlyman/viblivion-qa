"""Different door types, interrupted walks and an actual two-way toggle, without quest data."""

from types import SimpleNamespace

import pytest

from vibqa.play import passage, skills, vision

EXIT, GATE = "000000A1", "000000B2"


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
    assert skills.waypoint_passed([120, 23, 0], [list(p) for p in pts[3:]], interior=False)
    assert skills.waypoint_passed([245, 90, 0], [list(p) for p in pts[2:]], interior=True)
    # A sparse route can still join a high link if no level alternative connects.
    grid.adj = [[1], [0], [], [4], [3, 5], [4]]
    assert list(pts[3]) in grid.route([0, 0, 0], [-100, 90, 230], off_factor=6)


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
