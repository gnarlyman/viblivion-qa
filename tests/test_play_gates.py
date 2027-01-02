"""AI-661: a gate is a way from the side on which it can be opened and a wall from the other, and one may step
off a ledge to get to that side."""

import itertools
import json
import math
from types import SimpleNamespace

import pytest

from tests.test_play_levers import FAR, GATE, GOAL, NEAR, POINTS, _Hall
from tests.test_play_solid import _box, _ground
from vibqa.play import floorroute, ledges, levers, locks, navgrid, reach, skills, solid, trip
from vibqa.play import world as W
from vibqa.play.nav import NoWay, Way, ask

SECOND = "00000F01"


def _shut(ref=GATE, at=4, *, by=(), plates=(), **more):
    return levers.Gate(ref, "Iron Gate", 1, (POINTS[at],), tuple(by), plates=tuple(plates),
                       **{"first": True, **more})


def _hall(*gates, x=0.0, low=False, drops=None):
    """The hall of nine points. `low`: a room 300 units below it, with stairs up to its far end."""
    hall = _Hall(x=x)
    links = [[j for j in (i - 1, i + 1) if 0 <= j < 9] for i in range(9)]
    points = list(POINTS)
    if low:
        points += [(400.0, 400.0, -300.0), (1000.0, 400.0, -300.0)]
        links += [[10], [9, 8]]
        links[8].append(10)
    grid = navgrid.NavGrid(pts=points, adj=links, z_tol=navgrid.START_Z_TOL, gates=gates, drops=drops or {})
    hall.nav = SimpleNamespace(for_cell=lambda cell: grid if cell == 1 else None, for_world=lambda land: None,
                               told=grid.told)
    hall.levers = levers.Levers({1: gates}, {s.ref: (g,) for g in gates for s in g.switches})
    return hall, grid


def _world(hall, x=1600.0):
    """A door at `x` leads on to another ruin."""
    doors = [W._Record(0xA1, 1, "DOOR", "Stone Door", (x, 0.0, 0.0), 0xB1, (x, 0.0, 0.0, 0.0)),
             W._Record(0xB1, 2, "DOOR", "Stone Door", (0.0, 0.0, 0.0), 0xA1, (0.0, 0.0, 0.0, 0.0))]
    hall.world = W.World({1: W._Cell("Miscarcand", None, None), 2: W._Cell("Sel Vanua", None, None)}, {},
                         doors)
    return hall


# --- Which side opens it ---

@pytest.mark.parametrize("gate, x, wall", [
    (_shut(by=[FAR]), 0.0, True), (_shut(by=[NEAR]), 0.0, False),
    (_shut(by=[FAR]), 1600.0, False),  # from behind it is a way
    (_shut(plates=[POINTS[7]]), 0.0, True), (_shut(plates=[POINTS[1]]), 0.0, False),
    (_shut(by=[FAR], called=True), 0.0, False),  # a quest may have opened it
    (_shut(by=[FAR], first=False), 0.0, False),  # it stands open until she met it shut
    (_shut(), 0.0, False)])  # nobody knows what opens it
def test_a_gate_is_a_wall_only_from_the_side_that_cannot_open_it(gate, x, wall):
    hall, _ = _hall(gate, x=x)
    _world(hall, 1600.0 - x)
    assert (levers.barred(hall, [1600.0 - x, 0.0, 0.0]) is gate) == wall
    assert levers.doors_off(hall) == ({"000000A1"} if wall else set())


@pytest.mark.parametrize("first, barred", [(NEAR, False), (FAR, True)])
def test_a_switch_behind_another_gate_counts_when_that_one_opens(first, barred):
    """The block that opens the gate to Sel Vanua is itself behind a gate."""
    middle = levers.Switch("00000A03", "Push Block", (1000.0, 60.0, 90.0))
    one, two = _shut(at=4, by=[first]), _shut(SECOND, 6, by=[middle])
    hall, _ = _hall(one, two)
    assert bool(levers.barred(hall, GOAL)) == barred
    assert [s.ref for s in levers.in_reach(hall, two)] == ([] if barred else [middle.ref])


def _fork():
    """The hall with a gate at its middle and one at its end, before the goal. A way round the first one leads
    to its plate, at 5, and to the block of the second."""
    plate = _shut(at=4, plates=[POINTS[5]])
    block = _shut(SECOND, 8, by=[levers.Switch("00000A03", "Push Block", (1000.0, 860.0, 90.0))])
    hall, grid = _hall(plate, block)
    for spot, ends in (((400.0, 800.0, 0.0), [1]), ((1000.0, 800.0, 0.0), [9, 6])):
        grid.pts.append(spot)
        grid.adj.append(list(ends))
        for j in ends:
            grid.adj[j].append(len(grid.pts) - 1)
    grid.pts.append((1800.0, 0.0, 0.0))
    grid.adj.append([8])
    grid.adj[8].append(11)
    grid._index()
    return hall, plate, block


def test_of_two_gates_she_can_open_the_one_that_helps_is_named():
    """rt_life_27 stood before the first gate of Sel Vanua. Its plate can be got at from behind, and so can
    the block of the second gate, which is the only one on the way to the door (AI-661)."""
    hall, plate, block = _fork()
    assert levers.known_shut(hall, [1800.0, 0.0, 0.0]) is block
    assert levers.known_shut(hall, POINTS[5]) is None and levers.barred(hall, [1800.0, 0.0, 0.0]) is None
    levers._opened(hall, block)
    assert levers.known_shut(hall, [1800.0, 0.0, 0.0]) is None


def test_she_has_seen_it_open_and_it_is_no_wall_any_more():
    gate = _shut(by=[FAR])
    hall, grid = _hall(gate)
    _world(hall)
    assert levers.doors_off(hall) and levers.split(grid).part[0] != levers.split(grid).part[8]
    levers._opened(hall, gate)
    assert not levers.doors_off(hall) and levers.split(grid) is None


# --- Off a ledge to the side that opens it ---

@pytest.mark.parametrize("drops, way", [({}, False), ({2: 9}, True)])
def test_a_drop_may_be_the_way_to_the_switch(drops, way):
    """The way into Miscarcand: off the walkway, up the stairs, press the block."""
    gate = _shut(by=[FAR])
    hall, grid = _hall(gate, low=True, drops=drops)
    _world(hall)
    assert bool(levers.in_reach(hall, gate)) == way and bool(levers.doors_off(hall)) != way
    start, end = floorroute.part_at(grid, POINTS[0]), floorroute.part_at(grid, POINTS[8])
    assert (end in levers.beyond(grid, start, True)) == way and end not in levers.beyond(grid, start, False)
    # From the far side the gate opens, so nobody has to climb the ledge.
    assert start in levers.beyond(grid, end, False)


def test_a_plate_on_her_side_is_stepped_on(monkeypatch):
    gate, steps = _shut(plates=[POINTS[2]]), []
    hall, _ = _hall(gate)
    hall.nav.interiors = {}
    monkeypatch.setattr(levers, "_step_on", lambda s, plate: steps.append(plate) or {
        "outcome": "arrived", "steps": 3, "frames": 60})
    out = levers.pull(hall, gate)
    assert out["outcome"] == levers.OVER and steps == [POINTS[2]] and levers.is_open(hall, gate) is True


def test_a_wall_that_the_game_may_have_opened_hides_no_plate():
    """The King of Miscarcand had come out of his chamber, and the plate in it opens the way out. For over 100
    decisions batch1_neutral_095 heard that no switch was known (AI-874)."""
    chamber, gate = _shut("000000F9", 2, called=True), _shut(at=5, plates=[POINTS[3]])
    hall, _ = _hall(chamber, gate)
    assert levers.is_open(hall, chamber) is None
    assert levers._plates_here(hall, gate) == [POINTS[3]] and levers.barred(hall, POINTS[6]) is None
    levers._note(hall, chamber.ref, False)  # she has been there, and it is shut
    assert levers._plates_here(hall, gate) == [] and levers.barred(hall, POINTS[6]) is not None
    hall, _ = _hall(_shut("000000F9", 2), gate)  # and what no script opens is shut until she opens it
    assert levers._plates_here(hall, gate) == []


def test_a_plate_walked_over_in_passing_opens_its_gates():
    """rt_life_29 stepped on the plate in Morimath on her way to a chest, and held one of its three walls for
    shut for twenty minutes (AI-675)."""
    plate = POINTS[2]
    gates = _shut(plates=[plate]), _shut("000000F9", 6, plates=[plate]), _shut("000000FA", 7)
    hall, _ = _hall(*gates)

    def walk(*spots):
        for a, b in itertools.pairwise(spots):
            hall.cur["pos"] = list(b)
            levers.observe(hall, {"cell_id": hall.cur["cell_id"], "pos": list(a)}, "")

    x, y, z = plate
    walk((x - 100, y + 90, z), (x, y + 90, z), (x + 100, y + 90, z))  # past it
    assert [levers.is_open(hall, gate) for gate in gates] == [None] * 3
    walk((x - 70, y, z), (x + 70, y, z))  # over it within one turn
    assert [levers.is_open(hall, gate) for gate in gates] == [True, True, None]
    levers._note(hall, gates[0].ref, False)  # somebody shut it: the plate has done its work
    walk((x + 70, y, z), (x, y, z))
    assert levers.is_open(hall, gates[0]) is False


@pytest.mark.parametrize("frames, known", [(60, True), (600, None)])
def test_a_gate_walked_through_from_end_to_end_is_open(frames, known):
    """Three flights of steps rise out of the pit in Morimath (AI-677)."""
    steps = levers.Gate(GATE, "Stone Steps", 1, (POINTS[4], POINTS[5]), (), first=True, called=True)
    hall, _ = _hall(steps)
    for i, frame in ((3, 0), (4, 50), (5, 50 + frames)):
        hall.cur.update(pos=list(POINTS[i]), world_frame=frame)
        levers.observe(hall, {}, "")
    assert levers.is_open(hall, steps) is known


# --- Locked doors ---

def _locked_hall(monkeypatch, *others, picks=67, skill=30, key=None):
    hall, grid = _hall(*others)
    monkeypatch.setattr(levers, "_quests", lambda s, only=(): 1)
    monkeypatch.setattr(locks, "picks_carried", lambda s: picks)
    monkeypatch.setattr(locks, "security", lambda s: skill)
    monkeypatch.setattr(skills, "lock_key", lambda s, obs, ref: key)
    return hall, grid


DOOR = {"ref": "00024E76", "name": "Gate", "pos": [(a + b) / 2 for a, b in zip(
    POINTS[4], POINTS[5], strict=True)]}


def test_a_locked_door_is_not_called_a_gate_that_no_hand_opens(monkeypatch):
    """Urzara stood before a cage of ogres and read both "a gate is not opened by hand" and "activate it
    once", for a door that was locked (AI-1196)."""
    hall, _ = _locked_hall(monkeypatch)
    hall.cur["hud"] = ["Gate", "Very Hard"]
    levers.lock(hall, DOOR)
    assert DOOR["ref"] in {gate.ref for gate in levers.here(hall)}
    assert levers.at_gate(hall, DOOR["ref"]) is None  # she aims at it, and sees the lock


def _closet(monkeypatch, picks, quest):
    """A hall in two halves, with a locked door between them and a thing in the other one."""
    from vibqa.play import locks, quest_spots, quest_things

    hall, _ = _locked_hall(monkeypatch)
    hall.cur.update(hud=["Gate", "Average"], possessions={"items": [], "spells": []})
    monkeypatch.setattr(locks, "picks_carried", lambda s: picks)
    monkeypatch.setattr(locks, "security", lambda s: 36)
    monkeypatch.setattr(quest_spots, "open_stages", lambda s: [(0, "The Bezoar", 10)] if quest else [])
    monkeypatch.setattr(quest_things, "_ready", lambda s: True)
    monkeypatch.setattr(quest_things, "waiting", lambda s, title: ["bezoar"])
    monkeypatch.setattr(quest_things, "_places_now", lambda s, thing: (quest_things.Place(
        "04001A15", "", POINTS[8], levers.P.parse_hex_id(hall.cur["cell_id"])),))
    levers.lock(hall, DOOR)
    return hall, levers.known_shut(hall, POINTS[8])


def test_what_a_quest_waits_for_behind_a_locked_door_is_worth_the_last_picks(monkeypatch):
    """Mograsha had two lockpicks and the second bezoar of her quest behind an average lock. She came back to
    that door for an hour, and was sent away from it each time."""
    went = []
    monkeypatch.setattr(skills, "_go_to", lambda s, ref: went.append(ref) or {
        "outcome": "arrived", "steps": 4, "frames": 40})
    hall, gate = _closet(monkeypatch, 2, quest=True)
    out = levers.pull(hall, gate)
    assert went == [DOOR["ref"]] and (out["outcome"], out["blocked_by"]) == ("locked_door", DOOR["ref"])
    assert "your lockpicks may open it" in levers.shut_by(hall, gate)


@pytest.mark.parametrize("picks, quest", [(2, False), (0, True)])
def test_a_door_that_stays_shut_says_what_she_lacks(monkeypatch, picks, quest):
    hall, gate = _closet(monkeypatch, picks, quest)
    out = levers.pull(hall, gate)
    assert out["outcome"] == levers.SHUT and "you have nothing that opens it" in levers.shut_by(hall, gate)
    assert f"You carry {picks}, and 5 would do" in out["hint"] and "Security 36" in out["hint"]


def test_the_way_to_a_locked_door_is_not_barred_by_that_door(monkeypatch):
    from vibqa.play import trip

    hall, gate = _closet(monkeypatch, 0, quest=False)
    monkeypatch.setattr(trip, "coming", lambda *a, **k: None)
    hall.new_game, went = True, []

    def leg():
        went.append(1)
        return {"outcome": "arrived", "steps": 1, "frames": 10}

    assert trip.run(hall, leg, lambda: POINTS[8], goal="000000FF")["outcome"] == levers.SHUT and not went
    assert trip.run(hall, leg, lambda: POINTS[8], goal=gate.ref)["outcome"] == "arrived" and went


@pytest.mark.parametrize("locked, key, says", [
    (0, None, "shut: activate it once"),
    (1, None, "shut and locked: it takes its key, a lockpick or a spell"),
    (1, {"name": "Cage Key", "carried": None}, "shut and locked: it takes its key (Cage Key), a lock"),
    (1, {"name": "Cage Key", "carried": True}, "shut and locked: you carry its key (Cage Key), activate it")])
def test_the_note_on_a_shut_door_says_when_it_is_locked(monkeypatch, locked, key, says):
    monkeypatch.setattr(skills, "lock_hint", lambda *a: key)
    row = {"ref": "0x24E76", "ft": 24, "open_state": 3, "locked": locked}
    session = SimpleNamespace(cur={"nearby": [row]}, world=None, new_game=True,
                              names_index=SimpleNamespace(load_doors=set()))
    note = skills.swing_note(session, DOOR["ref"])
    assert note.startswith(says) and "open" not in note  # situation_v1 reads the state out of it


def test_a_door_she_cannot_open_is_a_wall(monkeypatch):
    """rt_life_29 went to and fro between two locked gates for five minutes (AI-677)."""
    hall, grid = _locked_hall(monkeypatch)
    _world(hall)
    front, back = floorroute.part_at(grid, POINTS[0]), floorroute.part_at(grid, POINTS[8])
    assert front == back and not levers.doors_off(hall)
    hall.cur["hud"] = ["Gate", "Very Hard"]
    levers.lock(hall, DOOR)
    assert floorroute.part_at(grid, POINTS[0]) != floorroute.part_at(grid, POINTS[8])
    assert levers.known_shut(hall, POINTS[8]).ref == DOOR["ref"] and levers.doors_off(hall) == {"000000A1"}
    out = levers.pull(hall, levers.known_shut(hall, POINTS[8]))
    assert out["outcome"] == levers.SHUT and "is locked" in out["hint"]
    again = levers._known(hall)[DOOR["ref"]].get("again")
    levers.lock(hall, DOOR)  # she still looks at it
    assert levers._known(hall)[DOOR["ref"]].get("again") == again
    # A session that goes on from here knows it too.
    later, grid = _locked_hall(monkeypatch)
    later._stash = {"gates": json.loads(json.dumps(levers._known(hall)))}
    assert levers.known_shut(later, POINTS[8]).ref == DOOR["ref"]
    levers.unlocked(hall, DOOR["ref"])
    assert levers.known_shut(hall, POINTS[8]) is None


def test_the_bars_of_a_cell_are_where_the_door_is_drawn_and_not_at_its_hinge(monkeypatch):
    """batch1_neutral: 14 walks to a prisoner of the House of Dementia, who sits behind them."""
    hall, _ = _locked_hall(monkeypatch)
    x, y, z = DOOR["pos"]
    bars = {**DOOR, "pos": [x, y + 60.0, z]}
    hall.cur["hud"] = ["Gate", "Needs a key"]
    levers.lock(hall, bars)
    assert not levers.locked_off(hall, POINTS[8])  # 60 from the path: any door at its side
    levers.lock(hall, {**bars, "mid": [x, y + 2.0, z + 50.0]})
    assert levers.locked_off(hall, POINTS[8]) and not levers.locked_off(hall, POINTS[2])
    assert not levers.locked_off(hall, None)
    monkeypatch.setattr(skills, "lock_key", lambda s, obs, ref: {"carried": True})
    assert not levers.locked_off(hall, POINTS[8])


def test_an_enemy_behind_a_locked_door_is_none_from_wherever_she_looks(monkeypatch):
    """Raelynn stood behind the door of Moss Rock Cavern and ended the walks of vanilla_new_knight_051."""
    hall, _ = _locked_hall(monkeypatch)
    monkeypatch.setattr(levers, "parts", lambda *_: None)  # the line between the two misses the door
    hall.cur.update(world_frame=1000, pos=list(POINTS[2]), hp=100.0)
    foe = {"ref": "0x185379", "ft": 35, "hostile": 1, "dead": 0, "can_reach": 1, "hp": 114.0,
           "after": "0x00000014", "pos": list(POINTS[8])}

    def away():
        row = dict(foe)
        reach.observe(hall, {**hall.cur, "nearby": [row]})
        return row.get("away")

    assert away() is None  # she does not know of the lock yet
    hall.cur["hud"] = ["Gate", "Needs a key"]
    levers.lock(hall, DOOR)
    assert away() == reach.BEHIND
    levers.unlocked(hall, DOOR["ref"])
    assert away() is None


@pytest.mark.parametrize("prompt, more", [
    ("Very Hard", {"key": {"carried": True}}), ("Easy", {}), ("Very Hard", {"skill": 100}), ("Open", {})])
def test_a_door_she_can_open_is_none(monkeypatch, prompt, more):
    hall, _ = _locked_hall(monkeypatch, **more)
    hall.cur["hud"] = ["Gate", prompt]
    levers.lock(hall, DOOR)
    assert levers.known_shut(hall, POINTS[8]) is None and not levers.here(hall)


def test_the_key_or_more_skill_opens_the_way_again(monkeypatch):
    hall, _ = _locked_hall(monkeypatch)
    hall.cur["hud"] = ["Gate", "Needs a key"]
    levers.lock(hall, DOOR)
    assert levers.known_shut(hall, POINTS[8])
    monkeypatch.setattr(skills, "lock_key", lambda s, obs, ref: {"carried": True})
    assert levers.known_shut(hall, POINTS[8]) is None


def test_the_walk_to_a_plate_knows_of_walls(monkeypatch):
    """rt_life_29 went for the first point of the path in a straight line, with a wall between (AI-675)."""
    gate, asked = _shut(plates=[POINTS[2]]), []
    hall, _ = _hall(gate)
    monkeypatch.setattr(levers, "in_reach", lambda s, g: [])
    monkeypatch.setattr(skills, "_travel", lambda s, pos, within: asked.append((tuple(pos), within)) or {
        "outcome": "stuck", "steps": 4, "frames": 80})
    assert levers.pull(hall, gate)["outcome"] == levers.SHUT and asked == [(POINTS[2], levers.UPON)]
    levers._opened(hall, gate)  # she went over it before the walk ended
    assert levers.pull(hall, gate)["outcome"] == levers.OVER


@pytest.mark.parametrize("gate, leads", [(_shut(by=[FAR]), False), (_shut(by=[NEAR]), True)])
def test_out_and_in_again_by_the_same_door_is_no_way(gate, leads):
    """rt_life_25 went in and out of Miscarcand by its front door, five times."""
    hall, _ = _hall(gate)
    front = W._Record(0xC1, 9, "DOOR", "Stone Door", (0.0, 0.0, 0.0), 0xC2, (0.0, 0.0, 0.0, 0.0))
    inside = W._Record(0xC2, 1, "DOOR", "Stone Door", POINTS[0], 0xC1, (*POINTS[0], 0.0))
    hall.world = W.World({1: W._Cell("Miscarcand", None, None), 9: W._Cell("", 0x3C, (0, 0))}, {},
                         [front, inside])
    hall.cur["cell_id"] = "0x00000009"
    assert isinstance(ask.way(hall, hall.cur, 1, GOAL), Way if leads else NoWay)


# --- Beside a shut gate ---

@pytest.mark.parametrize("x, side", [(780.0, 0), (960.0, 8)])
def test_beside_a_gate_she_is_still_on_her_side_of_it(x, side):
    """140 units before the gate to Sel Vanua the nearest point of the path lies behind it. rt_life_26 counted
    as through and was sent on by three doors to the block she had to press."""
    gate = _shut(by=[FAR])
    hall, grid = _hall(gate, low=True, drops={2: 9})
    grid.pts[5] = (840.0, 0.0, 0.0)  # close behind it
    assert floorroute.part_at(grid, (x, 0.0, 0.0)) == floorroute.part_at(grid, POINTS[side])
    way = grid.off_ledge([780.0, 0.0, 0.0], list(FAR.pos), [])
    assert way and min(p[2] for p in way) == -300.0


@pytest.mark.parametrize("her, foe, apart", [
    (750.0, 850.0, True), (850.0, 750.0, True), (650.0, 750.0, False), (850.0, 950.0, False),
    (750.0, 1300.0, False)])  # too far off to tell
def test_a_shut_gate_between_two_who_see_each_other(her, foe, apart):
    gate = _shut(by=[FAR])
    hall, _ = _hall(gate, x=her)
    assert (levers.parts(hall, [her, 0.0, 0.0], [foe, 0.0, 0.0]) is gate) == apart


@pytest.mark.parametrize("gate", [_shut(by=[FAR], first=False), _shut(by=[FAR], called=True)])
def test_a_gate_that_may_stand_open_keeps_nobody_apart_until_she_found_it_shut(gate):
    hall, _ = _hall(gate, x=750.0)
    assert levers.parts(hall, [750.0, 0.0, 0.0], [850.0, 0.0, 0.0]) is None
    levers._note(hall, gate.ref, False)
    assert levers.parts(hall, [750.0, 0.0, 0.0], [850.0, 0.0, 0.0]) is gate


def _meets(hall, frame, foe_x=850.0, hp=100.0, foe_hp=50.0):
    foe = dict(ref="0xFF0032CA", base="0x1", ft=36, pos=[foe_x, 0.0, 0.0], dead=0, hostile=1, can_reach=1,
               after="0x00000014", hp=foe_hp)
    hall.cur = {**hall.cur, "world_frame": frame, "hp": hp, "nearby": [foe]}
    reach.observe(hall, hall.cur)
    return reach.away(hall.cur, "FF0032CA")


def test_an_enemy_behind_bars_is_no_part_of_a_fight_and_ends_no_walk():
    """rt_life_26 swung at two goblins through a gate for a minute and a half."""
    hall, _ = _hall(_shut(by=[FAR]), x=750.0)
    assert _meets(hall, 100) == reach.BEHIND and trip.coming(hall, hall.cur) is None
    assert "gate is between you" in reach.refusal(hall.cur, "FF0032CA")["hint"]
    assert _meets(hall, 110, 700.0) is None and trip.coming(hall, hall.cur) == "FF0032CA"  # it came round


@pytest.mark.parametrize("gate, comes", [
    (_shut(by=[FAR]), False), (_shut(by=[FAR], first=False), True), (_shut(plates=(POINTS[6],)), True)])
def test_an_enemy_far_behind_a_shut_gate_ends_no_walk(gate, comes):
    """A Skeleton Hero stood behind the Stone Door of Malada, and Brienne before it with the key. It ended the
    walk to the door, and the next one ran into the door and did not open it."""
    hall, _ = _hall(gate, x=300.0)
    assert _meets(hall, 100, 880.0) is None  # 580 away, too far off for `parts`
    assert (trip.coming(hall, hall.cur, walking=True) == "FF0032CA") is comes
    levers._note(hall, gate.ref, True)
    assert trip.coming(hall, hall.cur, walking=True) == "FF0032CA"


@pytest.mark.parametrize("change", [{"hp": 90.0}, {"foe_hp": 40.0}])
def test_a_blow_that_lands_shows_that_the_gate_is_open(change):
    hall, _ = _hall(_shut(by=[FAR]), x=750.0)
    assert _meets(hall, 100) == reach.BEHIND
    assert _meets(hall, 110, **change) is None and _meets(hall, 400, **change) is None
    assert _meets(hall, 110 + reach.PROVEN, **change) == reach.BEHIND


def test_of_two_behind_the_gate_neither_is_the_excuse_for_the_other():
    """Two Deathdealers struck Elara through roots taken for shut, and her attacks were broken off."""
    hall, _ = _hall(_shut(by=[FAR]), x=750.0)

    def meet(frame, hp, *spots):
        foes = [dict(ref=f"0xFF0032C{n}", base="0x1", ft=36, pos=[x, 0.0, 0.0], dead=0, hostile=1,
                     can_reach=1, after="0x00000014", hp=50.0) for n, x in enumerate(spots)]
        hall.cur = {**hall.cur, "world_frame": frame, "hp": hp, "nearby": foes}
        reach.observe(hall, hall.cur)
        return [reach.away(hall.cur, f"FF0032C{n}") for n in range(len(spots))]

    assert meet(100, 100.0, 850.0, 860.0) == [reach.BEHIND, reach.BEHIND]
    assert meet(110, 90.0, 850.0, 860.0) == [None, None]
    # With one on her own side the wound may be from that one.
    late = 120 + reach.PROVEN
    assert meet(late, 90.0, 850.0, 700.0) == [reach.BEHIND, None]
    assert meet(late + 10, 80.0, 850.0, 700.0) == [reach.BEHIND, None]


# --- Finding the ledges ---

TOP, LOW = [8.0, -104.0, 356.0], [8.0, 296.0, 0.0]


def _ledge(high, *more):
    return _ground(_box(-900, -900, 900, 0, -10, high), *more)


def test_a_ledge_is_found_with_the_place_where_she_lands():
    before, after = ledges._over_edge(_ledge(356.0), TOP, LOW)
    assert all(p[2] > 350 for p in before) and all(p[2] < 10 for p in after)
    assert 0 < after[0][1] <= ledges.RUN[0] + 20 and after[-1][:2] == pytest.approx(LOW[:2], abs=17)


@pytest.mark.parametrize("ground, top, low", [
    (_ledge(620.0), [8.0, -104.0, 620.0], LOW),  # too deep
    (_ledge(356.0), LOW, TOP),  # up is no way
    (_ledge(356.0, _box(-900, -40, 900, -20, 356, 700)), TOP, LOW)])  # a wall along the edge
def test_what_is_no_ledge(ground, top, low):
    assert ledges._over_edge(ground, top, low) is None


def test_a_few_steps_that_the_paths_leave_out_are_no_drop():
    points, after = ledges._over_edge(_ground(), [8.0, -104.0, 0.0], LOW)
    assert after is None and points


def _two_floors(top, low):
    grid = navgrid.NavGrid(pts=[(8.0, -404.0, top), (8.0, -104.0, top), (8.0, 296.0, low), (8.0, 596.0, low)],
                           adj=[[1], [0], [3], [2]], z_tol=navgrid.START_Z_TOL)
    return grid, SimpleNamespace(interiors={1: grid}, for_cell=lambda cell: grid)


def test_the_ledge_becomes_a_way_down_and_never_up(monkeypatch):
    monkeypatch.setattr(solid, "surfaces", lambda *_: _ledge(356.0))
    monkeypatch.setattr(ledges, "OUT", 420.0)
    grid, nav = _two_floors(356.0, 0.0)
    found = ledges.search(None, 1, grid)
    assert len(found) == 1 and found[0][0] == grid.pts[1] and found[0][3] == grid.pts[2]
    ledges.add(nav, {1: found, 2: found[:0]})
    (edge, land), = grid.drops.items()
    assert grid.pts[edge][2] == pytest.approx(356.0, abs=5) and grid.pts[land][2] == pytest.approx(0.0, abs=5)
    up, down = floorroute.part_at(grid, grid.pts[0]), floorroute.part_at(grid, grid.pts[3])
    assert up != down and down in floorroute._on_foot(grid, up) and up not in floorroute._on_foot(grid, down)


def test_a_gap_in_the_paths_is_joined_both_ways_and_costs_more(monkeypatch):
    monkeypatch.setattr(solid, "surfaces", lambda *_: _ground())
    monkeypatch.setattr(ledges, "OUT", 420.0)
    grid, nav = _two_floors(0.0, 0.0)
    found = ledges.search(None, 1, grid)
    assert len(found) == 1 and found[0][2] is None  # there and back is one way
    ledges.add(nav, {1: found})
    assert floorroute.part_at(grid, grid.pts[0]) == floorroute.part_at(grid, grid.pts[3])
    assert not grid.drops and len(grid.gaps) == 2 and set(grid.risk.values()) == {ledges.PRICE}


def test_no_way_is_supposed_past_a_gate(monkeypatch):
    monkeypatch.setattr(solid, "surfaces", lambda *_: _ground())
    hall, grid = _hall(_shut(by=[FAR]))
    assert ledges.search(None, 1, grid) == []


class _Pool:
    """The workers, in this process."""

    def __init__(self, _, initializer, initargs):
        initializer(*initargs)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    map = staticmethod(map)


def test_the_search_is_made_once(tmp_path, monkeypatch):
    master, looked = tmp_path / "game.esm", []
    master.write_bytes(b"x")
    grid, nav = _two_floors(356.0, 0.0)
    monkeypatch.setattr(solid, "load", lambda *_: None)
    row = [grid.pts[1], [[8.0, -10.0, 356.0]], [[8.0, 100.0, 0.0]], grid.pts[2]]
    monkeypatch.setattr(ledges, "search", lambda *a: looked.append(a[1]) or [row])
    monkeypatch.setattr(ledges, "ProcessPoolExecutor", _Pool)
    first, again = (ledges.load(nav, master, tmp_path / "cache") for _ in range(2))
    assert looked == [1] and list(first) == list(again) == [1]
    ledges.add(nav, again)
    assert len(grid.drops) == 1


@pytest.mark.parametrize("change, speaks", [
    ({}, True),
    ({"pos": POINTS[8]}, False),  # far behind it
    ({"dead": 1}, False),
    ({"hostile": 1}, False),
    ({"ft": 23}, False),  # a chest needs a hand
])
def test_somebody_right_behind_a_locked_door_is_spoken_to_over_it(monkeypatch, change, speaks):
    """Jorundr sits in a cell. No way leads there, and the talk goes through the bars."""
    from vibqa.play import reach, trip

    hall, _ = _locked_hall(monkeypatch)
    hall.cur["hud"] = ["Gate", "Very Hard"]
    levers.lock(hall, DOOR)
    behind = [a + (b - a) * 60 / math.dist(DOOR["pos"], POINTS[5]) for a, b in zip(
        DOOR["pos"], POINTS[5], strict=True)]
    hall.cur["nearby"] = [{"ref": "0x00052229", "base": "0x00036244", "ft": 35, "pos": behind, "dead": 0,
                           "hostile": 0, **change}]
    hall.new_game = True
    walked = []

    def leg():
        walked.append(1)
        return {"outcome": "arrived", "steps": 1, "frames": 1}

    assert reach.over_the_bars(hall, "00052229") is speaks
    out = trip.run(hall, leg, lambda: hall.cur["nearby"][0]["pos"], goal="00052229")
    assert (out["outcome"] == "arrived") is bool(walked)
    assert bool(walked) is speaks, out


ONE_TIME = """scn FanacasTrigPressurePlate01SCRIPT
short activated
begin gamemode
if activated == 0
if getdistance player < 64
fanacasgate01ref.activate myself 1
set activated to 1
endif
endif
end
"""


@pytest.mark.parametrize("script, once", [
    (ONE_TIME, True),
    (ONE_TIME.replace("fanacasgate01ref.activate myself 1", "activate"), True),  # Vahtacen: it works its own
    (ONE_TIME + "begin onreset\nset activated to 0\nend\n", False),  # new again with its place
    (ONE_TIME.replace("activated == 0", "getstage mq16 > 10"), False),
    (ONE_TIME.replace("getdistance player < 64", "fighter.getdead == 1"), False),  # it waits for something
    ("", False),
])
def test_a_script_tells_whether_a_plate_works_a_single_time(script, once):
    assert levers._for_good(script) is once


def test_a_gate_whose_only_plate_is_used_up_is_shut_for_good(monkeypatch):
    """Fanacas on a second visit: its gates are shut again, and the plate knows that it was used. Veyra went
    through the falling blades to it and back three times, and each time the gate counted as open."""
    from vibqa.play import loot

    gate = _shut(plates=[POINTS[2]], once=True, called=True, leaf=POINTS[4])
    hall, _ = _hall(gate)
    hall._stash = {}
    hour = [10.0]
    monkeypatch.setattr(loot, "_hours", lambda session: hour[0])
    ref = int(gate.ref, 16)
    hall.levers = hall.levers._replace(poses={ref: (0.0, 1.0)})
    x, y, z = POINTS[4]
    row = {"ref": f"0x{gate.ref}", "ft": 18, "pos": [x, y, z], "mid": [x, y, z]}
    hall.cur["nearby"] = [row]

    def look():
        levers.observe_live(hall, hall.cur)
        return levers.barred(hall, POINTS[6])

    assert look() is None and levers._plates_here(hall, gate) == [POINTS[2]]  # nobody has stepped on it
    before = dict(hall.cur)
    hall.cur = {**hall.cur, "pos": list(POINTS[2])}
    levers._tread(hall, before)
    assert look() is None  # it takes a while to move
    row["mid"] = [x, y, z - 190.0]
    hour[0] += 1
    assert look() is None and levers.is_open(hall, gate) is True
    row["mid"] = [x, y, z]
    hour[0] += 200
    shut = look()
    assert shut.ref == gate.ref and "a single time" in levers.shut_by(hall, shut)
    assert levers.pull(hall, shut)["hint"].endswith("Leave it for good.")
    levers.lies_behind(hall, shut, "00017378")
    hour[0] += 1000
    hall.cur["nearby"] = []
    assert levers.is_open(hall, gate) is False  # also when nobody has looked for weeks
    assert "lost to you" in levers.lost(hall, "00017378") and levers.lost(hall, "00017379") is None
    row["mid"] = [x, y, z - 190.0]  # and if it does stand open, that counts
    hall.cur["nearby"] = [row]
    assert look() is None and levers.lost(hall, "00017378") is None
