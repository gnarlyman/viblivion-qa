"""AI-364: an enemy without a way to us, or after someone else, is no part of a fight."""

from types import SimpleNamespace

import pytest

from vibqa.play import attackers, reach, skills, trip
from vibqa.play import protocol as P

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
    down = _obs(1300, can=1, pos=(0.0, 700.0, 500.0))
    reach.observe(s, down)
    assert skills._hostiles(down, 1500.0) and reach.refusal(down, "FF00186E") is None
    again = _obs(1310)
    reach.observe(s, again)
    assert skills._hostiles(again, 1500.0)  # the two seconds start over


@pytest.mark.parametrize(("way", "cflags", "counts"), [
    ([], 0, True),  # straight there
    ([[200.0, 450.0, 375.0]], 0, True),
    ([[3000.0, 450.0, 375.0]], 0, False),  # a long way round
    (None, 0, False),  # the Scamp on its ledge
    ([], 1, False),  # under the open sky
])
def test_where_no_path_leads_the_floor_of_the_room_tells(monkeypatch, way, cflags, counts):
    """vanilla_new_good_056 was told that no way leads to Mankar Camoran, and ran at him (AI-1199)."""
    from vibqa.play import footing

    looked = []
    monkeypatch.setattr(skills, "nav_for", lambda *_: SimpleNamespace(anchored_route=lambda *_: []))
    monkeypatch.setattr(P, "is_interior", lambda obs: not cflags)
    monkeypatch.setattr(footing, "over_floor", lambda *a: looked.append(a[2]) or way)
    s = SimpleNamespace()
    for frame in range(1000, 1000 + 4 * reach.SETTLE, 60):
        obs = _obs(frame)
        reach.observe(s, obs)
    assert (reach.away(obs, FOE) is None) is counts
    assert len(looked) == (0 if cflags else 1)  # nobody has moved: one look is enough


def test_who_waits_behind_the_wall_ends_no_walk(monkeypatch):
    """Vahtacen Lorsel: a Gloom Wraith in a niche 150 units from the way (AI-1285)."""
    monkeypatch.setattr(reach, "_mapped", lambda *_: True)  # our map shows a path to it

    def look(frame, **more):
        s.cur = obs = _obs(frame, **{"pos": (150.0, 0.0, 0.0), "los": 0, **more})
        reach.observe(s, obs)
        return reach.away(obs, FOE), trip.coming(s, obs)

    s = SimpleNamespace()
    for frame in range(1000, 1000 + reach.ROOTED, 60):
        assert look(frame) == (None, P.fmt_id(P.parse_hex_id(FOE)))
    assert look(1000 + reach.ROOTED) == (reach.NO_WAY, None)
    for other in ({"los": 1}, {"can": 1}, {"pos": (80.0, 0.0, 0.0)}):  # it sees her, has a way, or sets out
        assert look(1700 + reach.ROOTED, **other)[0] is None
        for frame in range(1760 + reach.ROOTED, 1760 + 2 * reach.ROOTED + 60, 60):
            look(frame)
        assert look(1760 + 2 * reach.ROOTED)[0] == reach.NO_WAY


def test_a_flag_that_comes_and_goes_is_no_way(monkeypatch):
    # batch1_good_216: a Vampire Sorcerer behind a gate in Fanacas, 46 times within a quarter of an hour.
    s = SimpleNamespace()
    for frame in (1000, 1000 + reach.SETTLE):
        reach.observe(s, _obs(frame))
    for frame in range(1150, 2000, 50):
        obs = _obs(frame, can=frame // 150 % 2, pos=(frame % 100, 900.0, 750.0))
        reach.observe(s, obs)
        assert reach.away(obs, "FF00186E") == reach.NO_WAY
    step = 0
    while not skills._hostiles(obs := _obs(2000 + step, can=1, pos=(0.0, 900.0 - step, 750.0)), 1500.0) or (
            obs["nearby"][0].get("away") or not step):
        reach.observe(s, obs)
        if not obs["nearby"][0].get("away"):
            break
        step += 6
    assert step < 120  # it comes: that is no flicker
    monkeypatch.setattr(reach, "_mapped", lambda *_: True)
    s = SimpleNamespace()
    monkeypatch.setattr(reach, "_mapped", lambda *_: False)
    for frame in (1000, 1000 + reach.SETTLE):
        reach.observe(s, _obs(frame))
    monkeypatch.setattr(reach, "_mapped", lambda *_: True)  # she went to where a way leads to it
    there = _obs(1200, can=1)
    reach.observe(s, there)
    assert skills._hostiles(there, 1500.0)


def test_one_shut_away_does_not_end_every_walk_past_its_door(monkeypatch):
    """AI-674: a Skeleton in a secret room saw her for a moment on each pass, and forgot her again."""
    monkeypatch.setattr(reach.levers, "barred", lambda s, spot: "a hidden door")
    s = SimpleNamespace(cur=_obs(990))
    first = _obs(1000)
    reach.observe(s, first)
    assert reach.away(first, "FF00186E") == reach.NO_WAY and not skills._hostiles(first, 1500.0)
    beside = _obs(1010, pos=(0.0, 200.0, 0.0))  # whatever the map says: it stands before her
    reach.observe(s, beside)
    assert skills._hostiles(beside, 1500.0)


@pytest.mark.parametrize(("frame", "pos", "counts"), [
    (1500, (0.0, 900.0, 750.0), False), (1500, (0.0, 500.0, 750.0), True),  # it has come nearer
    (1200 + reach.KEPT, (0.0, 900.0, 750.0), True)])  # too long ago
def test_that_it_had_no_way_is_remembered_when_it_loses_sight_of_her(frame, pos, counts):
    s = SimpleNamespace()
    for obs in (_obs(1000), _obs(1000 + reach.SETTLE), _obs(1130, hostile=0)):
        reach.observe(s, obs)
    again = _obs(frame, pos=pos)
    reach.observe(s, again)
    assert bool(skills._hostiles(again, 1500.0)) == counts


@pytest.mark.parametrize("way, door, counts", [
    ([[400.0, 400.0, 0.0], [0.0, 800.0, 0.0]], None, True),  # around a pillar
    ([[2000.0, 400.0, 0.0], [0.0, 800.0, 0.0]], None, False),  # through half the cave
    ([[400.0, 400.0, 0.0], [0.0, 800.0, 0.0]], [390.0, 410.0, 50.0], False),  # a shut gate is in the way
    ([], None, False)])
def test_our_map_of_paths_knows_a_way_whatever_the_flag_says(way, door, counts):
    # shara_after_059: a goblin shaman on the same floor, 779 units off, given up as out of reach.
    grid = SimpleNamespace(anchored_route=lambda start, goal: way)
    s = SimpleNamespace(nav=grid)
    for frame in (1000, 1000 + reach.SETTLE):
        obs = _obs(frame, pos=(0.0, 800.0, 0.0))
        if door:
            obs["nearby"].append(dict(ref="0x99", ft=24, open_state=3, pos=door, mid=door))
        reach.observe(s, obs)
    assert bool(skills._hostiles(obs, 1500.0)) is counts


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


def test_a_deer_on_the_list_of_enemies_does_not_end_a_walk():
    # onward_try_003, turns 3518 and 3523: hostile for one look each, 200 units off, without a combat package.
    deer = {"ref": "0xFF000921", "base": "0x00031550", "ft": 36, "pos": [200.0, 0.0, 0.0], "dead": 0,
            "hostile": 1, "hp": 12.0, "mp": 0.0, "act": -1}
    obs = {"world_frame": 45603, "pos": [0.0, 0.0, 0.0], "mode": 1, "nearby": [deer]}
    s = SimpleNamespace(cur=obs)
    assert trip.coming(s, obs, walking=True) == "FF000921"
    reach.observe(s, obs)
    assert trip.coming(s, obs, walking=True) is None and not skills._hostiles(obs, 1500.0)
    assert deer["calm"] == 1 and reach.refusal(obs, "FF000921") is None  # she may still hunt it
    wolf = {**deer, "hostile": 1, "los": 0, "can_reach": 1, "after": "0x00000014"}
    wolf.pop("calm")
    obs["nearby"] = [wolf]
    reach.observe(s, obs)
    assert trip.coming(s, obs, walking=True) == "FF000921"


def _stand(s, start, frames, pos=(0.0, 100.0, 611.0), **more):
    for frame in range(start, start + frames + 1, 10):
        obs = _obs(frame, **{"can": 1, "los": 0, "pos": pos, "hp": 80.0, **more})
        reach.observe(s, obs)
    return obs


def test_an_enemy_and_we_who_get_no_nearer_part_after_eight_seconds():
    # shara_kv_set2: 45 s behind the shield, an enemy 611 above and out of sight, its `can_reach` at yes.
    s = SimpleNamespace()
    assert not reach.away(_stand(s, 1000, reach.STAND_OFF - 10), "FF00186E")
    obs = _stand(s, 1000 + reach.STAND_OFF, 0)
    assert reach.away(obs, "FF00186E") == reach.STANDS_OFF and not skills._hostiles(obs, 1500.0)
    assert "keep moving" in reach.refusal(obs, "FF00186E")["hint"]
    assert P.nearby_raw(obs)[0]["away"] in P.AWAY
    # Walking on below it does not bring it back. Its own steps do.
    below = _stand(s, 1490, 100, pos=(0.0, 0.0, 420.0))
    assert not reach.away(below, "FF00186E")
    s = SimpleNamespace()
    _stand(s, 1000, reach.STAND_OFF)
    us = _obs(1490, can=1, los=0, pos=(0.0, 100.0, 611.0), hp=80.0)
    us["pos"] = [0.0, 0.0, 150.0]
    reach.observe(s, us)
    assert reach.away(us, "FF00186E") == reach.STANDS_OFF


@pytest.mark.parametrize("pos,more", [
    ((0.0, 700.0, 0.0), {}),  # on our level it can come at any time
    ((0.0, 700.0, 200.0), dict(los=1)),  # a little above: a ramp, a few steps
    ((0.0, 210.0, 205.0), {}), ((0.0, 100.0, 190.0), {})])  # near enough to matter
def test_on_our_level_or_near_it_stays_a_fight(pos, more):
    assert not reach.away(_stand(SimpleNamespace(), 1000, 3 * reach.STAND_OFF, pos=pos, **more), "FF00186E")


def test_one_right_above_her_is_left_until_it_comes_down():
    """rt_life_47: a Mud Crab on a rock, 240 above her: two fights of 45 seconds without a blow (AI-720)."""
    s = SimpleNamespace()
    above = _stand(s, 1000, reach.STAND_OFF, pos=(0.0, 40.0, 240.0))
    assert reach.away(above, "FF00186E") == reach.STANDS_OFF
    aside = _stand(s, 1490, 60, pos=(0.0, 260.0, 240.0))  # her way leads on from under it
    assert reach.away(aside, "FF00186E") == reach.STANDS_OFF
    assert not reach.away(_stand(s, 1560, 10, pos=(0.0, 230.0, 20.0)), "FF00186E")


def test_one_that_sees_us_from_high_up_is_left_too():
    # The user: "the enemy is hostile, sees us, wants to kill us but can't reach us, and we end up aiming at
    # the enemy from a distance". climb_a_3: 932 above, in sight on and off, `can_reach` at yes.
    obs = _stand(SimpleNamespace(), 1000, reach.STAND_OFF, pos=(0.0, 820.0, 932.0), los=1)
    assert reach.away(obs, "FF00186E") == reach.STANDS_OFF


def test_blows_that_land_keep_the_fight_going_and_our_own_wounds_do_not():
    s = SimpleNamespace()
    for i in range(6):
        obs = _stand(s, 1000 + 200 * i, 190, hp=80.0 - 5 * i)
        obs["hp"] = 200.0 - 10 * i
    assert not reach.away(obs, "FF00186E")
    assert reach.away(_stand(s, 2200, reach.STAND_OFF, hp=55.0), "FF00186E") == reach.STANDS_OFF


def test_time_in_a_menu_is_no_time_apart():
    s = SimpleNamespace()
    _stand(s, 1000, 60)
    for frame in range(1070, 1070 + 2 * reach.STAND_OFF, 60):
        obs = _obs(frame, can=1, los=0, pos=(0.0, 100.0, 611.0), hp=80.0)
        reach.observe(s, {**obs, "mode": 2})
    assert not reach.away(_stand(s, frame + 10, 0), "FF00186E")
    assert reach.away(_stand(s, frame + 20, reach.STAND_OFF), "FF00186E") == reach.STANDS_OFF


def test_an_unreachable_attacker_does_not_bar_the_way_until_it_can_come():
    s = SimpleNamespace()
    shot = _obs(1000, act=2, los=1, pos=(0.0, 400.0, 100.0), can=1)
    for obs in (shot, _obs(1100), _obs(1100 + reach.SETTLE)):
        reach.observe(s, obs)
        attackers.observe(s, obs)
    assert s._attackers["FF00186E"]["let_go"] and not attackers.outstanding(s)
    back = _obs(1400, can=1, pos=(0.0, 800.0, 600.0))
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


@pytest.mark.parametrize("nearest, counts", [(1200.0, False), (700.0, True)])
def test_one_that_paces_its_room_is_not_on_its_way(nearest, counts):
    """AI-877: a Dread Zombie behind the walls of Morimath walked up and down, and every second turn ended the
    walks of batch1_neutral_097. One that then comes on past the end of its beat is on its way."""
    s, seen = SimpleNamespace(), []
    for frame in range(1000, 1000 + 14 * reach.SETTLE, 10):
        beat = abs((frame - 1000) / reach.SETTLE % 4 - 2) / 2  # 1 at the far end, 0 at the near one
        near = nearest if frame >= 1000 + 8 * reach.SETTLE else 1200.0
        obs = _obs(frame, pos=(0.0, near + 440.0 * beat, 0.0))
        reach.observe(s, obs)
        if frame >= 1000 + 5 * reach.SETTLE:  # it has walked its beat once
            seen.append(obs["nearby"][0]["hostile"] == 1)
    assert any(seen) is counts


@pytest.mark.parametrize("gate, counts", [(True, False), (False, True)])
def test_a_way_through_a_gate_that_nobody_saw_open_is_none(monkeypatch, gate, counts):
    """AI-877: the map led to the zombie through three walls that only a plate opens."""
    route = SimpleNamespace(anchored_route=lambda a, b: [b])
    monkeypatch.setattr(skills, "nav_for", lambda session, obs: route)
    monkeypatch.setattr(reach.levers, "between", lambda session, foe, still=False: (gate, {}))
    s = SimpleNamespace(cur=_obs(990))
    for frame in (1000, 1000 + reach.SETTLE):
        obs = _obs(frame, pos=(0.0, 900.0, 0.0))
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


def _ambush(**baurus):
    """shara_after_012 t185: Raven Camoran at 2.4 of 75 health, 329 away, after Baurus."""
    obs = _obs(1000, can=1, after="0x00032A17", pos=(0.0, 329.0, 0.0), hp=2.4, hp_base=75.0)
    obs["nearby"].append(dict(dict(ref="0x00032A17", base="0x00023F2A", ft=35, pos=[60.0, 380.0, 0.0], dead=0,
                                   hostile=0, hp=17.8, hp_base=98.0, after=FOE), **baurus))
    return obs


def test_she_may_help_a_friendly_person_who_is_attacked():
    s, obs = SimpleNamespace(), _ambush()
    reach.observe(s, obs)
    reach.observe(s, obs)  # the same look twice changes nothing
    assert reach.away(obs, FOE) == reach.FRIEND and reach.refusal(obs, FOE) is None
    assert not skills._hostiles(obs, 1500.0)  # it still ends no walk
    raven = next(r for r in P.nearby_raw(obs) if r["ref"] == "FF00186E")
    assert raven["attacks"] == "00032A17"


@pytest.mark.parametrize("change", [
    dict(hostile=1, after="0x00000014"), dict(dead=1), dict(ref="0x00000099")])
def test_an_enemy_of_an_enemy_and_one_after_nobody_in_sight_are_left_alone(change):
    s, obs = SimpleNamespace(), _ambush(**change)
    reach.observe(s, obs)
    reach.observe(s, obs)
    assert reach.away(obs, FOE) == reach.OTHER and "someone else" in reach.refusal(obs, FOE)["hint"]


@pytest.mark.parametrize("stop, later, left", [
    (True, {}, True),  # hangs where it was knocked to
    (False, {}, False),  # near her, and nothing says that the ground ends on the way
    (True, {"can": 1}, False),  # it found a way up
    (True, {"hp": 60.0}, False),  # a blow landed after all
    (True, {"pos": (60.0, 40.0, -20.0)}, False),  # it came nearer by itself
])
def test_a_near_enemy_beyond_an_edge_is_left_while_it_hangs_there(stop, later, left):
    # fall_lab_7: 78 stops at the edge of a platform, over a Dremora in a gap 120 units below (AI-789).
    s = SimpleNamespace(seq=500)
    hangs = {"pos": (60.0, 65.0, -120.0), "hp": 104.6}
    reach.observe(s, _obs(1000, **hangs))
    if stop:
        s._edge_stop = 499
    now = _obs(1000 + reach.SETTLE, **hangs)
    reach.observe(s, now)
    assert bool(reach.away(now, "FF00186E")) is stop
    s.seq += 2 * reach.HELD_BACK  # she has long stepped back from the edge
    after = _obs(1010 + reach.SETTLE, **{**hangs, **later})
    reach.observe(s, after)
    assert bool(reach.away(after, "FF00186E")) is left


@pytest.mark.parametrize(("mapped", "pos", "counts"), [
    (False, (0.0, 900.0, 750.0), False), (True, (0.0, 900.0, 750.0), True),  # a stair leads up there
    (False, (0.0, 900.0, 50.0), True)])  # on her level: she may get there where no path is
def test_an_archer_on_the_wall_is_let_go_though_it_shoots_at_a_friend(monkeypatch, mapped, pos, counts):
    """AI-872: 20 attacks on four Dremora on the wall of Castle Kvatch, without a swing."""
    monkeypatch.setattr(reach.companions, "observe", lambda session, obs: {0x732D4})
    monkeypatch.setattr(reach, "_mapped", lambda session, obs, spot: mapped)
    s, obs = SimpleNamespace(), _obs(1000, can=1, after="0x000732D4", pos=pos)
    reach.observe(s, obs)
    assert bool(skills._hostiles(obs, 1500.0)) is counts
    assert (reach.refusal(obs, "FF00186E") is None) is counts


def test_the_locked_exit_beside_a_fight_is_not_between_the_two():
    """The places are those of the Arena: the exit in the wall, Brienne on one side of it, and the Yellow Team
    Champion 122 units off on the other."""
    exit_door = {"ref": "0x00091B75", "ft": 24, "pos": [2054.0, -611.0, 5381.0], "open_state": 3, "locked": 1}
    foe = {"ref": "0x0018AE59", "ft": 35, "pos": [2050.0, -576.0, 5305.0], "hp": 127.8, "hostile": 1,
           "dead": 0, "can_reach": 1, "after": "0x00000014"}
    obs = {"mode": 1, "cell_id": "0x1", "cflags": 1, "pos": [2169.0, -611.0, 5296.0], "hp": 280.0,
           "world_frame": 100, "nearby": [exit_door, foe]}
    for doors, away in ((set(), reach.BEHIND), ({"00091B75"}, None)):
        s = SimpleNamespace(cur=obs, _stash={"hours": 1.0}, names_index=SimpleNamespace(load_doors=doors))
        seen = {**obs, "nearby": [exit_door, dict(foe)]}
        reach.observe(s, seen)
        assert seen["nearby"][1].get("away") == away


def test_live_locked_door_bars_close_foe_without_beside_stamp_or_third_party_clear():
    """Enemy standing 100u behind a closed lock_level=100 door is behind_a_gate immediately, never stamps
    was_beside, and player HP loss caused by a separate hostile does not clear behind_bars."""
    s = SimpleNamespace(
        cur={"mode": 1, "cell_id": "0x01001E1A", "cflags": 1, "pos": [0.0, 0.0, 0.0], "hp": 200.0,
             "world_frame": 100, "nearby": []},
        _stash={"hours": 1.0},
    )
    gate_door = {"ref": "0x01001E1F", "ft": 24, "pos": [50.0, 0.0, 0.0], "open_state": 3,
                 "locked": 1, "lock_level": 100}
    behind_foe = {"ref": "0xFF0082AA", "ft": 36, "pos": [100.0, 0.0, 0.0], "hp": 120.0,
                  "hostile": 1, "dead": 0, "can_reach": 1, "after": "0x00000014"}
    other_foe = {"ref": "0xFF0082BB", "ft": 36, "pos": [-40.0, 0.0, 0.0], "hp": 100.0,
                 "hostile": 1, "dead": 0, "can_reach": 1, "after": "0x00000014"}
    obs1 = {"mode": 1, "cell_id": "0x01001E1A", "cflags": 1, "pos": [0.0, 0.0, 0.0], "hp": 200.0,
            "world_frame": 100, "nearby": [gate_door, behind_foe, other_foe]}
    reach.observe(s, obs1)
    assert behind_foe["away"] == reach.BEHIND and behind_foe["hostile"] == 0
    assert "FF0082AA" not in reach.combat_memory(s).was_beside
    # Separate hostile damages player while behind_foe is behind the locked gate: stays barred.
    behind_foe2 = {**behind_foe, "hostile": 1}
    behind_foe2.pop("away", None)
    obs2 = {**obs1, "hp": 150.0, "world_frame": 110, "nearby": [gate_door, behind_foe2, other_foe]}
    reach.observe(s, obs2)
    assert behind_foe2["away"] == reach.BEHIND and behind_foe2["hostile"] == 0
    # Once the gate opens, the foe is no longer barred.
    open_door = {**gate_door, "open_state": 1, "locked": 0}
    behind_foe3 = {**behind_foe, "hostile": 1}
    behind_foe3.pop("away", None)
    obs3 = {**obs1, "hp": 150.0, "world_frame": 120, "nearby": [open_door, behind_foe3, other_foe]}
    reach.observe(s, obs3)
    assert behind_foe3.get("away") is None and behind_foe3["hostile"] == 1
