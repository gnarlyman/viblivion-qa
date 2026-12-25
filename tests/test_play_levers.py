"""AI-382: which lever opens the gate across the way, and enemies who have not noticed the player."""

from collections import Counter
from types import SimpleNamespace

import pytest

from vibqa.play import foes, levers, navgrid, skills, tracker, trip
from vibqa.play import protocol as P

# A hall of nine points along x, 200 apart. The gate closes the fifth.
POINTS = [(200.0 * i, 0.0, 0.0) for i in range(9)]
GATE = "00000F00"
NEAR, FAR = levers.Switch("00000A01", "Pull Lever", (420.0, 60.0, 90.0)), levers.Switch(
    "00000A02", "Push Block", (1400.0, 60.0, 90.0))
GOAL = [1600.0, 0.0, 0.0]


def _gate(*switches):
    return levers.Gate(GATE, "Iron Gate", 1, (POINTS[4],), switches)


class _Hall:
    """She walks until the gate stops her. A lever works it when it is under the crosshair."""

    new_game, seq, opt = True, 0, SimpleNamespace(senses=3)

    def __init__(self, *switches, x=0.0, ring=False):
        gate = _gate(*switches)
        adj = [[j for j in (i - 1, i + 1) if 0 <= j < 9] for i in range(9)]
        if ring:  # a way round
            adj[0].append(8)
            adj[8].append(0)
        grid = navgrid.NavGrid(pts=list(POINTS), adj=adj, z_tol=navgrid.START_Z_TOL)
        self.nav = SimpleNamespace(for_cell=lambda cell: grid)
        self.levers = levers.Levers({1: (gate,)}, {s.ref: (gate,) for s in switches})
        self._stash, self.world, self.open, self.walks = {"hours": 5.0}, None, False, []
        self.cur = {"mode": 1, "cflags": 1, "cell_id": "0x00000001", "pos": [x, 0.0, 0.0], "hp": 100.0,
                    "world_frame": 0, "possessions": {"max_hp": 100.0}, "nearby": []}

    def step(self, tf, kind):
        before, text = self.cur, tf.text()
        if "0x39" in text and skills._target_ref(before) in self.levers.works:
            self.open = not self.open
        self.cur = {**before, "frames_run": tf.frames, "world_frame": before["world_frame"] + tf.frames}
        levers.observe(self, before, text)
        return self.cur

    def walk(self, ref=None):
        """To a lever, or as far as one gets towards GOAL."""
        self.walks.append(ref)
        spot = next((s.pos for g in self.levers.cells[1] for s in g.switches if s.ref == ref), GOAL)
        at = [spot[0], 0.0, 0.0] if self.open or spot[0] < 800 else [740.0, 0.0, 0.0]
        self.cur = {**self.cur, "pos": at, "world_frame": self.cur["world_frame"] + 300,
                    "target": {"ref": f"0x{ref}"} if ref else None}
        return {"outcome": "arrived" if at[0] == spot[0] else "stuck", "steps": 30, "frames": 300}

    def go(self):
        return trip.run(self, self.walk, lambda: GOAL)


@pytest.fixture(autouse=True)
def _walks(monkeypatch):
    monkeypatch.setattr(skills, "_go_to", lambda session, ref, **_: session.walk(ref))


def test_she_pulls_the_lever_on_her_side_and_walks_on():
    hall = _Hall(FAR, NEAR)
    out = hall.go()
    assert out["outcome"] == "arrived" and hall.walks == [None, NEAR.ref, None]
    assert out["went_on_after"] == [f"Pull Lever {NEAR.ref} opened Iron Gate"]
    assert levers.is_open(hall, hall.levers.cells[1][0]) is True and hall.go()["outcome"] == "arrived"


def test_a_drawbridge_is_lowered_before_she_steps_on_it():
    # shara_after_044 and 045 fell off the edge before the one in Fangs of the Serpent. Its handle stood
    # beside their way. The first fall had put the bridge out of all later plans.
    hall = _Hall(NEAR)
    bridge = hall.levers.cells[1][0]._replace(name="Drawbridge", hole=True)
    hall.levers = levers.Levers({1: (bridge,)}, {NEAR.ref: (bridge,)})
    hall.fall_spots = {"0x00000001": [[740.0, 0.0, 0.0], [0.0, 0.0, 0.0]], "0x00000002": [[740.0, 0.0, 0.0]]}
    out = hall.go()
    assert out["outcome"] == "arrived" and hall.walks == [NEAR.ref, None]
    assert hall.cur["world_frame"] >= 600 + levers.LOWER * P.SHIM_FPS / 1000  # it takes its time
    assert hall.fall_spots == {"0x00000001": [[0.0, 0.0, 0.0]], "0x00000002": [[740.0, 0.0, 0.0]]}
    hall = _Hall()  # nothing is known that would lower it: she has to see for herself
    hall.levers = levers.Levers({1: (bridge._replace(switches=()),)}, {})
    hall.go()
    assert hall.walks == [None]


def test_a_lever_behind_the_gate_is_named_and_the_next_walk_does_not_try_again():
    # Fort Blueblood: the lever hung 200 units behind the bars.
    hall = _Hall(FAR)
    out = hall.go()
    assert (out["outcome"], out["blocked_by"]) == (levers.SHUT, GATE) and hall.walks == [None]
    assert f"Push Block {FAR.ref} opens it" in out["hint"] and "survey doors" in out["hint"]
    assert hall.go()["outcome"] == levers.SHUT and hall.walks == [None]
    hall._stash["hours"] += levers.HOURS
    hall.go()
    assert hall.walks == [None, None]  # after three days the place is as it was, whatever she did


def test_a_gate_is_not_blamed_for_everything():
    hall = _Hall(NEAR, ring=True)
    assert levers.across(hall, GOAL) is None  # there is a way round
    hall = _Hall(NEAR)
    assert levers.across(hall, [600.0, 0.0, 0.0]) is None and levers.across(hall, GOAL).ref == GATE
    assert levers.met(hall, {"outcome": "stuck"}, GOAL) is None  # stuck, but far from the gate
    hall.cur["pos"] = [700.0, 0.0, 0.0]
    assert levers.met(hall, {"outcome": "timeout"}, GOAL) is None
    assert levers.met(hall, {"outcome": "stuck"}, GOAL).ref == GATE


def test_a_lever_that_does_not_help_is_pulled_once_on_a_trip():
    hall = _Hall(NEAR)
    hall.step = lambda tf, kind: hall.cur  # nothing happens
    out = hall.go()
    assert out["outcome"] == "stuck" and hall.walks == [None, NEAR.ref, None]


def test_an_enemy_on_the_way_to_the_lever_ends_the_trip(monkeypatch):
    hall = _Hall(NEAR)
    met = {"outcome": "hostile_near", "steps": 1, "frames": 9}
    monkeypatch.setattr(skills, "_go_to", lambda *a, **k: met)
    assert hall.go()["outcome"] == "hostile_near"


def test_what_is_in_sight_says_what_it_is_for():
    hall = _Hall(NEAR)
    assert levers.row_note(hall, NEAR.ref) == {"opens": "Iron Gate"}
    assert levers.row_note(hall, GATE) == {"opened_by": f"Pull Lever {NEAR.ref}"}
    assert f"Pull Lever {NEAR.ref} opens it" in levers.told(hall)
    hall.go()
    assert levers.row_note(hall, NEAR.ref) == {"opens": "Iron Gate", "used": True}
    assert levers.row_note(hall, GATE) == {} and levers.told(hall) == ""
    assert levers.told(_Hall(FAR)) == "" and levers.row_note(SimpleNamespace(), GATE) == {}


def _person(base, x, **more):
    return dict(ref=f"0xFF{int(x):06X}", base=base, ft=35, pos=[x, 0.0, 0.0], dead=0, hostile=0, **more)


def test_a_bandit_who_has_not_noticed_her_is_an_enemy_all_the_same():
    # Telepe: "hostile: false" at 1,555 units, and nothing at all at 2,500, so she left again.
    hall = _Hall()
    hall.enemies, hall.name_of = frozenset({"000908AF"}), lambda ref, base: "Black Bow Bandit"
    hall.cur["nearby"] = [_person("0x000908AF", 2500.0), _person("0x00034E76", 300.0),
                          _person("0x000908AF", 2900.0), {**_person("0x000908AF", 200.0), "dead": 1}]
    hall.cur["rot"] = [0.0, 0.0]
    foes.mark(hall, hall.cur)
    assert [round(r["dist"]) for r in foes.alive(hall)] == [2500, 2900]
    rows = {r["dist"]: r.get("enemy") for r in P.nearby_of(hall.cur, hall.name_of)}
    assert rows == {200: None, 300: None, 2500: "has not noticed you", 2900: "has not noticed you"}
    hall.lairs = {1: Counter(Bandit=2)}
    hall.world = SimpleNamespace(_edges={})
    text = tracker._site(hall)
    assert "2 alive in this part. The nearest is a Black Bow Bandit, FF0009C4, 2500 units away" in text


def _bridge(hall):
    bridge = hall.levers.cells[1][0]._replace(name="Drawbridge", hole=True)
    hall.levers = levers.Levers({1: (bridge,)}, {NEAR.ref: (bridge,)})
    return bridge


def test_a_drawbridge_she_lowered_herself_has_time_to_come_down():
    # shara_after_046 used the handle, set out 3 seconds later and walked off the edge once more.
    hall = _Hall(NEAR)
    _bridge(hall)
    hall.walk(NEAR.ref)
    hall.step(P.compile_action({"type": "activate"}, 0), "play")
    used = hall.cur["world_frame"]
    hall.cur["world_frame"] += 60
    assert hall.go()["outcome"] == "arrived" and hall.walks == [NEAR.ref, None]
    assert hall.cur["world_frame"] - 300 - used == pytest.approx(levers.LOWER * P.SHIM_FPS / 1000, abs=60)
    before = hall.cur["world_frame"]
    hall.cur["pos"] = [0.0, 0.0, 0.0]
    hall.go()
    assert hall.cur["world_frame"] == before + 300  # it is down by now


def test_a_walk_to_the_handle_that_ended_early_is_not_called_out_of_reach(monkeypatch):
    hall = _Hall(NEAR)
    _bridge(hall)
    monkeypatch.setattr(skills, "_go_to", lambda *a, **k: {"outcome": "hazard_near", "steps": 1, "frames": 9})
    out = hall.go()
    assert out["outcome"] == levers.SHUT and out["hint"].endswith("go_to that ref and activate it.")
    assert "out of reach" not in out["hint"] and NEAR.ref in out["hint"]


def test_traps_on_the_way_to_a_lever_are_walked_past(monkeypatch):
    # Three dart traps along the hall to the handle ended three walks, and with them the trip.
    hall, asked = _Hall(NEAR), []
    _bridge(hall)

    def walk(session, ref, **_):
        asked.append(trip.past(session, session.cur, {"name": "Dart Trap"}))
        return session.walk(ref)

    monkeypatch.setattr(skills, "_go_to", walk)
    assert hall.go()["outcome"] == "arrived" and asked == [True]
