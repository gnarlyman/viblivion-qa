"""AI-487: a lock is tried when the picks she carries are likely to open it."""

import struct
from types import SimpleNamespace

import pytest
from test_play_world import _cell, _full, _group, _placed, _rec, _sub

from vibqa.play import alignment, locks, preparation, quest_things, skills

DOOR, CHEST = {"form_type": 24}, {"form_type": 23}
PICK = {"type": "menu_select", "option": 0}


def _menu(level="Hard", skill=27, picks=88):
    return {"kind": "lockpick", "options": [{"i": 0, "label": "Auto Attempt"}, {"i": 1, "label": "Close"}],
            "lock": {"difficulty": level, "skill_shown": skill, "picks_left": picks}}


def _session(faced=DOOR, picks=88, security=27, **extra):
    return SimpleNamespace(_faced=faced, saved_stats={"skills": {"Security": security}}, **extra, cur={
        "mode": 1, "possessions": {"items": [{"id": "0x0000000A", "count": picks}]}})


@pytest.mark.parametrize("level,skill,p", [
    ("Very Easy", 27, 0.491), ("Easy", 27, 0.242), ("Average", 27, 0.110), ("Hard", 27, 0.040),
    ("Very Hard", 27, 0.002), ("Hard", 7, 0.0092), ("Very Easy", 100, 0.71)])
def test_the_odds_are_the_games(level, skill, p):
    assert locks.chance(level, skill) == pytest.approx(p, abs=0.002)
    assert locks.chance("Needs a key", skill) is None is locks.chance(level, None)


def test_a_door_on_her_way_is_worth_all_the_picks_and_a_chest_a_few():
    # Shara at the door to the last cursed Blade: Hard, Security 27, 88 picks. She was told to leave.
    assert locks.refusal(_session(), _menu()) is None
    assert locks.opens("Hard", 27, 88) > 0.95
    said = locks.refusal(_session(CHEST), _menu())["hint"]
    assert said.startswith("Hard lock at your Security 27: one try in 25 opens it, each other one breaks")
    assert "not worth it" in said and "key" in said
    # AI-314: at Security 7 with five picks no Hard lock ever opened.
    assert "one try in 109" in locks.refusal(_session(), _menu(skill=7, picks=5))["hint"]
    assert locks.refusal(_session(CHEST), _menu("Easy", picks=5)) is None
    assert locks.refusal(_session(CHEST), _menu("Very Easy", 7, 1))  # her last one is for a door
    assert locks.refusal(_session(), _menu("Very Easy", 27, 2)) is None


def test_the_crosshair_tells_the_odds():
    door = {"ref": "000B1301", "type": "DOOR", "lock_prompt": "Hard"}
    assert locks.note(_session(), door) == (
        "Hard lock at your Security 27: one try in 25 opens it, each other one breaks a pick. You carry 88, "
        "enough for a chance of 97 in 100. Auto Attempt goes on until it opens.")
    few = locks.note(_session(picks=3), door)
    assert few.endswith("You carry 3. Not worth it: find the key, or leave it.")
    assert locks.note(_session(), {**door, "type": "CONT"}).endswith("find the key, or leave it.")
    for nothing in ({**door, "lock_prompt": "Easy"}, {**door, "lock_prompt": "Needs a key"}, None,
                    {**door, "type": "ACTI"}):
        assert locks.note(_session(), nothing) is None


def test_one_choice_goes_on_until_it_opens(monkeypatch):
    s, state = _session(), {"n": 0}

    def click(session, option):
        state["n"] += 1
        if state["n"] < 12:
            session.cur["possessions"]["items"][0]["count"] -= 1
        else:
            session.cur["mode"] = 1
        return {"outcome": "clicked", "steps": 1, "frames": 30}

    monkeypatch.setattr(skills, "menu_select", click)
    out = locks.pick(s, 0, lambda: {} if state["n"] >= 12 else _menu(picks=locks.picks_carried(s)))
    assert (out["outcome"], out["tries"], out["opened"], out["picks_broken"], out["frames"]) == (
        "clicked", 12, True, 11, 360)


@pytest.mark.parametrize("opens", [True, False])
def test_the_last_pick_breaks_and_the_door_is_still_shut(monkeypatch, opens):
    """lab_clo2: "You have run out of lockpicks." took the place of the menu and counted as open (AI-1267)."""
    s, state = _session(picks=2), {"n": 0}

    def click(session, option):
        state["n"] += 1
        if state["n"] == 1 or not opens:
            session.cur["possessions"]["items"][0]["count"] -= 1
        return {"outcome": "clicked", "steps": 1, "frames": 30}

    monkeypatch.setattr(skills, "menu_select", click)
    out = locks.pick(s, 0, lambda: {} if state["n"] >= 2 else _menu("Very Easy", 27, 2))
    assert (out["tries"], out["opened"], "last lockpick" in out.get("hint", "")) == (2, opens, not opens)


@pytest.mark.parametrize("key, tries, opened", [(True, 9, True), (False, 1, False)])
def test_a_miss_with_the_skeleton_key_changes_nothing_and_is_no_lost_click(monkeypatch, key, tries, opened):
    s, state = _session(picks=56, security=66), {"n": 0}
    s.cur["possessions"]["items"] += [{"id": "0x0000000B", "count": 1}] * key

    def click(session, option):
        state["n"] += 1
        return {"outcome": "clicked" if state["n"] == 9 else "unconfirmed", "steps": 3, "frames": 205}

    monkeypatch.setattr(skills, "menu_select", click)
    out = locks.pick(s, 0, lambda: {} if state["n"] >= 9 else _menu("Very Hard", 66, 57))
    assert (out["tries"], out["opened"], out["picks_broken"]) == (tries, opened, 0)


def test_the_skeleton_key_does_for_any_lock_that_can_be_picked():
    s = _session(picks=0, security=30)
    s.cur["possessions"]["items"].append({"id": "0x0000000B", "count": 1})
    door = {"ref": "000000D1", "type": "DOOR", "lock_prompt": "Hard", "crime_warning": False}
    assert locks.refusal(s, _menu("Hard", 30, 1)) is None and "never breaks" in locks.note(s, door)
    assert locks.worth_it("Hard", 30, locks.picks_carried(s), door=False)  # a chest costs her nothing
    assert not locks.worth_it("Needs a key", 30, locks.picks_carried(s), door=True)


def test_it_stops_when_the_picks_no_longer_do(monkeypatch):
    s = _session(picks=20)

    def click(session, option):
        session.cur["possessions"]["items"][0]["count"] -= 1
        return {"outcome": "clicked", "steps": 1, "frames": 30}

    monkeypatch.setattr(skills, "menu_select", click)
    out = locks.pick(s, 0, lambda: _menu(picks=locks.picks_carried(s)))
    assert out["opened"] is False and out["tries"] == 3 and "still shut" in out["hint"]  # 17 are too few


def test_the_end_of_a_level_keeps_her_from_a_chest_but_not_from_a_door(monkeypatch):
    monkeypatch.setattr(preparation.leveling, "plan", lambda saved: {
        "hold": True, "need": ["Strength"], "majors_left": 1})
    for faced, refused in ((DOOR, False), (CHEST, True)):
        s = _session(faced, _shown_menu=_menu("Very Easy"))
        assert bool(preparation._ends_the_level(s, PICK)) is refused


CHEST_REF, KEY, FALCAR = "0000884D", "0002E99F", "0002CD21"


def _drawers(monkeypatch, **more):
    s = _session(CHEST, **more, holders={FALCAR: frozenset({KEY})}, names_index=SimpleNamespace(
        names={FALCAR: "Falcar"}, lock_keys={CHEST_REF: KEY}),
        name_of=lambda ref, base: {FALCAR: "Falcar", KEY: "Falcar's Key"}.get(base))
    monkeypatch.setattr(quest_things, "rows", lambda session, title: [{"ref": CHEST_REF}])
    return s


def test_a_lock_she_gave_up_on_is_left_until_something_changes(monkeypatch):
    # rt_life_07 stood at Falcar's drawers with five picks, and went there six times in ten seconds.
    s = _drawers(monkeypatch, picks=0)
    assert locks.still_shut(s, CHEST_REF) is None is quest_things.locked_away(s, "Cheydinhal Recommendation")
    text = locks.leave(s, CHEST_REF, "average")
    assert text == (
        "It is locked and stays shut. Average lock at your Security 27: one try in 9 opens it, each other "
        "one breaks a pick. You carry 0. Its key is Falcar's Key. By the game data Falcar has it. Come back "
        "with more lockpicks or more Security.")
    assert locks.still_shut(s, CHEST_REF) == text == quest_things.locked_away(s, "Cheydinhal Recommendation")
    assert locks.still_shut(s, "00000BAD") is None
    s.cur["possessions"]["items"][0]["count"] = 3
    assert locks.still_shut(s, CHEST_REF) is None  # she has found some more
    s.cur["possessions"]["items"] = [{"id": f"0x{KEY}", "count": 1}]
    assert locks.still_shut(s, CHEST_REF) is None  # or the key


def test_nobody_is_sent_for_a_key_that_does_not_exist(monkeypatch):
    """The closet with the second bezoar has none. Mograsha went around it for 25 minutes, to look for it
    (AI-1275)."""
    s, closet = _drawers(monkeypatch, picks=1), "040019EB"
    assert locks.keyless(s, closet) and not locks.keyless(s, CHEST_REF)
    assert "No key for it exists. Look for more lockpicks" in locks.short_of(s, "average", closet)
    assert all("for its key" in locks.short_of(s, "average", ref) for ref in (CHEST_REF, None))
    s.names_index = None  # nothing is known then
    assert not locks.keyless(s, closet)
    # Nobody needs more lockpicks who has the one that never breaks.
    s.cur["possessions"]["items"] = [{"id": f"0x{locks.SKELETON_KEY}", "count": 1}]
    assert locks.leave(s, closet, "hard").endswith("Try again, or come back with more Security.")


def test_a_lock_without_a_key_or_a_chance(monkeypatch):
    s = _session(CHEST)
    assert locks.leave(s, "00000001", "needs a key") == "It is locked and stays shut."


@pytest.mark.parametrize("picks, told", [(5, "too few to try. Come back with 6 or more"), (6, "Legion")])
def test_a_door_that_she_has_too_few_picks_for_is_not_promised_to_open(monkeypatch, picks, told):
    """batch1_good_194 to 197 went to the house of Agarmir again and again, with five picks: "travel to this
    door crouches there and picks it when nobody looks"."""
    monkeypatch.setattr(alignment, "may_enter_or_pick", lambda s, ref: "a quest goes on behind it")
    monkeypatch.setattr(alignment, "watcher", lambda s: "Legion")
    door = {"type": "DOOR", "ref": "0001CE2F", "lock_prompt": "Average", "crime_warning": True}
    note = locks.note(_session(security=29, picks=picks), door)
    assert told in note and note.endswith("a quest goes on behind it.")


def test_the_note_at_a_locked_door_says_who_has_its_key():
    # Shara stood 600 from the bones of the man whose key opens the way to the last cursed Blade.
    key, warden, ring = "00035DAB", "00035DAA", "00099999"
    names = {warden: "Warden Kastav", ring: "All Keys", "00000005": "Beggar"}
    every = {f"{i:08X}": f"{0x500 + i:08X}" for i in range(40)}  # doors and their keys
    s = SimpleNamespace(
        names_index=SimpleNamespace(names=names, lock_keys={**every, "000B1301": key}),
        holders={warden: frozenset({key, "0000000F"}), ring: frozenset({key, *every.values()}),
                 "00000005": frozenset({"0000000F"})},
        name_of=lambda ref, base: names.get(base))
    far = {"ref": "0x00035DB7", "base": f"0x{warden}", "dead": 0, "dist": 900.0}
    assert locks.whereabouts(s, {"nearby": [far]}, key) == "By the game data Warden Kastav has it."
    assert locks.whereabouts(s, {"nearby": [{**far, "dead": 1}]}, key) == (
        "Warden Kastav had it and lies dead near here: loot 00035DB7.")
    assert locks.whereabouts(s, {}, "00000501") is None  # only in the developers' box
    assert locks.whereabouts(SimpleNamespace(), {}, key) is None


KEY = "00052252"


def _by_the_armory(owner=None, carried=0, **row):
    """Veyra before the locked armory of Vitharn, whose key lies on the other side of the keep."""
    return SimpleNamespace(
        keys_lying={KEY: (locks.Lying("00095269", 0x10343, (-11362.0, -8058.0, -198.0)),)},
        names_index=SimpleNamespace(names={}, lock_keys={"00053025": KEY}), holders={},
        name_of=lambda ref, base: "Vitharn Armory Key" if base == KEY else None,
        cur={"cell_id": "0x00010343", "pos": [-7649, -4695, 2], "possessions": {
            "items": [{"id": "0x00052252", "count": carried}], "items_complete": True}},
        world=SimpleNamespace(
            owner_match=lambda ref, cell, ranks: owner, location_label=lambda cell, pos: "Vitharn Keep",
            spots=lambda places, cell, pos: [
                {"type": kind, "name": name, "ref": ref, "cell": "00010343", "pos": list(at), **row}
                for kind, name, ref, _, at in places]))


def test_a_key_that_lies_about_is_named_and_found():
    s = _by_the_armory()
    assert locks.whereabouts(s, {}, KEY) == (
        'One lies in Vitharn Keep: travel with query "Vitharn Armory Key" goes there and takes it.')
    hit, = locks.rows(s, "vitharn armory key")
    assert hit["ref"] == "00095269" and hit["take"] == "Vitharn Armory Key"
    assert locks.rows(s, "armory") == [] and locks.to_fetch(s, "00053025") == "Vitharn Armory Key"
    assert locks.to_fetch(_by_the_armory(carried=1), "00053025") is None
    for gone in (_by_the_armory(owner=False), _by_the_armory(cell="00054766")):  # no theft, and no test room
        assert locks.whereabouts(gone, {}, KEY) is None is locks.to_fetch(gone, "00053025")


def test_a_walk_that_a_locked_door_ended_names_its_key_and_where_that_lies():
    """vanilla_new_evil_100 swam to one gate in Nornal five times, told of "a locked door" each time."""
    s = _by_the_armory()
    told = skills.locked_route(s, "00053025")
    assert told.startswith("The locked door (00053025) is in the way there") and "innkeeper" not in told
    assert ('It takes Vitharn Armory Key. One lies in Vitharn Keep: travel with query "Vitharn Armory Key" '
            "goes there and takes it.") in told
    held = skills.locked_route(_by_the_armory(carried=1), "00053025")
    assert held.endswith("You carry its key (Vitharn Armory Key): go to it and activate it.")
    rented = skills.locked_route(_by_the_armory(owner=False), "00053025")  # nobody leaves that key about
    assert "It takes Vitharn Armory Key. An inn room opens only after you rent it" in rented
    for ref in (None, "00099999"):  # not known which door, or nothing known of it
        assert skills.locked_route(s, ref) == skills.LOCKED_ROUTE_HINT


def test_a_key_in_a_chest_is_named_and_found(tmp_path):
    s = _by_the_armory()
    s.keys_lying = {KEY: (locks.Lying("0006C30C", 0x10343, (0.0, 0.0, 0.0), "Ayleid Chest"),)}
    assert locks.whereabouts(s, {}, KEY) == (
        'One lies in the Ayleid Chest 0006C30C in Vitharn Keep: travel with query "Vitharn Armory Key" goes '
        "there and takes it.")
    hit, = locks.rows(s, "vitharn armory key")
    assert (hit["type"], hit["name"], hit["take"], hit["from"]) == (
        "CONT", "Ayleid Chest", "Vitharn Armory Key", "Ayleid Chest")


def test_chests_with_a_key_are_read_from_the_game_data(tmp_path):
    def chest(form, *keys):
        return _rec(b"CONT", form, _full("Chest") + b"".join(
            _sub(b"CNTO", struct.pack("<Ii", key, 1)) for key in keys))

    every = range(0x500, 0x520)
    data = _rec(b"TES4", 0) + _group(0, b"KEYM", b"".join(_rec(b"KEYM", key) for key in every)) + _group(
        0, b"CONT", chest(0x10, 0x500) + chest(0x11, *every) + chest(0x12)) + _group(0, b"CELL", _cell(
            1, "Ruin", _placed(0xA1, 0x10, (5.0, 0.0, 0.0)), *(
                _placed(ref, base, (0.0, 0.0, 0.0))
                for ref, base in ((0xA2, 0x11), (0xA3, 0x12), (0xA4, 0x501)))))
    (path := tmp_path / "Oblivion.esm").write_bytes(data)
    found = locks.load(path)
    assert set(found) == {"00000500", "00000501"}  # and not the developers' box
    (box,), (loose,) = found["00000500"], found["00000501"]
    assert (box.ref, box.box, box.pos[0]) == ("000000A1", "Chest", 5.0)
    assert (loose.ref, loose.box) == ("000000A4", "")


def test_a_lock_that_is_a_crime_to_pick_says_so():
    door = {"type": "DOOR", "lock_prompt": "Hard", "crime_warning": True}
    assert "crime" in locks.note(_session(security=19, picks=63), door)
    assert "81 in 100" in locks.note(_session(security=19, picks=63), {**door, "crime_warning": False})


def test_who_opened_a_lock_to_pick_it_is_not_asked_again():
    """Six of ten locks that somebody had decided to pick were closed again in the next question."""
    from vibqa.rt_play import moves

    def offered(menu, last="activate"):
        return [m.action for m in moves.listed({"menu": menu, "last": {"action": last}})]

    assert offered(_menu("Very Easy", 32, 52)) == [PICK]
    assert len(offered(_menu("Very Easy", 32, 52), "menu_select")) == 2  # it did not open: she may leave it
    assert len(offered(_menu("Hard", 7, 5))) == 2  # her picks will not do
    assert locks.chosen({"kind": "lockpick"}) is None


def _chest(security=5, picks=0):
    s = _session(CHEST, picks, security, new_game=True, _stash={}, name_of=lambda *ids: None)
    s.names_index = SimpleNamespace(lock_keys={"00159857": "00011111"}, reciprocal_lock_keys={})
    return s


@pytest.mark.parametrize("level,then,picks,security,again", [
    ("very easy", 0, 6, 5, True),  # start_01_001: six picks on the skeleton beside the chest
    ("very easy", 0, 1, 5, False), ("average", 6, 16, 5, False), ("average", 6, 16, 40, True),
    ("very easy", 6, 6, 5, False), ("needs a key", 0, 60, 90, False), (None, 0, 60, 90, False)])
def test_a_chest_left_locked_counts_again(monkeypatch, level, then, picks, security, again):
    monkeypatch.setattr("vibqa.play.leveling.plan", lambda now: {})
    s = _chest(picks=then)
    locks.left_shut(s, "00159857", level)
    assert locks.worth_another_look(s) == []  # nothing has changed yet
    s.cur["possessions"]["items"][0]["count"] = picks
    s.saved_stats["skills"]["Security"] = security
    assert locks.worth_another_look(s) == (["00159857"] if again else [])
    assert locks.worth_another_look(s) == []  # and once is enough


def test_a_key_found_since_counts_too_and_one_that_did_not_open_it_does_not():
    s = _chest()
    locks.left_shut(s, "00159857", "needs a key")
    s.cur["possessions"]["items"].append({"id": "0x00011111", "count": 1})
    assert locks.worth_another_look(s) == ["00159857"]
    locks.left_shut(s, "00159857", "needs a key")
    assert locks.worth_another_look(s) == []


def test_who_carries_a_key_is_looked_up_once():
    class Holders(dict):
        looks = 0

        def items(self):
            self.looks += 1
            return super().items()

    s = SimpleNamespace(holders=Holders({"A": frozenset({"K"}), "B": frozenset({"X"})}),
                        names_index=SimpleNamespace(names={"A": "Jailor", "B": "Guard"},
                                                    lock_keys={"1": "K"}))
    assert [locks.carriers(s, "K") for _ in range(3)] == [["A"]] * 3
    assert s.holders.looks == 1
    s.holders = {"B": frozenset({"K"})}
    assert locks.carriers(s, "K") == ["B"]


# --- AI-1135: spells and scrolls that open locks ---

HARD, OPEN_IT, WEAK, OWN = "0001D04F", "000CBF7B", "000898F9", "0000AB00"


def _opens(*, scrolls=(OPEN_IT, WEAK), spells=(), picks=13, skill=30, level="Hard", faced=DOOR, **extra):
    """Elara before the basement of Agarmir. The weak scroll opens an Average lock, the other any."""
    known = {OPEN_IT: ("Open Very Hard Lock", "scroll", 99, "touch"),
             OWN: ("Open Hard Lock", "spell", 80, "target"),
             WEAK: ("Open Average Lock", "scroll", 40, "touch")}
    s = _session({**faced, "ref": HARD}, picks, skill, seq=1, **extra)
    s.magic = SimpleNamespace(describe=lambda form: {} if form not in known else {
        "name": known[form][0], "kind": known[form][1], "effects": [
            {"code": "OPEN", "range": known[form][3], "area": int(form == OPEN_IT), "hostile": False,
             "magnitude": known[form][2]}]})
    s.cur["possessions"].update(spells=[{"id": form} for form in spells])
    s.cur["possessions"]["items"] += [{"id": form, "count": 1} for form in scrolls]
    s.cur.update(hud=[level], target={"ref": HARD, **faced}, nearby=[], mp=100.0)
    return s


@pytest.mark.parametrize("level,name", [
    ("Very Easy", "Open Average Lock"), ("Average", "Open Average Lock"), ("Hard", "Open Very Hard Lock"),
    ("Very Hard", "Open Very Hard Lock"), ("Needs a key", None), (None, None)])
def test_the_weakest_scroll_that_does_opens_it(level, name):
    assert getattr(locks.opener(_opens(), level), "name", None) == name


def test_an_area_keeps_only_a_harmful_spell_from_being_cast_at_a_thing():
    from vibqa.play.quests import struck

    effect = {"code": "FIDG", "range": "target", "area": 5, "magnitude": 9}
    for hostile, does in ((True, False), (None, False), (False, True)):
        s = SimpleNamespace(magic=SimpleNamespace(describe=lambda form, h=hostile: {
            "name": "Ball", "kind": "spell", "effects": [{**effect, "hostile": h}]}))
        assert bool(struck._does(s, OWN)) is does


@pytest.mark.parametrize("swims, name", [(0, "Open Hard Lock"), (1, "Open Very Hard Lock")])
def test_who_swims_cannot_cast_at_a_distance(swims, name):
    """Veyrala cast at the gate under the pool of Nornal six times. Only a touch works there."""
    s = _opens(spells=(OWN,))
    s.cur["body"] = {"swimming": swims}
    assert locks.opener(s, "Hard").name == name
    alone = _opens(scrolls=(), spells=(OWN,))
    alone.cur["body"] = {"swimming": swims}
    assert bool(locks.opener(alone, "Hard")) != bool(swims)


def test_her_own_spell_comes_before_a_scroll():
    s = _opens(spells=(OWN,))
    assert locks.opener(s, "Average").name == locks.opener(s, "Hard").name == "Open Hard Lock"
    assert locks.opener(s, "Very Hard").name == "Open Very Hard Lock" and locks.strongest(s) == 5
    assert locks.strongest(_opens(scrolls=())) == 0


def test_a_lock_that_picks_will_not_do_for_is_worth_it_with_the_scroll():
    picks = ("Hard", 30, 13)
    assert locks.door_worth(_opens(), HARD, *picks)
    assert not locks.door_worth(_opens(scrolls=(WEAK,)), HARD, *picks)
    door = {"ref": HARD, "type": "DOOR", "lock_prompt": "Hard", "crime_warning": False}
    said = locks.note(_opens(), door)
    assert 'hardly do. Your scroll "Open Very Hard Lock" opens it at once' in said
    assert "Not worth it" in locks.note(_opens(scrolls=(WEAK,)), door)
    assert "Not worth it" in locks.note(_opens(), {**door, "type": "CONT"})  # no scroll for a mere chest
    assert "opens it at once" in locks.note(_opens(spells=(OWN,)), {**door, "type": "CONT"})


@pytest.mark.parametrize("picks", [0, 3])
def test_a_locked_door_in_the_way_names_the_spell_that_opens_it(monkeypatch, picks):
    """vanilla_new_knight_065 had Minor Latch Crack and no pick left. The walk spoke of picks only."""
    s = _opens(scrolls=(), spells=(OWN,))
    monkeypatch.setattr(locks, "picks_carried", lambda _: picks)
    said = locks._by_hand(s, "Average")
    assert 'Your spell "Open Hard Lock" opens it at once: cast with that name as item' in said
    assert ("Auto Attempt" in said) is bool(picks)  # no menu comes without one
    assert "Open Hard Lock" not in locks._by_hand(s, "Very Hard")


@pytest.fixture
def throws(monkeypatch):
    """What was cast at which door. The lock is open then, when the scroll is the strong one."""
    from vibqa.play import quest_uses

    done = []

    def throw(s, ref, it):
        done.append((ref, it.name))
        s.cur["hud"] = [] if it.name != "Open Average Lock" else s.cur["hud"]
        return {"outcome": "cast", "steps": 3, "frames": 90}

    monkeypatch.setattr(quest_uses, "throw", throw)
    monkeypatch.setattr(quest_things, "kept_in", lambda s, ref: None)
    return done


def test_it_is_cast_at_the_lock_before_her(throws):
    from vibqa.play import quest_uses

    s = _opens()
    assert quest_uses.castable(s, "open very hard lock") and not quest_uses.castable(s, "Open Hard Lock")
    weak = quest_uses.cast(s, "Open Average Lock")
    assert weak["outcome"] == "no_effect" and "Open Very Hard Lock opens it" in weak["hint"] and not throws
    assert quest_uses.cast(s, "Open Very Hard Lock")["outcome"] == "cast"
    assert throws == [(HARD, "Open Very Hard Lock")]
    assert quest_uses.cast(s, "Open Very Hard Lock")["outcome"] == "nothing_here"  # no lock is before her now


def test_no_scroll_makes_it_lawful(throws, monkeypatch):
    s = _opens()
    s.cur["crime_warning"] = True
    monkeypatch.setattr(alignment, "may_enter_or_pick", lambda s, ref: None)
    assert locks.cast(s, "Open Very Hard Lock")["outcome"] == "refused"
    monkeypatch.setattr(alignment, "may_enter_or_pick", lambda s, ref: "a reason")
    monkeypatch.setattr(alignment, "watcher", lambda s: "Agarmir")
    assert "Agarmir would see it" in locks.cast(s, "Open Very Hard Lock")["hint"] and not throws


def test_a_lock_that_stays_shut_is_said_to(throws):
    s = _opens(level="Average")
    assert locks.cast(s, "Open Average Lock")["outcome"] == "cast_unconfirmed"


def test_at_the_open_lock_the_scroll_takes_over_when_the_picks_no_longer_do(throws, monkeypatch):
    s, clicks = _opens(picks=17), []
    menu = {"now": _menu("Hard", 30, 17)}

    def click(session, option):
        clicks.append(option)
        if option:
            menu["now"] = {}
        else:
            s.cur["possessions"]["items"][0]["count"] -= 1
            menu["now"] = _menu("Hard", 30, locks.picks_carried(s))
        return {"outcome": "clicked", "steps": 1, "frames": 30}

    monkeypatch.setattr(skills, "menu_select", click)
    assert locks.refusal(s, menu["now"]) is None
    out = locks.pick(s, 0, lambda: menu["now"])
    assert clicks == [0, 0, 1] and throws == [(HARD, "Open Very Hard Lock")]  # fifteen are too few
    assert (out["outcome"], out["opened"], out["tries"], out["picks_broken"]) == ("cast", True, 2, 2)


def test_the_menu_is_gone_on_with_when_a_spell_will_do():
    menu = _menu("Hard", 30, 13)
    assert locks.chosen(menu) is None
    menu["lock"]["opens_with"] = "Open Very Hard Lock"
    assert locks.chosen(menu)["label"] == "Auto Attempt"


def test_a_way_leads_through_a_door_that_a_scroll_opens(monkeypatch):
    from vibqa.play import levers, welcome

    monkeypatch.setattr(levers, "_hers", lambda s, ref: False)
    monkeypatch.setattr(skills, "lock_key", lambda s, obs, ref: None)
    monkeypatch.setattr(welcome, "lets_out", lambda s, ref: False)
    assert levers._unlocks(_opens(), HARD, "Hard")
    assert not levers._unlocks(_opens(), HARD, "Needs a key")
    assert not levers._unlocks(_opens(scrolls=(WEAK,)), HARD, "Hard")


def test_a_gate_under_water_says_what_opens_it_and_what_does_not():
    """AI-1219: vanilla_new_evil_102 planned to cast "Open Average Lock" at the sunken gate three times, and
    had 3 picks where 4 are worth a try. Neither was ever said."""
    menu = {"kind": "lockpick", "lock": {"difficulty": "Average", "skill_shown": 49, "picks_left": 3}}
    s = _opens(scrolls=(), spells=(OWN,))
    s._faced = {"ref": HARD, "form_type": locks.DOOR}
    s.cur["body"] = {"swimming": 1}
    hint = locks.refusal(s, menu)["hint"]
    assert "Open Hard Lock does not work on it: nobody casts at a distance while swimming" in hint
    assert "Come back with 4 picks or more" in hint
    s.cur["body"] = {"swimming": 0}
    assert locks.refusal(s, menu) is None  # on dry ground the spell opens it
    assert "does not work" not in locks._drowned(s, "Average")
