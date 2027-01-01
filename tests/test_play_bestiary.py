"""AI-639: what the game itself knows of a kind of enemy, every character knows. The kinds are in conftest."""

from dataclasses import replace
from types import SimpleNamespace as NS

import pytest

from vibqa.play import bestiary

GHOST, WISP, WRAITH, TROLL = "0x00033E70", "0x000C5401", "0x00098304", "0x0003D792"
CAITIFF, SCAMP, CLANNFEAR = "0x00092D9A", "0x000C8924", "0x000C8BCD"


@pytest.mark.parametrize("base,only", [(GHOST, True), (WISP, True), (WRAITH, False), (TROLL, False),
                                       (CAITIFF, False), ("0x00ABCDEF", False)])
def test_who_does_harm_by_magic_alone(base, only):
    assert bestiary.kind(base).magic_only is only
    assert bestiary.magic(base) is only


def test_a_blow_of_one_that_is_casting_is_magic_too():
    assert bestiary.magic(WRAITH, 3) and not bestiary.magic(WRAITH, 1)


def test_what_a_spell_does_to_a_kind():
    assert bestiary.through(GHOST, "FRDG") == 0.0 and bestiary.through(GHOST, "FIDG") == 1.0
    assert bestiary.through(TROLL, "FIDG") == 1.5
    assert bestiary.through("0x00ABCDEF", "FIDG") == 1.0  # nothing is known of it


def test_who_summons_what_and_for_how_long():
    assert "000C8BCD" in bestiary.summons(CAITIFF) and bestiary.summons(GHOST) == ()
    assert bestiary.lasts(CLANNFEAR) == 45.0 and bestiary.lasts(CAITIFF) is None


@pytest.mark.parametrize("flags,fish", [(0x10, True), (0x1A, True), (0x50, False), (0x30, False)])
def test_a_fish_swims_and_neither_walks_nor_flies(flags, fish):
    assert bestiary.only_swims(bytes([flags, 0, 0, 0])) is fish
    assert not bestiary.only_swims(None)


def test_what_it_tells():
    ghost, troll, caitiff = (bestiary.tells(b, 13) for b in (GHOST, TROLL, CAITIFF))
    assert "strike, do not block" in ghost and "Feels no" in ghost and "frost" in ghost
    assert "Weak to fire" in troll and "Heals 2 health a second by itself" in troll
    assert "Summons" in caitiff and "strike it first" in caitiff
    assert bestiary.tells("0x00ABCDEF") == ""


def _row(ref, base, y, **more):
    return {"ref": ref, "base": base, "ft": 36, "pos": [0.0, y, 0.0], "hostile": 1, "dead": 0,
            "hp": 50.0, "hp_base": 50.0, **more}


def test_the_list_of_what_is_near_says_it_once_a_kind():
    raw = [_row("0x000000A1", GHOST, 300.0), _row("0x000000A2", GHOST, 400.0),
           _row("0x000000A3", TROLL, 500.0), _row("0x000000A4", TROLL, 200.0, dead=1),
           _row("0xFF000001", CLANNFEAR, 600.0), _row("0x000000A5", CAITIFF, 900.0)]
    visible = {"nearby": [{"ref": f"{int(r['ref'], 16):08X}"} for r in raw]}
    s = NS(cur={"mode": 1, "pos": [0.0, 0.0, 0.0], "rot": [0.0, 0.0], "nearby": raw},
           saved_stats={"level": 13})
    bestiary.annotate(s, visible)
    said = ["known" in r for r in visible["nearby"]]
    assert said[:4] == [True, False, True, False] and said[5]
    assert "Dremora Caitiff" in visible["nearby"][4]["summoned"]
    assert "strike that one first" in visible["nearby"][4]["summoned"]


RAVEN = """ScriptName RavenCamoranScript
Begin Gamemode
if dead > 0 && getstage MQ15 < 89
	if resurrectTimer > 0
		set resurrectTimer to resurrectTimer - getsecondsPassed
	else
		set dead to 0
		resurrect
	endif
endif
end
begin OnDeath
	set resurrectTimer to 20
	set dead to 1
end"""


def test_who_stands_up_again_is_read_from_its_script_and_told():
    """batch1_knight_186 killed Raven and Ruma Camoran over and over beside their father, who stayed down."""
    assert bestiary.rises(RAVEN)
    assert bestiary.rises(RAVEN.replace("\tresurrect\n", "\tResurrect 1 ; again\n").replace(
        "resurrectTimer - getsecondsPassed", "( timer + GetSecondsPassed )"))
    # One who brings back somebody else, one who waits until she has left, and one with the line switched off.
    assert not bestiary.rises(RAVEN.replace("\tresurrect\n", "\tHorseRef.Resurrect\n"))
    assert not bestiary.rises("begin gamemode\nif GetDead && getdistance player > 9\nresurrect\nendif\nend")
    assert not bestiary.rises(RAVEN.replace("\tresurrect\n", "\t;resurrect\n"))
    wolf = next(iter(bestiary.BOOK.actors))
    before = bestiary.BOOK
    try:
        assert "stand up again" not in bestiary.tells(wolf)
        bestiary.use(replace(before, rising=frozenset({wolf})))
        assert "go first for those who stay down" in bestiary.tells(wolf)
    finally:
        bestiary.use(before)
