"""Bodies that have sunk through the ground: who asks, and what is said."""

import json
from types import SimpleNamespace as NS

from test_play_ground import FLAT
from test_play_quest_things import BOSS, TITLE, _master, _serving

from vibqa.play import loot, protocol, quest_news, quest_things, skills, sunken

GABLE = "000366BB"


def _body(mid_z, rad, at=(1000.0, 1000.0, 20.0), mid=(1100.0, 1000.0), ref=GABLE):
    return {"ref": f"0x{ref}", "base": "0x000366BA", "ft": 36, "dead": 1, "hostile": 0, "hp": 264.0,
            "pos": list(at), "mid": [*mid, mid_z], "rad": rad}


def _by(*bodies, stash=None):
    return NS(ground=FLAT, world=NS(worldspace=lambda cell: "0000003C"), new_game=True,
              _stash={} if stash is None else stash,
              cur={"mode": 1, "pos": [900.0, 1000.0, 0.0], "cell_id": "0x00006702", "interior": 0,
                   "nearby": list(bodies)})


def test_a_body_far_below_the_land_is_gone_and_a_torn_one_is_not():
    # Gable, an hour after his death: the ball around the place of death and the limbs reaches 2,900 down.
    s = _by(_body(-1480.0, 1510.0))
    assert sunken.gone(s, GABLE)
    # A Storm Atronach in pieces, a whole body, one on a slope 900 units off: all on the ground.
    assert not sunken.gone(_by(_body(10.0, 620.0)), GABLE)
    assert not sunken.gone(_by(_body(40.0, 90.0)), GABLE)
    assert not sunken.gone(_by(_body(10.0, 460.0, mid=(1450.0, 1000.0))), GABLE)


def test_it_is_known_later_and_asked_anew_when_the_body_is_drawn():
    kept = {}
    assert sunken.gone(_by(_body(-1480.0, 1510.0), stash=kept), GABLE)
    kept = json.loads(json.dumps(kept))  # it goes with the save
    assert sunken.gone(_by(stash=kept), GABLE)  # far away
    undrawn = {k: v for k, v in _body(0.0, 0.0).items() if k not in ("mid", "rad")}
    assert sunken.gone(_by(undrawn, stash=kept), GABLE)  # after a load nothing is drawn of it
    assert not sunken.gone(_by(_body(40.0, 90.0), stash=kept), GABLE)  # the game has put it back
    assert not sunken.gone(_by(stash=kept), GABLE)


def test_in_a_room_the_lowest_path_is_the_floor(monkeypatch):
    paths = NS(pts=[(0.0, 0.0, -200.0), (9.0, 0.0, 60.0)])
    monkeypatch.setattr(skills, "nav_for", lambda session, obs: paths)
    for mid_z, rad, sunk in ((-900.0, 930.0, True), (-80.0, 170.0, False)):
        s = _by(_body(mid_z, rad))
        s.cur["interior"] = 1
        assert sunken.gone(s, GABLE) is sunk


def test_nobody_walks_to_it_and_no_search_goes_for_it(monkeypatch):
    s = _by(_body(-1480.0, 1510.0))
    assert skills.go_to(s, GABLE) == {"outcome": "out_of_reach", "steps": 0, "frames": 0, "hint": sunken.HINT}
    monkeypatch.setattr(loot, "can_hold", lambda *_: True)
    monkeypatch.setattr(loot, "_Pack", lambda session: NS(hammers=99))
    monkeypatch.setattr(loot.hazards, "trapped", lambda *_: set())
    assert loot.places(s) == []
    whole = _by(_body(40.0, 90.0))
    assert [row["ref"] for row in loot.places(whole)] == [GABLE] == [
        row["ref"] for row in protocol.nearby_raw(whole.cur)]


def test_a_quest_that_waits_for_what_it_had_is_left(tmp_path, monkeypatch):
    """The Forlorn Watchman waits for the key that Gable had. The news went on that Gable has it."""
    s = _serving("evil", quest_things.load(_master(tmp_path / "a.esm")))
    place = quest_things.Place(f"{BOSS:08X}", "Gable the Traitor", (0.0, 0.0, 0.0), 1, person=True)
    thing = quest_things.Thing("000366BC", "Small Key", 1, 80, (), (place,))
    known = [(thing, place)]
    monkeypatch.setattr(quest_things, "_known", lambda session, title: known)
    monkeypatch.setattr(quest_things, "rows", lambda session, title: [])
    assert quest_things.lost(s, TITLE) is None
    assert quest_things.how(s, TITLE).endswith("Gable the Traitor has it.")
    s._stash = {"sunken": [BOSS]}
    said = quest_things.lost(s, TITLE)
    assert "waits for the Small Key, which Gable the Traitor had" in said and "leave this quest" in said
    assert quest_things.how(s, TITLE) == said == quest_things.locked_away(s, TITLE)
    monkeypatch.setattr(quest_news.sought, "takers", lambda *_: "")
    monkeypatch.setattr(quest_news.liking, "refused", lambda *_: "")
    monkeypatch.setattr(quest_news, "_foes", lambda *_: {})
    monkeypatch.setattr(quest_news.prospects, "unbeaten", lambda *_: {})
    monkeypatch.setattr(quest_news.prospects, "outheals", lambda *_: {})
    monkeypatch.setattr(quest_news, "barred", lambda *_: [])
    assert quest_news.how(s, TITLE, "") == said and quest_news.stuck(s, TITLE)
    # Another one has it as well: nothing is lost.
    other = place._replace(ref="00000001", holder="Somebody")
    known.append((thing, other))
    assert quest_things.lost(s, TITLE) is None
