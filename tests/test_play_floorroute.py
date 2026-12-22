"""Door chains across disconnected floors of an interior (sig_p8: The Blood Feast)."""
from __future__ import annotations

from types import SimpleNamespace

from vibqa.play import floorroute


class _Grid:
    def __init__(self, pts, edges):
        self.pts = pts
        self.adj = [[] for _ in pts]
        for a, b in edges:
            self.adj[a].append(b)
            self.adj[b].append(a)


class _Nav:
    def __init__(self, cells):
        self.cells = cells

    def for_cell(self, cell):
        return self.cells.get(cell)


def _door(ref, cell, front, link):
    return SimpleNamespace(ref=ref, cell=cell, pos=front, approach=(*front, 0.0), link=link, kind="DOOR")


def _world(doors, names):
    by_ref = {d.ref: d for d in doors}
    return SimpleNamespace(_by_ref=by_ref, _cell_name=lambda c: names.get(c, ""))


TOWER, HALLS = 0x10, 0x20


def _tower():
    # Tower: ground floor (nodes 0-1) and an upper floor (2-3) with no edge between them.
    tower = _Grid([(0, 0, 0), (500, 0, 0), (0, 0, 1000), (500, 0, 1000)], [(0, 1), (2, 3)])
    # Halls: one ramp from low to high.
    halls = _Grid([(0, 0, 0), (300, 0, 500), (600, 0, 1000)], [(0, 1), (1, 2)])
    doors = [
        _door(0xA1, TOWER, (500, 0, 0), 0xB1),  # tower ground -> halls low
        _door(0xB1, HALLS, (0, 0, 0), 0xA1),
        _door(0xB2, HALLS, (600, 0, 1000), 0xA2),  # halls high -> tower upper
        _door(0xA2, TOWER, (0, 0, 1000), 0xB2),
        _door(0xA3, TOWER, (500, 0, 1000), 0xC1),  # the goal door on the upper floor
        _door(0xC1, 0x30, (0, 0, 0), 0xA3),
    ]
    nav = _Nav({TOWER: tower, HALLS: halls})
    world = _world(doors, {TOWER: "Tower", HALLS: "Halls", 0x30: "Top"})
    return nav, world


def test_chain_goes_out_and_back_in_higher():
    nav, world = _tower()
    steps = floorroute.chain(nav, world, TOWER, [0, 0, 0], TOWER, (500, 0, 1000))
    assert [s["ref"] for s in steps] == ["000000A1", "000000B2"]
    assert steps[0]["leads_to"] == "Halls" and steps[0]["dist"] == 500


def test_same_floor_needs_no_chain():
    nav, world = _tower()
    assert floorroute.chain(nav, world, TOWER, [0, 0, 1000], TOWER, (500, 0, 1000)) is None


def test_pending_follows_progress_and_clears_on_arrival():
    nav, world = _tower()
    session = SimpleNamespace(nav=nav, world=world)
    obs = {"cell_id": "00000010", "pos": [0, 0, 0]}
    found = floorroute.for_target(session, obs, {"ref": "000000A3", "pos": [500, 0, 1000]})
    assert found["via_ref"] == "000000A1"
    assert [d["ref"] for d in floorroute.pending(session, obs)] == ["000000A1", "000000B2"]
    in_halls = {"cell_id": "00000020", "pos": [10, 0, 0]}
    assert [d["ref"] for d in floorroute.pending(session, in_halls)] == ["000000B2"]
    upper = {"cell_id": "00000010", "pos": [0, 0, 1000]}
    assert floorroute.pending(session, upper) is None
    assert session._floor_route is None
