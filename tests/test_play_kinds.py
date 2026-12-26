"""What the fights of one character show of a kind of creature, all of them know (AI-627, AI-639)."""

import json
import os
from types import SimpleNamespace as NS

import pytest

from vibqa.play import duel, fight_settings, kinds

GHOST = "0x0005D2BC"


@pytest.fixture
def plays(tmp_path):
    """A session, from the save of an earlier one or from the start of a life."""
    def start(sid, after=None):
        (tmp_path / sid).mkdir()
        return NS(dir=tmp_path / sid, node={"node_id": f"{after}_t00120"} if after else None)
    return start


def _knows(s, kind=GHOST, arm=1.0):
    return kinds.seed(s, kind, arm, duel.Reach(), duel.STRIKE_PRIOR)


def _fight(s, blows=(), *, waits=(), hits=(), reach=None):
    reach = reach or _knows(s)
    for cls, dealt, lost in blows:
        reach.book(cls, dealt, lost)
    for d in hits:
        reach.struck(d)
    reach.waits += waits
    kinds.note(s, GHOST, 1.0, reach)
    return reach


BLOWS = [("bash", 1.0, 9.0)] * 6 + [("power_recoil", 12.0, 1.0)] * 6


def test_what_a_character_has_learned_it_knows_in_the_next_session_and_after_a_death(plays):
    first = plays("life_01")
    assert _knows(first).ledger == {} and _knows(first).worth("bash")  # nothing is known beforehand
    _fight(first, BLOWS, waits=[False] * 3, hits=[150.0] * 6)
    for sid, after in (("life_02", "life_01"), ("life_03", "life_02"), ("again", "life_01")):
        reach = _knows(plays(sid, after))
        assert not reach.worth("bash") and reach.worth("power_recoil") and kinds.in_vain(reach, 3)
        assert reach.theirs >= 150.0 and reach.melee_max == 150.0
        assert reach.ledger["bash"][0] == 6
        assert _knows(plays(sid + "x", after), "0x0002D802").ledger == {}
        dagger = _knows(plays(sid + "y", after), arm=0.6)
        assert dagger.ledger == {} and kinds.in_vain(dagger, 3)  # only blows are another matter


def test_everybody_else_knows_it_too(plays, tmp_path, monkeypatch):
    clock = iter(range(100, 110))
    monkeypatch.setattr(kinds.time, "time", lambda: float(next(clock)))
    _fight(plays("shara_01"), BLOWS, waits=[False] * 6)
    for other in (plays("mazgra_01"), plays("mazgra_09", "mazgra_08")):  # a new life, and an older one
        assert not _knows(other).worth("bash") and kinds.in_vain(_knows(other), 3)
        _fight(other, [("tap_bow", 5.0, 1.0)])
        assert (tmp_path / kinds.HOME / kinds.who(other) / kinds.NAME).exists()  # each writes its own file
    rows = kinds._rows(plays("shara_02", "shara_01"))[GHOST]
    assert [r["session"] for r in rows] == ["shara_01", "mazgra_01", "mazgra_09"] and rows[0]["at"] == 100


def test_everybody_starts_with_what_was_measured_in_the_lab(plays, monkeypatch, tmp_path):
    at = tmp_path / "start.json"
    at.write_text(json.dumps({"one_v_one": {GHOST: {"bash": [30, 60.0, 240.0], "tap_bow": [2, 9.0, 0.0]}}}))
    monkeypatch.setattr(kinds, "START", at)
    reach = _knows(plays("new_01"))
    assert reach.ledger == {"bash": [kinds.CAP, 16.0, 64.0]} and not reach.worth("bash")
    assert _knows(plays("new_02"), arm=0.6).ledger == {}  # measured with a sword


def test_a_fight_is_written_down_once_and_one_that_showed_nothing_is_not(plays, tmp_path):
    s = plays("life_01")
    reach = _fight(s)
    at = tmp_path / kinds.HOME / "life_01" / kinds.NAME
    assert not at.exists()
    for blows in ([("bash", 1.0, 2.0)], [("bash", 3.0, 4.0)], []):
        _fight(s, blows, reach=reach)
    assert [json.loads(line)["strikes"]["bash"] for line in at.read_text().splitlines()] == [
        [1, 1.0, 2.0], [1, 3.0, 4.0]]
    with open(at, "a") as f:
        f.write("not a line\n")
    assert _knows(plays("life_02", "life_01")).ledger == {}  # two strikes say nothing yet


def test_what_was_learned_long_ago_gives_way(plays):
    _fight(plays("life_01"), [("bash", 1.0, 9.0)] * 100, waits=[False] * 5, hits=[120.0] * 19 + [310.0])
    reach = _knows(s := plays("life_02", "life_01"))
    assert reach.ledger["bash"][0] == kinds.CAP and reach.melee_max == 120.0  # one hit was misread
    assert kinds.in_vain(reach, 3)
    _fight(s, [("bash", 20.0, 0.0)] * 6, waits=[True], reach=reach)
    assert reach.worth("bash") and not kinds.in_vain(_knows(plays("life_03", "life_02")), 3)


def test_the_fight_settings_are_the_same_for_every_start(monkeypatch):
    settings = fight_settings.load()
    for name in settings:
        monkeypatch.setenv(name, "")  # so that it is taken back after the test
        monkeypatch.delenv(name)
    monkeypatch.setenv("VIBQA_DUEL_KITE", "0")
    fight_settings.apply()
    assert settings["VIBQA_DUEL_ENGAGEMENT"] == os.environ["VIBQA_DUEL_ENGAGEMENT"] == "1"
    assert os.environ["VIBQA_DUEL_KITE"] == "0"  # what somebody has set stays
