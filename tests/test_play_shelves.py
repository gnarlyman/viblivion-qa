"""Where a thing is to be had: merchants by their chests, carriers, and what belongs to others (AI-469)."""

import struct
from types import SimpleNamespace

import pytest

from vibqa.play import errands, onward, shelves, vision

DUST, BOWL, APPLE, LIST, SUB, EACH = 0x10, 0x11, 0x12, 0x20, 0x21, 0x22
OGIER, SELENA = "00000A01", "00000A02"


def store(**more):
    lists = {
        LIST: (0, 0, [(1, APPLE, 1), (1, SUB, 1), (12, DUST, 1)]),  # from 12 on only the highest entry counts
        SUB: (50, 1, [(1, BOWL, 1), (5, APPLE, 1)]),
        EACH: (0, 3, [(1, APPLE, 1), (1, BOWL, 1)]),
    }
    names = {"glow dust": [DUST], "silver bowl": [BOWL], "apple": [APPLE], "stone": [0x99]}
    return shelves.Shelves(names, {OGIER: [(LIST, 1)], SELENA: [(APPLE, 5)]}, lists,
                           {"Will-o-the-Wisp": frozenset({f"{DUST:08X}"})}, **more)


def test_the_chance_follows_the_leveled_lists():
    s = store()
    assert s.sellers("glow dust", 9) == {} and s.sellers("glow dust", 12) == {OGIER: 1.0}
    assert s.from_level("glow dust", 9) == 12 and s.from_level("stone", 9) is None
    # Level 9: an apple itself half the time, else the other list, empty half the time, and half of that.
    assert s.sellers("apple", 9) == {OGIER: round(0.5 + 0.5 * 0.5 * 0.5, 2), SELENA: 1.0}
    assert s.chance(EACH, 3, frozenset({APPLE}), 1) == pytest.approx(1 - 0.5 ** 3)  # one roll for each
    assert s.chance(SUB, 3, frozenset({BOWL}), 1) == pytest.approx(0.5)  # one roll for all three
    assert s.item("Glow  Dust") == "glow dust" and s.item("Apples") == "apple" and s.item("Ogier") is None


def test_the_fields_of_a_list():
    entry = struct.pack("<hhIhh", 12, 0, DUST, 2, 0)
    assert shelves._list([(b"LVLD", b"\x19"), (b"LVLF", b"\x02"), (b"LVLO", entry)]) == (
        25, 2, [(12, DUST, 2)])
    assert shelves._list([(b"LVLD", b"\x80")])[:2] == (0, shelves.ALL_LEVELS)


def test_a_list_leaves_out_what_is_far_below_her_level():
    lists = {LIST: (0, 1, [(1, BOWL, 1), (5, APPLE, 1), (12, DUST, 1)])}
    s = shelves.Shelves({"silver bowl": [BOWL], "apple": [APPLE]}, {OGIER: [(LIST, 1)]}, lists, span=8)
    assert s.sellers("silver bowl", 9) == {OGIER: 0.5} and s.sellers("silver bowl", 12) == {}
    assert s.sellers("apple", 12) == {OGIER: 0.5}
    assert s.sellers("apple", 25) == {OGIER: 0.5}  # past the last entry the list is rolled at its level


def test_the_master_file_gives_the_chest_and_what_the_merchant_carries(tmp_path):
    def sub(tag, raw):
        return struct.pack("<4sH", tag, len(raw)) + raw

    def rec(kind, fid, *subs):
        return struct.pack("<4sIII4x", kind, len(b"".join(subs)), 0, fid) + b"".join(subs)

    def group(kind, label, *records):
        tag = struct.pack("<I", label) if isinstance(label, int) else label
        return struct.pack("<4sI4sI4x", b"GRUP", len(b"".join(records)) + 20, tag, kind) + b"".join(records)

    def has(item, count):
        return sub(b"CNTO", struct.pack("<Ii", item, count))

    def placed(kind, fid, base, *subs):
        return rec(kind, fid, sub(b"NAME", struct.pack("<I", base)),
                   sub(b"DATA", struct.pack("<6f", *[0] * 6)), *subs)

    def named(kind, fid, name):
        return rec(kind, fid, sub(b"FULL", name + b"\0"))

    path = tmp_path / "shop.esm"
    path.write_bytes(
        rec(b"TES4", 0)
        + group(0, b"GMST", rec(b"GMST", 0x5, sub(b"EDID", shelves.SPAN.encode() + b"\0"),
                                sub(b"DATA", struct.pack("<i", 8))))
        + group(0, b"INGR", named(b"INGR", DUST, b"Glow Dust"), named(b"INGR", APPLE, b"Apple"))
        + group(0, b"CLOT", named(b"CLOT", BOWL, b"Tan Linens"))
        + group(0, b"CONT", rec(b"CONT", 0x30, has(APPLE, 3)), rec(b"CONT", 0x32, has(DUST, 1), has(BOWL, 0)))
        + group(0, b"NPC_", rec(b"NPC_", 0x31, sub(b"AIDT", struct.pack("<4xIbBH", 1 << 4 | 1 << 2, 0, 0, 0)),
                                sub(b"FULL", b"Ogier Georick\0"), has(DUST, -1), has(BOWL, 1)))
        + group(0, b"CELL", rec(b"CELL", 0x40) + group(6, 0x40, group(
            8, 0x40, placed(b"REFR", 0xA0, 0x30), placed(b"REFR", 0xA2, 0x32),
            placed(b"ACHR", 0xA01, 0x31, sub(b"XMRC", struct.pack("<I", 0xA0)))))))
    s = shelves.load(path)
    assert s.span == 8 and s.sellers("apple", 1) == {OGIER: 1.0}
    assert s.sellers("glow dust", 1) == {OGIER: 1.0}  # his own
    assert s.sellers("tan linens", 1) == {}  # he wears them
    assert s.holders("glow dust") == ["Ogier Georick"] and s.holders("apple") == []


def looker(level, monkeypatch, live=()):
    def provider_rows(about, cell, pos, limit):
        people = {OGIER: "Ogier Georick", SELENA: "Selena Orania"}
        return [{"type": "SPAWN", "name": people[ref], "static": True, "estimated_walk": 500, "ref": None,
                 "_provider_ref": ref, **more} for ref, more in about.items()][:limit]

    monkeypatch.setattr(vision, "_live", lambda session, term: list(live))
    monkeypatch.setattr(vision, "_sells_again", lambda session, ref: {"sells_again": "08:00"})
    return SimpleNamespace(
        shelves=store(), saved_stats={"level": level}, _stash={}, goods_names={"Glow Dust", "Apple"},
        world=SimpleNamespace(provider_rows=provider_rows, owner_match=lambda ref, cell, ranks: (
            False if ref == "000000B1" else None)), magic=None,
        cur={"cell_id": "00000001", "pos": [0, 0, 0], "possessions": {}}, name_of=lambda ref, base: None)


def test_the_survey_names_merchants_and_marks_theft(monkeypatch):
    s = looker(13, monkeypatch)
    lying = [{"ref": "000000B1", "type": "INGR", "name": "Glow Dust", "static": False},
             {"ref": "000000B2", "type": "INGR", "name": "Glow Dust", "static": True}]
    out = shelves.rows(s, "glow dust", lying, 8)
    assert [r["name"] for r in out] == ["Ogier Georick", "Glow Dust", "Glow Dust"]
    assert out[0]["sells"] == "Glow Dust, always in stock" and out[0]["sells_again"] == "08:00"
    assert "_provider_ref" not in out[0] and out[2]["note"] == shelves.THEFT and "note" not in out[1]
    assert shelves.note(s, "Glow Dust") == "Carried by: Will-o-the-Wisp."
    assert shelves.rows(s, "gate", lying, 8) is lying and shelves.note(s, "gate") is None
    # Too early for it: no merchant, and she is told from when on.
    s = looker(9, monkeypatch)
    assert [r["name"] for r in shelves.rows(s, "glow dust", lying, 8)] == ["Glow Dust"] * 2
    assert shelves.note(s, "Glow Dust").startswith("Merchants have it from level 12 on.")
    assert shelves.note(s, "Stone") == "No merchant is known to have it."


def test_a_merchant_in_the_room_comes_first_and_one_searched_in_vain_not_at_all(monkeypatch):
    selena = {"ref": SELENA, "type": "NPC_", "name": "Selena Orania", "static": False, "dead": False}
    s = looker(9, monkeypatch, [selena])
    assert [r["name"] for r in shelves.rows(s, "apple", [], 8)] == ["Selena Orania", "Ogier Georick"]
    errands.take(s, "Buy an Apple for the horse.")
    errands.asked(s)["Selena Orania"] = ["Apple"]
    assert [r["name"] for r in shelves.rows(s, "apple", [], 8)] == ["Ogier Georick"]


def test_setting_out_to_a_merchant_is_an_errand_until_she_has_it(monkeypatch):
    s = looker(13, monkeypatch)
    s.survey, s.survey_query = shelves.rows(s, "glow dust", [], 8), "Glow Dust"
    monkeypatch.setattr(onward, "_door", lambda session, hit: None)
    monkeypatch.setattr(onward.trip, "_quest", lambda obs: None)
    onward.asked(s, {"type": "travel", "option": 0}, {"cell_id": "00000001", "mode": 1})
    assert s._onward["to"]["query"] == "Ogier Georick"  # after a door she looks for him
    assert errands.short(s) == {"Glow Dust": 1}
    errands.asked(s)["Ogier Georick"] = ["Glow Dust"]
    assert errands.ledger(s)["seek"]["shops"]
    s.name_of = lambda ref, base: "Glow Dust"
    s.cur["possessions"] = {"items": [{"id": "00000010", "count": 1}]}
    assert errands.short(s) == {} and errands.things(s) == {}


def test_who_has_the_thing_on_them_comes_first_when_it_lies_nowhere(monkeypatch):
    """onward_try_041 asked for the Brush of Truepaint eight times. It is on the dead thief (AI-470)."""
    thief = {"type": "SPAWN", "name": "Bosmer Thief", "static": True, "can_approach": True}
    monkeypatch.setattr(vision, "_survey", lambda session, term: [
        {"type": "BOOK", "name": "Thief", "static": True}, thief] if term == "Bosmer Thief" else [])
    s = looker(9, monkeypatch)
    s.goods_names = {"Silver Bowl"}
    s.shelves = store(people={"Bosmer Thief": frozenset({f"{BOWL:08X}"})})
    shut_in = {"type": "MISC", "name": "Silver Bowl", "static": True, "can_approach": False}
    s.shelves.chests = {}
    assert shelves.put_away(s, "silver bowl", [shut_in]) == [{**thief, "has": "Silver Bowl"}, shut_in]
    assert "Has it on them, by the game data: Bosmer Thief." in shelves.note(s, "Silver Bowl")
    free = {**shut_in, "can_approach": True}
    assert shelves.put_away(s, "silver bowl", [free]) == [free]  # it can simply be picked up
    s.shelves.people = {f"Guard {i}": frozenset({f"{BOWL:08X}"}) for i in range(3)}
    assert shelves.put_away(s, "silver bowl", [shut_in]) == [shut_in]  # a common thing


def test_one_word_finds_what_is_near_but_not_loaded(monkeypatch):
    trolls = [{"ref": f"0000000{i}", "name": "Painted Troll", "static": False, "dead": i > 1}
              for i in range(4)]
    body = {"ref": None, "name": "Bosmer Thief", "static": True, "pos": [0, 0, 0], "can_approach": True,
            "leg_dist": 9000}
    book = {"ref": "0000000A", "name": "Thief", "static": True, "pos": [5, 5, 5], "can_approach": False}
    found = {"painted": trolls, "thief": [body, book], "troll": trolls}
    monkeypatch.setattr(vision, "_survey", lambda session, term: found.get(term, []))
    # Three trolls fit one word and he alone the other, so he is meant. Two words beat one.
    assert vision._by_word(None, "Painted Thief") == [body, *trolls]
    assert vision._by_word(None, "the thief's body") == vision._by_word(None, "Dead Thief") == [body]
    assert vision._by_word(None, "dead painted troll") == trolls[2:]
    body["leg_dist"] = 40000
    assert vision._by_word(None, "Painted Thief") == trolls  # one word is too little to go that far for


def test_what_was_handed_over_is_not_bought_again():
    s = SimpleNamespace(_stash={}, goods_names={"Glow Dust"}, name_of=lambda ref, base: "Glow Dust",
                        cur={"possessions": {"items": [{"id": "00000010", "count": 1}]}})
    errands.take(s, "Glow Dust for Azura at dusk.")
    assert errands.short(s) == {}
    s.cur["possessions"]["items"] = []
    assert errands.short(s) == {}
    errands.take(s, "Buy Glow Dust once more.")
    assert errands.short(s) == {"Glow Dust": 1}


def chests(s, monkeypatch, *rows):
    """`rows`: (reference, walk, whose, fills up again) of containers with two silver bowls, nearest first."""
    def holding(name, cell, pos, limit, skip):
        return [{"ref": ref, "has": "Silver Bowl", "how_many": 2, "cell_name": f"Fort {ref[-1]}"}
                for ref, _, _, refills in rows if not skip(ref, "00000001", refills)][:limit]

    theirs = {ref for ref, _, whose, _ in rows if whose}
    s.world.holding = holding
    s.world.owner_match = lambda ref, cell, ranks: False if ref in theirs else None
    found = {ref.casefold(): [{"ref": ref, "type": "CONT", "name": "Wooden Chest", "static": True,
                               "getting_there": {"ref": "D"}, "estimated_walk": walk}]
             for ref, walk, _, _ in rows}
    before = vision._survey
    monkeypatch.setattr(vision, "_survey", lambda session, term: found.get(term) or before(session, term))


def test_a_thing_is_looked_for_in_the_chests_it_was_put_in(monkeypatch):
    """batch1_knight_117 asked 18 times for Shadowbanish Wine: two bottles each in the chests of seven forts.
    The one loose bottle, far away, was all the search named."""
    s = looker(9, monkeypatch)
    monkeypatch.setattr(vision, "_survey", lambda session, term: [])
    chests(s, monkeypatch, *((f"000000C{i}", 100 * i, False, i == 1) for i in range(1, 8)))
    loose = {"type": "ALCH", "name": "Silver Bowl", "static": True, "getting_there": {"ref": "D"},
             "estimated_walk": 250}
    out = shelves.put_away(s, "silver bowl", [loose])
    assert [hit["estimated_walk"] for hit in out] == [100, 200, 250, 300]
    assert out[0]["has"] == "Silver Bowl" and out[0]["how_many"] == 2 and "note" not in out[0]
    here = {**loose, "static": False, "can_approach": True}
    assert shelves.put_away(s, "silver bowl", [here])[0] is here
    assert shelves.note(s, "silver bowl").startswith(
        "Surely in a container, the nearest first: Fort 1, Fort 2, Fort 3, Fort 4, Fort 5, Fort 6, Fort 7.")
    # She has been at the first three. The game fills up only one of them, after three days.
    shelves.loot.searched(s).update({"000000C1": 0.0, "000000C2": 0.0, "000000C3": 0.0})
    assert [hit["ref"][-1] for hit in shelves.put_away(s, "silver bowl", [])] == ["4", "5", "6"]
    s._stash["hours"] = 80.0
    assert [hit["ref"][-1] for hit in shelves.put_away(s, "silver bowl", [])] == ["1", "4", "5"]


def test_what_is_in_the_chest_of_others_is_named_only_when_there_is_no_other_way(monkeypatch):
    """rt_shara_15 asked for the Black Soul Gem one floor above it, and was told of Necromancers 174,000 units
    away (AI-594)."""
    necromancer = {"type": "SPAWN", "name": "Necromancer", "static": True, "can_approach": True,
                   "estimated_walk": 174015}
    s = looker(9, monkeypatch)
    s.shelves = store(people={"Necromancer": frozenset({f"{BOWL:08X}"})})
    s.shelves.chests = {}
    monkeypatch.setattr(vision, "_survey", lambda _, term: [necromancer] if term == "Necromancer" else [])
    chests(s, monkeypatch, ("000000C1", 1876, True, False))
    out = shelves.put_away(s, "silver bowl", [])
    assert [(hit["name"], hit.get("note")) for hit in out] == [
        ("Wooden Chest", shelves.THEFT), ("Necromancer", None)]
    free = {"type": "MISC", "name": "Silver Bowl", "can_approach": True, "estimated_walk": 9000}
    assert shelves.put_away(s, "silver bowl", [free]) == [free]
    chests(s, monkeypatch, ("000000C1", 1876, True, False), ("000000C2", 5000, False, False))
    assert [hit["ref"] for hit in shelves.put_away(s, "silver bowl", [])] == ["000000C2"]


def test_what_she_has_taken_out_and_given_away_is_not_looked_for_again(monkeypatch):
    """batch1_good_183 went back four times for Din's Ashes: taken from their urn and handed over long before.
    The search only said that nothing by that name was known here."""
    s = looker(9, monkeypatch)
    monkeypatch.setattr(vision, "_survey", lambda session, term: [])
    chests(s, monkeypatch, ("000000C1", 100, False, False), ("000000C2", 200, False, False))
    plain = s.world.holding
    s.world.holding = lambda *a: [{**row, "name": "Wooden Chest"} for row in plain(*a)]
    s.name_of = lambda ref, base: "Silver Bowl"
    s.cur["possessions"] = {"items": []}
    gone = "You have been through every container that surely had it: Wooden Chest"
    shelves.loot.searched(s)["000000C1"] = 0.0
    assert gone not in (shelves.note(s, "silver bowl") or "")          # the second chest is still full
    shelves.loot.searched(s)["000000C2"] = 0.0
    assert shelves.note(s, "silver bowl").startswith(gone)
    s.cur["possessions"]["items"] = [{"id": "00000010", "count": 1}]
    assert gone not in (shelves.note(s, "silver bowl") or "")          # she has it with her
    s.cur["possessions"]["items"] = []
    chests(s, monkeypatch, ("000000C1", 100, False, True))
    assert gone not in (shelves.note(s, "silver bowl") or "")          # the game fills this one up again
