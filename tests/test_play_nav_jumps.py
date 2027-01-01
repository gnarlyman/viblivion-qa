"""Where one jumps indoors, and that it is looked for only where nothing else leads."""

import pytest
from test_play_gates import _ledge, _Pool, _two_floors

from vibqa.play import floorroute, levers, solid
from vibqa.play.nav import jumps


def _ground(monkeypatch, height):
    monkeypatch.setattr(solid, "around", lambda *_: None)
    made = _ledge(height)
    monkeypatch.setattr(solid, "Surfaces", lambda *_: made)


def _on_foot(grid, a, b):
    here, there = (floorroute.part_at(grid, grid.pts[i]) for i in (a, b))
    return here != there and there in floorroute._on_foot(grid, here)


def test_a_broken_ledge_is_jumped_up_to(monkeypatch):
    """Behind the entrance of the Shrine of the Crusader a ledge rises by 106."""
    _ground(monkeypatch, 100.0)
    grid, nav = _two_floors(100.0, 0.0)
    assert not _on_foot(grid, 3, 0)
    jumps.add(nav, {1: jumps.search(None, 1, grid)})
    assert _on_foot(grid, 3, 0) and _on_foot(grid, 0, 3)
    up = next(j for i, j in grid.drops.items() if grid.pts[j][2] > grid.pts[i][2])
    assert grid.pts[up][2] == pytest.approx(100.0, abs=5)
    assert jumps.search(None, 1, grid) == []  # all of it is known now


def test_nobody_jumps_as_high_as_a_storey(monkeypatch):
    _ground(monkeypatch, 356.0)
    grid, _ = _two_floors(356.0, 0.0)
    assert [(a[2], b[2]) for a, b, *_ in jumps.search(None, 1, grid)] == [(356.0, 0.0)]


def test_the_jumps_are_looked_for_once(tmp_path, monkeypatch):
    master, looked = tmp_path / "game.esm", []
    master.write_bytes(b"x")
    grid, nav = _two_floors(100.0, 0.0)
    row = [list(grid.pts[2]), list(grid.pts[1]), 500.0, [[[8.0, 0.0, 100.0], True]]]
    monkeypatch.setattr(solid, "load", lambda *_: None)
    monkeypatch.setattr(jumps, "search", lambda *a: looked.append(a[1]) or [row])
    monkeypatch.setattr(jumps, "ProcessPoolExecutor", _Pool)
    first, again = (jumps.load(nav, master, tmp_path / "cache") for _ in range(2))
    assert looked == [1] and first == again == {1: [row]}
    jumps.add(nav, again)
    assert _on_foot(grid, 3, 0) and not _on_foot(grid, 0, 3)


@pytest.mark.parametrize("leaf, found", [((1400.0, 96.0, 50.0), [(100.0, 0.0)]), ((8.0, 0.0, 100.0), [])])
def test_a_gate_that_opens_from_below_only_is_no_way_down(monkeypatch, leaf, found):
    """In Fanacas one jumps over the rail of a gallery and comes back through such a gate. Nobody jumps
    through the bars of one (AI-1192)."""
    _ground(monkeypatch, 100.0)
    grid, _ = _two_floors(100.0, 0.0)
    grid.pts += [(1400.0, 96.0, 50.0), (8.0, -60.0, 100.0)]
    grid.adj = [[1, 4], [0, 5], [3], [2, 4], [0, 3], [1]]
    grid._index()
    gate = levers.Gate("000000AA", "Iron Gate", 1, (grid.pts[4],), (), plates=(grid.pts[3],), first=True,
                       leaf=leaf)
    grid.gates = (gate,)
    assert [(a[2], b[2]) for a, b, *_ in jumps.search(None, 1, grid)] == found
    grid.gates = (gate._replace(points=(grid.pts[4], grid.pts[5]), leaf=(1400.0, 96.0, 50.0)),)
    assert [a for a, *_ in jumps.search(None, 1, grid)] == [list(grid.pts[1])]  # not from one that it closes
    grid.gates = (gate._replace(plates=(grid.pts[0], grid.pts[3])),)
    assert jumps.search(None, 1, grid) == []  # it opens from both sides: a way like any other
