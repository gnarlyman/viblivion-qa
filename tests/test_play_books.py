"""Books worth a look on the way (AI-403)."""

import struct
from types import SimpleNamespace

import pytest

from vibqa.play import belongings, books, leveling, loot, onward, protocol, shed, shelves, skills, v3

ARMORER, HERETICS, XARXES, PLAIN = "000243D9", "00026B1D", "00005599", "00000777"
SHELF = {
    ARMORER: books.Book(ARMORER, "The Armorer's Challenge", "Armorer", False, False, 25, 1.0),
    HERETICS: books.Book(HERETICS, "Modern Heretics", None, True, False, 5, 1.0),
    XARXES: books.Book(XARXES, "Mysterium Xarxes", None, True, True, 0, 0.0)}


def _rec(kind, fid, *subs):
    data = b"".join(struct.pack("<4sH", tag, len(raw)) + raw for tag, raw in subs)
    return struct.pack("<4sIII4x", kind, len(data), 0, fid) + data


def _book(fid, name, teaches, script=0):
    link = [(b"SCRI", struct.pack("<I", script))] if script else []
    return _rec(b"BOOK", fid, (b"FULL", name.encode() + b"\0"), *link,
                (b"DATA", struct.pack("<BBIf", 0, teaches, 25, 1.0)))


def _group(kind, *records):
    body = b"".join(records)
    return struct.pack("<4sI4sI4x", b"GRUP", 20 + len(body), kind, 0) + body


def test_the_game_data_says_what_a_book_does(tmp_path):
    esm = tmp_path / "Oblivion.esm"
    script = b"scn X\nBegin OnActivate\n  SetStage MS11 70\nEnd\n"
    taken = b"scn Y\nbegin onAdd player\n  setstage MQ05 45\nend\n"
    idle = b"scn Z\nBegin OnAdd\n  ; setstage MS11 70\n  Disable\nEnd\n"
    orders = b"scn O\nbegin OnEquip player\n  ;SetStage Fin 30\n  set Fin.orders to 1\nend\n"
    proof = b"scn P\nbegin OnActivate\n  set Following.TookJournal to 1\nend\n"
    counts = b"scn C\nbegin OnAdd\n  set Lex.ListInDesk to 1\nend\n"
    esm.write_bytes(
        _rec(b"TES4", 0)
        + _group(b"SCPT", *(_rec(b"SCPT", n, (b"SCTX", t)) for n, t in (
            (1, script), (2, taken), (3, idle), (4, orders), (5, proof), (6, counts))))
        + _group(b"BOOK", _book(0x10, "Heavy Armor Repair", 0), _book(0x11, "Journal", 255, 1),
                 _book(0x12, "Commentaries", 255, 2), _book(0x13, "House Area", 255, 3),
                 _book(0x14, "A Song", 255), _book(0x15, "Orders", 255, 4), _book(0x16, "Diary", 255, 5),
                 _book(0x17, "Forged List", 255, 6)))
    known = books.load(esm)
    assert [b.name for b in known.values() if b.from_pack] == ["Orders"]
    assert {b.name: (b.skill, b.quest, b.on_taking) for b in known.values()} == {
        "Orders": (None, True, False), "Diary": (None, True, False),
        "Heavy Armor Repair": ("Armorer", False, False), "Journal": (None, True, False),
        "Commentaries": (None, True, True)}
    assert known["00000010"].value == 25


def _session(monkeypatch, *, majors=("Blade",), hold=False, held=(), **more):
    monkeypatch.setattr(leveling, "plan", lambda saved: {"state": "building", "hold": hold, "need": {}})
    monkeypatch.setattr(leveling, "current", lambda s: {
        "skills": {"Armorer": 30}, "custom_class": {"major_skills": list(majors)}})
    return SimpleNamespace(
        books=SHELF, _stash={}, world=None, magic=None, apparel=None, commerce={}, seq=0,
        opt=SimpleNamespace(width=1, height=1), name_of=lambda ref, base: (SHELF.get(base) or
                                                                         SimpleNamespace(name="Book")).name,
        cur={"mode": 1, "pos": [0.0, 0.0, 0.0], "nearby": [], "hp": 100.0, "crime_warning": False,
             "possessions": {"items_complete": True, "carry_weight": 50.0, "carry_capacity": 200.0,
                             "items": [dict(id=f, ft=21, count=1) for f in held]}}, **more)


def test_each_book_counts_once_and_a_major_skill_waits_for_the_next_level(monkeypatch):
    s = _session(monkeypatch, held=[ARMORER, PLAIN])
    assert [b.form for b in books.unread(s)] == [ARMORER]
    books.note(s, ARMORER)
    assert books.unread(s) == [] and s._stash["read"] == [ARMORER]  # goes with the save
    s = _session(monkeypatch, majors=("Armorer",), hold=True, held=[ARMORER, HERETICS])
    assert [b.form for b in books.unread(s)] == [HERETICS]
    row = {"label": "The Armorer's Challenge", "category": "Books", "stats": {"weight": 1.0, "value": 2}}
    assert loot.wanted(s, row, loot._Pack(s)) == "book"  # but it comes along
    assert loot.wanted(s, {**row, "label": "A Song"}, loot._Pack(s)) is None


def test_a_letter_that_works_only_from_the_pack_is_not_read_on_the_ground(monkeypatch):
    """vanilla_new_evil_062 dropped Lucien's orders, opened them on the ground and waited for the quest."""
    orders = "00035E03"
    s = _session(monkeypatch, held=[orders])
    s.books = {orders: books.Book(orders, "Orders From Lucien Lachance", None, True, False, 0, 1.0, True)}
    s.name_of = lambda ref, base: "Orders From Lucien Lachance"
    books.note(s, orders)
    assert [b.form for b in books.unread(s)] == [orders]
    assert shed.to_wear(s, "Orders From Lucien Lachance") == ("Orders From Lucien Lachance", False)
    monkeypatch.setattr(loot._Search, "read", lambda run, only: books.note(s, only.form, held=True) or {
        only.name: books.says(only)})
    went = onward._read(s, {"mode": "game"})
    assert went["action"] == {"type": "wear", "item": "Orders From Lucien Lachance"}
    assert onward._read(s, {"mode": "game"}) is None  # once, whatever came of it
    done = shed.put_on(s, went["action"]["item"])
    assert done["outcome"] == "done" and done["read"] and books.unread(s) == []
    assert s._stash["read_from_pack"] == [orders]  # goes with the save
    s.cur["nearby"] = [_lying(orders)]
    s._stash.clear(), books.world_memory(s).books_from_pack.clear()
    assert [r["base"] for r in loot.places(s)] == [orders]
    assert loot._only_look(s, {"ref": "000000A1", "base": orders, "type": "BOOK"}, s.cur, False) is None


def test_what_she_put_down_herself_is_told_when_she_looks_for_it(monkeypatch):
    """vanilla_new_evil_063 left those orders in a street of Cheydinhal and rode to Bravil."""
    s = _session(monkeypatch)
    s.world = SimpleNamespace(place=lambda cell: {"00005E12": "Cheydinhal"}.get(cell, ""))
    assert shelves.note(s, "modern heretics") is None
    loot.laid_down(s)[HERETICS] = "00005E12"
    assert "in Cheydinhal" in shelves.note(s, "modern heretics")
    assert "in Cheydinhal" in shed.put_on(s, "Modern Heretics")["hint"]
    assert shelves.note(s, "heretics") is None  # another thing may have that word
    s.cur["possessions"]["items"].append(dict(id=HERETICS, ft=21, count=1))
    assert shelves.note(s, "modern heretics") is None  # she has it again


def test_nobody_opens_a_book_with_an_enemy_near(monkeypatch):
    s = _session(monkeypatch, held=[HERETICS])
    monkeypatch.setattr(onward.skills, "_hostiles", lambda obs, near: ["000000C1"])
    assert onward._read(s, {"mode": "game"}) is None


def _lying(base, ref="000000A1", **more):
    return dict(ref=ref, base=base, ft=21, pos=[80.0, 0.0, 60.0], **more)


@pytest.mark.parametrize("base, someone, wanted", [
    (ARMORER, True, True), (HERETICS, True, True), (PLAIN, False, False),
    (XARXES, False, True), (XARXES, True, False)])  # nobody takes the Xarxes before a whole cult by accident
def test_what_a_search_opens(monkeypatch, base, someone, wanted):
    s = _session(monkeypatch)
    s.cur["nearby"] = [_lying(base), *([dict(ref="000000B1", base="000000B2", ft=35, pos=[500.0, 0.0, 0.0],
                                             dead=0, hostile=0)] if someone else [])]
    assert [r["base"] for r in loot.places(s)] == ([base] if wanted else [])


def _room(monkeypatch, base, *, owned):
    s = _session(monkeypatch)
    s.cur["nearby"], state, log = [_lying(base)], {"menu": None}, []

    def step(turn, kind):
        log.append(kind)
        if kind == "loot_pick_up":
            s.cur["mode"], s.cur["top_menu"], state["menu"] = 2, 1026, "book"
        return {"frames_run": 4}

    def menu_select(session, i):
        if i == 1:
            s.cur["possessions"]["items"].append(dict(id=base, ft=21, count=1))
            s.cur["nearby"] = []
        log.append(["Exit", "Take"][i])
        s.cur["mode"], s.cur["top_menu"], state["menu"] = 1, 0, None
        return {"outcome": "clicked", "steps": 1, "frames": 1}

    def go_to(session, ref):
        s.cur["target"] = {"ref": f"0x{ref}", "base": f"0x{base}", "form_type": 21}
        s.cur["crime_warning"] = owned
        return {"outcome": "arrived", "steps": 1, "frames": 1}

    s.step = step
    monkeypatch.setattr(skills, "go_to", go_to)
    monkeypatch.setattr(skills, "menu_select", menu_select)
    monkeypatch.setattr(v3, "menu_of", lambda obs, **kw: {"kind": state["menu"], "options": [
        dict(i=0, label="Exit"), dict(i=1, label="Take")]} if state["menu"] else None)
    return s, log


@pytest.mark.parametrize("base, owned, asked, press, took", [
    (ARMORER, True, False, "Exit", {}),  # reading is no theft
    (ARMORER, False, False, "Take", {"The Armorer's Challenge": 1}),  # it sells for 25
    (HERETICS, False, False, "Take", {"Modern Heretics": 1}),
    (PLAIN, False, True, "Take", {"Book": 1})])  # she asked for it
def test_a_book_is_read_where_it_lies_and_taken_when_it_is_free(monkeypatch, base, owned, asked, press, took):
    s, log = _room(monkeypatch, base, owned=owned)
    out = loot.loot(s, "000000A1" if asked else None)
    assert out["outcome"] == "done" and out["took"] == took and press in log
    assert ("read" in out) is (base != PLAIN) and s.cur["mode"] == 1
    assert loot.places(s) == []


def test_a_book_of_someone_else_is_not_taken_when_she_asks(monkeypatch):
    s, log = _room(monkeypatch, PLAIN, owned=True)
    assert loot.loot(s, "000000A1")["skipped"] == {"owned": 1} and "Take" not in log


@pytest.mark.parametrize("owner, press", [(True, "Exit"), (False, "Take")])
def test_a_late_sign_of_theft_is_waited_for(monkeypatch, owner, press):
    """Two characters stole the same book, because the sign was still that of the thing before (AI-430)."""
    s, log = _room(monkeypatch, ARMORER, owned=False)
    monkeypatch.setattr(loot, "someone_elses", lambda session, ref: owner)
    quick = s.step

    def step(turn, kind):
        if kind == "loot_look":
            s.cur["crime_warning"] = True
        return quick(turn, kind)

    s.step = step
    assert loot.loot(s, "000000A1")["outcome"] == "done"
    assert press in log and ("loot_look" in log) is owner


def test_a_book_a_quest_is_after_comes_along_read_or_not(monkeypatch):
    """shara_after_054 left the journal in the murderer's room twice, and had no proof (AI-452)."""
    s, log = _room(monkeypatch, PLAIN, owned=False)
    assert loot.places(s) == []
    s.quest_items = {PLAIN, XARXES}
    books.note(s, PLAIN)
    assert [r["base"] for r in loot.places(s)] == [PLAIN] and not books.for_quest(s, XARXES)
    assert loot.loot(s)["took"] == {"Book": 1} and "Take" in log
    s, log = _room(monkeypatch, PLAIN, owned=False)
    s.quest_items = {PLAIN}
    monkeypatch.setattr(loot, "someone_elses", lambda session, ref: True)
    assert loot.places(s) == []


def test_a_notice_before_the_pages_does_not_forbid_taking_the_book():
    raw = dict(target=dict(ref="0x000000A1", base=f"0x{PLAIN}", form_type=21), crime_warning=False)
    look = dict(target=dict(ref="000000A1", type="BOOK", crime_warning=False))
    opened = dict(action=dict(type="activate"), before=raw, model_obs=look)
    clicked = dict(action=dict(type="menu_select", option=0), before={}, model_obs={})
    s = SimpleNamespace(quest_items={PLAIN}, books={})

    def shown(kind, may, decision):
        view = dict(menu=dict(kind=kind, options=[dict(i=0, label="Take"), dict(i=1, label="Exit")]))
        may = belongings.book_permission(view, may, decision)
        belongings.quest_book(s, view, decision)
        return may, view["menu"]

    may, menu = shown("generic", False, opened)
    assert may and "read_in_place" not in menu and "for_a_quest" not in menu
    may, menu = shown("book", may, clicked)
    assert may and "read_in_place" not in menu
    taken = {"type": "menu_select", "option": 0}
    assert onward._take_along({"menu": menu})["action"] == taken
    s.quest_items = set()
    assert onward._take_along({"menu": shown("book", may, clicked)[1]}) is None
    raw["crime_warning"] = look["target"]["crime_warning"] = True
    s.quest_items = {PLAIN}
    may, menu = shown("book", shown("generic", False, opened)[0], clicked)
    assert not may and menu["read_in_place"] and onward._take_along({"menu": menu}) is None


def test_the_press_that_opens_a_book_leaves_it_open():
    """The key also closes a book, so the crosshair comes back to it just before (AI-400)."""
    turn = protocol.compile_action({"type": "activate"}, 7)
    book = {"mode": 1, "target": {"ref": "0x1", "form_type": 21}}
    made = protocol.open_book(turn, book)
    assert made.lines[:2] == ["0 mouse_move 400 0", "3 mouse_move -400 0"]
    assert made.lines[2] == "8 key_down 0x39" and made.frames == turn.frames + 8
    assert protocol.open_book(turn, {**book, "target": {"form_type": 24}}) is turn
    assert protocol.open_book(turn, {**book, "mode": 2}) is turn
