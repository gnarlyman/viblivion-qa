"""Sigil stones on her own gear, and the gear that comes of it (AI-891)."""

from __future__ import annotations

import struct
from types import SimpleNamespace

import pytest

from vibqa.play import apparel, chores, kit, made_gear, market, sigil
from vibqa.play import magic as M

CUIRASS, BOOTS, HELMET, DAGGER, CLUB, RING = (f"0000000{n}" for n in range(1, 7))
WARD, FIRE, LIGHT, BLADE, FEATHER = (f"0000001{n}" for n in range(5))
MADE = "FF000D01"
PLATE = apparel.Piece("Daedric Cuirass", 0x04, 22.5, 90.0, False, True, 700)
GEAR = {CUIRASS: PLATE, BOOTS: apparel.Piece("Daedric Boots", 0x20, 7.5, 24.0, False, True, 500),
        HELMET: apparel.Piece("Helm of Ferocity", 0x02, 6.0, 8.0, True, True, 300),
        RING: apparel.Piece("Gold Ring", 0x40, 0, 0.1, False)}
ARMS = {DAGGER: apparel.Weapon("Daedric Dagger", "Blade", False, 15, 1.4, 400, 8, False, 0.6, True),
        CLUB: apparel.Weapon("Rusty Dagger", "Blade", False, 3, 1.4, 40, 3, False, 0.6)}


def _does(effect, size, where="self", **more):
    return {"effect": effect, "magnitude": size, "range": where, "hostile": where != "self",
            "detrimental": False, **more}


NAME = "Transcendent Sigil Stone"
STONES = {
    WARD: sigil.Stone(NAME, [_does("Soul Trap", 0, "touch")], [_does("Resist Magic", 20)]),
    FIRE: sigil.Stone(NAME, [_does("Fire Damage", 25, "touch")], [_does("Resist Fire", 35)]),
    LIGHT: sigil.Stone(NAME, [_does("Fire Damage", 15, "touch")], [_does("Light", 75)]),
    BLADE: sigil.Stone(NAME, [_does("Disintegrate Weapon", 50, "touch")],
                       [_does("Fortify Skill", 12, skill="Blade")]),
    FEATHER: sigil.Stone(NAME, [_does("Burden", 100, "touch")], [_does("Feather", 125)])}


def _her(stones, worn=(CUIRASS, BOOTS, HELMET, DAGGER), pack=(CLUB,), armorer=80, blade=90, **more):
    items = [dict(id=f, ft=33 if f in ARMS else 20, count=1, equipped=f in worn) for f in (*worn, *pack)]
    items += [dict(id=f, ft=42, count=1, equipped=False) for f in stones]
    names = {f: thing.name for f, thing in (*GEAR.items(), *ARMS.items(), *STONES.items())}
    s = SimpleNamespace(
        cur={"mode": 1, "possessions": {"items_complete": True, "items": items}}, goal={}, new_game=True,
        apparel=apparel.Catalog(dict(GEAR), dict(ARMS)), sigil_stones=STONES, commerce={}, broken_items=set(),
        saved_stats={"skills": {"Armorer": armorer, "Blade": blade, "Blunt": 20, "Heavy Armor": 90}}, **more)
    s.name_of = lambda ref, base: made_gear.name(s, base) or names.get(base)
    return s


def _plan(s):
    return {u.piece: u.stone for u in sigil.uses(s)}


def test_each_stone_goes_where_it_does_the_most():
    s = _her([WARD, FIRE, LIGHT, BLADE])
    # The dagger takes the stronger fire. Light changes only what she sees, and the helmet has its own magic.
    assert _plan(s) == {DAGGER: FIRE, CUIRASS: WARD, BOOTS: BLADE}
    assert [u.called for u in sigil.uses(s)] == [
        "Daedric Dagger of Fire", "Daedric Cuirass of Warding", "Daedric Boots of Blade"]
    assert BLADE not in _plan(_her([WARD, FIRE, BLADE], blade=100)).values()  # nothing above 100
    assert _plan(_her([LIGHT], worn=(CUIRASS, HELMET), pack=())) == {}


def test_a_ring_from_the_pack_serves_and_before_armorer_50_only_that():
    """A hammer takes enchanted gear from Armorer 50 on. A ring does not wear out."""
    assert _plan(_her([WARD, FIRE], pack=(RING,), armorer=30)) == {RING: WARD}
    assert "Armorer 50" in sigil._why_not(_her([WARD], armorer=30))


def test_what_a_quest_or_a_script_needs_is_left_alone():
    s = _her([WARD, FIRE])
    s.quest_items = {FIRE, CUIRASS}
    s.commerce = {DAGGER: {"scripted": True}}
    assert _plan(s) == {BOOTS: WARD}


def test_two_things_never_get_the_same_name():
    s = _her([WARD, WARD], worn=(CUIRASS,), pack=(RING,))
    s.name_of = lambda ref, base: "Ring"
    assert [u.called for u in sigil.uses(s)] == ["Ring of Warding", "Ring of Warding II"]


def test_the_menu_tells_which_stone_it_is():
    s = _her([WARD, FIRE, LIGHT, BLADE])
    for stone, says in ((FIRE, ["Fire Damage 25 pts on Touch", "Resist Fire 35% on Self"]),
                        (LIGHT, ["Fire Damage 15 pts on Touch", "Light 75 ft on Self"]),
                        (BLADE, ["Disintegrate Weapon 50 pts on Touch", "Fortify Blade 12 pts on Self"])):
        s.cur["menu_tiles"] = [{"n": "sigil_known_effect_text", "s": t} for t in says]
        assert sigil.opened(s) == stone
    s.cur["menu_tiles"] = []
    assert sigil.opened(s) is None


def _sub(tag, data):
    return tag + struct.pack("<H", len(data)) + data


def _bodies():
    """A cuirass and its enchantment as the save keeps them."""
    armor = b"".join((
        _sub(b"FULL", b"Daedric Cuirass of Warding\0"), _sub(b"ENAM", struct.pack("<I", 0xFF000D00)),
        _sub(b"BMDT", struct.pack("<HBB", 0x04, 0x80, 0)),
        _sub(b"DATA", struct.pack("<HIIf", 2250, 4800, 700, 90.0))))
    spell = b"".join((
        _sub(b"ENIT", struct.pack("<4I", 3, 0, 0, 0)), _sub(b"EFID", b"REMA"),
        _sub(b"EFIT", struct.pack("<4s4Ii", b"REMA", 20, 0, 0, 0, 0))))
    return [("ENCH", 0xFF000D00, 0, spell), ("ARMO", 0xFF000D01, 0, armor), ("ALCH", 0xFF000D02, 0, b"")]


def test_the_save_tells_what_was_made():
    made = made_gear._read(_bodies(), {b"REMA": M._BaseEffect("Resist Magic", 0)})
    assert set(made) == {MADE}
    kind, gear, (effect,) = made[MADE]
    assert kind == "ARMO" and gear == apparel.Piece("Daedric Cuirass of Warding", 4, 22.5, 90.0, True, True)
    assert gear.health == 700 and effect["effect"] == "Resist Magic" and effect["magnitude"] == 20


def test_what_she_made_is_gear_like_any_other_and_stays_on():
    s = _her([], worn=(MADE,), pack=(CUIRASS,), training=SimpleNamespace(gear={}, durability={}))
    assert made_gear.unknown(s)
    shared = s.apparel, s.training
    made_gear.adopt(s, made_gear._read(_bodies(), {b"REMA": M._BaseEffect("Resist Magic", 0)}))
    assert not made_gear.unknown(s) and MADE not in shared[0].by_id and not shared[1].durability
    assert s.name_of(None, MADE) == "Daedric Cuirass of Warding" and kit.suits(s, s.apparel.by_id[MADE])
    assert s.training.durability[MADE] == ("ARMO", "Daedric Cuirass of Warding", 700, True)
    assert s.training.gear[MADE] == "Heavy Armor" and s.weights[MADE] == 90.0
    # The plain one in the pack is as strong, and no reason to change. Nor is the made one for sale.
    assert chores.better_carried(s) == [] and MADE in market.kept(s)
    made, plain = s.cur["possessions"]["items"]
    made["equipped"], plain["equipped"] = False, True
    assert chores.better_carried(s) == ["Daedric Cuirass of Warding"]


@pytest.mark.parametrize(
    "obs, failed, now", [({}, False, True), ({"mode": 2}, False, False), ({}, True, False)])
def test_by_itself_only_in_peace_and_not_after_a_failure(monkeypatch, obs, failed, now):
    s = _her([WARD])
    s.cur.update(obs)
    monkeypatch.setattr(sigil.foes, "hint", lambda session: None)
    if failed:
        sigil.session_failed(s, "not_named")
    assert sigil.ready(s) is now
    monkeypatch.setattr(sigil.foes, "hint", lambda session: "someone is after you")
    assert not sigil.ready(s)


def test_what_was_made_is_saved_at_once(monkeypatch):
    s = _her([WARD])
    monkeypatch.setattr(sigil.foes, "hint", lambda session: None)
    monkeypatch.setattr(sigil, "work", lambda run: ([{"name": "Daedric Cuirass of Warding"}], None))
    assert sigil.enchant(s)["outcome"] == "done" and s._progress_event == "sigil_stone"
    s = _her([WARD])
    monkeypatch.setattr(sigil, "work", lambda run: ([], "not_named"))
    assert sigil.enchant(s)["outcome"] == "enchanting_failed" and not hasattr(s, "_progress_event")


def test_the_name_is_typed_key_by_key():
    """The shim refuses a line of text in a turn, and that ended the session."""
    assert sigil._taps("A b") == [
        "0 key_down 0x2A", "1 key_down 0x1E", "3 key_up 0x1E", "4 key_up 0x2A",
        "7 key_down 0x39", "9 key_up 0x39", "13 key_down 0x30", "15 key_up 0x30"]
    s = _her(list(STONES), pack=(CLUB, RING))
    assert all(sigil._taps(u.called) for u in sigil.uses(s))


@pytest.mark.parametrize("cursor", ["|", "\x7f", ""])
def test_the_blinking_cursor_is_no_part_of_the_name(monkeypatch, cursor):
    """Veyra's five names were taken, and Urzara's was not: its cursor was at the other half of its blink."""
    s = _her([WARD], seq=8)
    s.step = lambda turn, phase: s.cur.update(
        menu_tiles=[{"n": "sigil_name_text", "s": f"Ebony Shield of Warding{cursor}"}]) or {"frames_run": 150}
    run = sigil._Work(s)
    monkeypatch.setattr(run, "field", lambda name: {"i": 0})
    monkeypatch.setattr(run, "pick", lambda i: "clicked")
    assert run.type("Ebony Shield of Warding") and not run.type("Ebony Shield")


def test_one_of_several_alike_gets_a_stone(monkeypatch):
    """Four pairs of boots lay in the pack as one row, and three stones went into boots."""
    s, put = _her([WARD, FEATHER, BLADE], worn=(BOOTS, CUIRASS), pack=()), []
    s.cur["possessions"]["items"][0]["count"] = 4
    run = sigil._Work(s)

    def put_on(use):
        """The game takes a spare pair, so the plain one is still on."""
        put.append(use.piece)
        items = s.cur["possessions"]["items"]
        items.remove(next(i for i in items if i["id"] == use.stone))
        return "done"

    monkeypatch.setattr(sigil, "opened", lambda session: sigil.uses(s, put)[0].stone)
    for name, does in (("open_pack", lambda: True), ("another", lambda name, tried: True), ("put_on", put_on),
                       ("back", lambda: False), ("leave", lambda: True),
                       ("wear", lambda names, blunt, arm: worn.extend(names))):
        monkeypatch.setattr(run, name, does)
    worn = []
    done, why = sigil.work(run)
    assert why is None and put == [CUIRASS, BOOTS] and len(done) == len(worn) == 2
    assert len(sigil.held(s)) == 1  # kept for the next new piece


def test_behind_a_stone_of_no_use_the_next_of_that_name_is_opened(monkeypatch):
    """All stones of a rank are called the same. The game was asked for the first one again."""
    s, opened = _her([LIGHT, WARD]), []
    rows = [{"i": 3 + n, "label": NAME, "_place": 40 + n} for n in range(3)]
    monkeypatch.setattr(sigil.loot, "_menu", lambda session: {"kind": "inventory", "options": rows})
    run = sigil._Work(s)
    monkeypatch.setattr(run, "show", lambda name, tab: rows[0])
    monkeypatch.setattr(run, "pick", lambda i: opened.append(i) or "clicked")
    monkeypatch.setattr(run, "wait_for", lambda *kinds: kinds[0])
    tried = set()
    assert [run.another(NAME, tried) for _ in range(4)] == [True, True, True, False]
    assert opened == [3, 4, 5]
