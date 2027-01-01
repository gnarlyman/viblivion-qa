"""Tests for `rt_play` Arena exit-door refusal, unlootable corpses, and standstill protection."""

from __future__ import annotations

from tests import test_rt_play_life as life
from vibqa.play import errands, loot, quest_log, quest_spots, told
from vibqa.play.state.memory import world_memory
from vibqa.play.ui.memory import ledger, ui_memory
from vibqa.rt_play import commitment, pilot
from vibqa.rt_play import moves as M

flying = life.flying

BLOODWORKS_DOOR = "00091B75"
REFUSAL_TEXT = "You may not exit the Arena until you have slain your opponent!"
STANDSTILL = (
    "you have worked at it for 160 decisions, and it did not move. "
    "Leave it alone, do another quest, and come back to it in 24 hours with a new idea"
)


def test_refused_arena_exit_door_suppressed_until_attack(flying, monkeypatch):
    s, p = flying(life._Mind("plan_1"))
    s.door_latches = frozenset({BLOODWORKS_DOOR})
    s.cur["cell_id"] = "00034E6C"
    s.cur["possessions"] = {"items_complete": True, "items": []}
    use_turn = {
        "actor": "model",
        "action": {"type": "activate"},
        "before": {"target": {"ref": BLOODWORKS_DOOR, "form_type": 24}},
    }
    s.turns = [use_turn]
    world_memory(s).said[BLOODWORKS_DOOR] = {
        "text": REFUSAL_TEXT,
        "bag": told._bag(s),
        "times": 1,
        "use": use_turn,
        "lacks": None,
        "day": None,
    }
    seen = {
        "interior": True,
        "place": "Arena",
        "last": {"result": {"outcome": "searched"}},
        "survey_query": "Owyn",
        "survey": [
            {
                "i": 0,
                "name": "Owyn",
                "type": "NPC_",
                "can_approach": True,
                "getting_there": {"ref": BLOODWORKS_DOOR, "type": "DOOR"},
            }
        ],
        "nearby": [
            {
                "ref": BLOODWORKS_DOOR,
                "name": "Door to Arena Bloodworks",
                "type": "DOOR",
                "leads_to": "Arena Bloodworks",
                "dist": 80,
            }
        ],
    }
    refused = M.refused_door_refs(s, [BLOODWORKS_DOOR])
    assert refused == {BLOODWORKS_DOOR}

    rows = M.listed(seen, refused_doors=refused)
    assert not any(r.key.startswith("door_Door_to_Arena_Bloodworks") for r in rows)

    step_door = pilot.Step({"type": "go_to", "ref": BLOODWORKS_DOOR}, "exit")
    reason = p._in_vain(step_door, seen)
    assert reason is not None and "refused to open" in reason and REFUSAL_TEXT in reason

    step_owyn = pilot.Step({"type": "travel", "query": "Owyn"}, "report")
    owyn_reason = p._in_vain(step_owyn, seen)
    assert owyn_reason is not None and "refused to open" in owyn_reason

    # After an attack occurs, the door and travel route become eligible again.
    s.turns.append({"actor": "model", "action": {"type": "attack", "ref": "0018AE64"}})
    assert M.refused_door_refs(s, [BLOODWORKS_DOOR]) == set()
    rows_after = M.listed(seen, refused_doors=M.refused_door_refs(s, [BLOODWORKS_DOOR]))
    assert any(r.key.startswith("door_Door_to_Arena_Bloodworks") for r in rows_after)
    assert p._in_vain(step_door, seen) is None
    assert p._in_vain(step_owyn, seen) is None


def test_unlootable_arena_corpse_omitted_from_moves(flying, monkeypatch):
    s, _p = flying(life._Mind("plan_1"))
    s.cur["nearby"] = [
        {"ref": "0x0018AE64", "base": "0x00029908", "ft": 35, "dead": 1, "pos": [0.0, 0.0, 0.0]},
        {"ref": "0x00001234", "base": "0x00005678", "ft": 35, "dead": 1, "pos": [10.0, 0.0, 0.0]},
    ]
    monkeypatch.setattr(loot, "corpse_unlootable", lambda _s, b: b == "00029908", raising=False)
    ui_memory(s).unsaved["refused_corpses"] = {"00009999"}
    seen = {
        "nearby": [
            {"ref": "0018AE64", "name": "Yellow Team Bloodletter", "type": "NPC_", "dead": True, "dist": 120},
            {"ref": "00009999", "name": "Refused Corpse", "type": "NPC_", "dead": True, "dist": 140},
            {
                "ref": "00002222",
                "name": "Marked NoLoot",
                "type": "NPC_",
                "dead": True,
                "no_loot": True,
                "dist": 160,
            },
            {"ref": "00001234", "name": "Bandit", "type": "NPC_", "dead": True, "dist": 180},
        ]
    }
    skip = M.unlootable_corpse_refs(s, seen["nearby"])
    assert skip == {"0018AE64", "00009999", "00002222"}
    rows = M.listed(seen, unlootable=skip)
    loot_refs = {r.action["ref"] for r in rows if r.action["type"] == "loot"}
    assert loot_refs == {"00001234"}


def test_unfinished_expedition_and_wine_progress_prevent_standstill_eviction(flying, monkeypatch):
    s, p = flying(life._Mind("plan_1"))
    quest = "A Venerable Vintage"
    entry = "Find six bottles of Shadowbanish Wine."
    monkeypatch.setattr(quest_log, "current", lambda _s: {quest: entry})
    monkeypatch.setattr(quest_spots, "silent", lambda _s, q: STANDSTILL if q == quest else None)
    short_map = {"Shadowbanish Wine": 6}
    monkeypatch.setattr(errands, "short", lambda _s: dict(short_map))
    s.cur["cell_id"] = "00015E1D"
    p.expedition = commitment.Expedition(
        quest=quest,
        entry=entry,
        kind="dungeon",
        root_cell="00015E1D",
        region_cells=["00015E1D"],
    )
    ledger(s).setdefault("visits", {})["spent"] = {
        quest: {"entry": entry, "steps": 160, "rests": 1, "at": 10.0}
    }
    monkeypatch.setattr(
        p,
        "_open_ways",
        lambda *_a, **_k: {
            "untried": ["Old Wooden Door to Fort Magia Memorials 0003DFED"],
            "way_left": None,
            "way_back_later": None,
        },
    )
    # Active unfinished dungeon with untried door 0003DFED must NOT be evicted.
    assert p._effective_silent(quest) is None
    assert "spent" in ledger(s)["visits"] and quest not in ledger(s)["visits"]["spent"]

    # Put standstill back and simulate collecting one bottle (6 -> 5) off-site.
    monkeypatch.setattr(
        p,
        "_open_ways",
        lambda *_a, **_k: {"untried": [], "way_left": None, "way_back_later": None},
    )
    p.expedition = None
    ledger(s)["visits"]["spent"] = {
        quest: {"entry": entry, "steps": 160, "rests": 1, "at": 10.0}
    }
    short_map["Shadowbanish Wine"] = 5
    assert p._effective_silent(quest) is None
    assert quest not in ledger(s)["visits"]["spent"]

    # With no untried doors, no refused doors, and no progress change, standstill applies.
    ledger(s)["visits"]["spent"] = {
        quest: {"entry": entry, "steps": 160, "rests": 1, "at": 10.0}
    }
    assert p._effective_silent(quest) == STANDSTILL

    # Spot-call / engine-bug quarantine (not step-count standstill) is never suppressed.
    spot_msg = "you have been where it points and nothing came of it, time and again."
    monkeypatch.setattr(quest_spots, "silent", lambda _s, _q: spot_msg)
    assert p._effective_silent(quest) == spot_msg
