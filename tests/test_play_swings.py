"""AI-638: she runs through behind a blade that swings across the way, and not into it."""

import math
from types import SimpleNamespace

import pytest

from vibqa.play import hazards, swings
from vibqa.play.state.memory import world_memory

PIVOT, REF = [6442.0, 2095.0, 15488.0], "00070720"
U = (-0.905, 0.426)
WAY = [[6313, 1922, 15164], [6399, 2081, 15184], [6259, 2236, 15184], [6229, 2401, 15184]]
CODE = "begin onActivate\nset fTrapDamage to 20\nplaygroup forward 0\nend\n{}"


def _angle(frame, rest):
    """The real thing: a sweep, a rest at the side, and back."""
    turn = swings.SWEEP + rest
    n, t = divmod(frame, turn)
    return 0.70 * math.cos(math.pi * min(t, swings.SWEEP) / swings.SWEEP) * (1 if n % 2 == 0 else -1)


def _session():
    world = SimpleNamespace(hazards={
        REF: {"swings": True, "effect": "impact"}, "0000AAAA": {"effect": "impact"}})
    return SimpleNamespace(world=world)


def _obs(frame, pos, rest):
    a = _angle(frame, rest)
    mid = [PIVOT[0] + U[0] * 149 * math.sin(a), PIVOT[1] + U[1] * 149 * math.sin(a),
           PIVOT[2] - 149 * math.cos(a)]
    return {"mode": 1, "world_frame": frame, "pos": list(pos),
            "nearby": [{"ref": "0x" + REF, "pos": PIVOT, "mid": mid, "rad": 154.6}]}


def _run(start, rest, heed=True):
    """She runs along the way from its first corner. (whether it hit her, frames it took)"""
    s, frame, gone, pace = _session(), start, 0.0, 6.3
    path = [[6130, 1700, 15166], *WAY]
    size = sum(math.dist(a[:2], b[:2]) for a, b in zip(path, path[1:], strict=False))
    while gone < size - 40:
        pos = swings._along(path, gone)
        ahead = [p for p in path if p[1] > pos[1] + 5]
        hold = swings.pause(s, _obs(frame, pos, rest), ahead) if heed else 0
        for _ in range(hold or 10):
            frame += 1
            gone += 0 if hold else pace
            now = max(-1, min(1, _angle(frame, rest) / 0.70))
            a = swings.Blade(REF, PIVOT, U, 298.0, 0.70, math.acos(now))
            at = swings._along(path, gone)
            along, off = a.of(at)
            tip = 298 * math.sin(a.angle(0))
            if abs(off) < 40 and abs(along - tip) < 45:
                return True, frame - start
    return False, frame - start


@pytest.mark.parametrize("rest", [7, 127])  # the fast one and the slow one
def test_she_gets_past_whenever_she_comes(rest) -> None:
    starts = range(0, int(2 * (swings.SWEEP + rest)), 9)
    assert sum(_run(k, rest, heed=False)[0] for k in starts) >= 2  # what used to happen
    runs = [_run(k, rest) for k in starts]
    assert not any(hit for hit, _ in runs), [k for k, (hit, _) in zip(starts, runs, strict=True) if hit]
    assert max(took for _, took in runs) < 480


# ---- rows of them, each with its own beat (Vahtacen, where a step or a wait ends a little late) ----

def _row_of(y, frame, rest, begins):
    a = 0.70 if frame < begins else _angle(frame - begins, rest)
    return {"pos": [1024.0, y, -978.0], "a": a,
            "mid": [1024.0 + 149 * math.sin(a), y, -978.0 - 149 * math.cos(a)]}


LATE = (2, 1, 3, 2, 6, 2, 1, 4)  # frames until the next order is there, as recorded: she runs on meanwhile


def _step(hold, stop, turn):
    """(frames she runs, frames she stands) until the next look."""
    late = LATE[turn % len(LATE)]
    if stop:
        return round(stop[0] / stop[1]) + 1, 2 + late
    return (0, hold + 4 + late) if hold else (10 + late, 0)


def _through(come, gap, pace, aside=10.0, heed=True):
    """She runs past three: slow, one that swings when it likes, fast. (blows, frames it took, waits)"""
    beats = ((127, 0), (60, 37), (7, 91))
    s = SimpleNamespace(world=SimpleNamespace(hazards={f"0000000{i}": {"swings": True} for i in range(3)}))
    frame, y, blows, waits, down, turn = come, -5276.0, 0, [], False, come
    while y > -5576.0 - 2 * gap - 150 and frame - come < 4000:
        row = [_row_of(-5576.0 - i * gap, frame, *beat) for i, beat in enumerate(beats)]
        obs = {"mode": 1, "world_frame": frame, "pos": [1024.0 + aside, y, -1282.0], "nearby": [
            {"ref": f"0x0000000{i}", "pos": it["pos"], "mid": it["mid"]} for i, it in enumerate(row)]}
        way = [[1024.0 + aside, -6400.0, -1282.0]]
        hold = swings.pause(s, obs, way) if heed else 0
        if hold:
            waits.append(round(y))
        world_memory(s).strides.append(pace)
        run, stand = _step(hold, swings.halt(s, obs, way) if heed and not hold else None, turn)
        turn += 1
        for n in range(run + stand):
            frame += 1
            y -= pace if n < run else 0.0
            under = False
            for i, beat in enumerate(beats):
                it = _row_of(-5576.0 - i * gap, frame, *beat)
                ends = sorted(r * math.sin(it["a"]) for r in (190.0, 298.0))
                under |= abs(y - it["pos"][1]) < 25 and ends[0] - 55 < aside < ends[1] + 55
            blows += under and not down
            down = under
    return blows, frame - come, waits


@pytest.mark.parametrize("pace", [5.6, 7.4])
@pytest.mark.parametrize("gap", [96.0, 128.0])
def test_she_takes_a_row_of_them_one_by_one(gap, pace) -> None:
    beat = range(0, 480, 13)
    assert sum(_through(come, gap, pace, heed=False)[0] for come in beat) > 20
    runs = {come: _through(come, gap, pace) for come in beat}
    assert not {come: blows for come, (blows, _, _) in runs.items() if blows}
    assert max(took for _, took, _ in runs.values()) < 900
    assert all(abs(y + 5576 + i * gap) > 28 for _, _, waits in runs.values() for y in waits for i in range(3))


def test_an_old_look_does_not_tell_which_way_it_swings() -> None:
    s = SimpleNamespace(world=SimpleNamespace(hazards={"00014BDA": {"swings": True}}))

    def seen(frame, out, down):
        return {"mode": 1, "world_frame": frame, "pos": [1032.0, -5452.0, -1282.0], "nearby": [{
            "ref": "0x00014BDA", "pos": [1024.0, -5576.0, -978.0],
            "mid": [1024.0 + out, -5576.0, -978.0 - down]}]}

    way = [[1032.0, -6000.0, -1282.0]]
    swings.look(s, seen(7000856, 96.0, 115.0))  # as recorded: it hung at its side, and 47 frames later
    assert swings.pause(s, seen(7000903, 48.0, 142.0), way) == swings.STEP
    assert swings.pause(s, seen(7000915, 20.0, 148.0), way) > 0


def test_no_wait_far_from_it_or_when_the_way_leads_elsewhere() -> None:
    s = _session()
    assert swings.pause(s, _obs(60, [5880, 1493, 15189], 7), WAY) == 0
    assert swings.pause(s, _obs(70, [6317, 1930, 15166], 7), [[6100, 1700, 15166]]) == 0
    assert swings.pause(SimpleNamespace(world=None), _obs(60, [6317, 1930, 15166], 7), WAY) == 0


def test_the_game_data_tells_which_traps_swing() -> None:
    assert hazards.classify(CODE.format("playgroup backward 0")) == {"effect": "impact", "swings": True}
    assert hazards.classify(CODE.format("")) == {"effect": "impact"}


# ---- blades that fall across a walkway and are drawn up again (rt_shara_28) ----

BRIDGE, BAR = [4482.0, 2700.0, 15431.0], "0004BC70"
FLOOR, CYCLE = 15236.0, 600


def _height(frame, starts):
    """How far it hangs above its lowest point: at the top, down at once, up from the sixth second on."""
    t = frame - starts
    if t < 0:
        return 264.0
    t %= CYCLE
    return 264.0 * (1 - t / 40) if t < 40 else 0.0 if t < 360 else 264.0 * min(1.0, (t - 360) / 206)


BIG = {"swings": True, "name": "ARTrapBridgeBlade01", "size": 1.63}


def _cross(come, starts):
    """She runs along the walkway from 600 before it. (whether it was in her way, frames it took)"""
    s = SimpleNamespace(world=SimpleNamespace(hazards={BAR: BIG}))
    frame, x = come, BRIDGE[0] - 600.0
    while x < BRIDGE[0] + 200.0:
        up = _height(frame, starts)
        obs = {"mode": 1, "world_frame": frame, "pos": [x, BRIDGE[1], FLOOR], "nearby": [
            {"ref": "0x" + BAR, "pos": BRIDGE, "mid": [*BRIDGE[:2], BRIDGE[2] + 358.0 + up], "rad": 150.0}]}
        hold = swings.pause(s, obs, [[BRIDGE[0] + 900.0, BRIDGE[1], FLOOR]])
        for _ in range(hold or 10):
            frame += 1
            x += 0 if hold else 6.3
            if abs(x - BRIDGE[0]) < 30 and _height(frame, starts) < 125:
                return True, frame - come
        if frame - come > 3000:
            return False, 3000
    return False, frame - come


def test_she_waits_for_a_fallen_blade_to_be_drawn_up():
    runs = {come: _cross(come, 0) for come in range(0, CYCLE, 23)}
    assert not [come for come, (hit, _) in runs.items() if hit]
    assert max(took for _, took in runs.values()) < 2 * CYCLE


def test_one_that_does_not_run_yet_does_not_keep_her_long():
    hit, took = _cross(0, 10**6)
    assert not hit and took < 250


# The two in the corridor of Fanacas, as batch1_good_216 met them: where each one hangs, and when it falls.
PAIR = {"0004F3BF": (-448.0, 60), "0004F3BE": (-576.0, 177)}
TURN = 601


def _middle(frame, falls):
    """As recorded: how far the middle is above its point. 381 at the top, 219 when it is down."""
    t = (frame - falls) % TURN
    return 381 - 162 * t / 40 if t < 40 else 219.0 if t < 370 else min(381.0, 219 + 162 * (t - 370) / 190)


def _walk_the_corridor(come, south, gap=128.0):
    """(how often she was hit, frames it took, where she waited)"""
    at = {ref: (y if ref != "0004F3BE" else -448.0 - gap, falls) for ref, (y, falls) in PAIR.items()}
    s = SimpleNamespace(world=SimpleNamespace(hazards={ref: {
        "swings": True, "name": "ARTrapBridgeBlade01", "turn": math.pi / 2} for ref in at}))
    (y, end), frame, hits, waits = (-150.0, -900.0) if south else (-900.0, -150.0), come, 0, set()
    while (y > end if south else y < end) and frame - come < 6000:
        obs = {"mode": 1, "world_frame": frame, "pos": [3123.0, y, -105.0], "nearby": [
            {"ref": "0x" + ref, "pos": [3136.0, spot, 0.0], "mid": [3136.0, spot, _middle(frame, falls)]}
            for ref, (spot, falls) in at.items()]}
        way = [[3123.0, end - 300.0 if south else end + 300.0, -105.0]]
        hold = swings.pause(s, obs, way)
        if hold:
            waits.add(round(y))
        world_memory(s).strides.append(6.3)
        run, stand = _step(hold, None if hold else swings.halt(s, obs, way), frame)
        for n in range(run + stand):
            frame += 1
            y += 0.0 if n >= run else -6.3 if south else 6.3
            hits += any(abs(y - spot) < 36 and _middle(frame, falls) < 353 for spot, falls in at.values())
    return hits, frame - come, waits


@pytest.mark.parametrize("gap", [128.0, 96.0])
@pytest.mark.parametrize("south", [True, False])
def test_she_waits_between_two_blades_and_below_none(south, gap):
    runs = {come: _walk_the_corridor(come, south, gap) for come in range(0, TURN, 29)}
    assert not {come: hits for come, (hits, _, _) in runs.items() if hits}
    assert max(took for _, took, _ in runs.values()) < 3 * TURN
    assert all(min(abs(y + 448), abs(y + 448 + gap)) > 36 for _, _, waits in runs.values() for y in waits)


def test_who_stands_below_a_blade_stands_in_its_area():
    hit = {"swings": True, "name": "ARTrapBridgeBlade01", "turn": math.pi / 2}
    spot = swings.area(hit, [3136.0, -448.0, 0.0])
    inside = {y: spot.crossed([3123.0, y, -105.0], [3123.0, y, -105.0])
              for y in (-418.0, -479.0, -512.0, -380.0)}
    assert inside == {-418.0: True, -479.0: True, -512.0: False, -380.0: False}
    assert swings.area({"swings": True, "name": "XPTrapPendulum"}, [0.0, 0.0, 0.0]) is None


def test_a_blade_over_another_walkway_is_none_of_her_business():
    s = SimpleNamespace(world=SimpleNamespace(hazards={BAR: BIG}))
    obs = {"mode": 1, "world_frame": 50, "pos": [BRIDGE[0] - 100, BRIDGE[1] + 300, FLOOR], "nearby": [
        {"ref": "0x" + BAR, "pos": BRIDGE, "mid": [*BRIDGE[:2], BRIDGE[2] + 358.0], "rad": 150.0}]}
    assert swings.pause(s, obs, [[BRIDGE[0] + 900.0, BRIDGE[1] + 300, FLOOR]]) == 0


# ---- rocks that come down when somebody steps below them (rt_shara_31) ----

ROCKS, HEAP = [5988.0, 1607.0, 15462.0], "0007137E"
UNDER_IT = [[4693, 660, 15157], [5824, 1454, 15200], [5956, 1548, 15166], [6050, 1617, 15166],
            [6313, 1922, 15164]]


def _rocks(frame):
    """As recorded: 300 above their point, down in 65 frames."""
    return 299.0 - 509.0 * min(1.0, max(0, frame) / 65) ** 2


def test_she_stops_when_rocks_begin_to_fall_and_goes_on_when_they_lie():
    s = SimpleNamespace(world=SimpleNamespace(hazards={HEAP: {"effect": "impact", "name": "CTrapCaveIn01"}}))
    gone, frame, began, near = 1200.0, 0, None, []
    size = sum(math.dist(a[:2], b[:2]) for a, b in zip(UNDER_IT, UNDER_IT[1:], strict=False))
    while gone < size - 30 and frame < 2000:
        pos = swings._along(UNDER_IT, gone)
        if began is None and math.dist(pos[:2], ROCKS[:2]) < 260:
            began = frame  # her step sets it off
        up = _rocks(frame - began) if began is not None else 299.0
        obs = {"mode": 1, "world_frame": frame, "pos": pos, "nearby": [
            {"ref": "0x" + HEAP, "pos": ROCKS, "mid": [5996.0, 1624.0, ROCKS[2] + up], "rad": 247.5}]}
        hold = swings.pause(s, obs, [p for p in UNDER_IT if p[0] > pos[0] + 5])
        if began is not None and frame - began < 75:
            near.append(math.dist(pos[:2], ROCKS[:2]))
        frame += hold or 11
        gone += 0 if hold else 11 * 6.0
    assert min(near) > 110 and frame < 500  # not below them while they fall, and then on her way


def test_rocks_that_hang_beside_the_place_they_were_put_at():
    """rt_shara_35: turned round, they hang 300 units from it, over the walkway."""
    s = SimpleNamespace(world=SimpleNamespace(hazards={HEAP: {"effect": "impact", "name": "CTrapCaveIn01"}}))
    held = []
    for frame, x, up in ((3507, 3399, 16234), (3518, 3343, 16190), (3529, 3300, 16129), (3584, 3100, 15496)):
        obs = {"mode": 1, "world_frame": frame, "pos": [x, 4598, 15260], "nearby": [
            {"ref": "0x" + HEAP, "pos": [3149, 4908, 16257], "mid": [3164, 4608, up], "rad": 247.5}]}
        held.append(swings.pause(s, obs, [[2900, 4600, 15239]]))
    assert not held[0] and held[1] and held[2] and not held[3]  # and out from under them


def test_a_mace_that_hangs_still_does_not_stop_her():
    mace = {"effect": "impact", "name": "CTrapSwingMaceShort01"}
    s = SimpleNamespace(world=SimpleNamespace(hazards={HEAP: mace}))
    for frame in range(0, 200, 11):
        obs = {"mode": 1, "world_frame": frame, "pos": [5824, 1454, 15200], "nearby": [
            {"ref": "0x" + HEAP, "pos": ROCKS, "mid": [5996.0, 1624.0, 15400.0], "rad": 60.0}]}
        assert swings.pause(s, obs, [[5956, 1548, 15166], [6050, 1617, 15166]]) == 0


def test_below_them_she_goes_back_the_way_she_came():
    """batch1_knight_041 stopped 150 units from the middle of a heap 250 wide, and died there (AI-815)."""
    s = SimpleNamespace(world=SimpleNamespace(hazards={HEAP: {"effect": "impact", "name": "CTrapCaveIn01"}}))
    came = [(78168, 5533, 1366, 15762), (78179, 5624, 1376, 15762), (78192, 5697, 1399, 15762),
            (78203, 5763, 1424, 15762), (78214, 5839, 1464, 15754), (78221, 5874, 1482, 15740)]
    held = []
    for frame, x, y, up in came:
        obs = {"mode": 1, "world_frame": frame, "pos": [x, y, 15190.0], "nearby": [
            {"ref": "0x" + HEAP, "pos": ROCKS, "mid": [5997.0, 1624.0, up], "rad": 247.5}]}
        held.append((swings.pause(s, obs, [[5956, 1548, 15166], [6050, 1617, 15166]]), s._swing_back))
    assert not any(hold for hold, _ in held[:4])
    hold, back = held[4]
    assert hold and math.dist(back[:2], [5997.0, 1624.0]) >= 347.5 and back[0] == 5697
    obs = {**obs, "world_frame": 78228, "pos": back}  # and there she waits
    obs["nearby"][0]["mid"] = [5997.0, 1624.0, 15719.0]
    assert swings.pause(s, obs, [[5956, 1548, 15166], [6050, 1617, 15166]]) and s._swing_back is None
