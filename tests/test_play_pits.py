"""AI-635: boxes that kill, and whoever slips toward one goes back to the path."""

import math
from types import SimpleNamespace

import pytest

from vibqa.play import hazards, pits, skills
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


def test_she_jumps_when_she_gets_no_higher_and_is_let_go_in_the_end(ledge):
    s = ledge([90, 500, 280])
    seen = [_keys(s) for _ in range(pits.TRIES + 1)]
    assert "jump" in seen[pits.HOP - 1] and "jump" not in seen[1]
    assert seen[-1] == {"forward", "run"}
