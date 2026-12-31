"""AI-364: the nearest bandits, which carry the shield, armor and hammers still missing."""

from collections import Counter
from types import SimpleNamespace

from vibqa.play import foes, outings, tracker


def _world(*doors):
    out = [((False, room), SimpleNamespace(pos=pos, name=name)) for room, name, pos in doors]
    edges = {outings._WILDERNESS: out}
    names = {room: name for room, name, _ in doors}
    return SimpleNamespace(_edges=edges, _cell_name=names.get, _name=lambda door: f"Wood Door to {door.name}")


WORLD = _world((1, "Crumbling Mine", [9000.0, 0.0, 0.0]), (2, "Fort Nikel", [60000.0, 0.0, 0.0]),
               (3, "Troll Cave", [500.0, 0.0, 0.0]))
ROOMS = {1: Counter(Bandit=7), 2: Counter(Marauder=4)}


def test_the_nearest_lair_is_found_and_a_troll_cave_is_not_one():
    near = foes.nearest(WORLD, ROOMS, [[0.0, 0.0, 0.0]])
    assert [r["place"] for r in near] == ["Crumbling Mine", "Fort Nikel"]
    assert near[0]["survey"] == "path to Wood Door to Crumbling Mine" and near[0]["foes"] == {"Bandit": 7}
    assert foes.nearest(WORLD, ROOMS, [[0.0, 0.0, 0.0]], skip={1})[0]["place"] == "Fort Nikel"
    near = foes.nearest(WORLD, ROOMS, [[0.0, 0.0, 0.0], [59000.0, 0.0, 0.0]], limit=1)
    assert [(r["place"], r["distance"]) for r in near] == [("Fort Nikel", 1000)]  # the nearest way out counts
    assert foes.nearest(WORLD, ROOMS, []) == []


def test_a_lair_just_visited_is_left_until_it_fills_again(monkeypatch):
    monkeypatch.setattr(outings, "_wilderness_landings", lambda *a: [((0.0, 0.0, 0.0), 0.0)])
    s = SimpleNamespace(world=WORLD, lairs=ROOMS, _stash={"hours": 10.0},
                        cur={"cell_id": "0x00000099", "pos": [0.0, 0.0, 0.0], "cflags": 0})
    assert tracker.lair(s)["place"] == "Crumbling Mine"
    s.cur.update(cell_id="0x00000001", cflags=1)
    assert tracker.lair(s)["here"] and "You are in a lair (7 bandits" in tracker._site(s)
    s.cur.update(cell_id="0x00000099", cflags=0)
    assert tracker.lair(s)["place"] == "Fort Nikel"
    s._stash["hours"] = 100.0
    assert tracker.lair(s)["place"] == "Crumbling Mine"


def test_a_lair_with_a_locked_door_is_not_named_again(monkeypatch):
    # life_01_018 crossed the map for the North Tunnel: a hard lock, Security 27.
    monkeypatch.setattr(outings, "_wilderness_landings", lambda *a: [((0.0, 0.0, 0.0), 0.0)])
    world = SimpleNamespace(**vars(WORLD), door_destination=lambda ref: "00000001")
    s = SimpleNamespace(world=world, lairs=ROOMS, _stash={"hours": 10.0},
                        cur={"mode": 1, "cell_id": "0x00000099", "pos": [0.0, 0.0, 0.0], "cflags": 0,
                             "target": {"ref": "0x00067513", "form_type": 24}, "hud": ["Hard"]})
    assert tracker.lair(s)["place"] == "Fort Nikel"
    s.cur.update(target=None, hud=[])
    s._stash["hours"] = 200.0
    assert tracker.lair(s)["place"] == "Fort Nikel"
