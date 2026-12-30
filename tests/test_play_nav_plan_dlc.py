"""Offline route checks with the active Knights load order and prebuilt navigation tables."""

import os
import struct
from pathlib import Path
from types import SimpleNamespace

import pytest

from vibqa.config import load_config
from vibqa.play import crossings, esm_names, floorroute, ledges, levers, navgrid, solid, world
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
