"""Trigger zones in their real size: walls that open and traps that fall (AI-755, AI-756)."""

import itertools
import math
from types import SimpleNamespace

import pytest
from test_play_gates import GATE, POINTS, _hall, _world

from vibqa.play import hazards, levers, navgrid, skills, zones
from vibqa.play import protocol as P

SHEET = r"Dungeons\Misc\Triggers\TrigZone02.NIF"


def test_a_sheet_across_a_passage_is_touched_by_who_walks_through():
    """Hrota Cave: it stands across the passage, turned by 79 degrees and at 0.64 of its size."""
    zone = zones.zone(SHEET, (-1161.6, -756.8, 333.8), 0.64, math.radians(78.54))
    assert zone.half == pytest.approx((131.5, 13.1, 93.4), abs=0.1)
    assert zone.pos[2] == pytest.approx(365.2, abs=0.1)
    # A step of rt_life_51, which never came nearer to its middle than 60.6 units.
    assert zone.crossed((-1195.0, -693.0, 270.0), (-1119.0, -670.0, 287.0))
    assert not zone.crossed((-1240.0, -693.0, 270.0), (-1240.0, -900.0, 270.0))  # beside it
    assert not zone.crossed((-1195.0, -693.0, 480.0), (-1119.0, -670.0, 480.0))  # a floor above
    assert zone.crossed((-1195.0, -693.0, 160.0), (-1119.0, -670.0, 160.0))  # her head is in it
    assert zone.within() < 30


def test_only_known_boxes_count():
    assert zones.zone("Dungeons/Misc/Triggers/trigzone01.nif", (0.0, 0.0, 0.0), 1.0, 0.0)
    assert zones.zone(r"Dungeons\Caves\Triggers\CTrigPressurePlate01.NIF", (0.0, 0.0, 0.0), 1.0, 0.0) is None


# --- Walls that open (AI-755) ---

def _wall(**more):
    """A wall across the link from point 4 to point 5, with a sheet before its far end that opens it."""
    x, y, z = POINTS[5]
    sheet = zones.zone(SHEET, (x, y + 90.0, z), 1.0, math.pi / 2)
    return levers.Gate(GATE, "Rock Wall", 1, (POINTS[4], POINTS[5]), (), marked=False, first=True,
                       plates=((x, y + 90.0, z),), zones=(sheet,), **more)


def _walk(hall, *spots):
    for a, b in itertools.pairwise(spots):
        hall.cur["pos"] = list(b)
        levers.observe(hall, {"cell_id": hall.cur["cell_id"], "pos": list(a)}, "")


def test_who_walks_through_the_sheet_has_opened_the_wall():
    (x, y, z), gate = POINTS[5], _wall()
    hall, _ = _hall(gate)
    _walk(hall, (x + 90, y, z), (x + 45, y, z))
    assert levers.is_open(hall, gate) is None  # within 101 units of its middle, and not in it
    _walk(hall, (x + 45, y, z), (x - 20, y, z))
    assert levers.is_open(hall, gate) is True


def test_who_walks_from_one_end_to_the_other_has_seen_it_open():
    gate = _wall()._replace(plates=(), zones=())
    hall, _ = _hall(gate)
    for frame, point in enumerate((POINTS[4], POINTS[5])):
        hall.cur.update(pos=list(point), world_frame=1000 + 40 * frame)
        levers.observe(hall, {"cell_id": hall.cur["cell_id"], "pos": list(point)}, "")
    assert levers.is_open(hall, gate) is True


@pytest.mark.parametrize("door, at, now", [
    (1600.0, 0, True),  # she is behind the wall, and the only door is before it
    (0.0, 0, None),  # the door is on her side
])
def test_who_is_behind_a_wall_came_through_it(door, at, now):
    """rt_life_53 began behind the open wall, from a save, and found no way out of the cave."""
    gate = _wall()
    hall, _ = _hall(gate, x=POINTS[at][0])
    _world(hall, x=door)
    levers.observe(hall, {"cell_id": hall.cur["cell_id"], "pos": list(hall.cur["pos"])}, "")
    assert levers.is_open(hall, gate) is now


def test_a_wall_she_met_shut_stays_shut():
    gate = _wall()
    hall, _ = _hall(gate)
    _world(hall)
    levers._note(hall, gate.ref, False)
    levers._came(hall)
    assert levers.is_open(hall, gate) is not True


# --- Traps (AI-756) ---

TRIGGER = "0008558E"


def _cave(monkeypatch, pos=(0.0, 0.0, 0.0), ways=None):
    """Five points in a row, with the sheet of a trap between the third and the fourth, and `ways` more."""
    pts = [(400.0 * i, 0.0, 0.0) for i in range(5)]
    adj = [[j for j in (i - 1, i + 1) if 0 <= j < 5] for i in range(5)]
    for spot, ends in ways or ():
        pts.append(spot)
        adj.append(list(ends))
        for j in ends:
            adj[j].append(len(pts) - 1)
    grid = navgrid.NavGrid(pts=pts, adj=adj, z_tol=navgrid.START_Z_TOL)
    index = {TRIGGER: {
        "name": "Trigger for CTrapCaveIn01", "type": "ACTI", "base": "0004E4FE", "effect": "impact",
        "linked_trap": "0008558C", "zone": [[1000.0, 0.0, 0.0], [205.5, 20.5, 146.0], math.pi / 2]}}
    obs = {"pos": list(pos), "mode": 1, "nearby": [
        {"ref": TRIGGER, "base": "0004E4FE", "ft": 18, "pos": [1000.0, 0.0, 0.0]}]}
    monkeypatch.setattr(skills, "nav_for", lambda session, obs: grid)
    return SimpleNamespace(world=SimpleNamespace(hazards=index), cur=obs, new_game=True), obs, grid


def _thing(ref, x, y=0.0):
    return {"ref": ref, "pos": [x, y, 0.0]}


def test_what_lies_behind_a_trap_is_left_out(monkeypatch):
    here, obs, _ = _cave(monkeypatch)
    rows = [_thing("A", 850.0), _thing("B", 1150.0), _thing("C", 1600.0)]
    assert hazards.trapped(here, obs, rows) == {"B", "C"}
    assert not hazards.trapped(here, {**obs, "nearby": []}, rows)  # it fell long ago
    here, obs, _ = _cave(monkeypatch, pos=(1500.0, 0.0, 0.0))
    assert hazards.trapped(here, obs, rows) == {"A"}  # and from the other side the rest


def test_not_when_another_way_leads_there(monkeypatch):
    here, obs, grid = _cave(monkeypatch, ways=[((1000.0, 900.0, 0.0), (1, 4))])
    assert not hazards.trapped(here, obs, [_thing("C", 1600.0)])
    hazards.prepare(here, obs, grid)
    assert set(grid.risk.values()) == {hazards.SPRUNG} and set(grid.risk) == {(2, 3), (3, 2)}


def test_off_the_paths_the_floors_tell(monkeypatch):
    """The mushroom in Hrota Cave lies in a dead end that no path leads into."""
    from vibqa.play import footing

    here, obs, _ = _cave(monkeypatch, pos=(400.0, 0.0, 0.0))
    asked = []

    def floors(middle):
        def ways(start, ends, most, **how):
            asked.append(start)
            return {0: (900.0, [(list(start), False), (middle, False), (list(ends[0]), False)])}

        monkeypatch.setattr(footing, "_surfaces", lambda *a, **k: SimpleNamespace(ways=ways))

    thing = _thing("D", 1100.0, 700.0)
    floors([1000.0, 600.0, 0.0])
    assert not hazards.trapped(here, obs, [thing])  # the way there passes beside the sheet
    floors([1100.0, 0.0, 0.0])
    here._trapped.clear()
    assert hazards.trapped(here, obs, [thing]) == {"D"} and hazards.trapped(here, obs, [thing]) == {"D"}
    assert len(asked) == 2


def test_the_index_knows_the_box_of_a_trap():
    placements = {10: SimpleNamespace(base=1, pos=(0.0, 0.0, 0.0)),
                  11: SimpleNamespace(base=2, pos=(5.0, 6.0, 7.0))}
    forms = {1: ("CaveIn", "ACTI", 12), 2: ("Zone", "ACTI", 13)}
    scripts = {12: {"effect": "impact"}, 13: {"trigger": True}}
    out = hazards.catalog(placements, {11: 10}, forms, scripts, {11: (SHEET, 2.0, 0.5)})
    zone = zones.read(out[P.fmt_id(11)]["zone"])
    assert zone.half == (411.0, 41.0, 292.0) and zone.turn == 0.5 and zone.pos == (5.0, 6.0, 105.0)
    assert "zone" not in hazards.catalog(placements, {11: 10}, forms, scripts)[P.fmt_id(11)]
