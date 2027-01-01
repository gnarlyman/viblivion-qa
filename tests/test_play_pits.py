"""AI-635: boxes that kill, and whoever slips toward one goes back to the path."""

import math
from types import SimpleNamespace

import pytest

from vibqa.play import deadly, hazards, pits, skills, zones
from vibqa.play import protocol as P

KILL = ("scn KillBox01SCRIPT\r\nref target\r\nbegin onTriggerActor\r\n\tset target to getActionRef\r\n"
        "\ttarget.kill\r\nend")


class _Paths:
    pts = [(0.0, 0.0, 300.0), (0.0, 1000.0, 300.0)]
    adj = [[1], [0]]

    def near(self, x, y, r):
        return [(math.hypot(p[0] - x, p[1] - y), i) for i, p in enumerate(self.pts)]


@pytest.fixture
def ledge(monkeypatch):
    monkeypatch.setattr(skills, "nav_for", lambda session, obs: _Paths())

    def at(pos, yaw=0.0, cell="0x000704D3"):
        box = pits.Pit((0.0, 500.0, 0.0), (1000.0, 1000.0, 100.0), 0.0)
        world = SimpleNamespace(pits={"000704D3": [box]})
        cur = dict(mode=1, cell_id=cell, cflags=1, pos=list(pos), rot=[0.0, math.radians(yaw)])
        return SimpleNamespace(world=world, cur=cur)
    return at


def _keys(s, turn=None):
    turn = pits.mind(s, s.cur, turn or skills.walk_step(0, 0.0, frames=10))
    names = {v: k for k, v in P.KEY_DIK.items() if k in ("forward", "back", "left", "right", "run", "jump")}
    return {names[int(line.split()[2], 16)] for line in turn.lines if " key_down " in line}


def test_a_box_that_kills_is_known_by_its_script():
    assert pits.kills(KILL) and hazards.classify(KILL) == {"pit": True}
    asks = "\tif target.getLevel > 3\r\n\ttarget.kill\r\n\tendif"
    assert not pits.kills(KILL.replace("\ttarget.kill", asks))
    assert not pits.kills(KILL.replace("onTriggerActor", "onActivate"))
    assert pits.box("Dungeons\\Misc\\KillBox01.NIF", 5.0) == [1110.0, 785.0, 150.0]
    assert pits.box("Dungeons\\Misc\\Triggers\\TrigZone01.NIF", 1.0) is None


def test_a_box_lies_the_way_it_is_turned():
    box = pits.Pit((0.0, 0.0, 0.0), (1000.0, 100.0, 50.0), math.radians(90.0))
    assert box.under([0.0, 900.0, 500.0]) and not box.under([900.0, 0.0, 500.0])
    assert not box.under([0.0, 0.0, -200.0])


def test_whoever_slips_goes_back_to_the_path(ledge):
    assert _keys(ledge([90, 500, 280])) == {"left", "run"}  # the path lies to the west
    assert _keys(ledge([90, 500, 280], yaw=180.0)) == {"right", "run"}
    assert _keys(ledge([90, 500, 280], yaw=-90.0)) == {"forward", "run"}


def test_on_the_path_and_elsewhere_the_keys_stay(ledge):
    for pos, cell in (([20, 500, 285], "0x000704D3"), ([90, 500, 296], "0x000704D3"),
                      ([90, 500, 280], "0x00000001"), ([90, 500, -150], "0x000704D3")):
        assert _keys(ledge(pos, cell=cell)) == {"forward", "run"}
    look = P.TurnFile(seq=0, frames=10, stop_on_target=False, lines=["0 mouse_move 5 0"])
    s = ledge([90, 500, 280])
    assert pits.mind(s, s.cur, look).lines == ["0 mouse_move 5 0"]


@pytest.mark.parametrize("z, support, upright, slips", [
    (280, 2, 0.99, False),  # Veyra on a level block of the walkway: she may jump on from it
    (280, 2, 0.69, True),  # its side
    (280, 0, None, True),  # in the air
    (200, 2, 0.99, True),  # level, but far below the path
])
def test_who_stands_on_level_ground_beside_the_path_does_not_slip(ledge, z, support, upright, slips):
    s = ledge([90, 500, z])
    s.cur["body"] = {"support": support, "ground_normal": [0.0, 0.0, upright] if upright else None}
    assert (pits.slipping(s, s.cur) is not None) is slips


def test_the_way_back_ends_at_the_path_however_long_the_step_was(ledge):
    # A jump of 84 frames became a run of that length: over the path, and off the other side.
    s = ledge([90, 500, 280])
    turn = pits.mind(s, s.cur, skills.walk_step(0, 0.0, frames=84))
    ups = [int(line.split()[0]) for line in turn.lines if " key_up " in line]
    assert turn.frames == 84 and max(ups) * pits.PACE < 90 + pits.ASIDE


def test_she_jumps_when_she_gets_no_higher_and_is_let_go_in_the_end(ledge):
    s = ledge([90, 500, 280])
    seen = [_keys(s) for _ in range(pits.TRIES + 1)]
    assert "jump" in seen[pits.HOP - 1] and "jump" not in seen[1]
    assert seen[-1] == {"forward", "run"}


FIRE = """scn OBTrapLavaColumn01SCRIPT
short activated
begin onTriggerActor
	if activated == 0
		set Deadguy to GetActionRef
		cast TRAPFireColumnDEATH Deadguy
	endif
end"""


def test_an_area_whose_spell_kills_is_known_with_its_size():
    # AI-788. The same script with a spell one lives through is an ordinary trap.
    assert "deadly" not in hazards.classify(FIRE)
    risk = hazards.classify(FIRE, deadly_spells={"trapfirecolumndeath"})
    assert risk["deadly"] and risk["effect"] == "trap spell"
    placed = SimpleNamespace(base=7, cell=0x1D0C8, pos=(0.0, 0.0, 2048.0))
    rows = hazards.catalog({9: placed}, {}, {7: ("Fire", "ACTI", 5)}, {5: risk},
                           {9: ("Oblivion\\Fire Column\\TriggerAreaFireColumn.NIF", 0.5, 0.0)})
    row = rows["00000009"]
    assert row["cell"] == "0001D0C8"
    zone = zones.read(row["deadly"])
    assert zone.round and zone.pos == (0.0, 0.0, 2048.0) and zone.half[2] == pytest.approx(509.0, abs=0.2)
    assert zone.over(130.0, 0.0, 0.0) and not zone.over(110.0, 110.0, 0.0) and not zone.over(145.0, 0.0, 0.0)
    # Of unknown size it stays a warning as before.
    assert "deadly" not in hazards.catalog({9: placed}, {}, {7: ("Fire", "ACTI", 5)}, {5: risk})["00000009"]


W, A, S, D = (P.KEY_DIK[key] for key in ("forward", "left", "back", "right"))


def _toward(pos, kind, *keys, heading=290.0, frames=4):
    """The keys that are left of a step in the Sigil Keep, and what was written down."""
    column = zones.Zone((1.1, 46.7, -410.8), (128.5, 125.6, 468.2), 0.0, True)
    rows = []
    s = SimpleNamespace(seq=7, world=SimpleNamespace(deadly={"0001D4D5": [column]}),
                        _append=lambda name, row: rows.append(row))
    turn = P.TurnFile(7, frames, False, [f"0 key_down 0x{key:02X}" for key in (*keys, P.KEY_DIK["run"])])
    obs = {"mode": 1, "pos": list(pos), "cell_id": "0x0001D4D5", "rot": [0.0, math.radians(heading)]}
    out = deadly.mind(s, obs, turn, kind)
    return {int(line.split()[2], 16) for line in out.lines} - {P.KEY_DIK["run"]}, rows


@pytest.mark.parametrize("pos, kind, keys, left", [
    ((211, 80, -706), "duel_swing_follow", (W,), set()),  # fall_lab_9: seven steps later she was dead
    ((211, 80, -706), "duel_swing_follow", (S,), {S}),  # away from it
    ((211, 80, -706), "duel_close_in", (W, A), {A}),  # past it
    ((211, 80, -706), "duel_close_in", (W, D), {W, D}),
    ((150, 60, -700), "climb", (W,), {W}),  # the ground search takes it for a wall
    ((330, 20, -716), "duel_swing_follow", (W,), {W}),  # there is room
    ((211, 80, 400), "duel_swing_follow", (W,), {W}),  # a floor above its top
    ((160, 60, -700), "retreat", (S,), {S}),  # too near already: out is always open
    ((211, 80, -706), "walk", (W,), {W}),  # the paths of the game pass it closely
    ((150, 60, -700), "walk", (W,), set()),
])
def test_no_step_leads_into_an_area_that_kills(pos, kind, keys, left):
    got, rows = _toward(pos, kind, *keys)
    assert got == left
    assert [r["why"] for r in rows] == (["deadly"] if got != set(keys) else [])


def _tower():
    """The Flesh Spire, where batch1_knight_072 burned (AI-863)."""
    column = zones.Zone((0.0, 0.0, 0.0), (279.3, 273.1, 1017.9), 0.0, True)
    return SimpleNamespace(seq=7, world=SimpleNamespace(deadly={"00051890": [column]}))


def _at(pos, frame, heading=320.0):
    return {"mode": 1, "pos": list(pos), "cell_id": "0x00051890", "rot": [0.0, math.radians(heading)],
            "world_frame": frame}


@pytest.mark.parametrize("made, left", [(48, {W}), (95, set())])
def test_how_far_a_step_leads_is_her_own_speed(made, left):
    s, turn = _tower(), lambda: P.TurnFile(7, 10, False, [f"0 key_down 0x{W:02X}"])
    # A run far from the fire, then the step toward it from where hers began.
    for n in range(3):
        deadly.mind(s, _at((1500 - made * n, 1500, -250), 100 + 11 * n), turn(), "walk")
    out = deadly.mind(s, _at((180, -323, -151), 200), turn(), "walk")
    assert {int(line.split()[2], 16) for line in out.lines} == left


def test_a_fall_through_a_door_is_no_speed():
    s = _tower()
    deadly.pace(s, _at((1500, 1500, 0), 100))
    assert deadly.pace(s, _at((-1500, 1500, 0), 110)) == 5.0  # carried off
    assert deadly.pace(s, {**_at((-1400, 1500, 0), 121), "cell_id": "0x00051891"}) == 5.0


def test_she_does_not_go_for_what_lies_in_the_fire():
    s = _tower()
    s.cur = _at((11, -1467, -162), 100)
    assert deadly.holds(s, [70, -191, -322])  # the body she wanted
    assert not deadly.holds(s, [70, -260, -250])  # in reach from outside
    assert not deadly.holds(s, [70, -191, 1500]) and not deadly.holds(s, None)
    s.cur["cell_id"] = "0x00051891"
    assert not deadly.holds(s, [70, -191, -322])
