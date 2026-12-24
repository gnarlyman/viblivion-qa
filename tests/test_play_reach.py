"""AI-364: an enemy without a way to us, or after someone else, is no part of a fight."""

from types import SimpleNamespace

import pytest

from vibqa.play import attackers, reach, skills

FOE = "0xFF00186E"


def _obs(frame, *, can=0, after="0x00000014", pos=(0.0, 900.0, 750.0), **more):
    foe = dict(ref=FOE, base="0x0003E9CB", ft=36, pos=list(pos), dead=0, hostile=1,
               can_reach=can, after=after)
    return {"world_frame": frame, "pos": [0.0, 0.0, 0.0], "cell_id": "0x1", "hp": 219.0,
            "nearby": [dict(foe, **more)]}


def test_the_scamp_on_the_ledge_is_let_go_after_two_seconds_and_counts_again_with_a_way_down():
    # shara_kv_01: five attacks without a blow on a Scamp 750 above, then a stall at full health.
    s = SimpleNamespace()
    first = _obs(1000)
    reach.observe(s, first)
    assert skills._hostiles(first, 1500.0) and not reach.away(first, "FF00186E")
    later = _obs(1000 + reach.SETTLE)
    reach.observe(s, later)
    assert not skills._hostiles(later, 1500.0) and later["nearby"][0]["hostile_game"] == 1
    assert "no way between you" in reach.refusal(later, "FF00186E")["hint"]
    down = _obs(1300, can=1)
    reach.observe(s, down)
    assert skills._hostiles(down, 1500.0) and reach.refusal(down, "FF00186E") is None
    again = _obs(1310)
    reach.observe(s, again)
    assert skills._hostiles(again, 1500.0)  # the two seconds start over


@pytest.mark.parametrize("change,counts", [
    (dict(can=1, after="0x000ABCDE"), False),  # it fights a guard
    (dict(can=1, after="0x000ABCDE", pos=(0.0, 200.0, 0.0)), True),  # but right beside us
    (dict(can=0, pos=(0.0, 200.0, 0.0)), True), (dict(can=1), True)])
def test_who_counts(change, counts):
    s = SimpleNamespace(_no_way_since={"FF00186E": {"at": 0, "pos": None, "no_way": False, "track": []}})
    obs = _obs(1000, **change)
    reach.observe(s, obs)
    assert bool(skills._hostiles(obs, 1500.0)) is counts


def test_an_older_shim_changes_nothing():
    obs = _obs(1000)
    del obs["nearby"][0]["can_reach"]
    s = SimpleNamespace(_no_way_since={"FF00186E": {"at": 0, "pos": None, "no_way": False, "track": []}})
    reach.observe(s, obs)
    assert skills._hostiles(obs, 1500.0)


def test_an_unreachable_attacker_does_not_bar_the_way_until_it_can_come():
    s = SimpleNamespace()
    shot = _obs(1000, act=2, los=1, pos=(0.0, 400.0, 100.0), can=1)
    for obs in (shot, _obs(1100), _obs(1100 + reach.SETTLE)):
        reach.observe(s, obs)
        attackers.observe(s, obs)
    assert s._attackers["FF00186E"]["let_go"] and not attackers.outstanding(s)
    back = _obs(1400, can=1)
    reach.observe(s, back)
    attackers.observe(s, back)
    assert "FF00186E" in attackers.outstanding(s)


@pytest.mark.parametrize("state,counts", [(3, False), (2, True), (1, True), (None, False)])
def test_a_door_that_opens_gives_every_enemy_its_time_again(state, counts):
    """door_live_06: she opened the door between them, and it was still "no way between you"."""
    s = SimpleNamespace()
    door = dict(ref="0x00000D01", ft=24, pos=[0.0, 300.0, 0.0])
    for frame, now in ((1000, 3), (1000 + reach.SETTLE, 3), (1010 + reach.SETTLE, state)):
        obs = _obs(frame)
        obs["nearby"].append(dict(door, open_state=now))
        reach.observe(s, obs)
    assert bool(skills._hostiles(obs, 1500.0)) is counts


@pytest.mark.parametrize("step,counts", [(4.0, True), (0.0, False), (-4.0, False)])
def test_an_enemy_on_its_way_has_a_way_whatever_the_flag_says(step, counts):
    """rt_door_b2: a Clannfear ran 500 units at her with the game's flag still at "cannot reach"."""
    s = SimpleNamespace()
    for frame in range(1000, 1000 + 3 * reach.SETTLE, 10):
        obs = _obs(frame, pos=(0.0, 1900.0 - step * (frame - 1000), 0.0))
        reach.observe(s, obs)
    assert (obs["nearby"][0]["hostile"] == 1) is counts


def test_our_own_steps_are_not_the_enemy_coming():
    s = SimpleNamespace()
    for frame in range(1000, 1000 + 3 * reach.SETTLE, 10):
        obs = _obs(frame, pos=(0.0, 1900.0, 750.0))
        obs["pos"] = [0.0, 4.0 * (frame - 1000), 0.0]
        reach.observe(s, obs)
    assert obs["nearby"][0]["away"] == reach.NO_WAY


@pytest.mark.parametrize("height,counts", [(0.0, True), (250.0, False)])
def test_one_that_stood_beside_us_is_not_given_up_when_it_is_knocked_back(height, counts):
    """rt_door_d4: 110 units away, trading blows, with the flag at "cannot reach". Thrown back past 300, it
    was called unreachable. One that stands on a ledge over our heads proves nothing."""
    s = SimpleNamespace()
    for frame in range(1000, 1000 + 2 * reach.SETTLE, 10):
        reach.observe(s, _obs(frame, pos=(0.0, 110.0, height)))
    for frame in range(1240, 1240 + 2 * reach.SETTLE, 10):
        obs = _obs(frame, pos=(0.0, 400.0, height))
        reach.observe(s, obs)
    assert (obs["nearby"][0]["hostile"] == 1) is counts
    late = _obs(1240 + 2 * reach.PROVEN, pos=(0.0, 400.0, height))
    for frame in range(1240 + reach.PROVEN, 1240 + 2 * reach.PROVEN, 10):
        late = _obs(frame, pos=(0.0, 400.0, height))
        reach.observe(s, late)
    assert late["nearby"][0]["away"] == reach.NO_WAY


def test_one_that_has_just_set_out_is_not_given_up():
    """rt_door_e5: it noticed her, turned, and ran for the last half second of the two."""
    s = SimpleNamespace()
    for frame in range(1000, 1001 + reach.SETTLE, 10):
        ran = max(0, frame - 1000 - reach.SETTLE + 30)
        obs = _obs(frame, pos=(0.0, 900.0 - 4.0 * ran, 0.0))
        reach.observe(s, obs)
    assert obs["nearby"][0]["hostile"] == 1
