"""What the game has switched off is not in the way any more: of the map, and of the paths of a room."""

import struct
from types import SimpleNamespace

import numpy as np
import pytest

from tests.test_play_nav_rooms import DOOR, OUT, WALL, _cave
from tests.test_play_solid import _box, _ground
from tests.test_play_world import _cell, _group, _placed, _rec, _sub
from vibqa.play import quest_log, skills, solid
from vibqa.play.nav import cleared
from vibqa.play.state.memory import world_memory

BOX, STONE = 0x94B6, 0x700
OBS = {"cell_id": "0x00000001", "cflags": 1, "pos": [*DOOR], "mode": 1}


@pytest.fixture
def hall(monkeypatch):
    """The door is behind a box, as the stairs below the pillar are, and a stone lies somewhere."""
    grid, nav, world, known = _cave()
    placed = solid.Placed(["box.nif", "stone.nif"], np.array([[1, 0, 0], [1, 0, 0]]), np.array([0, 1]),
                          np.zeros((2, 7)), None)
    monkeypatch.setattr(solid, "load", lambda *a: placed)
    monkeypatch.setattr(solid, "refs", lambda *a: np.array([BOX, STONE]))
    monkeypatch.setattr(solid, "around", lambda now, *a: 0 in now.model)
    shut, free = _ground(WALL), _ground(_box(-60, -900, -20, 100, -10, 300))
    monkeypatch.setattr(solid, "Surfaces", lambda boxed, *_: shut if boxed else free)
    world.atlas.walk_on(nav)
    return SimpleNamespace(nav=nav, world=world, levers=known, master="m", cache="c", plugins=None, cur=OBS,
                           saved_journal=None, shut=shut, free=free)


def _save(session, *off):
    session.saved_journal = quest_log.SavedJournal((), 0, off=frozenset(off))


def test_the_way_is_there_from_the_save_on_that_has_the_box_as_gone(hall):
    for off in ((), (0x999,), (0x999, STONE)):
        _save(hall, *off)
        assert len(skills.nav_for(hall, OBS).pts) == 3
    memory = world_memory(hall)
    memory.ground_map = "old"
    _save(hall, 0x999, STONE, BOX)
    grid = skills.nav_for(hall, OBS)
    way = grid.route([*DOOR], [*OUT])
    assert DOOR in grid.pts and any(p[1] > 100.0 for p in way) and way[-1] == [*OUT]  # round the wall
    assert hall.world.way_out("1", list(DOOR)) == "000000A2"
    assert memory.ground_map is None and not len(cleared.standing(hall).model)


@pytest.mark.parametrize("lay_on_it", [True, False])
def test_what_moves_on_the_way_has_moved_when_the_box_on_it_is_gone(hall, monkeypatch, lay_on_it):
    # The stairs below the pillar are a part of it, and the map has them shut. Since the map knows that
    # (AI-1192), vanilla_new_good_059 was sent to the hidden door again, twelve times.
    monkeypatch.setattr(solid, "around", lambda now, *a: len(a) > 7 or (lay_on_it and 0 in now.model))
    monkeypatch.setattr(solid, "Surfaces", lambda blocked, *_: hall.shut if blocked else hall.free)
    _save(hall, BOX)
    grid = skills.nav_for(hall, OBS)
    assert (DOOR in grid.pts) is lay_on_it


def test_a_room_is_looked_at_once_for_each_change(hall, monkeypatch):
    looks = []
    monkeypatch.setattr(cleared.rooms, "lay_out", lambda *a: looks.append(a[1]))
    for off in ((BOX,), (BOX,), (BOX, 0x999), (BOX, STONE)):
        _save(hall, *off)
        skills.nav_for(hall, OBS)
        skills.nav_for(hall, OBS)
    assert looks == [1, 1]


def test_a_room_whose_doors_are_all_on_its_paths_is_left_alone(hall, monkeypatch):
    monkeypatch.setattr(cleared.rooms, "lay_out", lambda *a: pytest.fail("looked"))
    monkeypatch.setattr(cleared.floorroute, "part_at", lambda grid, p: 0)
    _save(hall, BOX)
    skills.nav_for(hall, OBS)


def test_what_is_gone_stays_out_of_the_map_only_as_long_as_it_is(hall):
    assert len(cleared.standing(hall).model) == 2
    _save(hall, BOX)
    assert cleared.standing(hall).model.tolist() == [1]
    _save(hall)
    assert len(cleared.standing(hall).model) == 2


def test_each_row_of_the_map_is_known_by_its_thing(tmp_path):
    def thing(ref, x, **more):
        return _placed(ref, 0x20, (x, 0.0, 0.0), **more)

    master = tmp_path / "Oblivion.esm"
    master.write_bytes(b"".join((
        _rec(b"TES4", 0), _group(0, b"ACTI", _rec(b"ACTI", 0x20, _sub(b"MODL", b"box.nif\0"))),
        _group(0, b"CELL", _group(2, 0, _group(3, 0, _cell(
            1, "Ruin", thing(0xF03, 10.0), thing(0xF01, 30.0), thing(0xF02, 20.0),
            thing(0xF04, 40.0, flags=0x800))))))))
    placed, refs = solid.load(master, tmp_path), solid.refs(master, tmp_path)
    assert dict(zip(refs.tolist(), placed.pose[:, 0].tolist(), strict=True)) == {
        0xF03: 10.0, 0xF01: 30.0, 0xF02: 20.0}
    assert solid.refs(master, tmp_path).tolist() == refs.tolist()  # now out of the cache
    assert solid.without(placed, np.array([0])).pose[:, 0].tolist() == placed.pose[1:, 0].tolist()


def test_a_save_tells_what_is_switched_off():
    marked = {BOX: 0xC0B, STONE: 0x40B}
    save = SimpleNamespace(change_records=[
        SimpleNamespace(form_type=49, form_id=ref, flags=1, data=struct.pack("<I", flags))
        for ref, flags in marked.items()])
    assert quest_log._marked(save) == marked
