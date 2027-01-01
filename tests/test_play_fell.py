"""AI-1200: a survey option says where the thing lies, and whether she died there."""

from types import SimpleNamespace

import pytest

from vibqa.play import fell, vision

MINE, DEEPER, CAVE, LAND = "00015E45", "0005F48A", "000280B0", "00005DE3"
NAMES = {MINE: "Pillaged Mine", DEEPER: "Pillaged Mine", CAVE: "Hackdirt Caverns", LAND: "Tamriel"}


def _space(cell):
    return None if cell not in NAMES else (0x3C, 0) if cell == LAND else (0, int(cell, 16))


WORLD = SimpleNamespace(
    space_of=_space, place=lambda cell: NAMES.get(cell, ""),
    site=lambda cell: frozenset(map(_space, (MINE, DEEPER))) if cell in (MINE, DEEPER) else frozenset(
        () if cell == LAND else (_space(cell),)),
    door_destination=lambda ref: {"00017530": MINE}.get(ref))


def _session(here=LAND, level=21, died=MINE):
    loss = {"cell": died, "place": NAMES[died], "foes": {"Ogre": 1}, "level": 21, "reason": "dead"}
    return SimpleNamespace(world=WORLD, cur={"cell_id": here}, saved_stats={"level": level},
                           opt=SimpleNamespace(career={"losses": [loss]}))


def _herb(cell):
    return {"type": "FLOR", "static": True, "ref": "00015E59", "cell": cell}


@pytest.mark.parametrize(("session", "hit", "place", "warned"), [
    (_session(), _herb(MINE), "Pillaged Mine", True),
    (_session(), _herb(DEEPER), "Pillaged Mine", True),  # its lower halls
    (_session(), _herb(CAVE), "Hackdirt Caverns", False),
    (_session(), _herb(LAND), None, False),
    (_session(), {"type": "DOOR", "static": True, "ref": "00017530", "cell": LAND}, None, True),
    (_session(level=23), _herb(MINE), "Pillaged Mine", False),  # she has outgrown it
    (_session(here=MINE), _herb(DEEPER), "Pillaged Mine", False),  # she is in there
    (_session(died=LAND), _herb(LAND), None, False),  # the open land is no place to stay out of
])
def test_an_option_names_its_cave_and_who_killed_her_there(session, hit, place, warned):
    fell.mark(session, [hit])
    assert hit.get("place") == place
    assert ("danger" in hit) is warned
    if warned:
        assert hit["danger"] == "Pillaged Mine: died there once, last with 1 Ogre near"
        row = {**hit, "i": 0, "name": "x", "can_approach": False}
        assert vision.compact([row])[0]["danger"] == hit["danger"]
