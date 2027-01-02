"""Tests for `rt_play` Arena exit-door refusal, unlootable corpses, and standstill protection."""

from __future__ import annotations

from tests import test_rt_play_life as life
from vibqa.play import (
    errands,
    hearsay,
    levers,
    loot,
    market,
    preparation,
    quest_log,
    quest_spots,
    quest_things,
    quest_uses,
    stash,
    told,
)
from vibqa.play.state.memory import world_memory
from vibqa.play.ui.memory import ledger, ui_memory
from vibqa.rt_play import commitment, housing_cues, pilot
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


def _arena_world(cell_id: str = "00034E6C"):
    class _World:
        def same_space(self, a: str, b: str) -> bool:
            return commitment.norm_cell(a) == commitment.norm_cell(b)

        def location_label(self, _cell: str, _pos: object) -> str:
            return "Arena"

        def in_town(self, _name: str) -> None:
            return None

    return _World()


def _arena_seen(
    *,
    last: dict | None = None,
    gate_locked: bool = True,
    door_state: str | None = None,
    extra_nearby: list[dict] | None = None,
    survey_query: str = "Frostcrag Spire Main Level",
    survey: list[dict] | None = None,
    sit_options: list[dict] | None = None,
    stash_chore: dict | None = None,
    your_goals: dict | None = None,
) -> dict:
    bloodworks = {
        "ref": BLOODWORKS_DOOR,
        "name": "Door to Arena Bloodworks",
        "type": "DOOR",
        "ft": 24,
        "locked": True,
        "dist": 200,
    }
    if door_state is not None:
        bloodworks["door_state"] = door_state
    gate = {
        "ref": "00091B7E",
        "name": "Iron Gate",
        "type": "DOOR",
        "ft": 24,
        "locked": gate_locked,
        "dist": 120,
    }
    nearby = [bloodworks, gate, *(extra_nearby or [])]
    out: dict = {
        "interior": True,
        "cell": "00034E6C",
        "place": "Arena",
        "nearby": nearby,
        "survey_query": survey_query,
        "survey": survey if survey is not None else [],
        "situation": {"options": sit_options if sit_options is not None else []},
        "your_goals": your_goals or {},
    }
    if last is not None:
        out["last"] = last
    if stash_chore is not None:
        out["stash_chore"] = stash_chore
    return out


_LOCKED_NO_ROUTE = {
    "action": "travel",
    "frames": 0,
    "result": {
        "outcome": "no_route",
        "frames": 0,
        "steps": 0,
        "hint": f"every way out of here is locked: Door {BLOODWORKS_DOOR} (needs a key)",
    },
}


def test_locked_in_suppresses_offsite_errands_quests_and_surveys(flying, monkeypatch):
    s, p = flying(life._Mind("plan_1"))
    s.cur["cell_id"] = "00034E6C"
    s.cur["interior"] = True
    s.world = _arena_world()
    s.turn_index = 617
    s.turns = []
    monkeypatch.setattr(levers, "locked_in", lambda _s: None)
    monkeypatch.setattr(levers, "doors_off", lambda _s: set())
    monkeypatch.setattr(market, "takers", lambda _s: [])
    monkeypatch.setattr(preparation, "_plants", lambda _obs, _s: 0)
    monkeypatch.setattr(stash, "next_step", lambda *_a, **_k: {"type": "survey", "query": "Frostcrag Spire"})
    monkeypatch.setattr(stash, "own", lambda _s: {"0800F08E": {"cell": "08001234", "place": "Frostcrag"}})
    monkeypatch.setattr(
        housing_cues,
        "stash_chore_cue",
        lambda *_a, **_k: {"where": "Frostcrag Spire", "items": "Sword", "weight": 47.0},
    )
    monkeypatch.setattr(housing_cues, "shop_note", lambda *_a, **_k: None)
    monkeypatch.setattr(housing_cues, "is_optional_house_quest", lambda *_a, **_k: False)
    monkeypatch.setattr(housing_cues, "evaluate", lambda _s: [])
    p._led = (
        (s.cur.get("cell_id"), p._news()),
        ["Corruption and Conscience", "The Arena"],
    )
    monkeypatch.setattr(
        quest_spots,
        "rows",
        lambda _s, title, _among=None: (
            [{"cell": "00034E6C", "name": "The Arena"}]
            if title == "The Arena"
            else [{"cell": "00011111", "name": "Corruption and Conscience"}]
        ),
    )
    monkeypatch.setattr(quest_uses, "rows", lambda *_a, **_k: [])
    monkeypatch.setattr(hearsay, "rows", lambda *_a, **_k: [])
    monkeypatch.setattr(quest_things, "rows", lambda *_a, **_k: [])

    seen = _arena_seen(
        last=_LOCKED_NO_ROUTE,
        extra_nearby=[
            {"ref": "00091BBE", "name": "Arena Entrance", "type": "DOOR", "ft": 24, "dist": 120},
        ],
        survey=[
            {"i": 0, "name": "Frostcrag Spire Main Level", "cell": "08001234", "can_approach": True},
            {"i": 1, "name": "Frostcrag Living Area", "cell": "08001235", "can_approach": False},
            {"i": 2, "name": "Frostcrag Vault", "cell": "08001236", "can_approach": True},
            {"i": 3, "name": "Cheydinhal Bridge Inn", "cell": "00011111", "can_approach": True},
        ],
        sit_options=[
            {
                "id": "prepare_store",
                "summary": "Store spare gear at Frostcrag Spire Main Level",
                "action": {"type": "survey", "query": "Frostcrag Spire Main Level"},
            },
            {
                "id": "prepare_sell",
                "summary": "Sell unused gear to a merchant",
                "action": {"type": "survey", "query": "merchant"},
            },
            {
                "id": "prepare_brew",
                "summary": "Brew potions",
                "action": {"type": "brew"},
            },
            {
                "id": "prepare_repair",
                "summary": "Repair worn gear",
                "action": {"type": "repair"},
            },
            {
                "id": "rejoin_path",
                "summary": "Rejoin nearest pathgrid node",
                "action": {"type": "rejoin_path"},
            },
        ],
        stash_chore={"where": "Frostcrag Spire", "items": "Sword", "weight": 47.0},
        your_goals={"working_on": {"goal": "Forage", "how": "Use gather here"}},
    )
    s.cur["nearby"] = list(seen["nearby"])

    # _with_housing drops off-site stash_chore while locked in.
    assert "stash_chore" not in p._with_housing(
        {"interior": True, "cell": "00034E6C", "last": _LOCKED_NO_ROUTE}
    )

    moves = p._moves(seen, lambda act: act)
    keys = {m.key for m in moves}
    assert "prepare_store" not in keys
    assert "stash_now" not in keys
    assert "prepare_sell" not in keys
    assert "gather_now" not in keys
    assert not any(k.startswith("found_") for k in keys)
    # Off-site quest dropped; same-space quest retained.
    quest_queries = {m.action["query"] for m in moves if m.source == "quest"}
    assert quest_queries == {"The Arena"}
    # Local options remain offered.
    assert "rejoin_path" in keys
    assert "prepare_brew" in keys
    assert "prepare_repair" in keys
    assert any(m.action == {"type": "go_to", "ref": "00091BBE"} for m in moves)

    # When storage container IS in the same space, prepare_store and stash_chore remain offered.
    monkeypatch.setattr(stash, "next_step", lambda *_a, **_k: {"type": "go_to", "ref": "00091F00"})
    assert "stash_chore" in p._with_housing({"interior": True, "cell": "00034E6C"})
    local_moves = p._moves(seen, lambda act: act)
    local_keys = {m.key for m in local_moves}
    assert "prepare_store" in local_keys
    assert "stash_now" in local_keys


def test_locked_in_unlatches_when_door_opens_without_rearming(flying, monkeypatch):
    s, p = flying(life._Mind("plan_1"))
    s.cur["cell_id"] = "00034E6C"
    s.cur["interior"] = True
    s.world = _arena_world()
    s.turn_index = 617
    s.turns = []
    monkeypatch.setattr(levers, "locked_in", lambda _s: None)
    monkeypatch.setattr(levers, "doors_off", lambda _s: set())

    armed_seen = _arena_seen(last=_LOCKED_NO_ROUTE, gate_locked=True)
    s.cur["nearby"] = list(armed_seen["nearby"])
    assert p._sync_locked_in(armed_seen) is True

    # Iron Gate unlocks while seen["last"] still holds the stale no_route.
    unlocked_seen = _arena_seen(last=_LOCKED_NO_ROUTE, gate_locked=False)
    s.cur["nearby"] = list(unlocked_seen["nearby"])
    assert p._sync_locked_in(unlocked_seen) is False
    # Subsequent call with the same stale last dict does NOT re-arm.
    assert p._sync_locked_in(unlocked_seen) is False

    # Re-arm on a new turn, then open Bloodworks door via door_state="open".
    s.turn_index = 618
    s.cur["nearby"] = list(armed_seen["nearby"])
    assert p._sync_locked_in(armed_seen) is True
    opened_seen = _arena_seen(last=_LOCKED_NO_ROUTE, gate_locked=True, door_state="open")
    s.cur["nearby"] = list(opened_seen["nearby"])
    assert p._sync_locked_in(opened_seen) is False
    assert p._sync_locked_in(opened_seen) is False


def test_locked_in_unlatches_when_foe_dies(flying, monkeypatch):
    s, p = flying(life._Mind("plan_1"))
    s.cur["cell_id"] = "00034E6C"
    s.cur["interior"] = True
    s.world = _arena_world()
    s.turn_index = 617
    s.turns = []
    monkeypatch.setattr(levers, "locked_in", lambda _s: None)
    monkeypatch.setattr(levers, "doors_off", lambda _s: set())

    armed_seen = _arena_seen(
        last=_LOCKED_NO_ROUTE,
        extra_nearby=[{"ref": "0018AE5F", "name": "Yellow Team Warrior", "type": "NPC_", "dead": False}],
    )
    s.cur["nearby"] = list(armed_seen["nearby"])
    assert p._sync_locked_in(armed_seen) is True

    # Subcase A: attack outcome="killed".
    s.turn_index = 629
    killed_seen = _arena_seen(
        last={"action": "attack", "frames": 100, "result": {"outcome": "killed"}},
        extra_nearby=[{"ref": "0018AE5F", "name": "Yellow Team Warrior", "type": "NPC_", "dead": False}],
    )
    s.cur["nearby"] = list(killed_seen["nearby"])
    assert p._sync_locked_in(killed_seen) is False

    # Subcase B: re-arm, then a new dead actor appears in nearby even with stale no_route last.
    s.turn_index = 630
    s.cur["nearby"] = list(armed_seen["nearby"])
    assert p._sync_locked_in(armed_seen) is True
    corpse_seen = _arena_seen(
        last=_LOCKED_NO_ROUTE,
        extra_nearby=[{"ref": "0018AE5F", "name": "Yellow Team Warrior", "type": "NPC_", "dead": True}],
    )
    s.cur["nearby"] = list(corpse_seen["nearby"])
    assert p._sync_locked_in(corpse_seen) is False
    assert p._sync_locked_in(corpse_seen) is False


def test_locked_in_unlatches_when_owner_clears(flying, monkeypatch):
    s, p = flying(life._Mind("plan_1"))
    s.cur["cell_id"] = "00034E6C"
    s.cur["interior"] = True
    s.world = _arena_world()
    s.turn_index = 617
    s.turns = []
    owner_reason: list[str | None] = [f"every way out of here is locked: Door {BLOODWORKS_DOOR}"]
    monkeypatch.setattr(levers, "locked_in", lambda _s: owner_reason[0])
    monkeypatch.setattr(levers, "doors_off", lambda _s: set())

    armed_seen = _arena_seen(last=_LOCKED_NO_ROUTE)
    s.cur["nearby"] = list(armed_seen["nearby"])
    assert p._sync_locked_in(armed_seen) is True

    # Authoritative levers.locked_in clears while seen["last"] still has no_route.
    owner_reason[0] = None
    assert p._sync_locked_in(armed_seen) is False
    assert p._sync_locked_in(armed_seen) is False
