"""Tests for H-540 (footing.ahead heightmap reuse) and AI-1230 (Arena door/corpse, local chest, climbs)."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from vibqa.play import climb, footing, loot, onward, quest_log, skills, solid, told, v3
from vibqa.play.nav import cleared
from vibqa.play.quests.visits import Now, Visits
from vibqa.play.state.memory import world_memory
from vibqa.play.ui.memory import ui_memory

ESM_PATH = Path(r"C:\Program Files (x86)\Steam\steamapps\common\Oblivion\Data\Oblivion.esm")
BLOODWORKS_DOOR = "00091B75"
ARENA_REFUSAL = "You may not exit the Arena until you have slain your opponent!"


def test_footing_ahead_reuses_cached_ground_map_across_waypoints(monkeypatch):
    calls: list[tuple[tuple[float, ...], float, bool]] = []
    fake_ground = NS(
        clear=lambda _a, _b: True,
        heights=lambda _x, _y: [0.0],
        ways=lambda *_a, **_k: {},
    )

    def fake_surfaces(_s, _obs, reach, keep=True):
        pos = tuple(_obs["pos"])
        calls.append((pos, reach, keep))
        if keep:
            world_memory(_s).ground_map = ((_obs["cell_id"], reach, None), list(pos), fake_ground)
        return fake_ground

    monkeypatch.setattr(cleared, "standing", lambda _s: object())
    monkeypatch.setattr(footing, "_surfaces", fake_surfaces)
    s = NS(seq=1, world=NS(worldspace=lambda _c: None))
    obs = {"cell_id": "0x00015E2C", "cflags": 1, "pos": [0.0, 0.0, 0.0]}

    assert footing.ahead(s, obs, [[200.0, 0.0, 0.0]]) == []
    assert len(calls) == 1
    assert calls[0][1] >= footing.REACH[0] and calls[0][2] is True

    # Next two waypoints stay well inside the cached 1000-unit ground_map: zero extra rasterizations.
    assert footing.ahead(s, {**obs, "pos": [200.0, 0.0, 0.0]}, [[400.0, 0.0, 0.0]]) == []
    assert footing.ahead(s, {**obs, "pos": [400.0, 0.0, 0.0]}, [[600.0, 0.0, 0.0]]) == []
    assert len(calls) == 1


def test_told_refused_arena_door_seals_immediately_and_blocks_fake_open_wait():
    use = {
        "actor": "model",
        "action": {"type": "activate"},
        "before": {"target": {"ref": f"0x{BLOODWORKS_DOOR}", "form_type": 24}},
    }
    s = NS(
        seq=1,
        cur={
            "mode": 1,
            "cell_id": "0x00034E6C",
            "pos": [0.0, 0.0, 0.0],
            "target": {"ref": f"0x{BLOODWORKS_DOOR}", "form_type": 24},
            "possessions": {"items": []},
        },
        turns=[use],
        door_latches=frozenset({BLOODWORKS_DOOR}),
        _onward={
            "quest": (None, None),
            "warned": False,
            "foot": {},
            "hp": 100.0,
            "next": "through",
            "door": BLOODWORKS_DOOR,
            "cells": ["0x00034E6C"],
            "floors": [],
            "passed": [],
            "to": {"query": "Owyn"},
            "beyond": True,
            "at": [0.0, 0.0, 0.0],
        },
    )
    told.note(s, ARENA_REFUSAL)
    assert told.refused_doors(s) == {BLOODWORKS_DOOR: ARENA_REFUSAL}
    assert BLOODWORKS_DOOR in told.shut_doors(s)
    assert told.opens_by_use(s, BLOODWORKS_DOOR) is False
    assert told.refusal(s)["outcome"] == "says_the_same"

    # Clicking Ok on the refusal notice must NOT emit "the door opens".
    seen = {
        "mode": "game",
        "last": {"clicked_label": "Ok", "result": {"outcome": "clicked"}},
    }
    assert onward._goes_on(s, s.cur, s._onward, seen) is None

    # After an attack turn runs, the refusal clears and opens_by_use is restored.
    s.turns.append({"actor": "model", "action": {"type": "attack", "ref": "0018AE64"}})
    assert told.refused_doors(s) == {}
    assert told.opens_by_use(s, BLOODWORKS_DOOR) is True


def test_onward_found_prefers_in_room_chest_with_item_over_distant_loose_bottles():
    hits = [
        {
            "i": 0,
            "name": "Wooden Chest",
            "type": "CONT",
            "has": "Shadowbanish Wine",
            "ref": "0018D930",
            "can_approach": True,
            "dist": 3040,
        },
        {
            "i": 1,
            "name": "Shadowbanish Wine",
            "type": "ALCH",
            "cell": "0200131F",
            "doors": 3,
            "can_approach": True,
            "getting_there": {"ref": "0012F6A2"},
            "dist": 292282,
        },
        {
            "i": 2,
            "name": "Shadowbanish Wine",
            "type": "ALCH",
            "cell": "0001B836",
            "doors": 3,
            "can_approach": True,
            "getting_there": {"ref": "0012F6A2"},
            "dist": 319893,
        },
    ]
    assert onward._found(hits, {"query": "Shadowbanish Wine"}, here="0x00015E2C", there=False) == 0


@pytest.mark.skipif(not ESM_PATH.is_file(), reason="Oblivion.esm not installed")
def test_loot_unlootable_actors_flags_arena_combatants_not_zahrasha():
    blocked = loot.unlootable_actors(ESM_PATH, None)
    assert "00029908" in blocked  # ArenaRank2A (ArenaCombatant)
    assert "00029233" in blocked  # ArenaRank1B (ArenaCombatantMulti)
    assert "00093C66" not in blocked  # ZahrashaDead (MG08ZahrashaScript)
    assert "000352B1" not in blocked  # Zahrasha


def test_loot_corpse_refusal_notice_tries_once_and_marks_refused(monkeypatch):
    presses = {"open": 0}
    notice_open = {"active": False}
    corpse_ref = "0018AE64"
    s = NS(
        seq=1,
        cur={
            "mode": 1,
            "top_menu": 0,
            "cell_id": "0x00034E6C",
            "pos": [0.0, 0.0, 0.0],
            "hp": 100.0,
            "crime_warning": False,
            "target": {"ref": f"0x{corpse_ref}", "base": "0x00029908", "form_type": 35},
            "nearby": [
                {
                    "ref": f"0x{corpse_ref}",
                    "base": "0x00029908",
                    "ft": 35,
                    "dead": 1,
                    "pos": [0.0, 0.0, 0.0],
                }
            ],
            "possessions": {"items_complete": True, "items": []},
        },
        opt=NS(width=1280, height=720),
        _stash={"hours": 1.0, "containers": {}},
        magic=None,
        books={},
        holders={},
        apparel=NS(weapons={}, weapons_by_name={}, by_id={}, by_name={}),
        name_of=lambda _r, _b: "Yellow Team Bloodletter",
    )

    def step(turn, kind):
        if kind == "loot_open":
            presses["open"] += 1
            notice_open["active"] = True
            s.cur.update(mode=2, top_menu=1001)
        return s.cur

    def menu_select(_session, _idx):
        notice_open["active"] = False
        s.cur.update(mode=1, top_menu=0)
        return {"outcome": "clicked", "steps": 1, "frames": 4}

    s.step = step
    monkeypatch.setattr(skills, "menu_select", menu_select)
    monkeypatch.setattr(skills, "go_to", lambda *_a, **_k: {"outcome": "arrived", "steps": 0, "frames": 0})
    monkeypatch.setattr(
        v3,
        "menu_of",
        lambda *_a, **_k: {
            "kind": "message",
            "text": ["Arena combatants may not loot the corpses of their fallen opponents!"],
            "options": [{"i": 0, "label": "Ok"}],
        }
        if notice_open["active"]
        else None,
    )
    monkeypatch.setattr(quest_log, "current", lambda _s, **_k: {})

    out = loot.loot(s, corpse_ref)
    assert presses["open"] == 1
    assert out["skipped"] == {"did not open": 1}
    assert corpse_ref in ui_memory(s).unsaved["refused_corpses"]
    assert corpse_ref in loot.emptied(s)
    assert loot.places(s, obs=s.cur) == []


def test_visits_untried_door_and_progress_prevent_false_standstill():
    quest = "A Venerable Vintage"
    entry = "Find six bottles."
    book: dict = {}
    visits = Visits(book, lambda a, b: a == b)
    journal = {quest: entry}
    hour = 0.0

    # 170 steps inside an unfinished dungeon with untried=True must NOT trigger worn().
    for _ in range(170):
        hour += 0.01
        visits.observe(
            Now("00015E1D", True, hour, quest, journal, progress=((), (("Wine", 6),)), untried=True)
        )
    assert visits.worn(quest, hour) is None

    # Collecting one bottle resets spent back to 1 (from 170) even outside a dungeon.
    visits.observe(
        Now("000066DF", False, hour + 0.01, quest, journal, progress=((), (("Wine", 5),)), untried=False)
    )
    assert book["spent"][quest]["steps"] == 1

    # Entering a new indoor room also resets spent.
    for _ in range(100):
        hour += 0.01
        visits.observe(
            Now("00015E1D", True, hour, quest, journal, progress=((), (("Wine", 5),)), untried=False)
        )
    assert book["spent"][quest]["steps"] == 101
    visits.observe(
        Now("00015E1E", True, hour + 0.01, quest, journal, progress=((), (("Wine", 5),)), untried=False)
    )
    assert book["spent"][quest]["steps"] == 1


def test_climb_up_refuses_sheer_wall_with_no_ground_way(monkeypatch):
    class Grid:
        pts = [[0.0, 0.0, 666.0], [2000.0, 0.0, 666.0]]
        adj = [[1], [0]]

        def near(self, _x, _y, _reach):
            return [(0.0, 0), (1500.0, 1)]

    jumps = []
    s = NS(
        seq=1,
        cur={
            "pos": [500.0, 200.0, 588.0],
            "rot": [0.0, 0.0],
            "mode": 1,
            "cell_id": "0x000065C8",
            "cflags": 0,
            "nearby": [],
            "body": {},
        },
        step=lambda turn, _kind: jumps.append(turn) or s.cur,
    )
    monkeypatch.setattr(skills, "nav_for", lambda *_a: Grid())
    monkeypatch.setattr(skills, "_hostiles", lambda *_a: set())
    monkeypatch.setattr(footing, "_surfaces", lambda *_a, **_k: NS(way=lambda *_wa, **_wk: None))
    assert solid is not None
    assert climb.up(s) is None
    assert jumps == []
