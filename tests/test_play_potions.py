"""rt_shara_59 carried three potions against the disease that made a vampire of her (AI-743)."""

from types import SimpleNamespace

import pytest

from vibqa.play import combat_magic, onward, potions, session, v3
from vibqa.play import protocol as P
from vibqa.rt_play import moves as M

CURE, SEA, WINE, HEAL, BAD = "0009283D", "00098471", "FF000101", "FF000102", "FF000103"


def _effect(name, **more):
    return {"effect": name, "range": "self", "hostile": False, "detrimental": False, "magnitude": 0, **more}


KNOWN = {
    CURE: {"name": "Cure Disease", "kind": "potion", "effects": [_effect("Cure Disease")]},
    SEA: {"name": "Weak Potion of the Sea", "kind": "potion", "effects": [_effect("Water Breathing")]},
    WINE: {"name": "Shara's Brew", "kind": "potion", "effects": [
        _effect("Water Breathing"), _effect("Light")]},
    HEAL: {"name": "Restore Health", "kind": "potion", "effects": [_effect("Restore Health", magnitude=8)]},
    BAD: {"name": "Cure Disease Mix", "kind": "potion", "effects": [
        _effect("Cure Disease"), _effect("Damage Health", detrimental=True)]},
    "0003DB3D": {"name": "Porphyric Hemophilia", "kind": "disease"},
}
MAGIC = SimpleNamespace(describe=lambda fid: KNOWN.get(fid, {}), effect_name=lambda code: code)
ILL = [{"code": "DRFA", "active": True, "magnitude": 5, "spell_id": "0003DB3D"}]


def _obs(*ids, ill=True, **more):
    return {"mode": 1, "cell_id": "00015C40", "pos": [0, 0, 0], "nearby": [], "hp": 100.0, "possessions": {
        "effects_valid": True, "effects": list(ILL) if ill else [],
        "items": [{"id": fid, "ft": 40, "count": 3} for fid in ids]}, **more}


def _player(*ids, ill=True, **more):
    return SimpleNamespace(cur=_obs(*ids, ill=ill, **more), magic=MAGIC, seq=0, world=None, new_game=True,
                           opt=SimpleNamespace(width=1280, height=720), turns=[], goal=None)


@pytest.mark.parametrize("query, found", [
    ("Cure Disease", CURE), ("Potion of Cure Disease", CURE), ("water-breathing potion", SEA),
    ("Water Breathing", SEA), ("Shara's Brew", WINE), ("Weak Potion of the Sea", SEA), ("light", WINE),
    ("Feather", None), ("potion", None), ("", None)])
def test_a_potion_is_found_by_its_name_or_by_what_it_does(query, found):
    # One that harms her as well is never meant
    row = potions.find(_obs(BAD, WINE, SEA, CURE, HEAL), MAGIC, query)
    assert (row and row["id"]) == found


def test_drinking_it_cures_her(monkeypatch):
    s = _player(CURE)

    def drink(session, effect, *, fits, stock, names):
        assert fits({"category": "Potions", "label": "Cure Disease"}) and stock() == 3
        assert not fits({"category": "Potions", "label": "Restore Health"})
        s.cur["possessions"]["items"][0]["count"] = 2
        return "Cure Disease", 3, 30

    def step(turnfile, phase):
        s.cur["possessions"]["effects"] = []
        return {"frames_run": 15}

    monkeypatch.setattr(combat_magic, "drink", drink)
    s.step = step
    out = potions.drink(s, "Cure Disease")
    assert (out["outcome"], out["left"], out["diseases"], out["steps"]) == ("drunk", 2, [], 4)
    assert potions.drink(s, "Cure Disease")["outcome"] == "not_needed"  # and the next one is kept
    assert "Yours: Cure Disease." in potions.drink(s, "Feather")["hint"]


def test_an_ingredient_is_eaten_only_by_its_own_name(monkeypatch):
    # batch1_neutral_138: the membrane before Dunroot Burrow opens for somebody who has eaten Felldew (AI-947)
    monkeypatch.setitem(KNOWN, "00013186", {"name": "Felldew", "kind": "ingredient"})
    s = _player(CURE, SEA, ill=False)
    s.cur["possessions"]["items"].append({"id": "00013186", "ft": 25, "count": 2})
    for query in ("Felldew Effect", "Restore Fatigue", "", "dew"):
        assert potions.find(s.cur, MAGIC, query) is None

    def drink(session, effect, *, fits, stock, names):
        assert fits({"category": "Ingredients", "label": "Felldew"}) and stock() == 2 and names == {"felldew"}
        assert not fits({"category": "Potions", "label": "Felldew"})
        s.cur["possessions"]["items"][-1]["count"] = 1
        return "Felldew", 3, 30

    monkeypatch.setattr(combat_magic, "drink", drink)
    out = potions.drink(s, "felldew")
    assert (out["outcome"], out["left"], out["effects"]) == ("drunk", 1, [])


def _herbs():
    """Mandrake Root cures first, Elf Cup Cap only among its other effects."""
    hurts = {"effect": "Damage Willpower", "hostile": True}
    cures = {"effect": potions.CURE, "hostile": False}
    KNOWN_HERBS = {"00033683": ("Mandrake Root", [cures, hurts], ["Mandrake"]),
                   "00033673": ("Elf Cup Cap", [hurts, cures], ["Elf Cup"])}
    known = {**KNOWN, **{fid: {"name": row[0], "kind": "ingredient"} for fid, row in KNOWN_HERBS.items()}}
    return SimpleNamespace(**{**vars(MAGIC), "describe": lambda fid: known.get(fid, {}),
                              "ingredients": KNOWN_HERBS})


def test_a_potion_with_a_script_is_drunk_by_its_own_name_only():
    """The catalog cannot say what such a one does. A quest waits until the Hist Sap is drunk."""
    told = {"0003356A": {"name": "Hist Sap", "type": "ALCH", "kind": "potion"},
            "0003356B": {"name": "Old Wine", "type": "ALCH", "kind": "food"}}
    obs = {"possessions": {"items": [{"id": form, "ft": 40, "count": 1} for form in told]}}
    book = SimpleNamespace(describe=told.get, ingredients={})
    assert potions.find(obs, book, "Hist Sap")["id"] == "0003356A"
    assert potions.find(obs, book, "hist sap potion")["id"] == "0003356A"
    assert potions.find(obs, book, "Sap") is None and potions.find(obs, book, "Old Wine") is None
    assert not potions.carried(obs, book)  # and never by herself


def test_an_ingredient_that_cures_first_is_a_cure():
    # batch1_knight_134 went from altar to altar for 2,300 turns. One Mandrake Root ended it (AI-950).
    magic = _herbs()
    roots = [{"id": fid, "ft": 25, "count": 3} for fid in ("00033673", "00033683")]
    s = _player(SEA)
    s.magic = magic
    s.cur["possessions"]["items"] += roots[:1]
    assert potions.find(s.cur, magic, potions.CURE) is None
    s.cur["possessions"]["items"] += roots[1:]
    found = potions.find(s.cur, magic, potions.CURE)
    assert (found["name"], found["effects"], found["eaten"]) == ("Mandrake Root", [potions.CURE], True)
    s.cur["possessions"]["items"] += _obs(CURE)["possessions"]["items"]
    assert "eaten" not in potions.find(s.cur, magic, potions.CURE)  # a potion first


def test_she_is_told_what_ends_invisibility(monkeypatch):
    # batch1_knight_048 drank it in the mine and went out by the door, into the Clannfear (AI-824)
    monkeypatch.setitem(KNOWN, SEA, {"name": "Veil", "kind": "potion", "effects": [_effect(potions.UNSEEN)]})
    monkeypatch.setattr(combat_magic, "drink", lambda *a, **k: ("Veil", 3, 30))
    out = potions.drink(_player(SEA), "Invisibility")
    assert out["outcome"] == "drunk" and "open a door" in out["hint"]
    assert "hint" not in potions.drink(_player(WINE), "Light")


@pytest.mark.parametrize("ids, ill, more, due", [
    ((CURE,), True, {"cflags": 0}, True),
    ((CURE,), False, {"cflags": 0}, False),
    ((SEA,), True, {"cflags": 0}, False),
    # Among the vampires she would catch it again at once, but midnight counts
    ((CURE,), True, {"cflags": 1, "game_hour": 19.0}, False),
    ((CURE,), True, {"cflags": 1, "game_hour": 21.0}, True),
])
def test_when_to_drink_it_without_being_told(ids, ill, more, due):
    s = _player(*ids, ill=ill, **more)
    assert potions.cure_due(s, s.cur) is due


def test_she_does_not_lie_down_to_sleep_with_it(monkeypatch):
    menu = {"kind": "sleep_wait", "text": ["How long would you like to rest?"],
            "options": [{"i": 0, "label": "Rest"}, {"i": 1, "label": "Cancel"}]}
    monkeypatch.setattr(onward.leveling, "current", lambda s: {})
    monkeypatch.setattr(onward.leveling, "plan", lambda saved: {"state": "waiting"})
    assert onward._rest(_player(CURE), {"menu": menu}) is None
    assert onward._rest(_player(CURE, ill=False), {"menu": menu})["action"]["option"] == 0


def test_the_first_try_to_sleep_with_it_is_refused(monkeypatch):
    menu = {"kind": "sleep_wait", "text": ["How long would you like to rest?"],
            "options": [{"i": 0, "label": "Rest"}, {"i": 1, "label": "Cancel"}]}
    monkeypatch.setattr(v3, "menu_of", lambda *a, **k: menu)
    ill, sleeps = session.PlaySession._sleeping_ill, {"type": "menu_select", "option": 0}
    s = _player(CURE)
    assert ill(s, {"type": "menu_select", "option": 1}) is None
    assert "drink" in ill(s, sleeps)["hint"]
    assert ill(s, sleeps) is None  # whoever wants to be a vampire
    assert "altar" in ill(_player(), sleeps)["hint"]
    assert ill(_player(CURE, ill=False), sleeps) is None


def test_both_drivers_can_ask_for_it():
    reply = {"action": {"type": "drink", "query": " Cure Disease "}, "why": "ill", "note": "n"}
    asks = {"type": "drink", "query": "Cure Disease"}
    assert P.validate_reply(reply, senses=3, clean=True)["action"] == asks
    with pytest.raises(P.ActionError):
        P.validate_reply({**reply, "action": {"type": "drink", "query": ""}}, senses=3, clean=True)
    rows = M._world({"conditions": {"diseases": ["Chills"], "cure_carried": 2}}, [], None, "", set())
    assert [(m.key, m.action) for m in rows] == [("cure", asks)]
