"""Ground that hurts: she walks back out of it instead of being stopped in it (AI-501)."""

from types import SimpleNamespace

import pytest

from vibqa.play import hurting, navguide, onward, trip

CELL = "0x00033C06"


def look(y, hp, **more):
    return {"mode": 1, "cell_id": CELL, "pos": [0.0, float(y), 0.0], "hp": hp, "nearby": [], "frames_run": 15,
            "possessions": {"max_hp": 267.0}, "active_quest": "1", "active_quest_stage": 10, **more}


def walk(*looks, **more):
    """A session after these looks, as `session.deliver` reports them."""
    s = SimpleNamespace(cur=looks[0], seq=0, new_game=True, driver=SimpleNamespace(name="codex-cli"), **more)
    for frame, obs in enumerate(looks):
        before, s.cur = s.cur, {"world_frame": frame, **obs}
        navguide.note_trail(s, obs)
        hurting.observe(s, before, obs)
    return s


# shara_after_066, seq 1846 to 1852: y and health at each look of the walk into the barrier.
WARD = [look(1630, 267.0), look(1730, 267.0), look(1815, 264.0), look(1899, 258.3), look(1984, 252.3),
        look(2065, 246.3), look(2146, 240.7)]


def test_the_barrier_is_seen_at_the_second_look_and_left_at_a_tenth_of_her_health():
    assert not hurting.burning(walk(*WARD[:3]))
    burn = hurting.burning(walk(*WARD[:4]))
    assert burn["safe"] == [0.0, 1730.0, 0.0] and burn["looks"] == 2
    assert not hurting.turn_back(walk(*WARD))  # 26 of 267: a strip of it is crossed for that
    deeper = walk(*WARD, look(2214, 235.0))
    assert hurting.turn_back(deeper)["lost"] == 32.0
    deeper._hurting = [{"cell": CELL, "safe": [0.0, 1720.0, 0.0], "times": 1}]
    assert not hurting.turn_back(deeper)  # she has asked for it again: up to a quarter
    deeper._hurting[0]["times"] = 2
    assert hurting.turn_back(deeper) and hurting.turn_back(walk(*WARD[:4], _hurting=deeper._hurting))


@pytest.mark.parametrize("more", [
    {"nearby": [{"ref": "0x00000099", "base": "0x1", "ft": 36, "hostile": 1, "dead": 0,
                 "pos": [0.0, 2100.0, 0.0]}]},
    {"body": {"underwater": 1}},
    {"possessions": {"max_hp": 267.0, "effects": [
        {"code": "FIDG", "active": True, "magnitude": -20, "state": "timed", "remaining_s": 3.0}]}},
])
def test_a_loss_with_another_cause_is_not_the_ground(more):
    assert not hurting.burning(walk(*[{**obs, **more} for obs in WARD]))


def test_flames_of_a_fight_that_is_over_are_not_the_ground():
    """rt_life_43 beat Kathutet and burned on for 15 seconds, one health a second. Three times it was led back
    off that ground."""
    def burns(*left):
        return {"possessions": {"max_hp": 267.0, "effects": [
            {"code": "FIDG", "active": True, "magnitude": -1, "remaining_s": s} for s in left]}}

    slow = [{**look(1700 + 80 * k, 235.0 - 0.5 * k, frames_run=29), **burns(9.0 - k)} for k in range(5)]
    assert not hurting.burning(walk(*slow))
    assert not hurting.burning(walk(*slow, {**look(2100, 232.5, frames_run=29), **burns()}))  # it just ended
    # The barrier takes far more than that.
    assert hurting.burning(walk(*[{**obs, **burns(5.0)} for obs in WARD]))


def test_blows_and_darts_are_not_the_ground():
    assert not hurting.burning(walk(look(0, 267.0), look(80, 222.0), look(160, 177.0)))  # 45 each
    assert not hurting.burning(walk(look(0, 267.0), look(80, 266.0), look(160, 246.0), look(240, 245.0)))
    assert not hurting.burning(walk(look(0, 267.0), look(80, 264.0), look(160, 264.0), look(240, 261.0)))


def _steps(s, monkeypatch, calls):
    def step(tf, kind):
        calls.append(kind)
        s.cur = {**s.cur, "frames_run": tf.frames}
        return s.cur

    s.step = step
    monkeypatch.setattr(navguide, "_walk_points", lambda session, grid, wps, through: calls.append(wps) or {
        "outcome": "arrived", "steps": len(wps), "frames": 60})


def test_she_goes_back_along_her_own_way_and_catches_her_breath(monkeypatch):
    s, calls = walk(look(1500, 267.0), look(1560, 267.0), *WARD, look(2214, 235.0)), []
    _steps(s, monkeypatch, calls)
    seen = dict(s._burn)
    out = hurting.back(s, seen)
    assert [p[1] for p in calls[0]] == [2146.0, 2065.0, 1984.0, 1899.0, 1815.0, 1730.0, 1630.0, 1560.0]
    assert out["outcome"] == "arrived" and out["ground_hurts"]["hp_lost"] == 32
    assert hurting.ONCE in out["hint"]
    s._burn = None  # out of it
    out = hurting.back(s, seen)
    assert calls[-3:] == ["breather"] * 3 and out["frames"] == 60 + hurting.BREATH
    assert s._hurting == [{"cell": CELL, "safe": [0.0, 1730.0, 0.0], "times": 2}]
    assert hurting.TWICE in out["hint"]


def test_nobody_is_asked_while_the_ground_hurts():
    s = walk(*WARD, look(2214, 235.0), _onward={"to": {"query": "Shrine"}}, _onward_told={}, survey=[],
             names_index=None)
    ended = {"mode": "game", "last": {"result": {"outcome": "hp_drop"}}}
    assert onward.decide(s, ended, "")[0]["action"] == {"type": "rejoin_path"} and s._onward is None
    # A shallow way in: she is out of it as well once the walk is over, unless this was the place.
    s = walk(*WARD[:5], _onward=None, _onward_told={}, survey=[], names_index=None)
    assert onward.decide(s, ended, "")[0]["action"] == {"type": "rejoin_path"}
    assert onward._off_it(s, {"last": {"result": {"outcome": "arrived"}}}) is None


def test_a_walk_ends_there(monkeypatch):
    s = walk(*WARD, look(2214, 235.0))
    s._trip = SimpleNamespace(fit=lambda obs, share: True)
    monkeypatch.setattr(trip, "coming", lambda session, obs, walking: None)
    assert trip.heed(s, s.cur) == {"outcome": "ground_hurts"}


def test_a_trip_does_not_go_on_through_it():
    """ward_lab_2 went on after eleven hits, one step each, because a trap lay near: the barrier itself."""
    s = walk(*WARD, look(2214, 235.0), hp=267.0)
    journey = trip._Trip(s, lambda: [0.0, 3000.0, 0.0], None)
    journey.hp0 = 267.0
    leg = {"outcome": "hp_drop", "frames": 15}
    assert not journey.goes_on(leg)
    s._hurting = [{"cell": CELL, "safe": [0.0, 1730.0, 0.0], "times": 1}]
    s.cur["nearby"] = [{"ref": "0x00000099", "base": "0x1", "ft": 36, "hostile": 0, "hostile_game": 1,
                        "dead": 0, "pos": [0.0, 2300.0, 0.0]}]
    assert journey.goes_on(leg)  # asked again, with something about that explains a hit


def test_ground_that_she_has_crossed_is_no_barrier():
    """onward_try_053 ran down over a landing between two dart traps, and was led back from it four times."""
    down = [look(2790, 255.0), look(2777, 255.0), look(2706, 248.5), look(2621, 235.1),
            look(2595, 232.0), look(2520, 232.0)]
    s = walk(*[{**o, "possessions": {"max_hp": 255.0}} for o in down])
    assert s._hurting == [{"cell": CELL, "safe": [0.0, 2777.0, 0.0], "times": 0, "crossed": 23}]
    # The way back up: the step holds her in the darts.
    up = (2600, 255.0), (2671, 248.0), (2678, 240.0), (2678, 232.0), (2678, 223.0), (2678, 214.0)
    for frame, (y, hp) in enumerate(up, 10):
        before, s.cur = s.cur, {**look(y, hp, world_frame=frame), "possessions": {"max_hp": 255.0}}
        hurting.observe(s, before, s.cur)
        assert hurting.passing(s) is (hp < 255.0) and not hurting.turn_back(s)
    before, s.cur = s.cur, {**look(2678, 190.0, world_frame=20), "possessions": {"max_hp": 255.0}}
    hurting.observe(s, before, s.cur)
    assert hurting.turn_back(s) and not hurting.passing(s)  # a quarter of her health


@pytest.mark.parametrize(("frames", "looks"), [(68, 2), (15, 0)])
def test_a_long_look_into_it_may_cost_more(frames, looks):
    """vanilla_new_evil_066, seq 9324 to 9326, in the gas of Fort Farragut. In a short look it is a blow."""
    full = {"possessions": {"max_hp": 289.0}}
    gas = [{**look(1070, 288.6), **full}, {**look(1081, 288.6), **full},
           {**look(1141, 280.9, frames_run=13), **full}, {**look(1187, 228.8, frames_run=frames), **full}]
    burn = hurting.turn_back(walk(*gas))
    assert (burn["looks"] if burn else 0) == looks


def test_who_turned_back_has_not_crossed_it():
    s = walk(*WARD, look(2000, 235.0), look(1850, 229.0), look(1700, 229.0))
    assert not s.__dict__.get("_hurting") and not hurting.passing(s)
    assert not hurting.passing(walk(*WARD))  # nobody knows it yet: a walk ends at the first hits


CRAB = {"nearby": [{"ref": "0x00000099", "base": "0x1", "ft": 36, "hostile": 1, "dead": 0,
                    "pos": [0.0, 2100.0, 0.0]}]}


def test_she_goes_back_to_where_it_did_not_hurt_and_not_to_where_the_fight_ended():
    """batch1_good_219 fought a crab in the gas of Vindasel, and was led to and fro in it afterwards."""
    fight = [look(1815, 264.0, **CRAB), look(1899, 258.3, **CRAB), look(1984, 252.3, **CRAB)]
    burn = hurting.burning(walk(*WARD[:2], *fight, *WARD[5:]))
    assert burn["safe"] == [0.0, 1730.0, 0.0] and burn["lost"] == pytest.approx(11.6)


def test_a_second_look_at_the_same_moment_says_nothing():
    s = walk(*WARD[:4])
    before, again = s.cur, dict(s.cur)
    hurting.observe(s, before, again)
    assert hurting.burning(s)["safe"] == [0.0, 1730.0, 0.0]


def test_who_knows_no_place_without_it_goes_on(monkeypatch):
    """batch1_good_220 was loaded in the same gas. There is nothing to go back to, and no walk ends there."""
    s = walk(*WARD[2:], look(2214, 235.0), look(2300, 220.0), look(2400, 200.0))
    assert not hurting.burning(s) and not hurting.turn_back(s) and hurting.passing(s)
