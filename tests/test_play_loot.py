"""AI-364: one action searches the bodies and containers around, takes what is useful and leaves the rest."""

from types import SimpleNamespace

import pytest

from vibqa.play import apparel, locks, loot, protocol, quest_uses, skills, v3, zones
from vibqa.play.state import ItemRecord, StackView
from vibqa.play.ui import menus
from vibqa.play.ui.memory import ui_memory

NAMES = {"0000000F": "Gold", "0000000C": "Repair Hammer", "00000031": "Mythic Dawn Robe",
         "00000032": "Steel Boots", "000105E3": "Novice Mortar & Pestle", "000000C1": "Bandit",
         "000000C2": "Barrel", "00000033": "Pearl"}
CATALOG = apparel.Catalog(
    {"00000032": apparel.Piece("Steel Boots", 1 << 5, 4.5, 10.5, False, True),
     "00000034": apparel.Piece("Iron Boots", 1 << 5, 4.0, 9.0, False, True),
     "00000035": apparel.Piece("Fur Boots", 1 << 5, 9.0, 2.0, False, False)},
    {"00000041": apparel.Weapon("Steel Longsword", "Blade", False, 12, 1.0, 200, 24, False),
     "00000042": apparel.Weapon("Iron Shortsword", "Blade", False, 7, 1.2, 100, 8, False),
     "00000043": apparel.Weapon("Steel Claymore", "Blade", True, 18, 0.8, 300, 32, False),
     "00000044": apparel.Weapon("Iron Mace", "Blunt", False, 11, 0.9, 150, 20, False)})
FX = {"Potion of Healing": [{"effect": "Restore Health", "detrimental": False}],
      "Poison": [{"effect": "Damage Health", "detrimental": True}]}


def _session(items=(), weight=50.0, **extra):
    heal = [dict(code="REHE", effect="Restore Health", hostile=False, detrimental=False)]
    magic = SimpleNamespace(ingredients={"000000A1": ("Rat Meat", [], []),
                                         "000000A2": ("Lavender Sprig", heal, [])},
                            describe=lambda fid: {},
                            lookup=lambda name, potion=False: FX.get(name, []))
    possessions = dict(items=[dict(i) for i in items], items_complete=True, carry_weight=weight,
                       carry_capacity=225.0)
    return SimpleNamespace(cur={"possessions": possessions, "mode": 1, "pos": [0.0, 0.0, 0.0], "nearby": [],
                                "hp": 100.0, "crime_warning": False},
                           magic=magic, apparel=CATALOG, name_of=lambda ref, base: NAMES.get(base), seq=0,
                           opt=SimpleNamespace(width=640, height=480), **extra)


def _row(label, weight=1.0, value=0, category="Misc", **stats):
    return dict(i=0, label=label, category=category, stats=dict(weight=weight, value=value, **stats))


@pytest.mark.parametrize("row,why", [
    (_row("Gold", 0), "supply"), (_row("Repair Hammer", 1), "supply"), (_row("Lockpick", 0), "supply"),
    (_row("Mine Key", 0), "supply"), (_row("Gold Trimmed Shoes", 2, 8), None),
    (_row("Lavender Sprig", 0.1, 1, "Ingredients"), "ingredient"),
    (_row("Rat Meat", 1, 1, "Ingredients"), None),  # it brews nothing good
    (_row("Potion of Healing", 0.5, 20, "Potions"), "potion"),
    (_row("Poison", 0.5, 20, "Potions"), "valuable"),
    (_row("Novice Mortar & Pestle", 1, 5), None),  # one is carried already
    (_row("Apprentice Alembic", 7, 100), "alchemy tool"),
    (_row("Steel Boots", 10.5, 25, "Armor"), "better armor"),  # iron ones are worn
    (_row("Steel Boots", 10.5, 0, "Armor", condition=0), None),  # broken
    (_row("Fur Boots", 2, 1, "Armor"), None),  # light armor on a heavy armor build, and the feet are covered
    (_row("Steel Longsword", 24, 45, "Weapons"), "better weapon"),
    (_row("Steel Claymore", 32, 70, "Weapons"), None),  # leaves no hand for the shield
    (_row("Iron Mace", 20, 20, "Weapons"), "practice weapon"),  # the first Blunt one: it trains Strength
    (_row("Mythic Dawn Robe", 5, 2, "Apparel"), None),
    (_row("Pearl", 0.1, 50), "valuable"), (_row("Clay Pot", 2, 3), None),
    (dict(i=5, label="Take All"), None),
])
def test_what_is_worth_taking(row, why):
    s = _session([dict(id="000105E3", ft=19, count=1), dict(id="00000034", ft=20, count=1),
                  dict(id="00000042", ft=33, count=1)], saved_stats={"skills": {"Blade": 40, "Blunt": 20}})
    assert loot.wanted(s, row, loot._Pack(s)) == why


@pytest.mark.parametrize("room, weight, count, last, n", [
    (1.5, 0.2, 5, False, 2),  # vanilla_new_knight_048 took all, and could not move (AI-1174)
    (1.5, 0.2, 5, True, 5), (0.5, 0.2, 5, True, 2), (30, 8, 5, False, 1), (100, 8, 5, False, 5),
    (0, 0, 7, False, 7), (0, 0.2, 5, False, 0)])
def test_of_a_pile_she_takes_what_she_can_carry(room, weight, count, last, n):
    pack = loot._Pack(_session(weight=225.0 - room))
    assert pack.how_many(weight, count, last) == n
    assert pack.fits(weight) == (pack.how_many(weight, count) > 0)


def test_a_skill_that_is_mastered_needs_no_practice_weapon():
    club = apparel.Weapon("Club", "Blunt", False, 5, 0.9, 100, 8, False)
    held = [dict(id="00000041", ft=33, count=1), dict(id="00000042", ft=33, count=1)]
    for rank, why in ((99, "practice weapon"), (100, None)):
        s = _session(held, saved_stats={"skills": {"Blade": 100, "Blunt": rank}})
        s.apparel = apparel.Catalog(CATALOG.by_id, {**CATALOG.weapons, "00000046": club})
        assert loot.wanted(s, _row("Club", 8, 3, "Weapons"), loot._Pack(s)) == why


@pytest.mark.parametrize("carried, broken, found, why", [
    (("00000041",), (), "Iron Shortsword", "spare weapon"),  # life_01: its only sword broke in a fight
    (("00000041", "00000044"), (), "Iron Shortsword", None),  # she has one
    (("00000041", "00000044"), ("00000044",), "Iron Shortsword", "spare weapon"),  # a broken one is none
    (("00000041",), (), "Rusty Dagger", None),  # too weak to fight on with
    (("00000041",), (), "Steel Claymore", None),
])
def test_a_second_weapon_is_taken_for_when_the_first_breaks(carried, broken, found, why):
    dagger = apparel.Weapon("Rusty Dagger", "Blade", False, 4, 1.4, 50, 3, False)
    s = _session([dict(id=f, ft=33, count=1) for f in carried], broken_items=set(broken))
    s.apparel = apparel.Catalog(CATALOG.by_id, {**CATALOG.weapons, "00000045": dagger})
    assert loot.wanted(s, _row(found, 8, 5, "Weapons"), loot._Pack(s)) == why


@pytest.mark.parametrize("room, worn, why", [
    (33.0, True, "better armor"),  # life_01_048: 40 for 35
    (10.0, True, "better armor"),  # rt_shara_59: what is kept free of loot may go into it
    (9.0, True, None),  # the difference does not fit either
    (33.0, False, None),  # the steel one only lies in the pack: nothing gets lighter
    (80.0, False, "better armor"),
])
def test_armor_that_takes_the_place_of_what_she_wears_may_be_heavier_than_the_room(room, worn, why):
    steel = apparel.Piece("Steel Cuirass", 4, 11.25, 35.0, False, True, 300)
    dwarven = apparel.Piece("Dwarven Cuirass", 4, 12.5, 40.0, False, True, 400)
    s = _session([dict(id="00000051", ft=20, count=1, equipped=worn)], weight=225.0 - room)
    s.apparel = apparel.Catalog({"00000051": steel, "00000052": dwarven}, CATALOG.weapons)
    assert loot.wanted(s, _row("Dwarven Cuirass", 40, 230, "Armor", condition=100), loot._Pack(s)) == why
    worse = loot.wanted(s, _row("Dwarven Cuirass", 40, 230, "Armor", condition=80), loot._Pack(s))
    assert worse is None  # as worn down as that it protects less than hers
    assert loot.wanted(s, _row("Dwarven Cuirass", 40, 0, "Armor", condition=0), loot._Pack(s)) is None


def test_a_bare_slot_takes_any_armor():
    s = _session()
    assert loot.wanted(s, _row("Fur Boots", 2, 1, "Armor"), loot._Pack(s)) == "better armor"


def test_found_gear_is_put_on_but_a_mace_stays_in_the_pack(monkeypatch):
    s = _session([dict(id="00000032", ft=20, count=1, equipped=False), dict(id="00000044", ft=33, count=1)])
    s.name_of = lambda ref, base: {"00000032": "Steel Boots", "00000044": "Iron Mace"}.get(base)
    shown = {"tab": None}

    def menu_of(obs, **kw):
        rows = [dict(i=0, label="Steel Boots", category="Armor")] if shown["tab"] else []
        return {"kind": "inventory", "options": [*rows, dict(i=5, label="Armor and clothing tab")]}

    def menu_select(session, i):
        if i == 5:
            shown["tab"] = True
        else:
            s.cur["possessions"]["items"][0]["equipped"] = True
        return {"outcome": "clicked", "steps": 1, "frames": 1}

    def step(turn, kind):
        s.cur["mode"] = 2 if kind == "loot_wear" else 1
        return {"frames_run": 1}

    s.step = step
    monkeypatch.setattr(skills, "menu_select", menu_select)
    monkeypatch.setattr(v3, "menu_of", menu_of)
    monkeypatch.setattr(protocol, "compile_action", lambda action, seq, real=protocol.compile_action: (
        real(action, seq) and None))
    assert loot._Search(s).wear(["Steel Boots", "Iron Mace"]) == ["Steel Boots"]
    assert s.cur["mode"] == 1


def test_a_staff_is_looked_for_among_the_weapons(monkeypatch):
    """The catalog has no staff, for it does no damage of its own. Two plans of batch1_neutral_075 had her
    look for one among the armor (AI-858)."""
    s = _session([dict(id="000914D0", ft=33, count=1, equipped=False),
                  dict(id="00000032", ft=20, count=1, equipped=False)])
    s.name_of = lambda ref, base: {"000914D0": "Greater Staff of Fire", "00000032": "Steel Boots"}.get(base)
    s.cur["body"] = {"act": 0}  # she is still drawing the last one (AI-900)
    shown, waited = {"tab": "Weapons tab"}, []

    def menu_of(obs, **kw):
        tabs = ["Weapons tab", "Armor and clothing tab"]
        rows = {"Weapons tab": "Greater Staff of Fire", "Armor and clothing tab": "Steel Boots"}
        return {"kind": "inventory", "options": [dict(i=0, label=rows[shown["tab"]]), *(
            dict(i=n + 5, label=t) for n, t in enumerate(tabs) if t != shown["tab"])]}

    def menu_select(session, i):
        if i >= 5:
            shown["tab"] = ("Weapons tab", "Armor and clothing tab")[i - 5]
        else:
            s.cur["possessions"]["items"][shown["tab"] != "Weapons tab"]["equipped"] = True
        return {"outcome": "clicked", "steps": 1, "frames": 1}

    def step(turn, kind):
        if kind == "blow_over":
            waited.append(kind)
            s.cur["body"] = {}
        else:
            s.cur["mode"] = 2 if kind == "loot_wear" else 1
        return {"frames_run": 1}

    s.step = step
    monkeypatch.setattr(skills, "menu_select", menu_select)
    monkeypatch.setattr(v3, "menu_of", menu_of)
    assert loot._Search(s).wear(["Steel Boots", "Greater Staff of Fire"], blunt=True) == [
        "Steel Boots", "Greater Staff of Fire"]
    assert waited == ["blow_over"]  # "You cannot change weapons while attacking"


def test_what_the_game_says_about_a_thing_she_puts_on_is_closed(monkeypatch):
    """The Bands of the Chosen "glow red briefly as they lock around your wrists"."""
    s = _session([dict(id="0003C803", ft=20, count=1, equipped=False)])
    s.name_of, menu = lambda ref, base: "Bands of the Chosen", {"kind": "inventory"}
    s.opt = SimpleNamespace(width=1920, height=1080)

    def menu_select(session, i):
        if menu["kind"] == "inventory":
            s.cur["possessions"]["items"][0]["equipped"] = True
            s.cur["top_menu"], menu["kind"] = 1011, "message"
        else:
            s.cur["top_menu"], menu["kind"] = 1002, "inventory"
        return {"outcome": "clicked", "steps": 1, "frames": 1}

    s.step = lambda turn, kind: s.cur.update(mode=2 if kind == "loot_wear" else 1) or {"frames_run": 1}
    monkeypatch.setattr(skills, "menu_select", menu_select)
    monkeypatch.setattr(v3, "menu_of", lambda obs, **kw: {**menu, "options": [
        dict(i=0, label="Done" if menu["kind"] == "message" else "Bands of the Chosen")]})
    assert loot._Search(s).wear(["Bands of the Chosen"], blunt=True) == ["Bands of the Chosen"]
    assert s.cur["mode"] == 1 and menu["kind"] == "inventory"


def test_a_lesson_over_the_inventory_does_not_keep_her_in_sack_cloth(monkeypatch):
    """start_03_001 opened her inventory for the cuirass from the first chest, and the lesson on the magic tab
    came up over it. The cuirass counted as not listed, and stayed in the pack (AI-763)."""
    s = _session([dict(id="000661C1", ft=20, count=1, equipped=False)])
    s.name_of, menu = lambda ref, base: "Rusty Iron Cuirass", {"kind": "generic"}
    s.opt = SimpleNamespace(width=640, height=480)

    def menu_select(session, i):
        if menu["kind"] == "generic":
            s.cur["top_menu"], menu["kind"] = 1, "inventory"
        else:
            s.cur["possessions"]["items"][0]["equipped"] = True
        return {"outcome": "clicked", "steps": 1, "frames": 1}

    opened, closed = {"mode": 2, "top_menu": 1011}, {"mode": 1, "top_menu": 0}
    s.step = lambda turn, kind: s.cur.update(opened if kind == "loot_wear" else closed) or {"frames_run": 1}
    monkeypatch.setattr(skills, "menu_select", menu_select)
    monkeypatch.setattr(v3, "menu_of", lambda obs, **kw: {**menu, "options": [
        dict(i=0, label="Continue" if menu["kind"] == "generic" else "Rusty Iron Cuirass")]})
    assert loot._Search(s).wear(["Rusty Iron Cuirass"]) == ["Rusty Iron Cuirass"]
    assert s.cur["mode"] == 1 and not ui_memory(s).not_listed


def test_a_heavy_find_is_left_when_the_pack_is_nearly_full_but_supplies_are_not():
    s = _session(weight=200.0)
    assert loot.wanted(s, _row("Steel Longsword", 24, 45, "Weapons"), loot._Pack(s)) is None
    assert loot.wanted(s, _row("Repair Hammer", 1), loot._Pack(s)) == "supply"


def _world(monkeypatch, contents, *, owned=(), locked=(), kinds=None):
    """Bodies and containers with their contents; clicks move items, tab closes."""
    kinds = kinds or {}
    s = _session([dict(id="00000034", ft=20, count=1)])
    s.cur["nearby"] = [
        dict(ref=ref, base="000000C2" if kinds.get(ref) == "CONT" else "000000C1",
             ft=23 if kinds.get(ref) == "CONT" else 35, pos=[100.0 * (n + 1), 0.0, 0.0], dead=1, hostile=0)
        for n, ref in enumerate(contents)]
    state = {"at": None}
    log = []

    def go_to(session, ref):
        state["at"] = ref
        s.cur["crime_warning"] = ref in owned
        log.append(ref)
        return {"outcome": "arrived", "steps": 3, "frames": 30}

    def step(turn, kind):
        if kind == "loot_open":
            s.cur.update(mode=2, top_menu=1008)
        if kind == "loot_close":
            s.cur.update(mode=1, top_menu=0)
        return {"frames_run": 4}

    def menu_of(obs, **kw):
        rows = [dict(r, i=n) for n, (_, r) in enumerate(contents[state["at"]])]
        return {"kind": "container", "showing": "container", "options": [*rows, dict(i=99, label="Exit")]}

    def menu_select(session, i):
        fid, _ = contents[state["at"]].pop(i)
        s.cur["possessions"]["items"].append(dict(id=fid, ft=27, count=1))
        return {"outcome": "clicked", "steps": 1, "frames": 4}

    s.step = step
    monkeypatch.setattr(skills, "go_to", go_to)
    monkeypatch.setattr(skills, "menu_select", menu_select)
    monkeypatch.setattr(skills, "_target_ref", lambda obs: state["at"])
    monkeypatch.setattr(skills, "locked_target", lambda obs: state["at"] if state["at"] in locked else None)
    monkeypatch.setattr(v3, "menu_of", menu_of)
    monkeypatch.setattr(protocol, "compile_action", lambda action, seq, real=protocol.compile_action: (
        real(action, seq) and None))
    return s, log


GOLD, ROBE = ("0000000F", _row("Gold", 0)), ("00000031", _row("Mythic Dawn Robe", 5, 2, "Apparel"))
BOOTS = ("00000032", _row("Steel Boots", 10.5, 25, "Armor"))


def test_one_action_searches_everything_around(monkeypatch):
    s, log = _world(monkeypatch, {"000000D1": [ROBE, GOLD], "000000D2": [ROBE, BOOTS], "000000D3": [ROBE]})
    out = loot.loot(s)
    assert out["outcome"] == "done" and out["took"] == {"Gold": 1, "Steel Boots": 1}
    assert [r["left"] for r in out["searched"]] == [["Mythic Dawn Robe"]] * 3
    assert s.cur["mode"] == 1  # every menu was closed again
    assert loot.loot(s)["outcome"] == "nothing_here" and len(log) == 3  # and none is searched twice


def test_the_search_goes_back_to_the_whole_list_from_a_tab(monkeypatch):
    # onward_try_053 took a potion on the Alchemy tab. The key and 46 gold lay on another one (AI-513).
    potion = ("00000035", _row("Potion of Healing", 0.5, 94, "Potions"))
    key = ("0018D13E", _row("First Hunter's Run Key", 0, 0, "Keys"))
    here = {"000000D1": [ROBE, potion, key, GOLD]}
    s, _ = _world(monkeypatch, here)
    state = {"tab": None}

    def rows():
        return [r for r in here["000000D1"] if state["tab"] in (None, r[1]["category"])]

    def menu_of(obs, **kw):
        tabs = [dict(i=90, label="All items tab")] if state["tab"] else []
        return {"kind": "container", "showing": "container", "options": [
            *(dict(r, i=n) for n, (_, r) in enumerate(rows())), *tabs, dict(i=99, label="Exit")]}

    def menu_select(session, i):
        if i == 90:
            state["tab"] = None
        else:
            row = rows()[i]
            state["tab"] = row[1]["category"] if row is potion else state["tab"]
            here["000000D1"].remove(row)
            s.cur["possessions"]["items"].append(dict(id=row[0], ft=27, count=1))
        return {"outcome": "clicked", "steps": 1, "frames": 4}

    monkeypatch.setattr(v3, "menu_of", menu_of)
    monkeypatch.setattr(skills, "menu_select", menu_select)
    out = loot.loot(s)
    assert out["took"] == {potion[0]: 1, key[0]: 1, "Gold": 1}  # the stand-in knows no other names
    assert "Mythic Dawn Robe" in out["searched"][0]["left"] and not state["tab"]


def test_owned_and_locked_things_are_never_opened(monkeypatch):
    refs = ["000000E1", "000000E2", "000000E3", "000000E4", "000000D1"]
    s, log = _world(monkeypatch, {r: [GOLD] for r in refs}, locked={"000000E1"},
                    owned={"000000E2", "000000E3"}, kinds=dict.fromkeys(refs[:4], "CONT"))
    out = loot.loot(s)
    assert out["skipped"] == {"locked": 1, "owned": 2}
    assert log == ["000000E1", "000000E2", "000000E3", "000000D1"]  # two owned in a row: someone's home
    assert out["took"] == {"Gold": 1}


def test_danger_stops_the_search_and_the_body_can_be_searched_later(monkeypatch):
    s, _ = _world(monkeypatch, {"000000D1": [GOLD]})
    monkeypatch.setattr(skills, "go_to", lambda session, ref: {"outcome": "hostile_near", "steps": 1})
    assert loot.loot(s)["outcome"] == "hostile_near"
    assert [r["ref"] for r in loot.places(s)] == ["000000D1"]


def test_our_own_storage_is_not_emptied(monkeypatch):
    s, log = _world(monkeypatch, {"000000E1": [GOLD]}, kinds={"000000E1": "CONT"})
    s._stash = {"containers": {"000000E1": {}}}
    assert loot.loot(s)["outcome"] == "nothing_here" and log == []


def test_the_action_is_accepted_with_and_without_a_ref():
    def reply(**action):
        return v3.validate_reply_v3(dict(action=dict(type="loot", **action), why="w"), clean=True,
                                    nearby_refs={"000000D1"})["action"]

    assert reply() == {"type": "loot"} and reply(ref="000000D1") == {"type": "loot", "ref": "000000D1"}
    with pytest.raises(protocol.ActionError):
        reply(ref="000000D9")


def _near(ref, base, ft, pos, **extra):
    return dict(ref=ref, base=base, ft=ft, pos=pos, dead=extra.pop("dead", None), **extra)


def test_a_loose_hammer_on_another_level_is_fetched_and_owned_things_are_left(monkeypatch):
    # nat_01_g: a hammer lay in the open, and the containers under the stairs were aimed at through the floor.
    s = _session([dict(id="0000000F", ft=27, count=5)])
    s.cur["nearby"] = [_near("0x00000A01", "0x0000000C", 27, [300.0, 0.0, -260.0]),
                       _near("0x00000A02", "0x00000033", 27, [50.0, 0.0, 0.0]),  # a pearl: not a supply
                       _near("0x00000A03", "0x0000000C", 27, [100.0, 0.0, 0.0])]
    walked = []

    def travel(session, pos):
        walked.append(("travel", pos[2]))
        return {"outcome": "arrived", "steps": 3, "frames": 30}

    def go_to(session, ref):
        walked.append(("go_to", ref))
        s.cur.update(target={"ref": "0x" + ref}, crime_warning=ref == "00000A03")
        return {"outcome": "arrived", "steps": 2, "frames": 20}

    def step(turn, kind):
        assert kind == "loot_pick_up" and turn.frames == 8  # not three seconds
        s.cur["possessions"]["items"].append(dict(id="0000000C", ft=27, count=1))
        return {"frames_run": 6}

    s.step = step
    monkeypatch.setattr(skills, "travel", travel)
    monkeypatch.setattr(skills, "go_to", go_to)
    monkeypatch.setattr(skills, "_hostiles", lambda obs, d: set())
    monkeypatch.setattr(skills, "locked_target", lambda obs: None)
    out = loot.loot(s)
    assert walked == [("go_to", "00000A03"), ("travel", -260.0), ("go_to", "00000A01")]
    assert out["took"] == {"Repair Hammer": 1} and out["skipped"] == {"owned": 1}


def test_only_places_that_can_hold_something_needed_are_opened_and_none_twice():
    s = _session()
    s.holders = {"000000C2": frozenset({"0000000C", "00000031"}),
                 "000000C3": frozenset({"00000031", "0000000F"})}
    s._stash = {"hours": 10.0, "containers": {}}
    s.cur["nearby"] = [_near("0x00000B01", "0x000000C2", 23, [100.0, 0.0, 0.0]),  # hammers or a robe
                       _near("0x00000B02", "0x000000C3", 23, [50.0, 0.0, 0.0])]  # a robe and some gold
    assert [r["ref"] for r in loot.places(s)] == ["00000B01"]
    loot.searched(s)["00000B01"] = 9.0
    assert not loot.places(s)
    s._stash["hours"] = 9.0 + loot.REFILL_HOURS
    assert [r["ref"] for r in loot.places(s)] == ["00000B01"]  # refilled by now
    s.cur["possessions"]["items"] = [dict(id="0000000C", ft=27, count=loot.HAMMERS_ENOUGH)]
    assert not loot.places(s)  # no more hammers needed


def test_a_lock_menu_is_closed_and_the_chest_left(monkeypatch):
    s = _session()
    shown = {"menu": {}}
    monkeypatch.setattr(loot, "_menu", lambda session: shown["menu"])
    monkeypatch.setattr(protocol, "compile_action", lambda action, seq, real=protocol.compile_action: (
        real(action, seq) and None))

    def step(turn, kind):
        shown["menu"] = {"kind": "lockpick", "options": [dict(i=0, label="Auto Attempt"),
                                                         dict(i=1, label="Close")]}
        return {"frames_run": 1}

    picked = []
    s.step = step
    monkeypatch.setattr(skills, "menu_select", lambda session, i: picked.append(i) or {
        "outcome": "clicked", "steps": 1, "frames": 1})
    run = loot._Search(s)
    # Never Auto Attempt: Security is a major.
    assert run.open("000000C1") is False and run.locked and picked == [1]


def test_naming_a_searched_place_does_not_search_it_again():
    s = _session()
    s._stash = {"hours": 10.0, "containers": {}, "searched": {"00000B01": 9.0}}
    assert loot.loot(s, "00000B01")["outcome"] == "already_searched"
    # Unless its script puts new things in: the main chest of Fort Bulwark holds eight, one after the other.
    s.quest_uses = quest_uses.Uses({}, frozenset(), refills=frozenset({"00000B01"}))
    assert loot.loot(s, "00000B01")["outcome"] != "already_searched"


def test_what_was_only_looked_at_and_still_lies_there_can_be_taken(monkeypatch):
    # AI-458: a search marks what it looks at. The journal was read, left, and asked for afterwards.
    s = _session()
    s._stash = {"hours": 10.0, "containers": {}, "searched": {"00000B01": 9.0}}
    s.cur["nearby"] = [dict(ft=21, ref="00000B01", base="000000B1", pos=[0.0, 100.0, 0.0])]
    walks = []
    monkeypatch.setattr(loot, "_walk_to", lambda session, ref, risky: walks.append(ref) or {
        "outcome": "blocked", "steps": 1, "frames": 1})
    assert loot.loot(s, "00000B01")["outcome"] != "already_searched" and walks == ["00000B01"]


def test_a_message_box_is_not_closed_with_tab():
    # nat_01_b pressed Tab 39 times at the lock tutorial.
    s = _session()
    s.cur.update(mode=2, top_menu=1011)
    s.step = lambda turn, kind: pytest.fail("a message needs its own button")
    assert loot._Search(s).close() is False


def test_the_notice_that_comes_as_the_list_closes_is_clicked_away_and_the_search_goes_on(monkeypatch):
    """inv_lab_loot7: a Focus Crystal moved a quest on, and the search ended before "Continue"."""
    s, _ = _world(monkeypatch, {"000000D1": [GOLD], "000000D2": [BOOTS]})
    menu_of, pick, step, shown = v3.menu_of, skills.menu_select, s.step, {"left": 1, "now": False}

    def closing(turn, kind):
        out = step(turn, kind)
        if kind == "loot_close" and shown["left"]:
            shown.update(left=0, now=True)
            s.cur.update(mode=2, top_menu=1011)
        return out

    def click(session, i):
        if not shown["now"]:
            return pick(session, i)
        shown["now"] = False
        s.cur.update(mode=1, top_menu=0)
        return {"outcome": "clicked", "steps": 1, "frames": 4}

    s.step = closing
    monkeypatch.setattr(skills, "menu_select", click)
    monkeypatch.setattr(v3, "menu_of", lambda obs, **kw: {
        "kind": "generic", "text": ["I have the first of three."], "options": [{"i": 0, "label": "Continue"}],
    } if shown["now"] else menu_of(obs, **kw))
    out = loot.loot(s)
    assert out["outcome"] == "done" and out["took"] == {"Gold": 1, "Steel Boots": 1}
    assert out["notices"] == ["I have the first of three."]


def test_a_chest_that_only_says_something_is_shut_and_no_lockpick_changes_that(monkeypatch):
    """The Diligence Crux is "frozen shut" until a puzzle is solved. Seven tries of Veyra's ended "done"."""
    s, _ = _world(monkeypatch, {"000000D1": [GOLD]}, kinds={"000000D1": "CONT"})
    menu_of, step, frozen = v3.menu_of, s.step, [True]

    def opening(turn, kind):
        out = step(turn, kind)
        if frozen and kind == "loot_open":
            s.cur.update(mode=2, top_menu=1001)
        return out

    def click(session, i, pick=skills.menu_select):
        if not frozen:
            return pick(session, i)
        s.cur.update(mode=1, top_menu=0)
        return {"outcome": "clicked", "steps": 1, "frames": 4}

    s.step = opening
    monkeypatch.setattr(skills, "menu_select", click)
    monkeypatch.setattr(v3, "menu_of", lambda obs, **kw: {
        "kind": "message", "text": ["It's frozen shut."], "options": [{"i": 0, "label": "OK"}],
    } if frozen else menu_of(obs, **kw))
    out = loot.loot(s, "000000D1")
    assert out["outcome"] == "locked" and '"It\'s frozen shut."' in out["hint"] and not out["took"]
    s.cur["possessions"]["items"].append(dict(id="0000000A", ft=27, count=60))
    assert locks.still_shut(s, "000000D1") == out["hint"]
    frozen.clear()  # the puzzle is solved
    assert loot.loot(s, "000000D1")["took"] == {"Gold": 1} and locks.still_shut(s, "000000D1") is None


@pytest.mark.parametrize("news, took, presses", [(1, {"Gold": 1}, 2), (9, {}, 2)])
def test_a_body_that_only_tells_its_news_at_first_is_opened_again(monkeypatch, news, took, presses):
    s, _ = _world(monkeypatch, {"000000D1": [GOLD]})
    menu_of, step, pick, state = v3.menu_of, s.step, skills.menu_select, {"presses": 0, "told": False}

    def opening(turn, kind):
        out = step(turn, kind)
        if kind == "loot_open":
            state["presses"] += 1
            if state["presses"] <= news:
                state["told"] = True
                s.cur.update(mode=2, top_menu=1001)
        return out

    def click(session, i):
        if not state["told"]:
            return pick(session, i)
        state["told"] = False
        s.cur.update(mode=1, top_menu=0)
        return {"outcome": "clicked", "steps": 1, "frames": 4}

    s.step = opening
    monkeypatch.setattr(skills, "menu_select", click)
    monkeypatch.setattr(v3, "menu_of", lambda obs, **kw: {
        "kind": "message", "text": ["I have found Zahrasha."], "options": [{"i": 0, "label": "OK"}],
    } if state["told"] else menu_of(obs, **kw))
    out = loot.loot(s, "000000D1")
    assert out["took"] == took and state["presses"] == presses and s.cur["mode"] == 1


def test_the_key_that_met_the_wall_above_the_lid_is_pressed_again(monkeypatch):
    """vanilla_new_evil_026 slid on for five units before the chest of Teekeeus. The crosshair was on the
    room behind it, nothing opened, and the search for the book was given up."""
    s, log = _world(monkeypatch, {"000000D1": [GOLD]}, kinds={"000000D1": "CONT"})
    step, at, presses = s.step, {"ref": "000000D1"}, []

    def slipped(turn, kind):
        if kind == "loot_open":
            presses.append(at["ref"])
            if len(presses) == 1:
                at["ref"] = "00028029"
                return {"frames_run": 180}
        return step(turn, kind)

    def aim(session, ref, go=skills.go_to):
        at["ref"] = ref
        return go(session, ref)

    s.step = slipped
    monkeypatch.setattr(skills, "go_to", aim)
    monkeypatch.setattr(skills, "_target_ref", lambda obs: at["ref"])
    out = loot.loot(s, "000000D1")
    assert out["took"] == {"Gold": 1} and "skipped" not in out and presses == ["000000D1"] * 2


def test_the_news_that_comes_as_a_chest_opens_is_no_refusal(monkeypatch):
    """The Waterlogged Chest takes three keys, opens, and moves the quest on: that news is over its list."""
    s, _ = _world(monkeypatch, {"000000D1": [GOLD]}, kinds={"000000D1": "CONT"})
    menu_of, step, pick, shown = v3.menu_of, s.step, skills.menu_select, {"now": False}

    def opening(turn, kind):
        out = step(turn, kind)
        shown["now"] |= kind == "loot_open"
        return out

    def click(session, i):
        if not shown["now"]:
            return pick(session, i)
        shown["now"] = False
        return {"outcome": "clicked", "steps": 1, "frames": 4}

    s.step = opening
    monkeypatch.setattr(skills, "menu_select", click)
    monkeypatch.setattr(v3, "menu_of", lambda obs, **kw: {
        "kind": "generic", "text": ["I opened it."], "options": [{"i": 0, "label": "Continue"}],
    } if shown["now"] else menu_of(obs, **kw))
    out = loot.loot(s, "000000D1")
    assert out["outcome"] == "done" and out["took"] == {"Gold": 1}
    assert out["notices"] == ["I opened it."] and locks.still_shut(s, "000000D1") is None


def test_every_piece_found_is_put_on_when_the_armor_tab_is_already_open(monkeypatch):
    # nat_01_u: the open tab has no button, and the list is longer than the screen.
    pieces = {"00000032": "Steel Boots", "00000034": "Iron Boots", "00000035": "Fur Boots"}
    s = _session([dict(id=fid, ft=20, count=1, equipped=False) for fid in pieces])
    s.name_of = lambda ref, base: pieces.get(base)
    top = {"at": 1}

    def menu_of(obs, **kw):
        rows = list(pieces.values())[top["at"]:top["at"] + 1]
        out = [dict(i=0, label=rows[0], category="Armor")]
        out += [dict(i=8, label="Scroll up")] if top["at"] else []
        out += [dict(i=9, label="Scroll down")] if top["at"] < 2 else []
        return {"kind": "inventory", "options": out}

    def menu_select(session, i):
        if i in (8, 9):
            top["at"] += 1 if i == 9 else -1
            return {"outcome": "scrolled", "steps": 1, "frames": 1}
        s.cur["possessions"]["items"][top["at"]]["equipped"] = True
        return {"outcome": "clicked", "steps": 1, "frames": 1}

    s.step = lambda turn, kind: s.cur.update(mode=2 if kind == "loot_wear" else 1) or {"frames_run": 1}
    monkeypatch.setattr(skills, "menu_select", menu_select)
    monkeypatch.setattr(v3, "menu_of", menu_of)
    monkeypatch.setattr(protocol, "compile_action", lambda action, seq, real=protocol.compile_action: (
        real(action, seq) and None))
    assert loot._Search(s).wear(["Fur Boots", "Steel Boots", "Iron Boots"]) == [
        "Fur Boots", "Steel Boots", "Iron Boots"]


def test_a_place_that_was_not_opened_is_not_searched(monkeypatch):
    # nat_01_q left a locked chest, and nat_01_r was told it had taken what was useful from it.
    s, log = _world(monkeypatch, {"000000D1": [GOLD]}, locked=("000000D1",))
    assert loot.loot(s)["skipped"] == {"locked": 1} and "000000D1" not in loot.searched(s)
    assert loot.places(s) == [] and loot.places(s, "000000D1")  # let alone for now, unless it is named
    monkeypatch.setattr(skills, "locked_target", lambda obs: None)
    assert loot.loot(s, "000000D1")["took"] == {"Gold": 1} and "000000D1" in loot.searched(s)


def test_a_chest_she_had_no_picks_for_is_opened_once_she_found_some(monkeypatch):
    # start_01_001: a Very Easy chest without a pick, then six on the skeleton beside it (AI-759).
    s, tries = _world(monkeypatch, {"000000D1": [GOLD]}, locked=("000000D1",), kinds={"000000D1": "CONT"})
    s.new_game, s.saved_stats, s.cur["hud"] = True, {"skills": {"Security": 5}}, ["Very Easy"]
    s.__dict__["_wayside_tried"] = {"000000D1"}
    monkeypatch.setattr("vibqa.play.leveling.plan", lambda now: {})
    assert loot.loot(s)["skipped"] == {"locked": 1} and loot.places(s) == []
    s.cur["possessions"]["items"].append(dict(id="0000000A", ft=27, count=6))
    assert [r["ref"] for r in loot.places(s)] == ["000000D1"] and not s.__dict__["_wayside_tried"]


@pytest.mark.parametrize("frames,took", [(17, {"Gold": 1}), (160, {})])
def test_what_a_locked_door_hides_does_not_end_the_search_and_counts_again_once_it_opens(
        monkeypatch, frames, took):
    # life_01_006: four chests behind one door, one step each, ended it beside the guild's steel armor, and
    # after she had picked the lock the building had "nothing more".
    behind = [f"000000D{n}" for n in range(1, 6)]
    s, log = _world(monkeypatch, {**{ref: [GOLD] for ref in behind}, "000000D9": [GOLD]})
    s._stash = {"hours": 10.0}
    s.cur.update(cell_id="0x1", cflags=1)
    s.world = type("World", (), {"region": lambda self, cell: "Leyawiin"})()
    door, reach = {"state": "shut"}, skills.go_to

    def go_to(session, ref):
        if ref in behind and door["state"] == "shut":
            return {"outcome": "locked_door", "blocked_by": "000000DD", "steps": 1, "frames": frames}
        return reach(session, ref)

    monkeypatch.setattr(skills, "go_to", go_to)
    monkeypatch.setattr(skills, "gate_seen", lambda session, ref: door["state"])
    first = loot.loot(s)
    assert first["took"] == took and first["skipped"] == {"out of reach": 5 if took else 4}
    assert loot.finished(s) is bool(took)  # with a long walk for nothing it stops, and may go on
    door["state"] = "open"
    assert not loot.finished(s)
    assert loot.loot(s)["took"] == {"Gold": 5 if took else 6} and loot.finished(s)


@pytest.mark.parametrize("region, town", [
    ("Leyawiin", True), ("Imperial City, Market District", True), ("Crucible", True), ("", False),
    ("Realm of Sheogorath", False), ("Plane of Oblivion", False)])
def test_only_a_towns_rooms_are_done_after_one_search(region, town):
    """The ruin of Xedilian passed for a house in town (AI-574)."""
    s = SimpleNamespace(cur={"cell_id": "0x1", "cflags": 1}, world=SimpleNamespace(region=lambda c: region))
    assert (loot._indoors_in_town(s) is not None) is town


@pytest.mark.parametrize("height,held,first", [
    (94.0, 5, "hammer"), (-300.0, 5, "barrel"), (94.0, 10, "barrel")])
def test_a_hammer_in_sight_comes_before_a_nearer_barrel(monkeypatch, height, held, first):
    # nat_01_za m0: five hammers, one more in the room, and the search went down to the barrels below.
    misc, cont = (next(k for k, v in protocol.FORM_TYPES.items() if v == t) for t in ("MISC", "CONT"))
    s = _session([dict(id="0000000C", ft=misc, count=held)])
    s.cur["nearby"] = [
        dict(ref="000000D1", base="000000C2", ft=cont, pos=[100.0, 0.0, 0.0], dead=0, hostile=0),
        dict(ref="000000D2", base="0000000C", ft=misc, pos=[600.0, 0.0, height], dead=0, hostile=0)]
    monkeypatch.setattr(loot, "can_hold", lambda session, row, pack: True)
    assert loot.places(s)[0]["ref"] == {"hammer": "000000D2", "barrel": "000000D1"}[first]


def _lock(monkeypatch, level, *, security=25, picks=60, opens_at=3, used=0, ref=None):
    """One locked chest. Auto Attempt opens it at the `opens_at`th try and breaks a pick before that."""
    s, _ = _world(monkeypatch, {"000000D1": [GOLD]}, kinds={"000000D1": "CONT"})
    names = ("Strength", "Willpower", "Endurance", "Intelligence", "Speed", "Agility", "Personality", "Luck")
    s.new_game = True  # on any quest, not only while preparing
    s.saved_stats = {"skills": {"Security": security}, "attributes": dict.fromkeys(names, 50),
                     "skill_advance_count": used, "attribute_skill_counts": [dict.fromkeys(names, 0)]}
    s.cur["possessions"]["items"].append(dict(id="0000000A", ft=27, count=picks))
    s.cur["hud"] = [level]
    state = {"tries": 0, "open": False}
    step, menu_of, select = s.step, v3.menu_of, skills.menu_select

    def lock_menu(obs, **kw):
        if state["open"]:
            return menu_of(obs, **kw)
        lock = {"difficulty": level, "skill_shown": security, "picks_left": picks}
        return {"kind": "lockpick", "lock": lock,
                "options": [dict(i=0, label="Auto Attempt"), dict(i=1, label="Close")]}

    def click(session, i):
        if state["open"]:
            return select(session, i)
        if i == 0:
            state["tries"] += 1
            state["open"] = state["tries"] >= opens_at
        else:
            s.cur["mode"] = 1
        return {"outcome": "clicked", "steps": 1, "frames": 4}

    s.step = step
    monkeypatch.setattr(loot, "can_hold", lambda session, row, pack: True)
    monkeypatch.setattr(v3, "menu_of", lock_menu)
    monkeypatch.setattr(skills, "menu_select", click)
    return loot.loot(s, ref), state["tries"]


@pytest.mark.parametrize("carried", [True, False])
def test_a_chest_opens_with_its_key(monkeypatch, carried):
    """Veyrala had Arnora's Chest Key, crouched before the chest unseen, and left it three times (AI-1141)."""
    s, _ = _world(monkeypatch, {"000000D1": [GOLD]}, kinds={"000000D1": "CONT"})
    s.cur["hud"] = ["Needs a key"]
    s.names_index = SimpleNamespace(lock_keys={"000000D1": "00093555"}, reciprocal_lock_keys={})
    if carried:
        s.cur["possessions"]["items"].append(dict(id="00093555", ft=39, count=1))
    monkeypatch.setattr(loot, "can_hold", lambda session, row, pack: True)
    out = loot.loot(s, "000000D1")
    assert out["took"] == ({"Gold": 1} if carried else {}) and (out["outcome"] == "locked") is not carried


@pytest.mark.parametrize("level,extra,took,tries", [
    ("Very Easy", {}, {"Gold": 1}, 3), ("Average", {}, {"Gold": 1}, 3),
    ("Average", dict(security=7), {}, 0), ("Average", dict(picks=5), {}, 0),  # too few picks
    ("Hard", {}, {}, 0), ("Needs a Key", {}, {}, 0), ("Easy", dict(picks=1), {}, 0),
    ("Easy", dict(opens_at=99), {}, loot.LOCK_TRIES),
    ("Easy", dict(used=9), {}, 0)])  # Security is a major skill: not with one gain left in the level
def test_locks_worth_their_picks_are_picked_on_the_way(monkeypatch, level, extra, took, tries):
    out, tried = _lock(monkeypatch, level, **extra)
    assert out["took"] == took and tried == tries
    assert took or out["skipped"] == {"locked": 1}


@pytest.mark.parametrize("extra,took,tries", [
    (dict(picks=5), {"Gold": 1}, 3), (dict(picks=1, opens_at=1), {"Gold": 1}, 1),  # her last one too
    (dict(used=9), {"Gold": 1}, 3), (dict(picks=0), {}, 0), (dict(level="Needs a Key"), {}, 0)])
def test_what_a_quest_waits_for_is_worth_every_pick(monkeypatch, extra, took, tries):
    # She tried the drawers with the Black Soul Gem twice, and kept the other five picks for another chest.
    monkeypatch.setattr(loot.quest_things, "kept_in", lambda session, ref: ("Black Soul Gem", "A Quest"))
    out, tried = _lock(monkeypatch, **{"level": "Average", "ref": "000000D1", **extra})
    assert (out["took"], tried) == (took, tries) and out["outcome"] == ("done" if took else "locked")
    assert took or out["hint"].startswith("It is locked and stays shut.")


def test_what_the_search_could_not_reach_is_named(monkeypatch):
    # life_01_011 tried the same sack behind a beam eight times: the answer only counted "out of reach".
    s, _ = _world(monkeypatch, {"000000D1": [GOLD], "000000D2": [GOLD]})
    reach = skills.go_to
    monkeypatch.setattr(skills, "go_to", lambda session, ref: (
        {"outcome": "stuck", "steps": 1, "frames": 5} if ref == "000000D1" else reach(session, ref)))
    out = loot.loot(s)
    assert out["took"] == {"Gold": 1} and out["not_reached"] == [{"ref": "000000D1", "walk": "stuck"}]


@pytest.mark.parametrize("walk,outcome", [
    ({"outcome": "wrong_floor", "via_ref": "00000F95", "hint": "Go in by 00000F95."}, "wrong_floor"),
    ({"outcome": "stuck"}, "stuck"), ({"outcome": "arrived"}, "not_reached")])
def test_the_one_thing_she_wanted_and_did_not_reach_is_not_done(monkeypatch, walk, outcome):
    """vanilla_new_good_006 stood behind the wall of the room with a letter, and heard "done" (AI-1008)."""
    s, _ = _world(monkeypatch, {"000000D1": [GOLD], "000000D2": [GOLD]})
    monkeypatch.setattr(skills, "go_to", lambda session, ref: {"steps": 1, "frames": 5, **walk})
    monkeypatch.setattr(skills, "_target_ref", lambda obs: None)
    out = loot.loot(s, "000000D1")
    assert out["outcome"] == outcome and not out["took"]
    assert (out.get("via_ref"), out.get("hint")) == (walk.get("via_ref"), walk.get("hint"))


PAPER = ("00022B04", _row("Mythic Dawn Commentaries 1", 5, 40, "Books"))
QUEST = ("0000510D", _row("Fingers of the Mountain", 1, 0))


def test_what_a_quest_is_after_is_taken_wherever_it_lies_and_papers_from_a_body(monkeypatch):
    # onward_try_008 and shara_after_012 went for the very body with the book on it, and `loot` left it there.
    kinds = {"000000D2": "CONT"}
    s, _ = _world(monkeypatch, {"000000D1": [PAPER, ROBE], "000000D2": [PAPER, QUEST]}, kinds=kinds)
    s.quest_names = {"fingers of the mountain"}
    s.name_of = lambda ref, base: {PAPER[0]: "the paper", QUEST[0]: "the book"}.get(base, "Bandit")
    out = loot.loot(s)
    assert [row["took"] for row in out["searched"]] == [{"the paper": 1}, {"the book": 1}]


def test_the_notice_of_a_quest_that_moved_on_does_not_end_the_search(monkeypatch):
    s, _ = _world(monkeypatch, {"000000D1": [QUEST, GOLD]})
    s.quest_names = {"fingers of the mountain"}
    menu_of, pick, shown = v3.menu_of, skills.menu_select, {"notice": False}

    def menu(obs, **kw):
        if shown["notice"]:
            return {"kind": "message", "text": ["I have found the book."], "options": [
                {"i": 0, "label": "Continue"}, {"i": 1, "label": "Make this my active quest"}]}
        return menu_of(obs, **kw)

    def click(session, i):
        if shown["notice"]:
            shown["notice"] = False
            return {"outcome": "clicked", "steps": 1, "frames": 4}
        shown["notice"] = len(s.cur["possessions"]["items"]) == 1  # the first thing taken is the book
        return pick(session, i)

    monkeypatch.setattr(v3, "menu_of", menu)
    monkeypatch.setattr(skills, "menu_select", click)
    out = loot.loot(s)
    assert out["notices"] == ["I have found the book."] and len(out["took"]) == 2


def test_a_victim_is_not_robbed_before_the_eyes_of_others(monkeypatch):
    # shara_after_048 beside Bradon Lirrian's widow: "Repeated tampering with Bradon's corpse is a crime".
    s, _ = _world(monkeypatch, {"000000D1": [GOLD], "000000D2": [GOLD]})
    assert [r["ref"] for r in loot.places(s)] == ["000000D1", "000000D2"]
    widow = dict(ref="000000A9", base="000000C1", ft=35, pos=[50.0, 0.0, 0.0], dead=0, hostile=0)
    s.cur["nearby"].append(widow)
    s.gains = SimpleNamespace(foes={"000000D2"})
    assert [r["ref"] for r in loot.places(s)] == ["000000D2"]  # the enemy she killed beside them
    assert [r["ref"] for r in loot.places(s, "000000D1")] == ["000000D1"]  # her own decision


def test_a_quests_thing_she_could_not_move_with_is_left_and_said(monkeypatch):
    # AI-503: the Ring of Burden weighs 150. life_01 took it at the bottom of a well, twice.
    ring = ("0002E5AC", _row("Ring of Burden", 150, 0))
    s, _ = _world(monkeypatch, {"000000D1": [ring, GOLD]})
    s.quest_names = {"ring of burden"}
    s.cur["possessions"].update(carry_weight=224.0, carry_capacity=270.0)
    out = loot.loot(s)
    assert out["took"] == {"Gold": 1} and out["hint"] == loot.TOO_HEAVY
    assert out["too_heavy"] == {"Ring of Burden": {"weighs": 150, "you_can_take_on": 46}}
    s, _ = _world(monkeypatch, {"000000D1": [ring, GOLD]})
    s.quest_names = {"ring of burden"}
    s.cur["possessions"].update(carry_weight=110.0, carry_capacity=270.0)
    out = loot.loot(s)
    assert len(out["took"]) == 2 and "too_heavy" not in out


@pytest.mark.parametrize("far, dead, foe, worth", [
    (90, 1, 140, True), (226, 1, 350, True), (400, 1, 140, False), (90, 0, 140, False), (90, 1, None, False)])
def test_the_body_at_her_feet_is_searched_with_an_enemy_near(monkeypatch, far, dead, foe, worth):
    """batch1_neutral_044 and 046 stood over the thief with the brush, and one troll kept it from them
    fourteen times. The game stands still while she looks into it (AI-810)."""
    s = _session()
    s.cur["nearby"] = [{"ref": "0x0001BC2B", "base": "0x000000C1", "ft": 35, "dead": dead, "hostile": 0,
                        "pos": [far, 0.0, 0.0]}]
    if foe:
        s.cur["nearby"].append({"ref": "0x0001D21B", "base": "0x000000C3", "ft": 36, "dead": 0, "hostile": 1,
                                "pos": [0.0, foe, 0.0]})
    monkeypatch.setattr(loot.keeper, "body", lambda session, obs: None)
    assert loot._at_her_feet(s, "0001BC2B") is worth
    assert loot._worth_the_risk(s, "0001BC2B") is worth
    assert not loot._at_her_feet(s, "0001D21B")  # the one she fights


def test_a_body_in_the_column_of_fire_is_left_there():
    """batch1_knight_072 went for one at 348 of 348 health (AI-863)."""
    bodies = [dict(ref=ref, base="000000C1", ft=35, pos=pos, dead=1, hostile=0) for ref, pos in (
        ("000000D1", [70.0, -191.0, -322.0]), ("000000D2", [70.0, -900.0, -250.0]))]
    s = _session()
    s.cur |= {"cell_id": "0x00051890", "pos": [11.0, -640.0, -250.0], "nearby": bodies}
    assert {r["ref"] for r in loot.places(s)} == {"000000D1", "000000D2"}
    s.world = SimpleNamespace(deadly={"00051890": [
        zones.Zone((0.0, 0.0, 0.0), (279.3, 273.1, 1017.9), 0.0, True)]})
    assert [r["ref"] for r in loot.places(s)] == ["000000D2"]


def test_of_two_with_one_name_the_worse_is_let_go_and_the_better_put_on(monkeypatch):
    """inv_lab_drop2 dropped an Ebony Cuirass at 101 percent and kept the one at 58."""
    s = _session()
    rows = [dict(i=n, label="Ebony Cuirass", equipped=on, stats={"condition": c})
            for n, (c, on) in enumerate(((101, False), (58, False), (12, True)))]
    monkeypatch.setattr(loot, "_menu", lambda session: {
        "kind": "inventory", "options": rows, "_rows": [(n, "Ebony Cuirass") for n in range(3)]})
    run = loot._Search(s)
    found = [run.show("Ebony Cuirass", "Armor and clothing tab", **how)["i"]
             for how in ({}, {"worn": True})]
    assert found == [0, 2]
    worse = StackView("00000001", 1, 20, 1, False, health=58.0)
    record = ItemRecord("00000001", "Ebony Cuirass", "ARMO", max_health=100)
    assert menus.which(rows, "drop", worse, record)["i"] == 1


@pytest.mark.parametrize("asked, steals, reads", [
    (True, True, False), (False, True, True), (True, False, True)])
def test_the_letter_that_a_quest_waits_for_is_not_only_read(monkeypatch, asked, steals, reads):
    """vanilla_new_good_005 read Ulrich's letter three times, and left without it."""
    letter = SimpleNamespace(on_taking=False, from_pack=False)
    monkeypatch.setattr(loot.books, "worth", lambda s, base: letter)
    monkeypatch.setattr(loot.quest_things, "to_take", lambda s, ref: ("Letter", "Title") if steals else None)
    monkeypatch.setattr(loot.alignment, "of", lambda s: SimpleNamespace(for_gain=False))
    row = {"type": "BOOK", "ref": "0003C37F", "base": "0003C37E"}
    assert (loot._only_look(_session(), row, {"crime_warning": True}, asked) is letter) == reads


def test_walk_to_short_circuits_when_already_targeted_even_not_risky(monkeypatch):
    s = _session()
    s.cur["target"] = {"ref": "0000ABCD"}
    monkeypatch.setattr(skills, "go_to", lambda *a, **kw: pytest.fail("should not walk when targeted"))
    assert loot._walk_to(s, "0000ABCD", risky=False) == {"outcome": "arrived", "steps": 0, "frames": 0}


def test_wanted_recognizes_books_in_container_menu_without_books_category():
    book = SimpleNamespace(form="00011111", name="Rislav The Righteous", quest=False)
    s = _session(books={book.form: book})
    pack = loot._Pack(s)
    # ContainerMenu 1008 can omit category == "Books"
    assert loot.wanted(s, _row("Rislav The Righteous", 1.0, 20, "Misc"), pack) == "book"
    assert loot.wanted(s, _row("Rislav The Righteous", 1.0, 0, ""), pack, body=True) == "papers"


def test_refill_hours_bypassed_when_active_quest_wants_item_inside(monkeypatch):
    s = _session()
    s._stash = {"hours": 10.0, "containers": {}, "searched": {"00000B01": 9.0}}
    s.cur["nearby"] = [
        dict(ft=23, ref="00000B01", base="000000C2", pos=[0.0, 100.0, 0.0], dead=0, hostile=0)
    ]
    monkeypatch.setattr(loot.quest_things, "kept_in", lambda session, ref: (
        ("Lost Book", "Quest") if ref == "00000B01" else None))
    assert any(r["ref"] == "00000B01" for r in loot.places(s))
    walks = []
    monkeypatch.setattr(loot, "_walk_to", lambda session, ref, risky: walks.append(ref) or {
        "outcome": "blocked", "steps": 1, "frames": 1})
    assert loot.loot(s, "00000B01")["outcome"] != "already_searched"
    assert walks == ["00000B01"]


@pytest.mark.parametrize("foe,worth,forbidden", [
    (True, False, True), (True, True, False), (False, False, False)])
def test_whether_a_foe_ends_a_search_before_it_begins(monkeypatch, foe, worth, forbidden):
    # Mograsha was offered five skeletons beside the Gatekeeper, and refused them 23 times in seven seconds.
    session = SimpleNamespace(cur={})
    monkeypatch.setattr(loot.skills, "_hostiles", lambda obs, near: {"000435B7"} if foe else set())
    monkeypatch.setattr(loot, "_worth_the_risk", lambda session, ref: worth)
    assert loot.foe_forbids(session, "0007FE00") is forbidden
    assert loot.foe_forbids(session, None) is foe
