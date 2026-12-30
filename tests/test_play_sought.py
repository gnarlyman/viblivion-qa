"""What somebody wants to see is fetched before she goes back to them (AI-458)."""

from types import SimpleNamespace

import pytest

from vibqa.play import dialogue_gates, loot, onward, sought
from vibqa.play import protocol as P

JOURNAL, REF, MS11 = 0x38447, "00038448", 0x17839


def _shara(*pack, stage=80, near=(), **more):
    """She has asked Carius about Gelebourne, and he answers otherwise to whoever carries the journal."""
    said = (dialogue_gates.Reply("carius runellius", at=((MS11, 3, 85),)),
            dialogue_gates.Reply("carius runellius", items=((JOURNAL, 0, 1.0),), known=False),
            dialogue_gates.Reply("carius runellius"))
    return SimpleNamespace(
        dialogue_gates=dialogue_gates.Gates(replies={"gelebourne": said}), _stash={}, _onward_told={},
        quest_items={P.fmt_id(JOURNAL)}, saved_journal=None, world=None, new_game=True,
        name_of=lambda ref, base: "Gelebourne's Journal", stage=stage,
        cur={"mode": 1, "pos": [0, 0, 0], "rot": [0, 0, 0], "cell_id": "000302F4", "nearby": list(near),
             "possessions": {"items_complete": True, "items": [
                 dict(id=f"0x{i:08X}", count=1) for i in (0xF, *pack)]}}, **more)


@pytest.fixture(autouse=True)
def _stages(monkeypatch):
    monkeypatch.setattr(sought.quest_log, "stages_now", lambda session: {MS11: session.stage})


def _asked(s, label="Gelebourne"):
    sought.note(s, {"kind": "dialogue", "text": ["Carius Runellius"], "options": [{"i": 0, "label": label}]})


def _book(dist=700.0, ref=REF, base=JOURNAL):
    return dict(ft=21, ref=ref, base=P.fmt_id(base), pos=[0, dist, 100])


def test_the_goal_names_it_until_it_is_shown():
    s = _shara()
    assert sought.says(s) == ""
    _asked(s, "Rumors")
    assert sought.due(s) == []
    _asked(s)
    assert s._stash["sought"] == {"00038447": {"who": "Carius Runellius", "topic": "Gelebourne"}}
    assert "Carius Runellius wants to see Gelebourne's Journal, and you do not carry it" in sought.says(s)
    s.cur["possessions"]["items"].append(dict(id=f"0x{JOURNAL:08X}", count=1))
    assert sought.says(s) == "You carry Gelebourne's Journal: ask Carius Runellius about Gelebourne. "
    s.stage = 85  # he has read it, and is on his way
    assert sought.says(s) == "" and s._stash["sought"] == {}


def test_what_was_handed_over_is_not_fetched_again():
    # AI-462: Erline took the amulet for a moment, and the goal said to look for it all the way to Azura.
    s = _shara(JOURNAL)
    _asked(s)
    assert sought.due(s) == []
    s.cur["possessions"]["items"].pop()
    _asked(s)
    assert sought.due(s) == [] and s._stash["quest_things_had"] == ["00038447"]
    menu = {"kind": "dialogue", "text": ["Carius Runellius"], "options": [{"i": 0, "label": "Gelebourne"}]}
    pack = dialogue_gates.carried(s.cur["possessions"])
    dialogue_gates.annotate(menu, s.dialogue_gates, {}, {MS11: 80}, pack, s.name_of, sought.past(s))
    assert menu["options"] == [{"i": 0, "label": "Gelebourne"}]


def test_a_quest_that_is_over_wants_nothing_more():
    s = _shara()
    s.dialogue_gates.replies["gelebourne"] = (dialogue_gates.Reply(
        "carius runellius", at=((MS11, 3, 80),), items=((JOURNAL, 0, 1.0),)),)
    _asked(s)
    assert [r["item"] for r in sought.due(s)] == ["00038447"]
    s.saved_journal = SimpleNamespace(entries=(), done=frozenset({MS11}))
    assert sought.due(s) == [] and s._stash["sought"] == {}


def test_an_answer_of_a_quest_that_is_over_is_not_waited_for():
    # Erline's answer names no stage of its quest. shara_after_058 searched for the amulet five times more,
    # in a session that began after she had handed it over.
    s = _shara()
    s.dialogue_gates.replies["gelebourne"] = (dialogue_gates.Reply(
        "carius runellius", items=((JOURNAL, 0, 1.0),), quest=MS11),)
    _asked(s)
    assert [r["item"] for r in sought.due(s)] == ["00038447"]
    s.saved_journal = SimpleNamespace(entries=(), done=frozenset({MS11}))
    assert sought.due(s) == [] and s._stash["sought"] == {}


def test_only_a_quests_own_things_are_remembered():
    s = _shara(quest_only=None)
    s.quest_items = set()  # ten Nirnroot, a coin for a beggar
    _asked(s)
    assert sought.due(s) == []


def test_it_is_taken_when_it_lies_in_reach_and_is_nobodys(monkeypatch):
    # shara_after_056 stood 736 units from it three times, and went back to Carius.
    s = _shara(near=[_book()])
    seen = {"mode": "game"}
    assert sought.step(s, seen) is None  # nobody has asked for it
    _asked(s)
    assert sought.step(s, {**seen, "stalled": True}) is None and sought.step(s, {"mode": "menu"}) is None
    out = onward.step(SimpleNamespace(**{**s.__dict__, "_onward": None}), seen)
    assert out == {"action": {"type": "loot", "ref": REF},
                   "why": "Carius Runellius wants to see Gelebourne's Journal"}
    s._sought_tried = {REF}
    assert sought.step(s, seen) is None  # once: after that it is hers to find a way
    s._sought_tried = set()
    monkeypatch.setattr(loot, "someone_elses", lambda session, ref: True)
    assert sought.step(s, seen) is None
    far = _shara(near=[_book(5000.0)])
    _asked(far)
    assert sought.step(far, seen) is None
    has = _shara(JOURNAL, near=[_book()])
    _asked(has)
    assert sought.step(has, seen) is None


def test_the_list_of_what_is_near_says_who_waits_for_it():
    s = _shara(near=[_book()])
    view = {"nearby": [{"ref": REF, "quest_item": "not in your pack"}, {"ref": "00000007"}]}
    sought.annotate(s, view)
    assert view["nearby"][0]["quest_item"] == "not in your pack"
    _asked(s)
    sought.annotate(s, view)
    assert view["nearby"][0]["quest_item"] == "not in your pack, and Carius Runellius wants to see it"


def test_a_quest_that_waits_for_gold_says_so_until_it_was_paid():
    # AI-475: "I should question him further to see how much he wants for it", and 17 visits to Velwyn.
    s, title = _shara(), "Where Spirits Have Lease"
    reply = dialogue_gates.Reply("carius runellius", quest=MS11, gold=5000, to=90)
    s.dialogue_gates.replies["yes, here's 5,000 gold."] = (reply,)
    s.quest_catalog = {MS11: SimpleNamespace(title=title, completes=())}
    assert sought.terms(s, title) == "" and not sought.too_dear(s, title)
    _asked(s, "Yes, here's 5,000 gold.")
    assert sought.too_dear(s, title) and sought.terms(s, title) == (
        "Carius Runellius wants 5,000 gold for it, and you carry 1. Leave it until you have that much.")
    s.cur["possessions"]["items"][0]["count"] = 6200
    assert not sought.too_dear(s, title) and sought.terms(s, title) == (
        "Carius Runellius wants 5,000 gold for it, and you carry 6,200.")
    s.stage = 90  # paid
    assert sought.terms(s, title) == "" and s._stash["prices"] == {}


MUSEUM, EYE, AMBER, INGREDIENT = 0x4340C, 0x43430, 0x78977, 0x1B6AF
THINGS = {EYE: "Blind Watcher's Eye", AMBER: "Sheogorath-shaped Amber", INGREDIENT: "Watcher's Eye"}


def _collector(*pack, only=(EYE, AMBER), title="The Museum of Oddities"):
    reply = dialogue_gates.Reply
    s = _shara(*pack, stage=80)
    s.dialogue_gates = dialogue_gates.Gates(replies={f"[offer {THINGS[i].casefold()}]": (
        reply("una armina", at=((MUSEUM, 3, 10.0),), items=((i, 2, 0.0),), quest=MUSEUM),) for i in only})
    s.quest_catalog = {MUSEUM: SimpleNamespace(title=title)}
    s.name_of = lambda ref, base: THINGS.get(P.parse_hex_id(base))
    s.world = SimpleNamespace(named_in=lambda text: [text])
    return s


@pytest.mark.parametrize("pack, says", [
    ((INGREDIENT,), "You carry none of them"), ((INGREDIENT, EYE), "You carry Blind Watcher's Eye: go and")])
def test_a_collector_is_visited_with_a_thing_that_counts(monkeypatch, pack, says):
    """AI-1002: seven visits with an ingredient that is only called much the same."""
    monkeypatch.setattr(sought.quest_log, "stages_now", lambda session: {MUSEUM: 10})
    monkeypatch.setattr(sought.quest_spots, "open_stages", lambda session: [
        (MUSEUM, "The Museum of Oddities", 10)])
    said = sought.takers(_collector(*pack), "The Museum of Oddities")
    assert said.startswith("Una Armina takes any of these for it: Blind Watcher's Eye; Sheogorath")
    assert says in said and ("Do not go to Una Armina" in said) is (EYE not in pack)
    assert sought.takers(_collector(*pack), "Another") == ""
    s = _collector(*pack)  # the amber was handed over
    s.progress = SimpleNamespace(curiosity=SimpleNamespace(
        _answers={("7", "[Offer Sheogorath-shaped Amber]"): 1}))
    assert "for it: Blind Watcher's Eye. You carry" in sought.takers(s, "The Museum of Oddities")
    assert sought.takers(_collector(*pack, only=(EYE,)), "The Museum of Oddities") == ""  # for `due`
    monkeypatch.setattr(sought.quest_log, "stages_now", lambda session: {MUSEUM: 5})  # not asked for yet
    assert sought.takers(_collector(*pack), "The Museum of Oddities") == ""
