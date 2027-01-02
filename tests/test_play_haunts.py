"""Where wild creatures live (AI-1308)."""

from types import SimpleNamespace

import pytest

from vibqa.play import haunts, vision
from vibqa.play import world as W

YOUNG, OLD, DEER, CORPSE, INNER, SHORE, SURE = range(1, 8)
NAMES = {YOUNG: "Young Baliwog", OLD: "Venemous Baliwog", DEER: "Deer", CORPSE: ""}
LISTS = {
    INNER: (True, 1.0, ((1, YOUNG), (20, OLD))),
    SHORE: (False, 0.5, ((1, DEER), (10, INNER), (10, CORPSE))),
    SURE: (False, 1.0, ((1, YOUNG), (20, OLD))),
}
LAND = 0x9F18
CELLS = {0x10 + i: W._Cell("", LAND, (i, 0)) for i in range(4)}


def _haunts(*spots):
    rows = ((ref, 0x10 + int(x // 4096), (x, 100.0, 0.0), which) for ref, x, which in spots)
    return haunts.Haunts(tuple(rows), LISTS, NAMES)


def _session(*spots, x=100.0, level=30):
    return SimpleNamespace(
        cur={"cell_id": hex(0x10 + int(x // 4096)), "pos": [x, 100.0, 0.0]}, saved_stats={"level": level},
        world=W.World(dict(CELLS), {LAND: "Realm of Sheogorath"}, []), haunts=_haunts(*spots),
        _stash={"hours": 100.0})


def test_a_list_brings_what_her_level_allows():
    table = _haunts()
    assert table.brings(SURE, 5) == {"Young Baliwog": 1.0}
    assert table.brings(SURE, 30) == {"Venemous Baliwog": 1.0}  # the highest level alone
    assert table.brings(SHORE, 5) == {"Deer": 0.5}
    assert table.brings(SHORE, 30) == pytest.approx({"Young Baliwog": 0.125, "Venemous Baliwog": 0.125})
    assert table.brings(99, 30) == {}


def test_a_list_within_itself_ends():
    table = haunts.Haunts((), {SURE: (True, 1.0, ((1, SURE), (1, DEER)))}, NAMES)
    assert table.brings(SURE, 5) == {"Deer": 0.5}


def test_a_sure_place_is_worth_a_longer_walk():
    rows = haunts.rows(_session((0xA1, 3000.0, SHORE), (0xA2, 6000.0, SURE)), "baliwog", 2)
    assert [round(row["pos"][0]) for row in rows] == [6000, 3000]
    assert rows[0]["name"] == "Venemous Baliwog" and "100 times in 100" in rows[0]["note"]
    assert "25 times in 100" in rows[1]["note"] and rows[0]["type"] == "SPAWN"


@pytest.mark.parametrize("term", ["bali", "ven", "smoked baliwog leg", "deers leg"])
def test_only_the_name_of_a_kind_counts(term):
    assert haunts.rows(_session((0xA2, 6000.0, SURE)), term, 3) == []


def test_a_place_where_none_was_stays_empty_for_three_days():
    s = _session((0xA1, 6000.0, SURE), (0xA2, 9000.0, SURE))
    s.cur["pos"], s.cur["cell_id"] = [5500.0, 100.0, 0.0], "0x11"
    assert [round(row["pos"][0]) for row in haunts.rows(s, "baliwogs", 3)] == [9000]
    s.cur["pos"] = [100.0, 100.0, 0.0]
    assert [round(row["pos"][0]) for row in haunts.rows(s, "baliwog", 3)] == [9000]
    s._stash["hours"] += haunts.EMPTY_FOR
    assert [round(row["pos"][0]) for row in haunts.rows(s, "baliwog", 3)] == [6000, 9000]


def test_without_a_level_or_a_table_there_is_nothing():
    assert haunts.rows(_session((0xA1, 6000.0, SURE), level=None), "baliwog", 3) == []
    s = _session()
    del s.haunts
    assert haunts.rows(s, "baliwog", 3) == []


LEG = {"type": "INGR", "name": "Smoked Baliwog Leg", "static": True, "cell": "000158B9"}
BODY = {"type": "CREA", "name": "Venemous Baliwog", "static": False, "dead": True, "cell": "00000010"}
LIVE = {**BODY, "dead": False}
NAMED = {"type": "SPAWN", "name": "Young Baliwog", "static": True, "cell": "00000012"}


@pytest.mark.parametrize(("hits", "order"), [
    ([BODY, LEG], ["wild", BODY, LEG]),
    ([LIVE, BODY, LEG], [LIVE, BODY, LEG]),  # one in sight is enough
    ([LEG, NAMED], [NAMED, "wild", LEG]),
])
def test_the_living_come_before_the_dead_and_the_cooked(hits, order):
    s = _session((0xA2, 6000.0, SURE))
    out = vision._with_haunts(s, s.world, "00000010", "baliwog", hits)
    assert ["wild" if "times in 100" in row.get("note", "") else row for row in out] == order
