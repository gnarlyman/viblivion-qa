"""AI-818: failing gear is mended before she goes on. batch1_neutral_044 was told of a helmet at 0 percent,
had hammers and nobody near, went on with the plan and met the next troll."""

from types import SimpleNamespace

import pytest

from vibqa.play import field_repair, onward

HELMET, SWORD = "0x00000010", "0x00000011"
TROLL = {"ref": "0xFF000001", "base": "0x00000099", "ft": 36, "pos": [300.0, 0, 0], "dist": 300.0,
         "hostile": 1, "dead": 0, "hp": 90.0}


def _player(wear=400, hammers=3, blows=0, nearby=(), **obs):
    held = {"items_complete": True, "items": [
        {"id": HELMET, "count": 1, "equipped": True, "ft": 20},
        {"id": SWORD, "count": 1, "equipped": True, "ft": 33},
        *([{"id": "0x0000000C", "count": hammers, "ft": 27}] if hammers else [])]}
    return SimpleNamespace(
        new_game=True, driver=SimpleNamespace(name="codex-cli"), _onward={"to": None}, _onward_told={},
        saved_wear={HELMET: wear}, saved_whole={SWORD}, _blows=blows, world=None, names_index=None,
        broken_items=(),
        training=SimpleNamespace(durability={HELMET: ("ARMO", "Dwarven Helmet", 400, False),
                                             SWORD: ("WEAP", "Steel Longsword", 200, False)}),
        cur={"mode": 1, "cell_id": "0x00000001", "pos": [0, 0, 0], "hp": 300.0, "nearby": list(nearby),
             "body": {}, "possessions": held, **obs})


SEEN = {"mode": "game"}


def test_a_broken_helmet_is_mended_before_she_goes_on():
    s = _player(wear=0)
    out = onward._mend(s, SEEN)
    assert out["action"] == {"type": "repair"} and "0%" in out["why"] and s._onward is None


@pytest.mark.parametrize("s,seen", [
    (_player(wear=200), SEEN), (_player(wear=0, hammers=0), SEEN), (_player(wear=0, nearby=[TROLL]), SEEN),
    (_player(wear=0, mode=2), {"mode": "menu"}), (_player(wear=0), {**SEEN, "pursuit": {"refs": 1}}),
    (_player(wear=0, body={"underwater": 1}), SEEN), (_player(blows=20), SEEN),
])
def test_not_when_it_can_wait_or_cannot_be_done(s, seen):
    assert onward._mend(s, seen) is None


def test_after_a_hard_fight_the_last_reading_is_not_believed():
    s = _player()
    field_repair.struck(s, {"blows_taken": 44, "blows_blocked": 17})  # its three minutes with a Painted Troll
    assert "61 blows" in onward._mend(s, SEEN)["why"]
    field_repair.tried(s)
    assert onward._mend(s, SEEN) is None


def test_what_hammers_do_not_mend_is_tried_once():
    s = _player(wear=100)
    assert onward._mend(s, SEEN)
    field_repair.tried(s)  # the pack was open, and it is still at 25 percent
    assert onward._mend(s, SEEN) is None
    s.saved_wear[HELMET] = 40
    assert onward._mend(s, SEEN)  # worse than then
    s.saved_wear[HELMET] = 400
    assert onward._mend(s, SEEN) is None  # a smith saw to it, and it counts afresh
    s.saved_wear[HELMET] = 160
    assert onward._mend(s, SEEN)


def test_what_is_broken_off_is_tried_twice():
    s = _player(wear=0)
    assert [bool(onward._mend(s, SEEN)) for _ in range(4)] == [True, True, False, False]
