"""A trap that fires for as long as somebody stands in its area is left before anything else is done there."""

from types import SimpleNamespace

import pytest

from vibqa.play import hurting, navguide, onward, skills
from vibqa.play import protocol as P
from vibqa.play.nav import traps

AREA, KIND, ATRONACH = "010010BE", "000930A6", "0xFF007395"
# The area before the dart wall of Fort Bulwark, and where Urzara stood in it (batch1_knight_147, turn 309)
ZONE = [[1106.582, -1802.084, 347.947], [350.0, 332.8, 112.0], 0.0, True]
SPOT, OUT = [1177.2, -1936.5, 269.9], [1177.0, -2300.0, 270.0]

AGAIN = """scn TrigZonePlayerRESET01SCRIPT
; Can be triggered again after a 6 second delay
begin onTrigger Player
    if triggered == 0
        target.activate mySelf 1
        set triggered to 1
    endif
end

begin gameMode
    if triggered == 1 && timer <= 0
        set triggered to 0
    endif
end
"""
ONCE = """begin onTrigger player
    if triggered == 0
        set triggered to 1
        target.activate mySelf 1
    endif
end
begin onReset
    set triggered to 0
end"""


def test_the_script_tells_whether_it_fires_again():
    assert traps.rearms(AGAIN) and traps.rearms(AGAIN.replace("\n", "\r\n"))
    assert not traps.rearms(ONCE) and not traps.rearms(ONCE + "\nbegin gamemode\nset timer to 0\nend\n")
    assert not traps.rearms(AGAIN.replace("onTrigger", "onActivate"))


def look(hp, pos=SPOT, foe=1200.0, **more):
    near = [dict(ref=f"0x{AREA}", base=f"0x{KIND}", ft=18, pos=[1106.6, -1802.1, 235.9]),
            dict(ref=ATRONACH, base="0x0001FF22", ft=36, pos=[pos[0] - foe, *pos[1:]], hostile=1, dead=0)]
    return {"mode": 1, "cell_id": "0x01000FD6", "cflags": 1, "pos": pos, "rot": [0.0, 0.0], "hp": hp,
            "nearby": near, "nearby_ok": 1, "frames_run": 15, "possessions": {"max_hp": 435.0}, **more}


def stand(*looks, kinds=(KIND,)):
    row = dict(base=KIND, type="ACTI", name="Trigger for darts", effect="impact", zone=ZONE)
    s = SimpleNamespace(cur=looks[0], seq=0, new_game=True, trap_areas=frozenset(kinds),
                        world=SimpleNamespace(hazards={AREA: row}))
    for obs in looks:
        before, s.cur = s.cur, obs
        traps.observe(s, before, obs)
    return s


def test_what_strikes_her_in_there_is_the_trap_and_not_an_enemy_far_away():
    s = stand(look(346.0), look(276.0))
    assert traps.firing(s) and hurting.passing(s)  # a walk through it goes on
    assert traps.firing(stand(look(346.0), look(276.0), look(276.0)))  # until she is out
    assert not traps.firing(stand(look(346.0), look(276.0), look(276.0, OUT)))
    assert not traps.firing(stand(look(346.0), look(346.0)))  # it has not fired
    assert not traps.firing(stand(look(346.0, OUT), look(276.0, OUT)))
    assert not traps.firing(stand(look(346.0, foe=120.0), look(276.0, foe=120.0)))  # that one did it
    assert not traps.firing(stand(look(346.0), look(276.0), kinds=()))  # rocks fall once


@pytest.fixture
def paths(monkeypatch):
    pts = [(x, y, 270.0) for x, y in (
        (1177.0, -1900.0), (1177.0, -2100.0), (1177.0, -2300.0), (700.0, -1900.0), (400.0, -1900.0))]
    grid = SimpleNamespace(pts=pts, adj=[[1, 3], [0, 2], [1], [0, 4], [3]], near=lambda x, y, r: sorted(
        (((p[0] - x) ** 2 + (p[1] - y) ** 2) ** 0.5, i) for i, p in enumerate(pts)))
    monkeypatch.setattr(skills, "nav_for", lambda session, obs: grid)
    walked = []

    def walk(session, grid, points, *, through=False):
        walked.append((points, through))
        before, session.cur = session.cur, look(270.0, [*points[-1]])
        traps.observe(session, before, session.cur)
        return {"outcome": "arrived", "steps": 1, "frames": 15}

    monkeypatch.setattr(navguide, "_walk_points", walk)
    return walked


def test_she_leaves_by_the_shortest_way_and_not_for_ever(paths):
    s = stand(look(346.0), look(276.0))
    assert onward._off_it(s, {})["why"] == traps.WHY
    assert navguide.rejoin_path(s)["outcome"] == "arrived" and not traps.firing(s)
    points, through = paths[0]
    assert through and points[-1] == [1177.0, -2300.0, 270.0] and P.is_interior(s.cur)
    assert traps.leave(s) is None
    for n in range(traps.TRIES):  # what she wants in there is worth its price at last
        s.trap_memory.cost.clear()
        traps.observe(s, look(276.0), look(206.0))
        s.cur = look(206.0)
        assert traps.firing(s) is (n < traps.TRIES - 1)
        traps.leave(s)
    s.cur = look(206.0, [*SPOT])
    traps.observe(s, look(276.0), s.cur)
    assert not traps.firing(s)
    s.cur = look(140.0)  # two more of those would kill her (batch1_knight_149)
    traps.observe(s, look(206.0), s.cur)
    assert traps.firing(s)


def test_the_way_out_ends_as_far_outside_as_the_walk_may_end_short_of_it(paths):
    grid = skills.nav_for(None, None)
    grid.pts[1] = (1177.0, -2170.0, 270.0)  # 35 units outside of it: the walk is over 45 units before that
    s = stand(look(346.0), look(276.0))
    traps.leave(s)
    assert paths[0][0][-1] == [1177.0, -2300.0, 270.0]
