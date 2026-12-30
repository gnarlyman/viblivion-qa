"""Who took all her things, and has them (AI-401)."""

import struct
from types import SimpleNamespace

import pytest

from vibqa.play import afoot, apparel, keeper, loot, onward, preparation
from vibqa.play.ui.memory import ui_memory

HARROW, SWORD, DAGGER = "0003391B", "00000041", "00022C29"
KINDS = [SWORD, *(f"000000{n:02X}" for n in range(0x50, 0x59))]
CATALOG = apparel.Catalog({}, {
    SWORD: apparel.Weapon("Steel Longsword", "Blade", False, 12, 1.0, 200, 24, False),
    "00000099": apparel.Weapon("Silver Dagger", "Blade", False, 8, 1.4, 90, 6, False)})


def _obs(*held, menu=0, foe=None, harrow=0, dagger=78.0):
    near = [dict(ref=HARROW, base="00033905", ft=35, pos=[168.0, 0.0, 0.0], dead=harrow, hostile=0),
            dict(ref=DAGGER, base="00000099", ft=33, pos=[0.0, dagger, 0.0])]
    if foe is not None:
        near.append(dict(ref="000000F1", base="000000F2", ft=35, pos=[foe, 0.0, 0.0], dead=0, hostile=1))
    return dict(mode=2 if menu else 1, top_menu=menu, pos=[0.0, 0.0, 0.0], nearby=near, cell_id="0x0001E8CD",
                hp=200.0, nearby_ok=True,
                possessions=dict(items_complete=True, items=[
                    dict(id=f, ft=33 if f == SWORD else 27, count=1, equipped=f == SWORD) for f in held]))


def _session(obs, **more):
    return SimpleNamespace(cur=obs, _stash={}, apparel=CATALOG, new_game=True, world=None, saved_stats={},
                           name_of=lambda ref, base: {HARROW: "Harrow", DAGGER: "Silver Dagger"}.get(ref),
                           **more)


def test_what_went_in_one_conversation_is_on_the_one_she_spoke_with():
    s = _session(_obs(*KINDS))
    keeper.note(s, _obs(*KINDS, menu=keeper.DIALOGUE), _obs("000000AA", menu=keeper.DIALOGUE))
    assert keeper.of(s)["name"] == "Harrow" and len(keeper.of(s)["items"]) == len(KINDS)
    assert "Harrow has all your things" in keeper.advice(s, _obs("000000AA"))
    keeper.note(s, _obs("000000AA"), _obs(*KINDS[:6]))  # taken back
    assert keeper.of(s) is None and keeper.advice(s, _obs()) is None


@pytest.mark.parametrize("before, after, menu", [
    (KINDS, KINDS[:7], keeper.DIALOGUE),  # sold three things
    (KINDS, [], 0),  # not in a conversation
    (KINDS[:4], [], keeper.DIALOGUE),  # she had next to nothing
])
def test_a_sale_or_a_gift_is_no_robbery(before, after, menu):
    s = _session(_obs(*before))
    keeper.note(s, _obs(*before, menu=menu), _obs(*after, menu=menu))
    assert keeper.of(s) is None


def test_her_things_are_taken_from_the_body_first():
    s = _session(_obs())
    keeper.note(s, _obs(*KINDS, menu=keeper.DIALOGUE), _obs(menu=keeper.DIALOGUE))
    dead = _obs(harrow=1)
    s.cur = dead
    assert preparation.arm_offers(s, dead)[0]["action"] == {"type": "loot", "ref": HARROW}
    ui_memory(s).arm_tries[HARROW] = loot.ARM_TRIES
    assert preparation.arm_offers(s, dead)[0]["id"] == "arm_yourself"


def test_without_a_weapon_the_free_one_is_fetched_without_a_question():
    s = _session(_obs(), opt=SimpleNamespace(goal="own_life"))
    move = onward._arm(s, {"mode": "game"})
    assert move["action"] == {"type": "loot", "ref": DAGGER} and "Silver Dagger" in move["why"]
    assert onward._arm(s, {"mode": "menu"}) is None
    ui_memory(s).arm_tries[DAGGER] = loot.ARM_TRIES  # three walks did not get there
    assert onward._arm(s, {"mode": "game"}) is None
    s = _session(_obs(SWORD))
    assert onward._arm(s, {"mode": "game"}) is None
    assert {"arm_yourself", "own_things"} <= afoot.AT_ONCE


@pytest.mark.parametrize("change, offered", [
    ({}, True), ({"hp": 100.0}, False), ({"foe": 2700.0}, False), ({"foe": 3300.0}, True),
    ({"foe": 600.0, "side": 3}, True), ({"law": True}, False),
    ({"harrow": 1}, False)])
def test_the_one_who_has_her_things_is_attacked_when_alone(change, offered):
    """shara_after_035: the way out was locked, and Harrow walked behind her alone (AI-401)."""
    obs = {**_obs(DAGGER, harrow=change.get("harrow", 0), foe=change.get("foe")),
           "hp": change.get("hp", 200.0)}
    obs["possessions"]["max_hp"] = 200.0
    if "foe" in change:
        obs["nearby"][-1]["hostile"] = 0  # another cultist, far down the hall
    s = _session(obs, outlaws={} if "law" in change else {
        "00033905": frozenset({1, 2}), "000000F2": frozenset({change.get("side", 1)})})
    s._stash["keeper"] = {"ref": HARROW, "base": "00033905", "name": "Harrow", "items": {SWORD: 1}}
    assert bool(keeper.alone(s, obs)) is offered
    said = keeper.advice(s, obs)
    assert ("this is the moment" in said) is offered and ("no crime" in said) is (
        "law" not in change and "harrow" not in change)


def test_an_outlaw_belongs_to_no_lawful_faction(tmp_path):
    def rec(kind, fid, *subs):
        data = b"".join(struct.pack("<4sH", tag, len(raw)) + raw for tag, raw in subs)
        return struct.pack("<4sIII4x", kind, len(data), 0, fid) + data

    def group(kind, *records):
        body = b"".join(records)
        return struct.pack("<4sI4sI4x", b"GRUP", 20 + len(body), kind, 0) + body

    def npc(fid, *sides):
        return rec(b"NPC_", fid, *((b"SNAM", struct.pack("<IB3x", s, 0)) for s in sides))

    esm = tmp_path / "Oblivion.esm"
    esm.write_bytes(
        rec(b"TES4", 0)
        + group(b"FACT", rec(b"FACT", 1, (b"DATA", b"\x02")), rec(b"FACT", 2, (b"DATA", b"\x01")),
                rec(b"FACT", 3, (b"DATA", b"\x03")))
        + group(b"NPC_", npc(0x21, 1, 3), npc(0x22, 1, 2), npc(0x23)))
    assert keeper.outlaws(esm) == {"00000021": frozenset({1, 3})}


@pytest.mark.parametrize("foe, dagger, offered", [
    (600.0, 78.0, True), (100.0, 300.0, True), (300.0, 900.0, False)])
def test_in_a_fight_only_a_near_weapon_is_fetched(foe, dagger, offered):
    s = _session(_obs(foe=foe, dagger=dagger))
    assert bool(loot.arms(s)) is offered


def test_waking_from_a_dream_is_no_robbery():
    """The 24 things of the dream went and her own 125 came back with one line. Mazgra was told for five
    sessions that Henantier had everything she owned (AI-596)."""
    own = [f"000001{i:02X}" for i in range(30)]
    s = _session(_obs(*KINDS))
    keeper.note(s, _obs(*KINDS, menu=keeper.DIALOGUE), _obs(*own, menu=keeper.DIALOGUE))
    assert keeper.of(s) is None


def test_an_old_note_goes_once_she_has_plenty_again():
    s = _session(_obs(*KINDS))
    keeper.note(s, _obs(*KINDS, menu=keeper.DIALOGUE), _obs("000000AA", menu=keeper.DIALOGUE))
    few, plenty = [f"000001{i:02X}" for i in range(len(KINDS))], [f"000001{i:02X}" for i in range(30)]
    keeper.note(s, _obs(*few), _obs(*few))
    assert keeper.of(s)
    keeper.note(s, _obs(*plenty), _obs(*plenty))
    assert keeper.of(s) is None
