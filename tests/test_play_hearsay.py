"""AI-636: a quest that goes on once anybody in the right place has said a word."""

from types import SimpleNamespace

import pytest

from vibqa.play import hearsay, quest_spots

LEASE = 0x3636F
COUNTS, GARDENS = 0x308D1, 0x9276
EQ, NE, GE, LT, OR = 0 << 5, 1 << 5, 3 << 5, 4 << 5, 1


def test_what_an_answer_asks():
    terms = hearsay._terms([
        (EQ, 0.0, 69, 0x191C1), (GE, 45.0, 58, LEASE), (EQ, 1.0, 71, 0x9274), (EQ, 1.0, 67, COUNTS),
        (EQ, 0.0, 72, 0x3628D)])
    assert terms["factions"] == {0x9274} and terms["cells"] == [COUNTS] and terms["not_who"] == {0x3628D}
    assert terms["stages"] == [(LEASE, ">=", 45)] and terms["not_races"] == {0x191C1}


def test_one_persons_answer_is_no_hearsay():
    assert hearsay._terms([(EQ, 1.0, 72, 0x3628D), (EQ, 1.0, 71, 0x9274)]) is None
    assert hearsay._terms([(GE, 45.0, 58, LEASE)]) is None  # it does not say who
    assert hearsay._terms([(EQ, 1.0, 71, 0x9274), (EQ, 1.0, 79, LEASE)]) is None  # it asks for something else


def test_an_answer_for_gold_or_for_friends():
    terms = hearsay._terms([(EQ, 1.0, 71, 0x9), (GE | OR, 70.0, 76, 0), (EQ, 1.0, 59, LEASE)])
    assert terms["gold"] and not terms["likes"]
    assert hearsay._terms([(EQ, 1.0, 71, 0x9), (GE, 60.0, 76, 0)])["likes"] == 60
    assert hearsay._terms([(EQ, 1.0, 71, 0x9), (LT, 60.0, 76, 0)]) is None


def test_a_place_by_the_name_it_goes_by():
    assert hearsay.place("AnvilTheCountsArms", "The Count's Arms") == "The Count's Arms"
    assert hearsay.place("ICElvenGardens", "Dummy cell") == "the Imperial City Elven Gardens"
    assert hearsay.place("IC", "Dummy cell") == "the Imperial City" and hearsay.place("Anvil", "") == "Anvil"


@pytest.fixture
def manor(monkeypatch):
    at = {"stage": 45}
    monkeypatch.setattr(quest_spots, "open_stages",
                        lambda s: [(LEASE, "Where Spirits Have Lease", at["stage"])])
    words = (
        hearsay.Word("Velwyn Benirus", 10, ((LEASE, "<", 10),), (("00000001", "Clesa"),), "Anvil", 0, False),
        hearsay.Word("Velwyn Benirus", 50, ((LEASE, ">=", 45),),
                     (("00000002", "Wilbur"), ("00000003", "Didier Aumilie")), "The Count's Arms", 0, False),
        hearsay.Word("Velwyn Benirus", 60, ((LEASE, ">=", 50),), (("00000004", "Luther Broad"),),
                     "the Imperial City Elven Gardens", 0, False))
    return SimpleNamespace(hearsay={LEASE: words}, _stash={}, cur={}), at


def test_the_next_step_is_told(manor):
    s, at = manor
    text = hearsay.how(s, "Where Spirits Have Lease")
    assert "Wilbur, Didier Aumilie can" in text and "in The Count's Arms" in text and "Luther" not in text
    at["stage"] = 50
    assert "Luther Broad" in hearsay.how(s, "Where Spirits Have Lease")
    at["stage"] = 60
    assert hearsay.how(s, "Where Spirits Have Lease") is None and hearsay.how(s, "Another") is None


def test_how_only_advises_travel_when_rows_exist(manor):
    s, _ = manor
    text = hearsay.how(s, "Where Spirits Have Lease")
    assert "travel with query" not in text
    assert "Ask one of them" in text
    s.cur = {"cell_id": "0x00001000", "pos": [0.0, 0.0, 0.0]}
    s.world = SimpleNamespace(
        search=lambda name, cell, pos, limit=3, where=None: (
            [{"ref": "00000002", "name": "Wilbur", "estimated_walk": 120.0}] if name == "Wilbur" else []
        ),
    )
    text_with_path = hearsay.how(s, "Where Spirits Have Lease")
    assert 'travel with query "Where Spirits Have Lease"' in text_with_path


def test_who_was_asked_in_vain_is_not_asked_again(manor):
    s, at = manor
    hearsay.note(s, "0x00000002")
    assert "Wilbur" not in hearsay.how(s, "Where Spirits Have Lease")
    hearsay.note(s, "00000003")
    assert hearsay.how(s, "Where Spirits Have Lease") is None
    at["stage"] = 50  # another stage, other people
    assert "Luther Broad" in hearsay.how(s, "Where Spirits Have Lease")
