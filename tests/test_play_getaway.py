"""`retreat` turns round and runs: through a door, or along the paths (AI-1083)."""

from types import SimpleNamespace

import pytest

from vibqa.play import duel, getaway, reach, skills
from vibqa.play.combat.memory import combat_memory

FOE, OTHER, DOOR = "000000A1", "000000A2", "000000D1"


def _scene(foes, here=(0.0, 0.0, 0.0), hp=200.0, cell="0x1"):
    return {"mode": 1, "cell_id": cell, "cflags": 1, "pos": list(here), "rot": [0.0, 0.0], "hp": hp,
            "nearby": [{"ref": f"0x{ref}", "base": "0x00000111", "ft": 36, "pos": [float(v) for v in at],
                        "hostile": 1, "dead": 0, "hp": 100.0} for ref, at in foes]}


def _line(*xs, side=()):
    """Paths along x, and with `side` a branch off the first point along y."""
    pts = [[float(x), 0.0, 0.0] for x in xs] + [[0.0, float(y), 0.0] for y in side]
    adj = {i: set() for i in range(len(pts))}
    for a, b in [(i, i + 1) for i in range(len(xs) - 1)] + [
            (len(xs) + k - 1 if k else xs.index(0), len(xs) + k) for k in range(len(side))]:
        adj[a].add(b)
        adj[b].add(a)
    return SimpleNamespace(pts=pts, adj=adj)


@pytest.fixture
def stage(monkeypatch):
    """A session whose walks end where they should, with whatever scene comes `after` each."""
    def make(obs, grid=None, door=None, after=()):
        s, scenes = SimpleNamespace(cur=obs, name_of=lambda ref, base: "Ogre", walks=[]), list(after)

        def go(session, goal):
            assert session._past_enemies and session._running_from  # no enemy behind her stops it
            s.walks.append(goal)
            s.cur = scenes.pop(0)
            return {"outcome": "arrived", "steps": 3, "frames": 90}

        monkeypatch.setattr(skills, "travel", go)
        monkeypatch.setattr(skills, "nav_for", lambda session, obs: grid)
        rows = [{"ref": DOOR, "pos": [float(v) for v in door]}] if door else []
        monkeypatch.setattr(duel, "escape_door", lambda session, obs, fits: next(
            (row["ref"] for row in rows if fits(row)), None))
        return s
    return make


def test_she_runs_to_the_point_farthest_from_them_and_never_past_them(stage):
    s = stage(_scene([(FOE, (300, 0, 0))]), _line(-1800, -900, 0, 900, 1800, 3600),
              after=[_scene([(FOE, (300, 0, 0))], here=(-1800, 0, 0))])
    out = getaway.away(s, FOE)
    assert s.walks == [[-1800.0, 0.0, 0.0]]
    assert out["outcome"] == "escaped" and out["steps"] == 3 and out["frames"] == 90


def test_the_nearest_point_on_their_side_does_not_shut_her_in(stage):
    s = stage(_scene([(FOE, (150, 0, 0))]), _line(-1500, -700, 120, 900),
              after=[_scene([], here=(-1500, 0, 0))])
    assert getaway.away(s, FOE)["outcome"] == "escaped" and s.walks == [[-1500.0, 0.0, 0.0]]


def test_an_enemy_beside_her_walks_the_winding_path_as_well(stage):
    grid = _line(0, side=(400, 800, 1200, 1600))
    for i, pt in enumerate(grid.pts):  # from side to side, half as long again as the straight line
        pt[0] = 200.0 * (i % 2)
    s = stage(_scene([(FOE, (0, -60, 0))]), grid, after=[_scene([], here=grid.pts[-1])])
    assert getaway.away(s, FOE)["outcome"] == "escaped" and s.walks == [grid.pts[-1]]


def test_past_one_beside_her_where_that_is_the_only_way(stage):
    s = stage(_scene([(FOE, (120, 0, 0))]), _line(0, 900, 1800), after=[_scene([], here=(1800, 0, 0))])
    assert getaway.away(s, FOE)["outcome"] == "escaped" and s.walks == [[1800.0, 0.0, 0.0]]
    s = stage(_scene([(FOE, (700, 0, 0))]), _line(0, 900, 1800))
    assert getaway.away(s, FOE)["outcome"] == "blocked"  # that one is no step ahead: it bars the way


def test_from_enemies_far_off_she_does_not_run_into_the_next_ones(stage):
    s = stage(_scene([(FOE, (1800, 0, 0))]), _line(-1800, 0, 1800))
    assert getaway.away(s, FOE)["outcome"] == "escaped" and not s.walks


def test_where_she_has_been_comes_before_where_nobody_has_looked(stage):
    """vanilla_new_evil_067 ran from three of the dead to two more in a part of the cave she had not seen."""
    foes, grid = [(FOE, (0, 300, 0))], _line(-3600, -1800, 0, 1800)
    for trail, goal in (
            ([("0x1", [1700.0, 0.0, 0.0])], 1800.0), ([("0x2", [1700.0, 0.0, 0.0])], -3600.0), ([], -3600.0),
            ([("0x1", [100.0, 0.0, 0.0])], -3600.0)):  # there they are still upon her
        s = stage(_scene(foes), grid, after=[_scene([], here=(goal, 0, 0))])
        s._trail = trail
        assert getaway.away(s, FOE)["outcome"] == "escaped" and s.walks == [[goal, 0.0, 0.0]], trail


def test_whoever_keeps_up_is_not_shaken_off_by_running_on(stage):
    near = [_scene([(FOE, (x + 200, 0, 0))], here=(x, 0, 0)) for x in (-1800, -3600, -5400)]
    s = stage(_scene([(FOE, (300, 0, 0))]), _line(-7200, -5400, -3600, -1800, 0, 900), after=near)
    out = getaway.away(s, FOE)
    assert out["outcome"] == "danger" and out["hint"] == getaway.KEEPS_UP and len(s.walks) <= getaway.LEGS


def test_a_run_that_costs_too_much_is_over(stage):
    s = stage(_scene([(FOE, (300, 0, 0))]), _line(-1800, 0),
              after=[_scene([(FOE, (-1600, 0, 0))], here=(-1800, 0, 0), hp=140.0)])
    out = getaway.away(s, FOE)
    assert out["outcome"] == "danger" and len(s.walks) == 1


def test_between_two_of_them_she_takes_the_side_way_or_stays(stage):
    foes = [(FOE, (300, 0, 0)), (OTHER, (-300, 0, 0))]
    s = stage(_scene(foes), _line(-1800, 0, 1800, side=(900, 1800)),
              after=[_scene(foes, here=(0, 1800, 0))])
    assert getaway.away(s, FOE)["outcome"] == "escaped" and s.walks == [[0.0, 1800.0, 0.0]]
    s = stage(_scene(foes), _line(-1800, 0, 1800))
    out = getaway.away(s, FOE)
    assert out["outcome"] == "blocked" and out["hint"] == getaway.NO_WAY and not s.walks


@pytest.mark.parametrize("door, taken", [((-800, 0, 0), True), ((800, 0, 0), False)])
def test_a_door_that_she_reaches_first_is_better_than_any_run(monkeypatch, stage, door, taken):
    s = stage(_scene([(FOE, (300, 0, 0)), (OTHER, (600, 0, 0))]), _line(-1800, 0), door=door,
              after=[_scene([], here=(-1800, 0, 0))])
    gone = []

    def through(session, by, *, ref, chased):
        gone.append(by)
        session.cur = _scene([(OTHER, (200, 0, 0))], cell="0x2")
        return {"outcome": "pulled", "first": OTHER, "steps": 5, "frames": 200}

    monkeypatch.setattr(duel, "escape", through)
    out = getaway.away(s, FOE)
    assert bool(gone) == taken and bool(s.walks) != taken
    if taken:
        assert out["outcome"] == "danger" and out["followed_by"] == OTHER and "Ogre alone" in out["hint"]
        assert OTHER in combat_memory(s).door_followers and FOE in combat_memory(s).left_at
        # It comes through doors: the next one is no help against it.
        s.cur = _scene([(OTHER, (300, 0, 0))], cell="0x2")
        assert getaway._door(s, s.cur, getaway._after_her(s.cur, OTHER)) is None


def test_whoever_was_behind_the_door_before_did_not_follow(monkeypatch, stage):
    s = stage(_scene([(FOE, (300, 0, 0))]), door=(-800, 0, 0))

    def through(session, by, *, ref, chased):
        session.cur = _scene([(OTHER, (200, 0, 0))], cell="0x2")
        return {"outcome": "pulled", "first": OTHER, "steps": 5, "frames": 200}

    monkeypatch.setattr(duel, "escape", through)
    out = getaway.away(s, FOE)
    assert out["outcome"] == "danger" and "followed_by" not in out and "on this side" in out["hint"]
    assert not combat_memory(s).door_followers


def test_the_note_counts_the_others_on_this_side(monkeypatch, stage):
    s = stage(_scene([(FOE, (300, 0, 0))]), door=(-800, 0, 0))

    def through(session, by, *, ref, chased):
        session.cur = _scene([(FOE, (200, 0, 0)), (OTHER, (400, 0, 0)), ("A3", (9000, 0, 0))], cell="0x2")
        return {"outcome": "pulled", "first": FOE, "steps": 5, "frames": 200}

    monkeypatch.setattr(duel, "escape", through)
    assert "1 more are on this side" in getaway.away(s, FOE)["hint"]


def _behind(monkeypatch, *, follows, later=0, waits=True):
    """She has walked out of room 1 with enemies about, and stands in room 2 beside the door back."""
    s = SimpleNamespace(names_index=SimpleNamespace(load_doors={DOOR}), world=SimpleNamespace(
        door_destination=lambda ref: "00000001", space_of=lambda cell: (0, int(cell, 16))))
    monkeypatch.setattr(skills, "refuge", lambda *_: True)
    monkeypatch.setattr(skills, "shut_to_her", lambda *_: False)
    monkeypatch.setattr(duel, "_same_floor", lambda *_, **__: True)
    s.cur = {**_scene([(FOE, (300, 0, 0)), *([(OTHER, (600, 0, 0))] if waits else [])]), "world_frame": 1000}
    reach.observe(s, s.cur)
    s.cur = {**_scene([(FOE, (200, 0, 0))] if follows else [], cell="0x2"), "world_frame": 1100}
    reach.observe(s, s.cur)
    s.cur = {**s.cur, "world_frame": 1100 + later}
    s.cur["nearby"].append({"ref": f"0x{DOOR}", "base": "0x1", "ft": 24, "pos": [-100.0, 0.0, 0.0]})
    return s


@pytest.mark.parametrize(("how", "door"), [
    ({"follows": True}, None), ({"follows": False}, None),
    ({"follows": True, "waits": False}, DOOR),  # nobody is left behind it
    ({"follows": False, "later": duel.LEFT_THERE}, DOOR)])
def test_she_does_not_flee_back_to_those_she_has_just_left(monkeypatch, how, door):
    """vanilla_new_good_056 fled from one of the dead straight back to five of them (AI-1202)."""
    s = _behind(monkeypatch, **how)
    assert duel.escape_door(s, s.cur) == door
    if how["follows"]:
        assert duel._followed(s, s.cur, FOE)  # no door shakes it off, whichever way she came through


def test_without_known_paths_she_backs_off_as_before(monkeypatch, stage):
    s = stage(_scene([(FOE, (300, 0, 0))]))
    backwards = {"outcome": "retreated", "steps": 4, "frames": 9}
    monkeypatch.setattr(skills, "retreat", lambda session, ref: backwards)
    assert getaway.away(s, FOE) == backwards
    assert getaway.away(s, OTHER)["outcome"] == "lost"


def test_the_flight_is_over_once_she_stands(stage):
    s = stage(_scene([(FOE, (300, 0, 0))]), _line(-1800, 0), after=[_scene([], here=(-1800, 0, 0))])
    getaway.away(s, FOE)
    assert not s._running_from and not s._past_enemies
