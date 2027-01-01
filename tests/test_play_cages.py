"""Things under a cage that only a block in some wall raises: Varla Stones, the helm of Vahtacen."""

from types import SimpleNamespace

import pytest
from test_play_levers import GOAL, NEAR, _Hall

from vibqa.play import levers, skills, trip
from vibqa.play import protocol as P
from vibqa.play.nav import cages

CAGE = """begin onactivate
if isactionref player == 1 && raised == 0
message "this cage is raised remotely."
elseif isactionref player == 0 && raised == 0
set raised to 1
set timer to 1
playgroup forward 0
endif
end
begin gamemode
if raised == 1 && timer <= 0
set raised to 2
endif
end"""
BLOCK = "begin onactivate\nset target to getparentref\ntarget.activate myself 1\nend"
BOX = ((1550.0, -50.0, 50.0), (1650.0, 50.0, 150.0))
HELM = [1600.0, 0.0, 100.0]


def _raised(script):
    return cages.raised(levers._guarded(levers._block(script, "onactivate")), script)


@pytest.mark.parametrize("script, kept", [
    (CAGE, ("raised", 2)),
    (CAGE.replace("set raised to 2", ""), ("raised", 1)),
    (CAGE.replace("player == 0 &&", "player == 1 &&"), None),  # she can work it herself
    (CAGE + "\nbegin onreset\nplaygroup backward 0\nend", None),
    (CAGE.replace("set raised to 1", ""), None),
    (BLOCK, None), ("", None)])
def test_a_cage_says_that_somebody_else_raises_it(script, kept):
    assert _raised(script) == kept


def _found(goods, switch=(420.0, 60.0, 90.0)):
    placed = {0xC1: (1, (1600.0, 0.0, 570.0), 0xC2), 0xC2: (1, (1200.0, 0.0, 570.0), 0),
              0xA01: (2, switch, 0xC1)}
    names, scripts = {0xC1: "Varla Stone Cage", 0xC2: "", 0xA01: "Push Block"}, {1: CAGE, 2: BLOCK}
    return levers._cages(
        {0xC1, 0xC2}, placed, dict.fromkeys(placed, 1), goods, names.get, lambda ref: scripts[placed[ref][0]],
        lambda ref: BOX if ref == 0xC1 else ((1150.0, -50.0, 50.0), (1250.0, 50.0, 150.0)))


def test_one_block_raises_a_row_of_cages_and_only_those_over_something_count():
    both = _found({1: [tuple(HELM), (1200.0, 0.0, 100.0)]})
    assert [(gate.ref, gate.name, [s.ref for s in gate.switches], kept) for gate, kept in both] == [
        ("000000C1", "Varla Stone Cage", ["00000A01"], ("raised", 2)),
        ("000000C2", "cage", ["00000A01"], ("raised", 2))]
    assert [gate.ref for gate, _ in _found({1: [tuple(HELM)]})] == ["000000C1"]
    assert not _found({}) and not _found({2: [tuple(HELM)]})
    assert not _found({1: [tuple(HELM)]}, switch=(1600.0, 0.0, 60.0))  # a Sigil Stone in its own ward


class _Shrine(_Hall):
    """The helm stands over the last point. She sees it, and the cage is in the way of her hand."""

    def __init__(self, *switches):
        super().__init__()
        self.cage = levers.Gate("000000C1", "cage", 1, (), switches, marked=False, first=True, over=BOX)
        self.levers = levers.Levers({}, {s.ref: (self.cage,) for s in switches}, cages={1: (self.cage,)})

    def walk(self, ref=None):
        self.walks.append(ref)
        at = [NEAR.pos[0] if ref else GOAL[0], 0.0, 0.0]
        self.cur = {**self.cur, "pos": at, "target": {"ref": f"0x{ref}"} if ref else None}
        return {"outcome": "arrived" if ref or self.open else "wrong_floor", "steps": 30, "frames": 300}

    def go(self, goal=HELM):
        return trip.run(self, self.walk, lambda: goal)


def test_she_presses_the_block_and_goes_back_to_what_is_under_the_cage():
    hall = _Shrine(NEAR)
    assert levers.row_note(hall, NEAR.ref) == {"opens": "cage"}
    out = hall.go()
    assert out["outcome"] == "arrived" and hall.walks == [None, NEAR.ref, None]
    assert out["went_on_after"] == [f"Pull Lever {NEAR.ref} opened cage"]
    assert levers.caged(hall, HELM) is None and levers.row_note(hall, NEAR.ref)["used"]
    levers.observe(hall, {**hall.cur, "target": {"ref": f"0x{NEAR.ref}"}},
                   P.compile_action({"type": "activate"}, 0).text())
    assert levers.is_open(hall, hall.cage)  # nothing lets it down again


def test_a_walk_to_anywhere_else_leaves_the_cage_alone():
    hall = _Shrine(NEAR)
    assert hall.go([1600.0, 0.0, 0.0])["outcome"] == "wrong_floor" and hall.walks == [None]
    assert not levers.here(hall) and levers.barred(hall, HELM) is None


def test_a_block_out_of_reach_is_named():
    hall = _Shrine(NEAR._replace(pos=(420.0, 60.0, 2000.0)))
    out = hall.go()
    assert out["outcome"] == levers.SHUT and out["hint"].startswith("It is under a cage, which nobody raises")
    assert NEAR.ref in out["hint"]


def test_the_save_tells_which_cages_are_up():
    hall = _Shrine(NEAR)
    for stands, over in (({0xC1: True}, None), ({0xC1: False}, hall.cage)):
        hall.saved_journal = SimpleNamespace(gates=stands)
        levers.learn(hall)
        assert levers.caged(hall, HELM) == over


@pytest.fixture(autouse=True)
def _walks(monkeypatch):
    monkeypatch.setattr(skills, "_go_to", lambda session, ref, **_: session.walk(ref))
