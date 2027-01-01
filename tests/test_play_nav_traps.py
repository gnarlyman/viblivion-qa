"""A trap that fires for as long as somebody stands in its area is left before anything else is done there."""

from itertools import pairwise
from types import SimpleNamespace

import pytest

from vibqa.play import hazards, hurting, navguide, onward, skills, smashers, trip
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


def test_a_blade_that_comes_down_on_her_is_such_a_trap():
    # batch1_good_216 in Fanacas: she healed below one, and it took 52 to 92 health at each turn.
    def under(hp, y):
        obs = look(hp, [3123.0, y, -105.0])
        obs["nearby"].append(dict(ref="0x0004F3BF", base="0x0004BC70", ft=18, pos=[3136.0, -448.0, 0.0]))
        return obs

    def after(*looks):
        s = stand(*looks[:1])
        s.world.hazards["0004F3BF"] = dict(base="0004BC70", type="ACTI", name="ARTrapBridgeBlade01",
                                           effect="impact", swings=True, size=1.0, turn=1.5708)
        for obs in looks[1:]:
            before, s.cur = s.cur, obs
            traps.observe(s, before, obs)
        return s

    assert traps.firing(after(under(400.0, -418.0), under(328.0, -418.0)))
    assert not traps.firing(after(under(400.0, -418.0), under(328.0, -418.0), under(328.0, -512.0)))
    assert not traps.firing(after(under(400.0, -512.0), under(328.0, -512.0)))


# batch1_neutral_183 on the ledge of Fort Bulwark: even losses, as in a barrier.
LEDGE = [{**look(hp, [SPOT[0], SPOT[1] - 30.0 * n, SPOT[2]], foe=3000.0), "world_frame": n}
         for n, hp in enumerate((435.0, 411.0, 388.0, 363.0, 339.0, 316.0))]


def test_the_area_of_a_trap_is_no_barrier(monkeypatch):
    """It has an end on every side. She was led back from its middle, though the way ahead was shorter."""
    s = stand(LEDGE[0])
    monkeypatch.setattr(trip, "coming", lambda session, obs, walking: None)
    s._trip = SimpleNamespace(fit=lambda obs, share: obs["hp"] > 330.0, rooted=lambda obs: False,
                              breathless=False, busy=True)
    for before, s.cur in pairwise(LEDGE):
        traps.observe(s, before, s.cur)
        hurting.observe(s, before, s.cur)
        assert not hurting.burning(s) and hurting.passing(s)
    monkeypatch.setattr(traps, "_way", lambda session, areas, pos=None: [OUT])
    assert traps.firing(s)
    assert trip.heed(s, s.cur, 300.0, OUT) is None  # through, without a stop
    assert trip.heed(s, s.cur, 60.0, SPOT) is None  # to the handle, and out again
    assert trip.past(s, s.cur, {"ref": "0100144E", "effect": "impact"})  # each stop would cost more
    s.cur = {**s.cur, "hp": 120.0}
    assert trip.heed(s, s.cur, 300.0, SPOT) == {"outcome": "hp_drop"}  # she could not pay for the way back
    s.trap_areas = frozenset()  # nobody knows what hurts there
    s.trap_memory.struck = None
    unhurt = {**LEDGE[0], "world_frame": -1}
    for before, s.cur in pairwise([{**unhurt, "world_frame": -2}, unhurt, *LEDGE]):
        traps.observe(s, before, s.cur)
        hurting.observe(s, before, s.cur)
    assert hurting.burning(s) and trip.heed(s, s.cur) == {"outcome": hurting.NAME}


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
        traps.observe(s, look(336.0), look(306.0))
        s.cur, s.trap_memory.toll[AREA] = look(306.0), (200.0, 200)
        assert traps.firing(s) is (n < traps.TRIES - 1)
        traps.leave(s)
    s.cur = look(306.0, [*SPOT])
    traps.observe(s, look(336.0), s.cur)
    assert not traps.firing(s) and s.trap_memory.toll[AREA] == (230.0, 215)
    s.cur = look(140.0)  # the way out would take more (batch1_knight_149)
    assert traps.firing(s)


def test_the_way_out_ends_as_far_outside_as_the_walk_may_end_short_of_it(paths):
    grid = skills.nav_for(None, None)
    grid.pts[1] = (1177.0, -2170.0, 270.0)  # 35 units outside of it: the walk is over 45 units before that
    s = stand(look(346.0), look(276.0))
    traps.leave(s)
    assert paths[0][0][-1] == [1177.0, -2300.0, 270.0]


def test_what_she_came_for_is_used_before_she_leaves(paths, monkeypatch):
    """batch1_knight_187 and batch1_neutral_183 stood at the handle of the drawbridge and were led away."""
    s, row = stand(look(346.0), look(326.0)), {}
    monkeypatch.setattr(traps.levers, "row_note", lambda session, ref: row)
    s.cur["target"] = {"ref": "0x0100155F", "form_type": 18}
    assert traps.firing(s)  # it opens nothing
    row["opens"] = "Drawbridge"
    assert not traps.firing(s)
    row["used"] = True
    assert traps.firing(s)


def test_the_way_out_does_not_lead_over_a_raised_drawbridge(paths, monkeypatch):
    grid = skills.nav_for(None, None)
    bridge, walls, coming = "0100144A", set(), []
    monkeypatch.setattr(traps.levers, "_floor", lambda session: SimpleNamespace(
        pts=grid.pts, adj=grid.adj, of={1: bridge}))
    monkeypatch.setattr(traps.levers, "split", lambda grid: SimpleNamespace(walls=walls) if walls else None)
    monkeypatch.setattr(traps.levers, "coming_down", lambda session, gate: 300 if gate in coming else 0)
    s = stand(look(346.0), look(276.0))
    over, round_it = [1177.0, -2300.0, 270.0], [400.0, -1900.0, 270.0]
    assert traps._way(s, [traps.zones.read(ZONE)])[-1] == over
    walls.add(bridge)
    assert traps._way(s, [traps.zones.read(ZONE)])[-1] == round_it
    walls.clear()
    coming.append(bridge)  # its handle has been used, and it needs six seconds
    assert traps._way(s, [traps.zones.read(ZONE)])[-1] == round_it


# The spike pit 0004D476 of Vahtacen Lorsel: its cover fills the crossing but for a rim of 16 units.
PIT, COVER = "0004D476", "0004BC72"
RIM = -1255.0


def over(pos, hp=396.0):
    cover = dict(ref=f"0x{PIT}", base=f"0x{COVER}", ft=18, pos=[1024.0, -64.0, -1280.0])
    return look(hp, pos, nearby=[cover])


@pytest.fixture
def pit(monkeypatch):
    placed = SimpleNamespace(base=int(COVER, 16), pos=(1024.0, -64.0, -1280.0), cell=0x4B77B)
    mesh = r"Dungeons\AyleidRuins\Interior\Traps\ARTrapSpikePit01.NIF"
    rows = hazards.catalog({int(PIT, 16): placed}, {}, {int(COVER, 16): ("ARTrapSpikePit01", "ACTI", 5)},
                           {5: {"effect": "impact"}},
                           {int(PIT, 16): (mesh, 1.0, 0.0)})
    pts = [(1030.0, -368.0, RIM), (1024.0, -64.0, RIM), (1020.0, 250.0, RIM)]  # before it, on it, behind it
    grid = SimpleNamespace(pts=pts, adj=[[1], [0, 2], [1]], near=lambda x, y, r: sorted(
        (((p[0] - x) ** 2 + (p[1] - y) ** 2) ** 0.5, i) for i, p in enumerate(pts)))
    monkeypatch.setattr(skills, "nav_for", lambda session, obs: grid)
    s = SimpleNamespace(cur=over([1030.0, -247.0, RIM]), seq=0, new_game=True, trap_areas=frozenset(),
                        world=SimpleNamespace(hazards=rows), walked=[], waits=0)

    def walk(session, grid, points, *, through=False):
        session.walked.append(points[-1])
        return {"outcome": "arrived", "steps": 1, "frames": 15}

    def step(turn, kind):  # the cover comes up by 1.5 units a frame
        s.waits += 1
        x, y, z = s.cur["pos"]
        s.fell([x, y, min(z + 1.5 * turn.frames, RIM)])
        return s.cur

    def fell(pos, hp=337.0):
        before, s.cur = s.cur, over(pos, hp)
        traps.observe(s, before, s.cur)

    monkeypatch.setattr(navguide, "_walk_points", walk)
    s.step, s.fell = step, fell
    return s


def test_a_cover_that_sinks_is_known_as_the_area_it_has(pit):
    area = traps.zones.read(pit.world.hazards[PIT]["zone"])
    assert area.crossed((1019.0, 121.0, RIM), (1023.0, 10.0, RIM))  # both ways that she fell
    assert area.crossed((801.0, 111.0, RIM), (935.0, 119.0, RIM))
    assert not area.crossed((1030.0, -368.0, RIM), (700.0, -368.0, RIM))  # the passage before it
    assert not area.crossed((1024.0, -64.0, RIM + 400.0), (1024.0, 0.0, RIM + 400.0))  # the floor above


def test_she_waits_for_the_cover_to_rise_and_walks_off_it_on_the_far_side(pit):
    assert not traps.firing(pit)
    pit.fell([1028.0, -191.0, RIM - 55.0], 396.0)
    assert not traps.firing(pit)  # she may still run across
    pit.fell([1027.0, -135.0, -1430.0], 396.0)
    pit.fell([1027.0, -135.0, -1787.0])
    assert traps.firing(pit)  # before she heals, or stands about on it
    out = traps.leave(pit)
    assert out["outcome"] == "arrived" and pit.cur["pos"][2] == RIM and pit.waits > 5
    assert pit.walked == [[1020.0, 250.0, RIM]] and out["steps"] == pit.waits + 1


def test_a_cover_that_she_stands_on_is_left_when_it_has_sunk_once(pit):
    pit.fell([1027.0, -135.0, -1787.0])
    pit.fell([1027.0, -135.0, RIM])
    assert traps.firing(pit)  # ten seconds later it sinks again
    pit.fell([1020.0, 250.0, RIM])
    assert not traps.firing(pit)


def test_a_pit_that_never_rises_does_not_hold_her(pit, monkeypatch):
    pit.fell([1027.0, -135.0, -1787.0])
    pit.step = lambda turn, kind: pit.cur
    for _ in range(traps.TRIES):
        assert traps.leave(pit)["steps"] == traps.RISES + 1
    assert not traps.firing(pit)


def test_a_plate_has_one_price_and_back_is_no_cheaper_than_on(pit, monkeypatch):
    """AI-1212: every walk across it ended on it, and the next one stepped on it again."""
    far = [1020.0, 2250.0, RIM]
    pit.fell([1027.0, -135.0, -1787.0], 60.0)
    pit.fell([1027.0, -135.0, RIM], 60.0)
    assert not traps.paying(pit, 2400.0, far)  # by the step she could not pay for the way
    monkeypatch.setattr(smashers, "on", lambda session: object())
    assert traps.paying(pit, 2400.0, far)
