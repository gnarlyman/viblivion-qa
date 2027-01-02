"""AI-908: whoever leads her for a quest is followed, before the map, loot and repairs."""

from __future__ import annotations

import struct
from types import SimpleNamespace

import pytest

from vibqa.play import guides, onward, quest_log
from vibqa.play.guides import Ask, Lead

OREYN, FORM, QUEST, ATATAR, LORIA = "00023510", "000234C0", 0x2D71B, 0x2C5C2, 0x2907
LEADS = Lead(QUEST, (Ask(67, ATATAR, 0, 0.0, False, frozenset({ATATAR, LORIA})),
                     Ask(58, QUEST, 0, 40.0, False)))


def _sub(tag, data):
    return tag + struct.pack("<H", len(data)) + data


def _rec(tag, form, *subs):
    body = b"".join(subs)
    return tag + struct.pack("<IIII", len(body), 0, form, 0) + body


def _group(tag, *recs):
    body = b"".join(recs)
    return b"GRUP" + struct.pack("<I", 20 + len(body)) + tag + struct.pack("<II", 0, 0) + body


def _pack(form, kind, *asks, whom=0x14):
    return _rec(b"PACK", form, _sub(b"PKDT", struct.pack("<IB3x", 0, kind)),
                _sub(b"PTDT", struct.pack("<iIi", 0, whom, 500)),
                *(_sub(b"CTDA", struct.pack("<IfIIII", *ask, 0, 0)) for ask in asks))


def test_who_leads_her_is_read_from_the_packages(tmp_path):
    stage = (0, 40.0, 58, QUEST)
    esm = tmp_path / "Oblivion.esm"
    esm.write_bytes(
        _rec(b"TES4", 0)
        + _group(b"NPC_", *(_rec(b"NPC_", 0x100 + n, _sub(b"PKID", struct.pack("<I", 0x200 + n)))
                            for n in range(5)))
        + _group(b"CELL", *(_rec(b"CELL", form, _sub(b"EDID", name)) for form, name in (
            (ATATAR, b"Atatar\0"), (LORIA, b"ATATAR04\0"), (0x2C56F, b"Arpenia\0"))))
        + _group(b"PACK", _pack(0x200, 2, (0, 0.0, 67, ATATAR), stage),
                 _pack(0x201, 1, stage),  # he follows her
                 _pack(0x202, 2, stage, whom=0x999),  # he leads somebody else
                 _pack(0x203, 2, stage, (0, 1.0, 79, QUEST)),  # a variable says whether he has begun
                 _pack(0x204, 2)))
    assert guides.load(esm) == {"00000100": (LEADS,)}


@pytest.mark.parametrize("stage, cell, leads", [
    (40, 0x2C56F, True), (40, ATATAR, False), (40, LORIA, False), (35, 0x2C56F, False), (50, 0x2C56F, False)])
def test_he_leads_at_his_stage_until_they_are_there(stage, cell, leads):
    assert guides.holds(LEADS, stage, cell) is leads


def test_one_of_two_rooms_is_enough():
    inside = Lead(1, (Ask(58, 1, 0, 40.0, False), Ask(67, 7, 0, 1.0, True), Ask(67, 8, 0, 1.0, True)))
    assert [guides.holds(inside, 40, cell) for cell in (7, 8, 9)] == [True, True, False]


def _player(stage=40, cell=0x2C56F, **row):
    oreyn = {"ref": f"0x{OREYN}", "base": f"0x{FORM}", "ft": 35, "pos": [300, 0, 0], "dead": 0, "hostile": 0,
             **row}
    return SimpleNamespace(
        new_game=True, driver=SimpleNamespace(name="codex-cli"), survey=[], survey_query="", names_index=None,
        _onward=None, _onward_told={}, guides={FORM: (LEADS,)}, completed_quests=[], saved_journal=None,
        quest_catalog={QUEST: quest_log.Quest("Azani Blackheart", ())},
        name_of=lambda ref, base: "Modryn Oreyn" if ref == OREYN else None,
        cur={"mode": 1, "cell_id": f"0x{cell:08X}", "cflags": 1, "pos": [0, 0, 0], "hp": 100.0, "hud": [],
             "active_quest": f"0x{QUEST:08X}", "active_quest_stage": stage, "nearby": [oreyn],
             "possessions": {"max_hp": 100.0}, "target": None})


def _seen(action="menu_select", outcome="clicked"):
    return {"mode": "game", "last": {"action": action, "result": {"outcome": outcome}}}


def test_she_goes_with_whoever_leads_her_after_the_talk(monkeypatch):
    monkeypatch.setattr(onward, "ON", True)
    s = _player()
    for last in (_seen(), _seen("follow", "followed"), _seen("follow", "hostile_near")):
        out, said = onward.decide(s, last, "")
        assert out["action"] == {"type": "follow", "ref": OREYN}
        assert said["why"] == "Modryn Oreyn leads the way for Azani Blackheart"
    assert s._onward["next"] == "follow"  # out of sight, she looks for him


@pytest.mark.parametrize("other", [
    {"stage": 50}, {"dead": 1}, {"hostile": 1}, {"pos": [9000, 0, 0]}, {"base": "0x00000001"},
    # batch1_neutral_198-200 in a farther part of Atatar: each waited for the other, and all three stalled.
    {"follows": 1, "cell": LORIA}])
def test_nobody_leads_her(other):
    assert guides.step(_player(**other), _seen()) is None


def test_he_leads_though_the_game_still_counts_him_as_a_follower():
    """After the talk in Arpenia it did until the next door (vanilla_new_good_064)."""
    assert guides.step(_player(follows=1), _seen())["action"] == {"type": "follow", "ref": OREYN}


def test_with_an_enemy_on_her_she_fights_first():
    s = _player()
    s.cur["nearby"].append({"ref": "0x00000099", "base": "0x00000098", "ft": 36, "pos": [200, 0, 0],
                            "dead": 0, "hostile": 1})
    assert guides.step(s, _seen()) is None


def test_a_guide_who_stands_still_does_not_hold_her_for_ever():
    s = _player()
    assert guides.step(s, _seen())
    idle = {"mode": "game", "last": {"action": "follow", "result": {"outcome": "stationary", "frames": 900}}}
    waits = [bool(guides.step(s, idle)) for _ in range(6)]
    assert waits == [True] * (guides.IDLE - 1) + [False] * (7 - guides.IDLE)
    s.cur["active_quest_stage"] = 41
    assert guides.step(s, _seen()) is None
    s.cur["active_quest_stage"] = 40
    assert guides.step(s, _seen()) is None  # the same leg of the same quest


def test_without_a_way_to_them_she_lets_some_time_pass():
    # In Arpenia four follows in a row asked for the same way in the same moment.
    s, none = _player(), _seen("follow", "no_safe_route")
    assert guides.step(s, none)["action"] == {"type": "wait", "ms": guides.PAUSE}
    assert guides.step(s, _seen("wait", "quiet"))["action"]["type"] == "follow"
