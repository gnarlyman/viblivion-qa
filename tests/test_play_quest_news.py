"""What the journal does not know. batch1_knight went to the Gatekeeper three times to fetch a dead man, and
ran from it with three bottles of the cure in the pack."""

from functools import lru_cache
from types import SimpleNamespace as NS

import pytest

from vibqa.play import (
    bestiary,
    poisons,
    prospects,
    quest_news,
    quest_targets,
    quest_things,
    whereabouts,
)
from vibqa.play import protocol as P
from vibqa.play.session import PlaySession
from vibqa.rt_play import focus, pilot

KEEPER, TEARS, SWORD, AXE, JAYRED = "000435A2", "00013205", "00035E6A", "00035E6B", 0x11FC4
GABLE = "000366BA"
TITLE = "Through the Fringe of Madness"
TEXT = ("I've squeezed the handkerchief full of tears into a bottle. Jayred is still willing to "
        "come fight the Gatekeeper with me.")


@pytest.fixture(autouse=True)
def keeper(monkeypatch):
    known = {KEEPER: bestiary.Kind(name="Gatekeeper", blow=49.0, regrows=18.0)}
    monkeypatch.setattr(bestiary, "kind", lambda base, level=None: known.get(
        P.fmt_id(P.parse_hex_id(base)), bestiary.Kind()))
    monkeypatch.setattr(quest_targets, "people", lambda session, title: [])


def _knight(*, tears=0, hand=SWORD, dead=(), hp=630.0):
    items = [{"id": hand, "ft": 33, "count": 1, "equipped": True}]
    items += [{"id": TEARS, "ft": 40, "count": tears}] if tears else []
    foe = {"ref": "0x000435B7", "ft": 36, "base": f"0x{KEEPER}", "hp": hp, "hp_base": 630.0, "dead": 0,
           "hostile": 1, "pos": [0.0, 200.0, 0.0]}
    return NS(
        world=NS(named_in=lambda text: ["Jayred Ice-Veins"] if "Jayred" in text else [],
                 people_called=lambda name: [JAYRED], person=lambda ref: ("Jayred Ice-Veins", "The Fringe")),
        too_strong={KEEPER: {"name": "Gatekeeper", "regenerates": True, "weapon": SWORD, "you_lost": 244,
                             "it_lost_pct": 11}},
        poisons=poisons.Poisons({}, frozenset(), {TEARS: frozenset({KEEPER})}),
        magic=NS(describe=lambda fid: {"name": "Relmyna's Tears"} if fid == TEARS else {},
                 lookup=lambda *_, **__: []),
        apparel=NS(weapons={SWORD: 1, AXE: 1}), saved_stats={"level": 22},
        _stash={"seen_dead": list(dead), "fight_pace": [700.0, 100.0, 300.0, 100.0]},
        cur={"pos": [0.0, 0.0, 0.0], "hp": 400.0, "nearby": [foe],
             "possessions": {"items": items, "items_complete": True}})


def test_the_planner_hears_who_is_dead_and_whom_she_cannot_beat():
    s = _knight(dead=[JAYRED])
    said = quest_news.how(s, TITLE, TEXT)
    assert "Jayred Ice-Veins is dead" in said and "The Gatekeeper healed as fast" in said
    assert "Leave this quest until" in said
    assert quest_news.how(_knight(hand=AXE), TITLE, TEXT) == ""  # another weapon, and he lives
    assert quest_news.how(s, "Another", "I should speak to the smith.") == ""


def test_with_the_cure_in_the_pack_it_is_sent_to_the_fight():
    said = quest_news.how(_knight(tears=3), TITLE, TEXT)
    assert "You carry 3 Relmyna's Tears" in said and "go and fight it" in said and "Leave this" not in said


def test_the_cure_makes_the_fight_one_that_can_be_won():
    without, with_it = _knight(), _knight(tears=3)
    assert prospects.takes(without, KEEPER, 630.0) is None and prospects.unbeaten(without)
    assert prospects.takes(with_it, KEEPER, 630.0) == pytest.approx(90.0) and not prospects.unbeaten(with_it)
    assert KEEPER in PlaySession._still_too_strong(without)
    assert KEEPER not in PlaySession._still_too_strong(with_it)
    seen = {"nearby": [{"ref": "000435B7", "type": "CREA", "hostile": True}]}
    prospects.annotate(with_it, seen)
    poisons.annotate(with_it, seen)
    assert "outlook" not in seen["nearby"][0] and "ends its healing" in seen["nearby"][0]["poison"]


def test_one_bottle_goes_on_before_the_first_hit_and_no_second_one():
    s = _knight(tears=3)
    assert poisons.ready(s, s.cur, KEEPER, 630.0) == (TEARS, "Relmyna's Tears", 0.0)
    poisons.ui_memory(s).poison_on = {"weapon": SWORD, "name": "Relmyna's Tears", "harm": 0.0, "id": TEARS}
    assert poisons.spent(s, "0x000435A2") == 0.0
    assert poisons.ready(s, s.cur, KEEPER, 630.0) is None and poisons.heals(s, KEEPER) == 0
    s.cur["possessions"]["items"].pop()  # and it stays so when the bottles are gone
    assert prospects.takes(s, KEEPER, 630.0) is not None


def test_a_bottle_that_did_not_get_on_the_weapon_has_ended_nothing():
    s = _knight(tears=3)
    poisons.ui_memory(s).poison_on = {"weapon": SWORD, "name": "Relmyna's Tears", "harm": 0.0, "id": None}
    poisons.spent(s, KEEPER)
    assert poisons.heals(s, KEEPER) == 0 and poisons.stopper(s, s.cur, KEEPER)
    assert poisons.kept(s, TEARS) and poisons.worth(s, "Relmyna's Tears")


def test_the_script_of_a_bottle_tells_whose_healing_it_ends():
    script = ("begin ScriptEffectStart\n if GetIsID Keeper1 == 1 ; removespell No\n  removeSpell Regrow1\n"
              " elseif GetIsID Keeper2 == 1\n  removeSpell Regrow2\n endif\n removespell Other\nend")
    assert poisons._taken_off(script) == [("keeper1", "regrow1"), ("keeper2", "regrow2")]


def test_a_body_that_she_has_seen_is_remembered():
    s = _knight()
    assert not whereabouts.all_dead(s, "Jayred Ice-Veins")
    s.cur["cell_id"] = "0x000120CB"
    s.cur["nearby"].append({"ref": f"0x{JAYRED:08X}", "ft": 35, "dead": 1, "pos": [0.0, 0.0, 0.0]})
    whereabouts._meet(s, s.cur)
    whereabouts._meet(s, s.cur)
    assert s._stash["seen_dead"] == [JAYRED] and whereabouts.all_dead(s, "Jayred Ice-Veins")


def _against_gable(monkeypatch, dealt, holder="Gable the Traitor"):
    """vanilla_new_evil_016: he has the key that the quest waits for, and she has not met him yet."""
    s = _knight()
    s.too_strong, s._stash["fight_pace"] = {}, [dealt * 100.0, 100.0, 200.0, 100.0]
    monkeypatch.setattr(bestiary, "healers", lru_cache(lambda level=None: {GABLE: "Gable the Traitor"}))
    monkeypatch.setattr(bestiary, "kind", lambda base, level=None: bestiary.Kind(
        name="Gable the Traitor", regrows=4.0) if base == GABLE else bestiary.Kind())
    key = quest_things.Thing("000366BC", "Small Key", 1, 80, (), (
        quest_things.Place("0x000366BB", holder, (0.0, 0.0, 0.0), 1, person=True),))
    monkeypatch.setattr(quest_things, "waiting", lambda session, title: [key])
    return s


@pytest.mark.parametrize("dealt, holder, barred", [
    (3.0, "Gable the Traitor", True), (6.0, "Gable the Traitor", False), (3.0, "Grantham", False)])
def test_whom_she_cannot_beat_is_told_before_she_meets_him(monkeypatch, dealt, holder, barred):
    s, text = _against_gable(monkeypatch, dealt, holder), "I should search the wreck of the Emma May."
    monkeypatch.setattr(quest_news.quest_log, "current", lambda session: {"The Forlorn Watchman": text})
    said = quest_news.how(s, "The Forlorn Watchman", text)
    assert ("Gable the Traitor has what this quest waits for, heals 4 health a second" in said) is barred
    assert quest_news.stuck(s, "The Forlorn Watchman") is barred
    # Only spoken of: the way to beat him may be what the quest is about.
    monkeypatch.setattr(quest_things, "waiting", lambda session, title: [])
    assert quest_news.how(s, "The Forlorn Watchman", "I must weaken Gable the Traitor.") == ""


def test_a_quest_with_an_unbeatable_foe_does_not_hold_her(monkeypatch):
    monkeypatch.setattr(pilot.quest_log, "current", lambda session, **_: {TITLE: TEXT})
    monkeypatch.setattr(pilot.quest_spots, "silent", lambda *_: False)
    for tears, holds in ((0, False), (3, True)):
        p = NS(focus=focus.Focus(TITLE, TEXT), session=_knight(tears=tears), plan=None, _foes=lambda: [],
               _effective_silent=lambda title: False)
        assert pilot.RtPilot._on_quest(p) is holds
