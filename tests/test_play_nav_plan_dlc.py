"""Offline route checks with the active Knights load order and prebuilt navigation tables."""

import os
import struct
from pathlib import Path
from types import SimpleNamespace

import pytest

from vibqa.config import load_config
from vibqa.play import crossings, esm_names, floorroute, ledges, levers, navgrid, skills, solid, world
from vibqa.play.nav import NoWay, Way, jumps, outside, rooms, walks


@pytest.fixture(scope="module")
def atlas():
    if not os.getenv("VIBQA_DLC_CONFIG") or not os.getenv("VIBQA_DLC_CACHE"):
        pytest.skip("Set VIBQA_DLC_CONFIG and VIBQA_DLC_CACHE to check the installed DLC")
    cfg = load_config(Path(os.environ["VIBQA_DLC_CONFIG"]))
    master = cfg.game_dir / "Data" / "Oblivion.esm"
    plugins = esm_names.sandbox_plugins(master.parent, cfg.sandbox_config_dir / "Plugins.txt")
    cache = Path(os.environ["VIBQA_DLC_CACHE"])
    files = master, cache, plugins
    nav, w = navgrid.load(*files), world.load(*files)
    known = levers.load(master, plugins)
    floorroute.gated(nav, known.walls)
    crossings.add(nav, w, crossings.load(nav, w, *files))
    known = rooms.add(nav, known, rooms.load(nav, w, *files))
    ledges.add(nav, ledges.load(nav, *files))
    jumps.add(nav, jumps.load(nav, *files))
    outside.add(nav, w, outside.load(nav, w, *files))
    w.atlas.walk_on(nav)
    w.atlas.walk_on(nav, walks.load(w.atlas.open_lands, w.files, cache, world._VERSION, navgrid.NAV_VERSION,
                                    crossings.VERSION, outside.VERSION, solid.VERSION))
    records = esm_names.IndexRecords(esm_names.load_order(master, plugins), {b"CELL"})

    def at(ref):
        if ref in w._by_ref:
            door = w._by_ref[ref]
            return door.cell, floorroute.landing(door)
        _, _, _, _, cell, rec = records.overrides[ref]
        return cell, struct.unpack_from("<3f", dict(esm_names._subrecords(rec))[b"DATA"])

    return w.atlas, nav, known, at


def test_both_shrine_entrances_lead_through_the_catacombs_to_the_helm_and_back(atlas):
    plan, _, _, at = atlas
    helm = at(0x01001E22)
    assert helm[0] == 0x01001E1A
    for door in (0x01001857, 0x01001856, 0x01001E24, 0x01001E25):
        way = plan.plan(at(door), helm)
        assert isinstance(way, Way)
        assert [d.ref for d, _ in way.steps][-2:] == [0x01001E29, 0x010024BF]
        assert way.steps[-1][0].cell == 0x010024BE
    assert isinstance(plan.plan(helm, at(0x01001E25)), Way)


def test_bulwark_both_inner_floors_and_the_order_of_the_plates(atlas):
    plan, nav, known, at = atlas
    source = at(0x01000FDF)
    for door, path in [(0x01001459, [0x01000FDE]), (0x01001D1C, [0x01000FDE, 0x01001458])]:
        way = plan.plan(source, at(door))
        assert isinstance(way, Way)
        assert [d.ref for d, _ in way.steps] == path
    gate = next(g for g in known.cells[source[0]] if g.ref == "01000FD9")
    assert gate.ordered and gate.radius == 32 and len(gate.resets) == 8
    assert gate.plates == tuple(at(ref)[1] for ref in (0x010010D4, 0x010010CE, 0x010010D5, 0x01000FE4))
    assert not set(gate.plates).intersection(gate.resets)
    s = SimpleNamespace(cur={"cell_id": "01000FD6", "pos": [-1065, 2020, 415], "cflags": 1},
                        nav=nav, levers=known, _stash={})
    assert not levers.in_reach(s, gate)
    for i, plate in enumerate(gate.plates):
        assert levers._plates_here(s, gate) == [plate]
        before, s.cur = s.cur, {**s.cur, "pos": plate}
        levers._tread(s, before)
        assert bool(levers.is_open(s, gate)) == (i == 3)


def test_priory_needs_the_ring_until_the_stairs_open(atlas):
    plan, nav, known, at = atlas
    source, goal = at(0x01002285), at(0x01002281)
    gate = next(g for g in known.cells[source[0]] if g.ref == "0100227D")
    switch, = gate.switches
    assert switch.ref == gate.ref and switch.needs == (0x01000EDF, "Sir Amiel's Ring")
    s = SimpleNamespace(cur={"cell_id": "01002277", "pos": source[1], "cflags": 1},
                        nav=nav, levers=known, _stash={})
    for carried in (False, True, False, True):
        items = [{"id": "01000EDF", "count": 1}] if carried else []
        s.cur["possessions"] = {"items_complete": True, "items": items}
        levers.tell(s)
        assert isinstance(plan.plan(source, goal), Way if carried else NoWay)
        assert levers.known_shut(s, goal[1]) == gate
        assert levers.in_reach(s, gate) == ([switch] if carried else [])
        assert (levers.at_gate(s, gate.ref) is None) == carried
    levers._opened(s, gate)
    s.cur["possessions"]["items"] = []
    levers.tell(s)
    assert isinstance(plan.plan(goal, source), Way)
    nav.told.clear()


def test_the_symbol_of_the_priory_is_used_from_the_floor_over_its_stairs(atlas):
    """batch1_good_137: the basement door hangs between two floors, on the paths of neither, and the symbol
    has its place at the foot of the stairs that it opens."""
    _, nav, known, at = atlas
    names = SimpleNamespace(door_approach={"01002281": (*at(0x01002281)[1], 0.0)}, load_doors=(), names={})
    door = {"ref": "0x01002281", "ft": 24, "pos": [-406.3, -838.7, -595.6]}
    symbol = {"ref": "0x0100227D", "base": "0x01000E56", "ft": 18, "pos": [-405.1, -513.3, -866.4],
              "mid": [-406.5, -576.6, -604.7], "rad": 413.3}
    obs = {"cell_id": "0x01002277", "cflags": 1, "mode": 1, "pos": [-24.0, -263.0, -479.0],
           "nearby": [door, symbol]}
    s = SimpleNamespace(cur=obs, nav=nav, levers=known, names_index=names, _stash={}, new_game=True)
    for _ in range(2):  # it is asked twice of the first look of a session
        levers.observe_live(s, obs)
        assert levers._known(s)["0100227D"]["open"] is False
    seen = skills._find(obs, "0100227D")
    assert seen["pos"] == seen["mid"] and abs(seen["pos"][2] - obs["pos"][2]) < 10
    told = []
    with pytest.MonkeyPatch.context() as m:
        m.setattr(skills.trip, "run", lambda session, leg, where, go, goal: told.append(where()) or {})
        m.setattr(skills.lava, "sunk", lambda *a: False)
        m.setattr(skills.lava, "first", lambda *a: None)
        skills.go_to(s, "01002281")
    assert levers.known_shut(s, told[0]).ref == "0100227D"
    assert levers.known_shut(s, door["pos"]) is None
    for y in (-413.0, -474.0, -516.0, -601.0):  # on the lid of the stairs too, all along it
        obs["pos"] = [-410.0, y, -478.0]
        assert levers.known_shut(s, told[0]).ref == "0100227D", y
