"""AI-588: the gates that shut the yards round an Oblivion keep, and the switches up in the towers."""

import math
import pickle
from types import SimpleNamespace

import pytest
from test_play_onward import player, quiet, seen  # noqa: F401
from test_play_onward import world as at

from vibqa.play import floorroute, levers, navgrid, onward, vision
from vibqa.play import world as W
from vibqa.play.nav import ask

TAMRIEL, PLANE = 0x3C, 0x99
FIELD, YARD, TOWER, KEEP = 0x01, 0x10, 0x20, 0x30
TOWER_DOOR, KEEP_DOOR = 0xA1, 0xB1
CONTROL = levers.Switch("00000A0A", "Gate Control", (400.0, 0.0, 90.0), TOWER)
# It stands across the way along x, with its walls along y.
WALL = levers.Gate("00000F00", "War Gate", PLANE, ((0.0, 0.0, 0.0),), (CONTROL,), facing=math.pi / 2)
WEST, EAST, STONE = [-900.0, 0.0, 0.0], [900.0, 0.0, 0.0], [400.0, 0.0, 0.0]


def _atlas():
    """A yard before the gate with a tower, and one behind it with the keep."""
    cells = {FIELD: W._Cell("", TAMRIEL, (0, 0)), YARD: W._Cell("", PLANE, (0, 0)),
             TOWER: W._Cell("Tsunami", None, None), KEEP: W._Cell("The Keep", None, None),
             0x02: W._Cell("House", None, None)}

    def pair(out, x, room):
        return (W._Record(out, YARD, "DOOR", "Door", (x, 0.0, 0.0), out + 1),
                W._Record(out + 1, room, "DOOR", "Door", (0.0, 0.0, 0.0), out))

    return W.World(cells, {TAMRIEL: "Tamriel", PLANE: "Wastes of Oblivion"}, [
        W._Record(0x91, FIELD, "DOOR", "Door", (9.0, 9.0, 0.0), 0x92),
        W._Record(0x92, 0x02, "DOOR", "Door", (0.0, 0.0, 0.0), 0x91),
        W._Record(0xA0, FIELD, "DOOR", "Oblivion Gate", (0.0, 0.0, 0.0), leads=(PLANE,)),
        *pair(TOWER_DOOR, -1000.0, TOWER), *pair(KEEP_DOOR, 1000.0, KEEP),
        W._Record(0xE1, KEEP, "ACTI", "Sigil Stone", tuple(STONE))])


def _path(*points):
    return navgrid.NavGrid(list(points), [[j for j in (i - 1, i + 1) if 0 <= j < len(points)]
                                          for i in range(len(points))])


def _session(cell=YARD, pos=WEST, walls=(WALL,), **more):
    land = _path((-1000, 0, 0), (-300, 0, 0), (300, 0, 0), (1000, 0, 0))
    rooms = {room: _path((0, 0, 0), (400, 0, 0)) for room in (TOWER, KEEP)}
    nav = SimpleNamespace(for_cell=rooms.get, for_world={PLANE: land}.get)
    floorroute.gated(nav, walls)
    return SimpleNamespace(
        world=_atlas(), nav=nav, name_of=lambda *_: None, new_game=True, area_history=[f"{YARD:08X}"],
        quest_spots={}, quest_things={}, saved_stats={}, _stash={"hours": 5.0}, completed_quests=[],
        saved_journal=None, quest_catalog={},
        levers=levers.Levers({PLANE: walls}, {CONTROL.ref: walls} if walls else {}, walls=walls),
        cur={"cell_id": f"{cell:08X}", "pos": list(pos), "mode": 1, "nearby": [],
             "cflags": int(cell in (TOWER, KEEP))}, **more)


def _way(session, goal_cell=KEEP, goal=STONE):
    way = ask.way(session, session.cur, goal_cell, goal)
    return [int(step["ref"], 16) for step in ask.steps(session, way, session.cur["pos"])]


def test_the_way_through_a_shut_gate_begins_at_its_switch():
    # rt_shara_13 walked into three of them round one keep, and got stuck at each.
    control, inside = int(CONTROL.ref, 16), TOWER_DOOR + 1
    assert _way(_session()) == [TOWER_DOOR, control, inside, KEEP_DOOR]
    assert _way(_session(TOWER, [0.0, 0.0, 0.0])) == [control, inside, KEEP_DOOR]
    assert _way(_session(pos=EAST)) == [KEEP_DOOR]  # behind it already
    assert _way(_session(walls=())) == [KEEP_DOOR]


def test_an_opened_gate_stays_open():
    s = _session()
    for _ in range(2):  # unlike a lever, its switch does not shut it again
        levers.observe(s, {"mode": 1, "target": {"ref": f"0x{CONTROL.ref}"}}, "key_down 0x39")
        assert levers.stand_open(s) == {WALL.ref} and levers.needless(s, CONTROL.ref)
    assert _way(s) == [KEEP_DOOR] and not levers.opens(s, CONTROL.ref)


def test_the_paths_meet_in_the_gateway_while_it_stands_open():
    # The gate of the Tornado yard was open, and she walked straight at the door beyond it, over a ledge.
    s = _session()
    land = navgrid.NavGrid(  # the last two are the bridge above it
        [(-1000, 0, 0), (-300, 0, 0), (300, 0, 0), (1000, 0, 0), (0, -99, 2900), (0, 99, 2900)],
        [[1], [0], [3], [2], [5], [4]])
    s.nav.for_world = {PLANE: land}.get
    assert vision.skills.nav_for(s, s.cur) is land and land.adj[1] == [0]
    levers._note(s, WALL.ref, True)
    for _ in range(2):
        assert vision.skills.nav_for(s, s.cur).pts[6:] == [(0.0, 0.0, 0.0)] and land.adj[6] == [1, 2]
    assert [-300, 0, 300] == [round(p[0]) for p in land.route(WEST, EAST)][1:4] and _way(s) == [KEEP_DOOR]
    levers._note(s, WALL.ref, False)  # she has gone back to an earlier save
    assert vision.skills.nav_for(s, s.cur).adj == [[1], [0], [3], [2], [5], [4], []]
    assert _way(s)[0] == TOWER_DOOR


def test_a_stored_plane_still_has_its_gates_floors_and_crossings():
    # Only the first session after a change built the catalogs. The others read them back and knew no gate.
    plane, room = _path((-300, 0, 0), (300, 0, 0)), _path((0, 0, 0))
    nav = navgrid.NavGrid(interiors={TOWER: room}, exteriors={PLANE: plane})
    floorroute.gated(nav, (WALL,))
    floorroute.bridge(nav, _atlas())
    floorroute.cross(plane, [])
    floorroute.on_floors(room, "floors")
    nav, points = pickle.loads(pickle.dumps(nav)), len(plane.pts)
    floorroute.bridge(nav, _atlas())  # as every session does, and it adds nothing twice
    plane = nav.for_world(PLANE)
    assert floorroute.great_gates(nav) == floorroute.walls(plane) == (WALL,) and len(plane.pts) == points
    assert plane.facts["crossed"] == set() and nav.for_cell(TOWER).facts["floors"] == "floors"


@pytest.mark.parametrize("a, b, shut", [
    ((-300, 0, 0), (300, 0, 0), True), ((-300, 1200, 0), (300, 1200, 0), True),
    ((-300, 1500, 0), (300, 1500, 0), False),  # past the end of its wall
    ((300, 0, 0), (900, 0, 0), False), ((-300, 0, 2500), (300, 0, 2500), False)])  # a bridge over it
def test_the_wall_reaches_from_the_tower_to_the_keep(a, b, shut):
    assert floorroute._through(WALL, a, b) is shut


def test_what_she_looks_for_leads_to_the_switch_first():
    s = _session(TOWER, [0.0, 0.0, 0.0])
    hit = vision.survey(s, "sigil stone")[0]
    leg = hit["getting_there"]
    assert (leg["ref"], leg["type"], leg["name"], leg["cell_name"]) == (
        CONTROL.ref, "ACTI", "Gate Control", "Tsunami") and hit["can_approach"]
    assert [int(ref, 16) for ref in hit["door_chain"]] == [0xA0A, TOWER_DOOR + 1, KEEP_DOOR]
    assert ask.pending(s, s.cur)[0] == {
        "ref": CONTROL.ref, "leads_to": "nowhere: it opens the War Gate"}
    levers.observe(s, {"mode": 1, "target": {"ref": f"0x{CONTROL.ref}"}}, "key_down 0x39")
    assert ask.pending(s, s.cur)[0]["ref"] == f"{TOWER_DOOR + 1:08X}"


@pytest.mark.parametrize("near", [True, False])
def test_she_walks_up_to_a_switch_on_the_way(near, monkeypatch):
    s, went = _session(TOWER, [0.0, 0.0, 0.0]), []
    hit = vision.survey(s, "sigil stone")[0]
    row = [{"ref": f"0x{CONTROL.ref}", "ft": 18, "pos": list(CONTROL.pos)}]
    s.cur["nearby"] = row if near else []

    def walk(what):
        def go(session, to, **_):
            went.append((what, to if what == "go_to" else tuple(to)))
            session.cur["nearby"] = row
            return {"outcome": "arrived", "frames": 60, "steps": 1}
        return go

    monkeypatch.setattr(vision.skills, "go_to", walk("go_to"))
    monkeypatch.setattr(vision.skills, "travel", walk("travel"))
    out = vision.approach(s, hit)
    assert out["outcome"] == "arrived" and went[-1] == ("go_to", CONTROL.ref) and len(went) == 2 - near
    assert out["frames"] == 60 * len(went)


@pytest.mark.parametrize("goal, then", [(False, None), (True, {"type": "survey", "query": "Rasheda"})])
def test_a_switch_she_came_for_is_used(goal, then):
    # She went up to the gate control, and back down to the shut gate without using it.
    control = {"ref": CONTROL.ref, "name": "Gate Control", "type": "ACTI", "cell": f"{TOWER:08X}",
               "can_approach": True}
    stone = {"ref": "000000E1", "name": "Sigil Stone", "type": "ACTI", "cell": f"{KEEP:08X}",
             "can_approach": True, "getting_there": control}
    s = player([stone if goal else control], at(f"0x{TOWER:08X}"), _stash={"hours": 5.0},
               levers=_session().levers)
    onward.asked(s, {"type": "travel", "option": 0}, s.cur)
    s.cur = at(f"0x{TOWER:08X}", CONTROL.ref)
    s.cur["target"]["form_type"] = 18
    assert onward.decide(s, seen(), "")[0]["action"] == {"type": "activate"}
    levers.observe(s, s.cur, "key_down 0x39")
    out = onward.decide(s, seen("completed"), "")
    assert (out and out[0]["action"]) == then
    onward.asked(s, {"type": "travel", "option": 0}, s.cur)
    assert goal or onward.decide(s, seen(), "") is None  # once is enough


def test_the_master_file_tells_which_switch_opens_which_gate():
    gate = "scn G\nbegin onactivate\nif isactionref player\nmessage \"this gate is opened elsewhere.\"\nend\n"
    zone = "scn Z\nref me\nbegin ontrigger player\nif control.gatesopen == 1\nme.activate\nend\n"
    scripts = {1: gate, 2: gate, 3: zone, 4: gate, 5: gate}
    placed = {1: (0, (0.0, 0.0, 0.0), 2), 2: (0, (9.0, 0.0, 0.0), 0), 3: (0, (5.0, 0.0, 0.0), 1),
              4: (0, (7.0, 0.0, 0.0), 0), 5: (0, (8.0, 0.0, 0.0), 0), 6: (0, (1.0, 2.0, 3.0), 0)}
    outside = {n: (PLANE, (0.0, 0.0, 1.5)) for n in (1, 2, 4)} | {5: (PLANE, (1.2, 0.0, 0.0))}
    walls = levers._walls(placed, outside, {6: TOWER}, {"control": 6}, lambda n: f"Gate {n}",
                          lambda n: scripts.get(n, ""))
    # The one linked to it opens with it. The fourth has no switch, and the fifth lies on the ground.
    assert [(w.ref, w.cell, w.facing) for w in walls] == [("00000001", PLANE, 1.5), ("00000002", PLANE, 1.5)]
    assert {w.switches for w in walls} == {(levers.Switch("00000006", "Gate 6", (1.0, 2.0, 3.0), TOWER),)}


def test_a_shut_gate_names_its_switch_and_the_tower():
    s = _session()
    assert levers.row_note(s, WALL.ref) == {"opened_by": f"Gate Control {CONTROL.ref} in Tsunami"}
    assert f"Gate Control {CONTROL.ref} in Tsunami opens it" in levers.at_gate(s, WALL.ref)
    assert levers.row_note(s, CONTROL.ref) == {"opens": "War Gate"}


# --- Bridges that are drawn back at first (AI-732) ---

SECOND = levers.Switch("00000A0B", "Geared Batten", (0.0, 0.0, 90.0), TOWER)
DECK = levers.Gate("00000F10", "drawn back bridge", PLANE, ((0.0, 0.0, 0.0),), (CONTROL, SECOND), hole=True,
                   facing=math.pi / 2, locks=2)
SPAN = DECK._replace(ref="00000F11", locks=1, until=2, points=((0.0, 5000.0, 0.0),))


def _bridged():
    s = _session(walls=(DECK, SPAN))
    s.levers = s.levers._replace(works={s_.ref: (DECK, SPAN) for s_ in (CONTROL, SECOND)})
    s.steps = []
    s.step = lambda turn, why: s.steps.append(turn)
    s.seq = 0
    return s


def _use(s, switch):
    levers.observe(s, {"mode": 1, "target": {"ref": f"0x{switch.ref}", "form_type": 18}}, "key_down 0x39")


def test_a_drawn_back_bridge_wants_both_levers_and_is_no_way_until_then():
    """rt_shara_56 walked over the edge of one and fell 4,000 units (AI-732)."""
    s = _bridged()
    land = s.nav.for_world(PLANE)
    floorroute.bridge(s.nav, s.world)

    def linked():
        floorroute.let_through(land, levers.stand_open(s))
        return 2 in land.adj[1] and 1 in land.adj[2]

    one, two, inside = int(CONTROL.ref, 16), int(SECOND.ref, 16), TOWER_DOOR + 1
    assert not linked()
    assert sorted(_way(s)[1:3]) == [one, two] and _way(s)[3:] == [inside, KEEP_DOOR]
    _use(s, CONTROL)
    assert levers.needless(s, CONTROL.ref) and not levers.needless(s, SECOND.ref)
    assert levers.row_note(s, CONTROL.ref)["used"] and "used" not in levers.row_note(s, SECOND.ref)
    assert levers.is_open(s, SPAN) and not levers.is_open(s, DECK) and not linked()
    assert _way(s) == [TOWER_DOOR, two, inside, KEEP_DOOR]
    _use(s, CONTROL)  # once more changes nothing
    assert levers.is_open(s, SPAN) and not levers.is_open(s, DECK)
    _use(s, SECOND)
    assert levers.is_open(s, DECK) and not levers.is_open(s, SPAN) and linked()
    assert _way(s) == [KEEP_DOOR]


def test_a_lever_of_a_bridge_stays_used():
    """Weeks later the plane was the same: the first lever took the bridge between them away (AI-897)."""
    s = _bridged()
    _use(s, CONTROL)
    _use(s, SECOND)
    for row in levers._known(s).values():
        row["at"] -= 20 * levers.HOURS
    assert levers.needless(s, CONTROL.ref) and levers.needless(s, SECOND.ref)
    assert levers.is_open(s, DECK) and levers.is_open(s, SPAN) is False
    assert levers.stand_open(s) == {CONTROL.ref, SECOND.ref, DECK.ref}
    _use(s, CONTROL)
    assert not levers.is_open(s, SPAN)


def test_the_game_says_that_both_levers_were_used():
    s = _bridged()
    s.cur["hud_since"] = ["Lock one of two has been released"]
    _use(s, CONTROL)
    assert levers.is_open(s, SPAN)
    s = _bridged()
    s.cur["hud_since"] = ["Bridges have been extended."]
    _use(s, CONTROL)
    assert levers.is_open(s, DECK) and not levers.is_open(s, SPAN) and levers.needless(s, SECOND.ref)


def test_the_bridge_at_the_door_is_waited_for_once():
    s = _bridged()
    levers._let_down(s)
    assert not s.steps  # it is drawn back
    _use(s, CONTROL)
    _use(s, SECOND)
    s.cur["pos"] = [-900.0, 0.0, -4000.0]
    levers._let_down(s)
    assert not s.steps  # far below it
    s.cur["pos"] = WEST
    levers._let_down(s)
    assert len(s.steps) == levers.LOWER // levers.SWING
    levers._let_down(s)
    assert len(s.steps) == levers.LOWER // levers.SWING


def test_the_master_file_tells_which_levers_bring_which_bridge():
    lever = "scn L\nbegin onactivate\nset p to getparentref\np.activate me 1\nend\n"
    zone = ("scn Z\nbegin ontrigger\nif left.bridgeextend == 1 && right.bridgeextend == 1\n"
            "set p to getparentref\np.activate me 1\nend\n")
    scripts = {1: "", 2: "", 3: zone, 4: lever, 5: lever, 6: lever, 7: ""}
    at_ = (1.0, 2.0, 3.0)
    placed = {1: (91, at_, 0), 2: (91, at_, 0), 3: (92, at_, 1), 4: (93, at_, 6), 5: (93, at_, 2),
              6: (94, at_, 2), 7: (95, at_, 0)}
    outside = {n: (PLANE, (0.3, 0.2, 1.0)) for n in (1, 2, 3, 7)}
    models = {91: "walkways\\towerbridgeextralong02anim.nif", 95: "ruins\\oblivionbridgeruingate01.nif"}
    names = {4: "Batten", 5: "Batten"}
    got = levers._bridges(placed, outside, {"left": 4, "right": 5}, {4: TOWER, 5: KEEP}, models,
                          lambda n: names.get(n, ""), lambda n: scripts.get(n, ""))
    assert [(g.ref, g.locks, g.until, [s.cell for s in g.switches]) for g in got] == [
        ("00000001", 2, 99, [TOWER, KEEP]), ("00000002", 1, 2, [TOWER, KEEP])]
