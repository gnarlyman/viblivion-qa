"""Poison on the blade. onward_try_041 died among Painted Trolls with six bottles of Turpentine (AI-472)."""

import struct
from types import SimpleNamespace

import pytest

from vibqa.play import poisons, skills, v3

TROLL, WOLF, SKELETON = "0001C5A0", "00000A01", "00000A02"
TURPENTINE, WEAK, STRONG, CURE = "000CD2DD", "00000B01", "00000B02", "00000B03"
KATANA, MACE = "00000C01", "00000C02"


def _harms(magnitude, effect="Damage Health", duration=0):
    return dict(effect=effect, magnitude=magnitude, duration=duration, hostile=True, detrimental=True)


ITEMS = {
    TURPENTINE: dict(name="Turpentine", kind="potion"),  # a script effect: the catalogue knows no more
    WEAK: dict(name="Weak Poison of Illness", kind="poison", effects=[_harms(5)]),
    STRONG: dict(name="Strong Poison of Illness", kind="poison", effects=[_harms(30)]),
    CURE: dict(name="Cure", kind="potion", effects=[dict(effect="Restore Health", magnitude=30, duration=1)]),
}


def game(*carried, hand=KATANA):
    items = [dict(id=fid, ft=40, count=2) for fid in carried] + [dict(id=hand, ft=33, count=1, equipped=True)]
    by_name = {i["name"]: i.get("effects") or [] for i in ITEMS.values()}
    return SimpleNamespace(
        magic=SimpleNamespace(describe=lambda fid: ITEMS.get(fid) or {},
                              lookup=lambda n, **_: by_name.get(n, [])),
        poisons=poisons.Poisons({TURPENTINE: (frozenset({TROLL}), 150.0)}, frozenset({SKELETON})),
        apparel=SimpleNamespace(weapons={KATANA: 1, MACE: 1}),
        cur={"possessions": dict(items=items, items_complete=True)}, seq=0,
        opt=SimpleNamespace(width=640, height=480))


def test_the_master_file_tells_whom_a_bottle_is_made_for_and_whom_none_harms(tmp_path):
    def sub(tag, raw):
        return struct.pack("<4sH", tag, len(raw)) + raw

    def group(kind, *records):
        rows = b"".join(struct.pack("<4sIII4x", kind, len(b), 0, fid) + b for fid, b in records)
        return struct.pack("<4sI4sI4x", b"GRUP", len(rows) + 20, kind, 0) + rows

    def ability(kind, percent):
        return sub(b"SPIT", struct.pack("<4I", kind, 0, 0, 0)) + sub(b"EFID", b"RSPO") + sub(
            b"EFIT", struct.pack("<4s5I", b"RSPO", percent, 0, 0, 0, 0))

    text = b"if ( GetIsID MS14PaintedTroll == 1 )\r\n  modav health -150\r\nendif"
    path = tmp_path / "poisons.esm"
    path.write_bytes(
        struct.pack("<4sIII4x", b"TES4", 0, 0, 0)
        + group(b"SCPT", (0x50, sub(b"SCTX", text)), (0x51, sub(b"SCTX", b"player.additem gold001 5")))
        + group(b"SPEL", (0x60, ability(4, 100)), (0x61, ability(0, 100)), (0x62, ability(4, 50)))
        + group(b"NPC_", (0x70, sub(b"EDID", b"Ghoul\0") + sub(b"SPLO", struct.pack("<I", 0x62))))
        + group(b"CREA", (0x1C5A0, sub(b"EDID", b"MS14PaintedTroll\0")),
                (0xA02, sub(b"EDID", b"Bones\0") + sub(b"SPLO", struct.pack("<I", 0x60))),
                (0xA03, sub(b"EDID", b"Mage\0") + sub(b"SPLO", struct.pack("<I", 0x61))))
        + group(b"ALCH", (0xCD2DD, sub(b"SCIT", struct.pack("<I", 0x50))),
                (0xB09, sub(b"SCIT", struct.pack("<I", 0x51)))))
    known = poisons.load(path)
    assert known.special == {TURPENTINE: (frozenset({TROLL}), 150.0)}
    assert known.proof == {SKELETON}  # a spell that must be cast first does not count, nor does half


def test_the_harm_depends_on_the_enemy():
    s = game()
    assert poisons.harm(s, TURPENTINE, "0x0001C5A0") == 150 and poisons.harm(s, TURPENTINE, WOLF) == 0
    assert poisons.harm(s, STRONG, WOLF) == 30 and poisons.harm(s, STRONG, SKELETON) == 0
    assert poisons.harm(s, CURE, WOLF) == 0
    assert poisons._points([_harms(0, "Paralyze", 3)]) == 45
    assert poisons._points([_harms(5, "Fire Damage", 4)]) == 20
    # Kept and picked up by the same measure.
    assert [poisons.kept(s, f) for f in (TURPENTINE, STRONG, WEAK, CURE)] == [True, True, False, False]
    assert [poisons.worth(s, ITEMS[f]["name"]) for f in (TURPENTINE, STRONG, WEAK, CURE)] == [
        True, True, False, False]


def test_the_best_bottle_for_this_enemy_and_none_wasted():
    s = game(TURPENTINE, STRONG, WEAK)
    assert poisons.ready(s, s.cur, TROLL, 235.0) == (TURPENTINE, "Turpentine", 150.0)
    assert poisons.ready(s, s.cur, TROLL, 40.0)[1] == "Strong Poison of Illness"  # 150 for 40 is a waste
    assert poisons.ready(s, s.cur, WOLF, 60.0)[0] == STRONG
    assert poisons.ready(s, s.cur, WOLF, 10.0) is None and poisons.ready(s, s.cur, WOLF, None) is None
    fists = game(TURPENTINE, hand="00000D01")
    assert poisons.ready(fists, fists.cur, TROLL, 235.0) is None


def test_the_enemy_is_shown_with_what_the_bottles_do_to_it():
    s = game(TURPENTINE)
    s.cur["pos"] = [0.0, 0.0, 0.0]
    s.cur["nearby"] = [dict(ref="0x0001D21B", base="0x0001C5A0", ft=36, hp=235.0, hostile=1, pos=[0, 0, 0]),
                       dict(ref="0x0001D21C", base="0x00000A01", ft=36, hp=60.0, hostile=1, pos=[0, 0, 0])]
    rows = [dict(ref="0001D21B", hostile=True), dict(ref="0001D21C", hostile=True), dict(ref="00000009")]
    poisons.annotate(s, {"nearby": rows})
    assert rows[0]["poison"].startswith("You carry 2 Turpentine. Each costs it 150 health.")
    assert not any("poison" in r for r in rows[1:])


@pytest.mark.parametrize("asks, said", [(["Yes", "No"], "Yes"), (["Ok"], "Ok")])
def test_the_question_is_answered_and_one_is_enough_until_the_next_hit(monkeypatch, asks, said):
    s, clicked = game(TURPENTINE), []
    s.cur.update(mode=2, top_menu=1, menu_class=1002)
    bottle = s.cur["possessions"]["items"][0]
    menus = [dict(kind="inventory", options=[dict(label="Turpentine", category="Potions", i=0)])]
    s.step = lambda tf, kind: {"frames_run": 2}

    def choose(_, i):
        label = menus[-1]["options"][i]["label"]
        clicked.append(label)
        if label == "Turpentine":
            menus.append(dict(kind="message", options=[dict(label=n, i=k) for k, n in enumerate(asks)]))
        else:
            menus.pop()
            bottle["count"] -= label == "Yes"
        return dict(steps=1, frames=2, outcome="clicked")

    monkeypatch.setattr(skills, "menu_select", choose)
    monkeypatch.setattr(v3, "menu_of", lambda *a, **kw: menus[-1])
    name, _, _ = poisons.smear(s, poisons.ready(s, s.cur, TROLL, 235.0))
    assert clicked == ["Turpentine", said]
    assert name == ("Turpentine" if said == "Yes" else None)
    assert poisons.ready(s, s.cur, TROLL, 235.0) is None  # that is on it now, or something else was before
    s.cur["possessions"]["items"][-1]["id"] = MACE
    assert poisons.ready(s, s.cur, TROLL, 235.0)  # another weapon has none
    assert poisons.spent(s) == (150.0 if said == "Yes" else 0.0) and poisons.spent(s) == 0.0
    s.cur["possessions"]["items"][-1]["id"] = KATANA
    assert poisons.ready(s, s.cur, TROLL, 235.0)
