"""Which better self-heal she could learn, and from whom (AI-1303)."""

from types import SimpleNamespace

import pytest

from vibqa.play import heal_spells, market


def _heal(points, seconds=0):
    return [{"effect": "Restore Health", "code": "REHE", "range": "self", "magnitude": points,
             "duration": seconds, "detrimental": False, "hostile": False}]


SPELLS = {"000A9822": ("Heal Major Wounds", _heal(25), 25),
          "000AA03A": ("Heal Greater Wounds", _heal(20, 2), 50),
          "000AA03B": ("Heal Superior Wounds", _heal(25, 4), 75),
          "00083714": ("Heal Legen~dary Wounds", _heal(30, 6), 100)}


def _teaches(*forms):
    return {"offers": ["Spell merchant"], "spells": [
        {"name": SPELLS[f][0], "effects": ["Restore Health"], "base_min_skill": SPELLS[f][2]} for f in forms]}


def her(skill, pool=250.0, gold=30000, known=("000A9822",), **more):
    magic = SimpleNamespace(
        describe=lambda fid: {"kind": "spell", "name": SPELLS[fid][0], "effects": SPELLS[fid][1]},
        spell=lambda name: next(e for n, e, _ in SPELLS.values() if n == name))
    pack = {"spells": [{"id": f} for f in known], "spells_complete": True, "max_mp": pool,
            "items": [{"id": "0000000F", "count": gold}], "stacks_complete": True}
    return SimpleNamespace(
        cur={"possessions": pack, "game_hour": 12.0}, magic=magic,
        saved_stats={"skills": {"Restoration": skill}},
        training=SimpleNamespace(schools={}, spell_min_skill={}),
        world=SimpleNamespace(providers={"0000364D": _teaches("000A9822", "000AA03B"),
                                         "0000A127": _teaches("000A9822", "000AA03A"),
                                         "00034EBE": _teaches("00083714")}), **more)


@pytest.mark.parametrize("skill, more, best", [
    (100, {}, "Heal Legen~dary Wounds"), (76, {}, "Heal Superior Wounds"), (65, {}, "Heal Greater Wounds"),
    (40, {}, None),  # she cannot cast any of them yet
    (76, {"pool": 112.0}, "Heal Greater Wounds"),  # the other takes more than she has to spare
    (76, {"gold": 2000}, "Heal Greater Wounds"), (76, {"gold": 300}, None),
    (76, {"known": ("000A9822", "000AA03B")}, None),
])
def test_the_best_heal_is_the_one_that_she_can_cast_and_pay(skill, more, best):
    rows = heal_spells.lessons(her(skill, **more))
    assert (rows[0].name if rows else None) == best


def test_whoever_she_talks_to_sells_her_their_best():
    s = her(100)
    assert heal_spells.from_them(s, "0000364D") == ["Heal Superior Wounds"]
    assert heal_spells.from_them(s, "0000A127") == ["Heal Greater Wounds"]
    assert heal_spells.from_them(s, "00000001") == heal_spells.from_them(s, None) == []


def test_the_plan_hears_what_it_gives_and_who_teaches_it(monkeypatch):
    monkeypatch.setattr(market, "_open_shop", lambda s, refs: ("Ohtesse", "Cheydinhal", "")
                        if refs == {"0000364D"} else None)
    text = heal_spells.advice(her(80, ui_memory=None))
    assert "Heal Superior Wounds: 100 health a cast" in text and "Ohtesse in Cheydinhal" in text
    assert heal_spells.nearest(her(80, ui_memory=None)) == "Ohtesse"
    # The very best is taught by somebody that no way leads to. Then it is the next.
    assert "Heal Superior Wounds" in heal_spells.advice(her(100, ui_memory=None))
    assert heal_spells.advice(her(40, ui_memory=None)) == ""
