"""She does not go to the same place again and again for a quest that does not move."""

import json
from types import SimpleNamespace as NS

import pytest

from vibqa.play import quest_log, revisits
from vibqa.play.quests.visits import Now, Visits

LAND, FAR, CAVE, DEEPER = "00000001", "00000002", "00000010", "00000011"
QUEST, LINE = "Mystery at Harlun's Watch", "I should look for the trolls."


class Walk:
    """Her ways in and out, by the hour."""

    def __init__(self):
        self.book, self.hour, self.journal = {}, 0.0, {QUEST: LINE}

    def __call__(self, *cells, hours=1.0, **more):
        for cell in cells:
            self.hour += hours
            Visits(self.book, lambda a, b: a == b).observe(Now(
                cell, cell not in (LAND, FAR), self.hour, more.pop("quest", QUEST), self.journal, **more))

    def left(self, cell=CAVE, **more):
        return Visits(self.book, None).left(QUEST, cell, self.hour, **more)


def test_the_third_visit_without_a_result_waits():
    walk = Walk()
    walk(LAND, CAVE, LAND)  # she had never been in there
    walk(CAVE, LAND)
    assert walk.left() is None
    walk(CAVE, LAND)
    assert walk.left() == 24.0 and walk.left(DEEPER) is None  # what she has not seen is worth a visit
    walk.hour += 24.0
    assert walk.left() is None
    walk(CAVE, LAND)
    assert walk.left() == 48.0  # and nothing came of that one either


@pytest.mark.parametrize("result", ["journal", "news", "served", "deeper", "through", "got"])
def test_what_counts_as_a_result(result):
    walk = Walk()
    walk(LAND, CAVE, LAND, CAVE, LAND)
    if result == "journal":
        walk(CAVE)
        walk.journal = {QUEST: "The trolls are dead."}
        walk(LAND)
    elif result == "deeper":
        walk(CAVE, DEEPER, LAND)
    elif result == "through":
        walk(CAVE, FAR)
    elif result == "got":
        walk(CAVE, wanted=lambda: {"Horn": 1}, held=lambda: {"Horn": 0})
        walk(LAND, held=lambda: {"Horn": 1})
    else:
        walk(CAVE, LAND, **{result: True})
    assert walk.left() is None


def test_somebody_keeps_hours_and_a_cave_does_not():
    """Agarmir was at home until five in the afternoon, and out then."""
    walk = Walk()
    walk(LAND, CAVE, LAND, CAVE, LAND, CAVE, LAND)
    assert walk.left(person=True) is not None
    walk.hour += 8.0
    assert walk.left(person=True) is None and walk.left() == 16.0


def _session(monkeypatch, walk, **cur):
    monkeypatch.setattr(quest_log, "current", lambda s: walk.journal)
    names = {CAVE: "Swampy Cave", DEEPER: "Dry Rock Run"}
    world = NS(place=lambda c: names.get(c, "Nibenay Basin"), worldspace=lambda c: c in (LAND, FAR),
               behind=lambda ref: (int(CAVE, 16), None), same_space=lambda a, b: a == b)
    return NS(world=world, _stash={"hours": walk.hour, "visits": {**walk.book, "quest": QUEST}},
              cur={"cell_id": LAND, "cflags": 0, **cur})


@pytest.mark.parametrize("row,shut", [
    ({"type": "DOOR", "ref": "00090F5E", "cell": LAND, "leads_to": "Swampy Cave"}, True),
    ({"type": "PLACE", "name": "Swampy Cave", "cell": LAND}, True),
    ({"type": "CREA", "name": "Swamp Troll", "cell": CAVE}, True),
    ({"type": "CREA", "name": "Swamp Troll", "cell": DEEPER, "leads_to": "Dry Rock Run"}, False),
    ({"type": "PLACE", "name": "Harlun's Watch", "cell": FAR}, False),
    ({"name": "swampy cave"}, True),  # a step of the plan, by its words
])
def test_whatever_she_looks_for_there(monkeypatch, row, shut):
    walk = Walk()
    walk(LAND, CAVE, LAND, CAVE, LAND, CAVE, LAND)
    s = _session(monkeypatch, walk)
    assert bool(revisits.in_vain(s, row)) == shut
    assert revisits.in_vain(s, row, "bed") is None
    assert revisits.told(s) == [{"place": "Swampy Cave", "for": QUEST, "visits_without_result": 2,
                                 "leave_it_for_hours": 24}]
    s.cur.update(cell_id=CAVE, cflags=1)  # once she is inside she goes where she likes
    assert revisits.in_vain(s, row) is None


def test_each_decision_is_seen_and_another_quest_may_go_there(monkeypatch):
    walk = Walk()
    s = _session(monkeypatch, walk)
    monkeypatch.setattr(revisits.errands, "short", lambda s: {})
    for cell in (LAND, CAVE, LAND, CAVE, LAND, CAVE, LAND):
        s.cur = {"cell_id": cell, "cflags": int(cell == CAVE)}
        revisits.observe(s, QUEST, {"action": "travel", "result": {"outcome": "arrived"}})
    row = {"type": "CELL", "cell": CAVE}
    assert "2 times" in revisits.in_vain(s, row) and revisits.holds_back(s, QUEST)
    revisits.observe(s, "The Fugitives", {})
    assert revisits.in_vain(s, row) is None and not revisits.holds_back(s, "The Fugitives")


def test_a_quest_that_leads_nowhere_rests():
    """"Taxonomy of Obsession": 1,523 decisions, no marker on the map, and never the same place twice."""
    walk = Walk()
    worn = lambda: Visits(walk.book, None).worn(QUEST, walk.hour)  # noqa: E731
    walk(*[LAND] * 159, hours=0.01)
    assert worn() is None
    walk(LAND, hours=0.01)
    assert worn() == (160, 24.0)
    walk(*[LAND] * 60, hours=0.01)  # what she does meanwhile is not held against it
    assert worn()[0] == 160
    walk.hour += 24.0
    assert worn() is None  # another look
    walk(*[LAND] * 50, hours=0.01)
    assert worn() == (210, pytest.approx(48.0))
    walk.journal = {QUEST: "The trolls are dead."}
    walk(LAND)
    assert worn() is None


@pytest.mark.parametrize("more, rests", [
    ({"bound": True}, False), ({"quest": None}, False), ({"news": True, "moved": QUEST.casefold()}, False),
    ({"news": True, "moved": "Another"}, True)])
def test_what_is_counted_for_a_quest(more, rests):
    walk = Walk()
    for _ in range(200):
        walk(LAND, hours=0.01, **more)
    assert bool(Visits(walk.book, None).worn(QUEST, walk.hour)) is rests


def test_a_worn_quest_is_silent_and_never_behind_a_gate(monkeypatch):
    from vibqa.play import quest_spots

    walk = Walk()
    her, behind = _session(monkeypatch, walk), []
    her.world.behind_gate = lambda cell: bool(behind)
    monkeypatch.setattr(quest_spots, "_hours", lambda s: walk.hour)
    revisits._visits(her).book["spent"] = {QUEST: {"entry": LINE, "steps": 160, "rests": 1, "at": 0.0}}
    why = quest_spots.silent(her, QUEST)
    assert "for 160 decisions" in why and "24 hours" in why
    behind.append(1)
    assert quest_spots.silent(her, QUEST) is None


def test_a_gate_that_opens_for_the_first_time_is_progress():
    """Lindai: the last block before the crown sank in step 42, and step 43 put the quest aside."""
    walk = Walk()
    worn = lambda: Visits(walk.book, None).worn(QUEST, walk.hour)  # noqa: E731
    walk(CAVE, hours=0.01, opened=["A"])  # it stood open when the counting began
    walk(*[CAVE] * 158, hours=0.01, opened=["A"])
    walk(CAVE, hours=0.01, opened=["A", "B"])
    walk(*[CAVE] * 100, hours=0.01, opened=["A", "B"])
    assert worn() is None
    for _ in range(30):  # a lever that shuts one and opens the other goes on for ever
        walk(CAVE, hours=0.01, opened=["A"])
        walk(CAVE, hours=0.01, opened=["B"])
    assert worn()


def test_the_gates_of_the_place_are_asked(monkeypatch):
    walk = Walk()
    s, seen = _session(monkeypatch, walk, cell_id=CAVE, cflags=1), []
    monkeypatch.setattr(revisits.errands, "short", lambda s: {})
    monkeypatch.setattr(revisits.levers, "here", lambda s: [NS(ref="A"), NS(ref="B"), NS(ref="C")])
    monkeypatch.setattr(revisits.levers, "is_open", lambda s, gate: {"A": True, "B": False}.get(gate.ref))
    monkeypatch.setattr(Visits, "observe", lambda self, now: seen.append(now.opened))
    revisits.observe(s, QUEST, {})
    assert seen == [["A"]]


def _at_it(book, steps, hour=0.0, cell=LAND, **more):
    """So many decisions for the quest, and how long it rests after them."""
    visits = Visits(book, lambda a, b: a == b)
    for _ in range(steps):
        visits.observe(Now(cell, cell != LAND, hour, QUEST, {QUEST: LINE}, **more))
    return visits.worn(QUEST, hour)


def test_a_load_is_no_progress():
    """What the book holds comes back from the save as lists, and each load began Urzara's count anew."""
    book: dict = {}
    assert _at_it(book, 100, progress=(("0002228F", 9),)) is None
    book = json.loads(json.dumps(book))
    assert _at_it(book, 59, progress=(("0002228F", 9),)) is None
    assert _at_it(book, 1, progress=(("0002228F", 9),)) == (160, 24.0)
    assert _at_it(book, 1, progress=(("0002228F", 10),)) is None  # a higher rank is
    assert (book["spent"][QUEST]["steps"], book["spent"][QUEST]["rests"]) == (1, 0)


def test_news_of_another_quest_is_none_of_this_one():
    book: dict = {}
    _at_it(book, 100, cell=CAVE)
    _at_it(book, 1, cell=CAVE, news=True, moved="Den of Thieves")
    assert book["spent"][QUEST]["steps"] == 101
    _at_it(book, 1, cell=CAVE, news=True, moved=QUEST)
    assert book["spent"][QUEST]["steps"] == 1


def test_new_rooms_keep_a_search_going_for_a_while_only():
    """The Antipodean Hammer took 1,600 decisions, with a room she had not seen yet now and then."""
    book: dict = {}
    for room in range(4):
        assert _at_it(book, 100, cell=f"000001{room:02X}") is None
        Visits(book, lambda a, b: a == b).observe(Now(LAND, False, 0.0, None, {QUEST: LINE}))
    assert book["spent"][QUEST]["steps"] == 100 and book["spent"][QUEST]["all"] == 400
    assert _at_it(book, 60, cell="000001AA") == (160, 24.0)
    assert _at_it(book, 50, hour=24.0, cell="000001AB") == (210, 48.0)  # and she knows how often it was


def test_only_what_the_quest_speaks_of_is_its_progress(monkeypatch):
    called = {"000299B9": "Arena", "00022C9A": "Arena Player", "0002228F": "Fighters Guild",
              "00000ABC": "Faction"}
    monkeypatch.setattr(revisits.affiliations, "called", lambda *_: called)
    monkeypatch.setattr(revisits.errands, "short", lambda s: {"Nirnroot": 70, "Diamond": 1})
    monkeypatch.setattr(revisits.errands, "_named", lambda s, text, small: [
        (name, 0, 0) for name in ("Nirnroot", "Diamond") if name.casefold() in text.casefold()])
    s = NS(master="m", plugins=None, saved_stats={"faction_ranks": {
        "000299B9": 7, "00022C9A": 0, "0002228F": 9, "00000ABC": 1, "01000CEA": 2}})
    arena = revisits._progress(s, "The Arena", "I am now a combatant in the Arena faction.")
    assert arena == [[["00022C9A", 0], ["000299B9", 7]], []]
    assert revisits._progress(s, "Seeking Your Roots", "He needs more samples of Nirnroot.") == [
        [], [["Nirnroot", 70]]]
    assert revisits._progress(s, "Brithaur", "He has refused to stop his crime spree.") == [[], []]
