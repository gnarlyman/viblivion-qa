from __future__ import annotations

import dataclasses
from typing import Any

import pytest

from vibqa.play.state import CharState, Support, WorldSnapshot

OLD: dict[str, Any] = {  # as the shim tells it without the new fields
    "seq": 7, "world_frame": 20, "cell_id": "0x0001663A", "pos": [-5493.9, 672.1, 189.0], "hp": 488.0,
    "mp": 338.0,
    "active_quest": "0x00011F9D", "active_quest_stage": 80,
    "body": {"in_water": 0, "swimming": 0, "breath": 37.0},
    "possessions": {"items": [{"id": "000BE335", "ft": 22, "count": 1, "equipped": True},
                              {"id": "0000000F", "ft": 27, "count": 312, "equipped": False}]},
    "nearby": [{"ref": "0x00016B61", "base": "0x000123AB", "ft": 24, "pos": [1.0, 2.0, 3.0], "open_state": 0},
               {"ref": "0x0006C356", "base": "0x0006C355", "ft": 35, "pos": [4.0, 5.0, 6.0]}],
}
NEW: dict[str, Any] = {
    **OLD,
    "possessions": {**OLD["possessions"], "stacks": [
        {"id": "000BE335", "ft": 22, "count": 1, "worn": True, "health": 71.5},
        {"id": "000BE335", "ft": 22, "count": 2, "worn": False, "health": 200.0},
        {"id": "00000C35", "ft": 33, "count": 1, "worn": False, "charge": 0.0, "poison": "0x00056E53"},
        {"id": "000382E0", "ft": 38, "count": 1, "worn": False, "soul": 0}]},
    "body": {**OLD["body"], "char_state": 2, "support": 0, "ground_normal": [0, 0, 1], "fall_time": 0.4},
    "nearby": [{**OLD["nearby"][0], "locked": 1, "lock_level": 60, "key": "0x0000ABCD", "link": "0x00000BEE",
                "dest_pos": [9, 8, 7]},
               {"ref": "0x00000C0C", "base": "0x00000C0D", "ft": 23, "pos": [0, 0, 0], "locked": 0, "key":
                "0x00000000"}],
    "nearby_furn": [{"ref": "0x000000F1", "base": "0x000000F0", "pos": [1, 1, 1]}],
    "active_quests": [{"id": "0001E723", "stage": 40, "completed": 0, "done_stages": [10, 20, 40]}],
}


def test_what_this_shim_does_not_tell_is_none_and_not_no() -> None:
    s = WorldSnapshot.from_obs(OLD)
    assert (s.seq, s.world_frame, s.cell, s.hp) == (7, 20, "0001663A", 488.0)
    assert not s.stacks_detailed and s.count("0x0000000F") == 312
    assert s.held("000BE335")[0].worn and s.held("000BE335")[0].health is None
    assert s.physics.char_state is None and s.physics.on_ground is None
    assert s.furniture is None and s.quests is None
    door = s.lock("0x00016B61")
    assert door and door.is_door and door.open_state == 0 and door.locked is None and door.lock_level is None
    assert len(s.locks) == 1  # a person is no door


def test_what_the_new_shim_tells() -> None:
    s = WorldSnapshot.from_obs(NEW)
    worn, spare = s.held("000BE335")
    assert (worn.index, worn.worn, worn.health) == (0, True, 71.5)
    assert (spare.index, spare.worn, spare.count, spare.health) == (1, False, 2, 200.0)
    staff, gem = s.held("00000C35")[0], s.held("000382E0")[0]
    assert staff.charge == 0.0 and staff.poison == "00056E53"  # an empty staff is not one of unknown charge
    assert gem.soul == 0 and gem.charge is None
    assert s.stacks_detailed and s.count("000BE335") == 3 and s.count("00000001") == 0
    assert s.physics.char_state is CharState.IN_AIR and s.physics.support is Support.NONE
    assert s.physics.on_ground is False and s.physics.fall_time == 0.4
    door, chest = s.lock("00016B61"), s.lock("00000C0C")
    assert door and (door.locked, door.lock_level, door.key, door.link) == (True, 60, "0000ABCD", "00000BEE")
    assert door.dest_pos == (9.0, 8.0, 7.0)
    assert chest and not chest.is_door and chest.locked is False and chest.key is None  # form 0 is no key
    assert s.furniture and s.furniture[0].ref == "000000F1"
    quest = s.quest("0x0001E723")
    assert quest and quest.completed is False and quest.done_stages == {10, 20, 40}


def test_a_snapshot_does_not_change_with_the_observation() -> None:
    obs = {**OLD, "pos": [1.0, 2.0, 3.0]}
    s = WorldSnapshot.from_obs(obs)
    obs["pos"][0] = 99.0
    assert s.pos == (1.0, 2.0, 3.0)
    assert hash(s) == hash(WorldSnapshot.from_obs({**OLD, "pos": [1.0, 2.0, 3.0]}))
    with pytest.raises(dataclasses.FrozenInstanceError):
        s.hp = 1.0  # type: ignore[misc]


@pytest.mark.parametrize("obs", [
    {}, {"possessions": None, "nearby": None, "body": None, "pos": None},
    {"pos": [1.0, None, 2.0], "body": {"char_state": 11, "support": 9, "ground_normal": []}},
    {"possessions": {"stacks": [{"id": None}, {"id": "xyz"}]}, "nearby": [{"ft": 24, "ref": None}]},
])
def test_a_broken_or_empty_observation_is_no_error(obs: dict[str, Any]) -> None:
    s = WorldSnapshot.from_obs(obs)
    assert s.pos is None and s.physics.char_state is None and not s.stacks and s.locks == ()


def test_a_poison_may_come_as_a_name() -> None:
    row = {"id": "00000C35", "count": 1, "poison": "Drothmeri"}
    s = WorldSnapshot.from_obs({"possessions": {"stacks": [row]}})
    assert s.held("00000C35")[0].poison == "Drothmeri"


def test_unlocked_door_differs_from_unreadable_door() -> None:
    obs = {
        "nearby": [
            {"ref": "0x0000AA01", "base": "0x0000BB01", "ft": 24, "pos": [1.0, 2.0, 3.0], "locked": 0},
            {"ref": "0x0000AA02", "base": "0x0000BB02", "ft": 24, "pos": [4.0, 5.0, 6.0]},
        ]
    }
    s = WorldSnapshot.from_obs(obs)
    unlocked = s.lock("0x0000AA01")
    unknown = s.lock("0x0000AA02")
    assert unlocked is not None and unlocked.locked is False and unlocked.lock_level is None
    assert unknown is not None and unknown.locked is None and unknown.lock_level is None


def test_optional_runtime_stack_metadata_preserves_zero_and_false():
    gear = dict(id="FF012345", ft=20, name="Iron", weight=0, gold_value=0, rating=2.5,
                slot="head", skill="Heavy Armor", quest_item=0, enchanted=True,
                max_health=100, max_charge=0)
    bare = dict(id=gear["id"], ft=20)
    state = WorldSnapshot.from_obs({"possessions": {"stacks": [gear, bare]}})
    first, second = state.stacks
    assert first.name == "Iron" and first.slot == "head" and first.skill == "Heavy Armor"
    assert (first.weight, first.gold_value, first.rating) == (0, 0, 2.5)
    assert first.quest_item is False and first.enchanted is True
    assert (first.max_health, first.max_charge) == (100, 0)
    assert all(getattr(second, key) is None for key in gear.keys() - bare.keys())
    gear["rating"] = 1000
    assert first.rating == 2.5 and first.index != second.index


def test_invalid_equipment_metadata_is_unknown():
    row = dict(id="FF000001", name={}, slot=" ", weight=float("nan"), rating=-1,
               gold_value=True, max_charge=-3, max_health="100", skill=[])
    stack = WorldSnapshot.from_obs({"possessions": {"items": [row]}}).stacks[0]
    assert all(getattr(stack, key) is None for key in row.keys() - {"id"})


def test_a_pack_is_read_once_and_a_changed_one_again():
    rows = [{"id": "0000000F", "count": 3}]
    first = WorldSnapshot.from_obs({"possessions": {"items": rows}}).stacks
    assert WorldSnapshot.from_obs({"possessions": {"items": rows}}).stacks is first
    rows[0]["count"] = 4
    assert WorldSnapshot.from_obs({"possessions": {"items": rows}}).stacks[0].count == 4
    rows.append({"id": "0000000A", "count": 1})
    assert len(WorldSnapshot.from_obs({"possessions": {"items": rows}}).stacks) == 2
