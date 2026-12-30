"""How far one walks in the open air: along the paths, measured once."""

import math

import pytest

from vibqa.play import navgrid
from vibqa.play.nav import walks

LAKE = [(0.0, 0.0, 0.0), (0.0, 4000.0, 0.0), (4000.0, 4000.0, 0.0), (4000.0, 0.0, 0.0), (20000.0, 0.0, 0.0),
        (21000.0, 0.0, 0.0)]
DOORS = {1: (0.0, 0.0, 0.0), 2: (4000.0, 0.0, 0.0), 3: (21000.0, 0.0, 0.0), 4: (0.0, -9000.0, 0.0)}


def _land(table=None, stops=None):
    """A path round three sides of a lake, one that nothing joins to it, and a door far off every path."""
    grid = navgrid.NavGrid(list(LAKE), [[1], [0, 2], [1, 3], [2], [5], [4]])
    return walks.Walks(grid, DOORS, table, stops)


def test_the_way_round_the_lake_counts_and_not_the_way_across():
    land = _land()
    assert land.between(DOORS[1], DOORS[2]) == land.from_door(1)[land.index[2]] == 12000
    assert land.between((0.0, 100.0, 0.0), DOORS[2]) == 12100  # she stands beside the path
    assert land.between(DOORS[2], DOORS[3]) == 17000 * walks.OFF  # no path leads there
    assert land.between(DOORS[1], DOORS[4]) == 9000 * walks.OFF
    assert land.between((0.0, 10.0, 0.0), (0.0, 30.0, 0.0)) == 20


def test_without_paths_the_straight_line_will_do():
    land = walks.Walks(None, DOORS)
    assert land.between(DOORS[1], DOORS[2]) == 4000 == land.from_door(1)[land.index[2]]


def test_from_the_map_she_starts_at_the_nearest_stop():
    land = _land(stops={9: (4000.0, 100.0, 0.0)})
    assert land.from_map[land.index[2]] == 100 and land.from_map_to(DOORS[1]) == 12100
    assert _land().from_map_to(DOORS[1]) == math.inf


def test_the_walks_are_measured_once_and_say_the_same(tmp_path, monkeypatch):
    monkeypatch.setattr(walks, "ProcessPoolExecutor", _Here)
    first = walks.load(lambda: {7: _land()}, "base", tmp_path / "cache", 1)
    again = walks.load(lambda: pytest.fail("measured twice"), "base", tmp_path / "cache", 1)
    known, fresh = _land(table=again[7]), _land()
    assert known.known and (first[7][1] == again[7][1]).all()
    monkeypatch.setattr(walks, "AROUND", 5000.0)  # beyond that the table tells
    for a in (*DOORS.values(), (0.0, 3000.0, 0.0)):
        for b in (*DOORS.values(), (3000.0, 4000.0, 0.0)):
            assert known.between(a, b) == pytest.approx(fresh.between(a, b))
    monkeypatch.setattr(walks, "AROUND", 10.0)  # nor is any door so near: then the paths are followed on
    assert _land(table=again[7]).between((0.0, 3000.0, 0.0), DOORS[2]) == 9000
    other = walks.Walks(known.grid, {**DOORS, 5: (0.0, 0.0, 0.0)}, again[7])
    assert not other.known  # the table is of other doors


def test_other_game_files_get_a_table_of_their_own(tmp_path, monkeypatch):
    """The doors of the add-ons came into the world, and the table of the master file fitted no more: three
    careers measured 834 doors one by one, and their games stood still for 6 to 8 minutes."""
    monkeypatch.setattr(walks, "ProcessPoolExecutor", _Here)
    grid = _land().grid
    more = walks.Walks(grid, {**DOORS, 5: (0.0, 4000.0, 0.0)})
    walks.load(lambda: {7: _land()}, "base", tmp_path, 1)
    table = walks.load(lambda: {7: more}, "with add-ons", tmp_path, 1)[7]
    assert walks.Walks(grid, {**DOORS, 5: (0.0, 4000.0, 0.0)}, table).known
    assert _land(table=walks.load(dict, "base", tmp_path, 1)[7]).known


class _Here:
    """The workers of the search, in this very process."""

    def __init__(self, _workers, initializer, initargs):
        initializer(*initargs)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def map(self, work, jobs, chunksize):
        return map(work, jobs)


def test_the_walk_that_was_measured_can_be_gone_and_leaves_out_what_is_shut():
    pts = [(0.0, 0.0, 0.0), (100.0, 0.0, 0.0), (100.0, 100.0, 0.0), (0.0, 300.0, 0.0), (200.0, 100.0, 0.0)]
    adj = [[1, 3], [0, 2], [1, 3, 4], [0, 2], [2]]
    far = walks.follow(pts, adj, 0)
    assert walks.back(pts, adj, far, 4) == [0, 1, 2, 4] and walks.back(pts, adj, far, 0) == [0]
    round_it = walks.follow(pts, adj, 0, shut={1})
    assert 1 not in round_it and walks.back(pts, adj, round_it, 4) == [0, 3, 2, 4]
