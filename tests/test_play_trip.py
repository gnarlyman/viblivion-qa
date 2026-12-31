"""AI-368 step 1: one request, one trip. The timer, a trap warning and an enemy that stays away end a leg."""

import math
from types import SimpleNamespace

import pytest

from vibqa.play import care, hazards, heels, loot, navgrid, prospects, reach, skills, trip, wayside
from vibqa.play import protocol as P

GOAL = [0.0, 6000.0, 0.0]
FOE = "0xFF00186E"


def _foe(pos, *, los=1, **more):
    return dict(ref=FOE, base="0x0003E9CB", ft=36, pos=list(pos), dead=0, hostile=1, hp=50.0, los=los,
                can_reach=1, after="0x00000014", **more)


class _Game:
    """She stands at `y` on the road to GOAL. Each leg is a script: what happens, and how it ends."""

    def __init__(self, *legs, new_game=True, hp=200.0, nearby=()):
        self.new_game, self.legs, self.walked = new_game, list(legs), 0
        self.cur = {"mode": 1, "pos": [0.0, 0.0, 0.0], "cell_id": "0x1", "hp": hp, "world_frame": 1000,
                    "possessions": {"max_hp": 200.0}, "nearby": list(nearby)}

    seq = 0

    def step(self, tf, kind):
        self.cur = {**self.cur, "frames_run": tf.frames}
        return self.cur

    def leg(self):
        self.walked += 1
        outcome, change = self.legs.pop(0)
        extra = change.pop("result", {})
        self.cur = {**self.cur, "world_frame": self.cur["world_frame"] + 480, **change}
        return {"outcome": outcome, "steps": 48, "frames": 480, **extra}

    def run(self, where=lambda: GOAL, go=None):
        return trip.run(self, self.leg, where, go)


def _at(y, x=0.0, z=0.0, **more):
    return {"pos": [x, float(y), z], **more}


def test_the_timer_does_not_end_a_trip_that_gets_nearer():
    # 21 percent of 730 walks at Kvatch, and 1,432 of 1,894 in all sessions were getting nearer when cut off.
    game = _Game(("timeout", _at(2000)), ("timeout", _at(4000)), ("arrived", _at(5950)))
    out = game.run()
    assert out["outcome"] == "arrived" and out["legs"] == 3 and out["went_on_after"] == ["timeout"] * 2
    assert (out["steps"], out["frames"]) == (144, 1440)
    assert game._trip is None


def test_a_way_round_leads_away_first_but_not_for_ever():
    # Over new ground, no nearer: a detour. Eight seconds a leg, and 55 in all at this distance.
    away = [("timeout", _at(-600 * i)) for i in range(1, 9)]
    out = _Game(*away).run()
    assert out["outcome"] == "timeout" and out["legs"] == 7
    back = _Game(("timeout", _at(-600)), ("timeout", _at(-900, 900)), ("arrived", _at(5950)))
    assert back.run()["outcome"] == "arrived"


def test_a_way_that_gets_shorter_is_walked_to_its_end():
    """shara_after_018 rounded the walls of Anvil for 88 seconds, and half of the way was done."""
    game, ends = _Game(), {}
    for name, lengths in {"shorter": range(9000, 0, -500), "the same": [9000] * 18}.items():
        game.cur = {**game.cur, **_at(0), "world_frame": 1000}
        way = iter(lengths)

        def leg(way=way):
            for i, left in enumerate(way):
                game.cur = {**game.cur, **_at(-600 * i), "world_frame": game.cur["world_frame"] + 480}
                if news := trip.heed(game, game.cur, left):
                    return {**news, "steps": 1, "frames": 480}
            return {"outcome": "arrived", "steps": 1, "frames": 480}

        ends[name] = trip.run(game, leg, lambda: GOAL)["outcome"]
    assert ends == {"shorter": "arrived", "the same": "timeout"}


def test_losing_health_ends_the_trip_at_the_timer_but_setting_out_wounded_does_not():
    poisoned = _Game(("timeout", _at(2000, hp=170.0)), ("timeout", _at(4000, hp=130.0)))
    assert poisoned.run()["outcome"] == "timeout" and poisoned.walked == 2
    wounded = _Game(("timeout", _at(2000)), ("arrived", _at(5950)), hp=60.0)
    assert wounded.run()["outcome"] == "arrived"


def test_the_same_end_at_the_same_spot_ends_the_trip():
    game = _Game(*[("hostile_near", _at(2000))] * 9)
    assert game.run()["outcome"] == "hostile_near" and game.walked == 2


def test_a_leg_that_takes_no_time_is_not_repeated():
    still = {"result": {"hazard": {"name": "Spiddal Stick"}, "frames": 0}}
    game = _Game(("hazard_near", dict(still)), ("arrived", _at(5950)))
    assert game.run()["outcome"] == "hazard_near" and game.walked == 1


def test_walking_on_the_spot_ends_the_trip():
    game = _Game(("timeout", _at(1000)), ("timeout", _at(1010)), ("arrived", _at(5950)))
    assert game.run()["outcome"] == "timeout" and game.walked == 2


def test_a_target_as_fast_as_she_is_is_let_go_and_she_says_why():
    game = _Game(*(("timeout", _at(1000 * i)) for i in range(1, 9)))
    out = game.run(where=lambda: [0.0, game.cur["pos"][1] + 900.0, 0.0])
    assert out["outcome"] == "timeout" and out["legs"] == 2 and "keeps its distance" in out["hint"]
    # One that only stands on another floor is no runner: the way there may lead away from it first.
    game = _Game(*(("timeout", _at(-600 * i)) for i in range(1, 9)))
    assert game.run(where=lambda: [0.0, 300.0, 600.0])["legs"] == 6


def test_a_trap_warning_ends_the_trip_only_when_she_is_hurt_or_there_is_no_way_past():
    plant = {"result": {"hazard": {"name": "Spiddal Stick"}}}
    assert _Game(("hazard_near", {**_at(900), **plant}), ("arrived", _at(5950))).run()["outcome"] == "arrived"
    pit = {"result": {"hazard": {"name": "Spike Pit"}}}
    assert _Game(("hazard_near", {**_at(900), **pit})).run()["outcome"] == "hazard_near"
    assert _Game(("hazard_near", {**_at(900, hp=110.0), **plant})).run()["outcome"] == "hazard_near"


@pytest.mark.parametrize("foe,goes_on", [
    (_foe((0.0, 2900.0, 0.0)), False),  # sees her, on her level: 47 of 50 such came at her
    (_foe((0.0, 2400.0, 0.0), los=0), False),  # round the corner on her level: 19 of 22
    (_foe((0.0, 2400.0, 200.0)), False),  # up a few steps: 7 of 7
    (_foe((0.0, 2400.0, 600.0), los=0), True),  # on another floor: 1 of 21
    (_foe((0.0, 2800.0, 932.0)), True),  # and one there that sees her: climb_a_3 stopped for it twice
    (_foe((0.0, 4000.0, 0.0)), True)])  # 2,000 away
def test_an_enemy_ends_the_trip_when_it_is_one_that_comes(foe, goes_on):
    game = _Game(("hostile_near", _at(2000, nearby=[foe])), ("arrived", _at(5950, nearby=[])))
    out = game.run()
    assert out["outcome"] == ("arrived" if goes_on else "hostile_near")


def _errand(game, past, bottles=0):
    """How the errand ends, and what she drank on it."""
    drunk = []

    def drink(session):
        if len(drunk) < bottles:
            drunk.append(session.cur["hp"])
            session.cur = {**session.cur, "hp": session.cur["hp"] + 60.0}
            return {"outcome": "partial", "steps": 2, "frames": 0, "uses": [{}]}
        return {"outcome": "unsafe", "steps": 0, "frames": 0, "uses": []}

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(care, "drink_under_fire", drink)
        return trip.errand(game, game.run, past_enemies=past), drunk


def test_past_enemies_she_runs_on_and_drinks_on_the_way():
    """The Great Gate stood open, and each walk to it ended after a few steps (AI-682)."""
    near = {"nearby": [_foe((0.0, 2300.0, 0.0))]}

    def game():
        return _Game(("hostile_near", _at(2000, **near)), ("hp_drop", _at(3000, hp=40.0, **near)),
                     ("hp_drop", _at(4000, hp=36.0, **near)), ("arrived", _at(5950, hp=80.0, **near)))

    out, drunk = _errand(game(), False, 2)
    assert out["outcome"] == "hostile_near" and not drunk
    out, drunk = _errand(run := game(), True, 2)
    assert out["outcome"] == "arrived" and drunk == [40.0, 36.0] and out["went_on_after"].count("drank") == 2
    assert not trip.rushing(run)  # the next walk stops for enemies again
    out, _ = _errand(game(), True)  # nothing to drink: she runs on while there is some health left
    assert out["outcome"] == "arrived"
    out, _ = _errand(_Game(("hp_drop", _at(3000, hp=20.0, **near))), True)
    assert out["outcome"] == "hp_drop"


def _bitten(monkeypatch, *, every=60, bite=20.0, bites=12, pace=280, hp=200.0, goal=30000.0, beatable=True,
            behind=120.0):
    """She runs past a mountain lion that keeps up with her and bites (AI-801)."""
    monkeypatch.setattr(heels, "beatable", lambda *a: beatable)
    monkeypatch.setattr(care, "drink_under_fire", lambda session: {
        "outcome": "unsafe", "steps": 0, "frames": 0, "uses": []})
    game = _Game(hp=hp)

    def leg():
        for n in range(bites * every // 10):
            y = game.cur["pos"][1] + pace / 6
            blow = bite if n and n % (every // 10) == 0 else 0.0
            game.cur = {**game.cur, "pos": [0.0, y, 0.0], "world_frame": game.cur["world_frame"] + 10,
                        "hp": game.cur["hp"] - blow, "nearby": [_foe((0.0, y - behind, 0.0))]}
            if game.cur["hp"] <= 0:
                return {"outcome": "died", "steps": n, "frames": n * 10}
            if y >= goal:
                break
            if over := trip.heed(game, game.cur):
                return {"steps": n, "frames": n * 10, **over}
        return {"outcome": "arrived", "steps": 1, "frames": 10}

    def errand():
        return trip.errand(game, lambda: trip.run(game, leg, lambda: [0.0, goal, 0.0]), past_enemies=True)

    return game, errand


@pytest.mark.parametrize("step,loss,ends", [(2.0, 2.0, True), (50.0, 2.0, False), (2.0, 0.0, False)])
def test_a_run_that_gets_nowhere_among_them_ends(monkeypatch, step, loss, ends):
    # batch1_knight_043: 64 units in eleven seconds, from 174 health to 12 (AI-819). Too weak a bite to count
    # as one at her heels, and nobody she could beat.
    monkeypatch.setattr(heels, "beatable", lambda *a: False)
    game, out = _Game(), None
    run = heels.Heels(200.0)
    for n in range(40):
        y = n * step
        game.cur = {**game.cur, "pos": [0.0, y, 0.0], "world_frame": 1000 + 10 * n, "hp": 200.0 - n * loss,
                    "nearby": [_foe((0.0, y - 80.0, 0.0))]}
        if out := run.hemmed(game, game.cur):
            break
    assert bool(out) is ends and heels.no_run(game) is ends
    if ends:
        assert n * 10 >= heels.HELD and game.cur["hp"] > 140.0
        game.cur = {**game.cur, "nearby": [_foe((0.0, 900.0, 0.0))]}
        assert not heels.no_run(game)  # nobody is beside her any more


def test_with_a_pack_on_her_the_way_to_a_door_is_a_run(monkeypatch):
    """batch1_knight_088 was stopped seven times on the way to a door 470 units off, and died (AI-873)."""
    door = {"ref": "0x00047D13", "ft": 24, "base": "0x00000001", "pos": [0.0, 470.0, 0.0]}
    pack = [{**_foe([200.0 + n, 0.0, 0.0]), "ref": f"0xFF00000{n}"} for n in range(3)]
    game = SimpleNamespace(cur=_at(0.0, nearby=[door, *pack], hp=250.0))
    assert heels.runs_to(game, "00047D13")
    assert not heels.runs_to(game, "FF000001") and not heels.runs_to(game, None)  # only a door ends it
    monkeypatch.setattr(heels, "no_run", lambda session: True)
    assert not heels.runs_to(game, "00047D13")
    monkeypatch.undo()
    pack[0]["pos"] = [heels.AROUND + 1, 0.0, 0.0]
    assert not heels.runs_to(game, "00047D13")


def test_a_run_ends_when_one_at_her_heels_would_kill_her_on_the_way(monkeypatch):
    game, errand = _bitten(monkeypatch)
    out = errand()
    assert out["outcome"] == "hostile_near" and out["hostile"] == "FF00186E" and "Turn round" in out["hint"]
    assert game.cur["hp"] == 140.0  # the third bite, and not the last
    seen = {}
    heels.annotate(game, seen)
    assert "turn round and fight it" in seen["at_your_heels"]
    # The same request again takes no step, as long as it is about.
    assert errand()["frames"] == 0
    game.cur = {**game.cur, "nearby": []}
    assert heels.chaser(game) is None


@pytest.mark.parametrize("goal,ends", [(150000.0, True), (15000.0, False)])
def test_a_slow_chase_is_weighed_over_the_whole_way(monkeypatch, goal, ends):
    # batch1_knight_048: 22 health every few seconds, never three times in ten,
    # and 150,000 units to go (AI-824)
    game, errand = _bitten(monkeypatch, every=900, bite=22.0, hp=328.0, goal=goal, bites=20)
    out = errand()
    if not ends:
        assert out["outcome"] == "arrived"
        return
    assert out["outcome"] == "hostile_near" and game.cur["hp"] == 328.0 - heels.MANY * 22.0
    assert heels.chaser(game)["ref"] == "FF00186E"  # what was left of that way still counts
    assert heels.chaser(game, 1000.0) is None  # to the next door it is not far


@pytest.mark.parametrize("more", [
    {"goal": 1500.0},  # she is there before that
    # It hurts little: batch1_good_030 lost 75 on such a run, and got there.
    {"bite": 6.0, "every": 180, "goal": 12000.0},
    {"beatable": False},  # turning round would be no better
    {"behind": 600.0}])  # what hurts her is not this one
def test_a_run_goes_on_when_it_gets_her_there_or_a_fight_would_not_help(monkeypatch, more):
    game, errand = _bitten(monkeypatch, **more)
    assert errand()["outcome"] != "hostile_near"


def test_she_turns_round_only_to_what_falls_before_she_does(monkeypatch):
    monkeypatch.setattr(prospects, "takes", lambda session, base, hp: hp / 10.0)
    monkeypatch.setattr(prospects, "pace", lambda session: (10.0, 5.0))
    game, row = _Game(), {"base": "0003E9CB", "hp": 160.0}
    for hp, holds in ((160.0, True), (60.0, False)):
        assert heels.beatable(game, {**game.cur, "hp": hp}, row) is holds


def test_past_enemies_no_step_of_a_walk_ends_for_one():
    game, seen = _Game(), []

    def leg():
        for hp in (200.0, 100.0, 40.0):
            seen.append(trip.heed(game, {**game.cur, "hp": hp, "nearby": [_foe((0.0, 300.0, 0.0))]}))
        game.cur = {**game.cur, "hp": 40.0}
        seen.append(trip.heed(game, game.cur))
        return {"outcome": "arrived", "steps": 1, "frames": 10}

    trip.errand(game, lambda: trip.run(game, leg, lambda: GOAL), past_enemies=True)
    assert seen == [None, None, None, {"outcome": "hp_drop"}]  # time for a potion


@pytest.mark.parametrize("end", ["timeout", "hazard_near"])
def test_a_leg_that_ends_as_an_enemy_comes_says_so(end):
    # climb_b_2: the trip ended for an enemy on her level and answered "timeout".
    game = _Game(("timeout", _at(2000)), (end, _at(4000, nearby=[_foe((0.0, 4600.0, -160.0))])))
    out = game.run()
    assert out["outcome"] == "hostile_near" and out["hostile"] == "FF00186E" and out["legs"] == 2


@pytest.mark.parametrize("busy", [False, True])
def test_every_enemy_is_watched_at_every_step_and_also_beside_the_way(busy):
    # shara_kv_tr2 t32-45: on her level, from 1,457 to 837 while she stepped aside, and nobody noticed.
    game, seen = _Game(), {}

    def ask(name, *spots, los=1):
        obs = game.cur
        for k, spot in enumerate(spots):
            frame = 1000 * (len(seen) + 1) + 10 * k
            obs = {**game.cur, "world_frame": frame, "nearby": [_foe(spot, los=los)]}
            reach.observe(game, obs)
        seen[name] = (trip.heed(game, obs) or {}).get("hostile")

    def leg():
        game._trip.busy = busy
        ask("far, standing", (0.0, 1400.0, 0.0), (0.0, 1400.0, 0.0))
        ask("far, setting out", (0.0, 1457.0, 0.0), (0.0, 1390.0, 0.0))
        ask("near", (0.0, 690.0, 0.0))
        ask("above", (0.0, 400.0, 600.0), los=0)
        ask("coming down", (0.0, 400.0, 600.0), (0.0, 350.0, 500.0), los=0)
        return {"outcome": "arrived", "steps": 1, "frames": 10}

    trip.run(game, leg, lambda: GOAL)
    assert seen == {"far, standing": None, "far, setting out": "FF00186E", "near": "FF00186E", "above": None,
                    "coming down": "FF00186E"}
    assert trip.heed(game, game.cur) is None  # outside a trip nothing is


@pytest.mark.parametrize("how, ends", [("on the spot", 121), ("to and fro", None), ("waits", None)])
@pytest.mark.parametrize("busy", [True, False])
def test_nobody_walks_on_one_spot_for_ever(how, ends, busy):
    """batch1_good_073 was on her way to a switch, and pushed at a door for ten minutes (AI-861)."""
    game, seen = _Game(), []

    def leg():
        game._trip.busy = busy
        for i in range(200):
            y = 100.0 * (i % 2) if how == "to and fro" else 0.5 * (i % 2)
            late = 400 if how == "waits" and i % 50 == 0 else 10  # at a bridge that comes down
            game.cur = {**game.cur, **_at(y), "world_frame": game.cur["world_frame"] + late}
            game._trip.gained = game._trip.fresh = game.cur["world_frame"]  # not the other check
            if news := trip.heed(game, game.cur):
                seen.append((i + 1, news["outcome"]))
                break
        return {"outcome": "arrived", "steps": 1, "frames": 10}

    trip.run(game, leg, lambda: GOAL)
    assert seen == ([(ends, "timeout")] if ends else [])


def test_a_trip_that_costs_too_much_health_ends_at_once():
    game, seen = _Game(), []

    def leg():
        seen.append(trip.heed(game, {**game.cur, "hp": 145.0}))
        seen.append(trip.heed(game, {**game.cur, "hp": 130.0}))
        return {**seen[-1], "steps": 1, "frames": 10}

    trip.run(game, leg, lambda: GOAL)
    assert seen == [None, {"outcome": "hp_drop"}]


@pytest.mark.parametrize("away,counts", [(400.0, True), (1200.0, False)])  # climb_a_2: 1,390, for nothing
def test_an_enemy_that_comes_down_the_stairs_counts_before_it_is_there(away, counts):
    game = _Game()
    for frame, nearer in ((1000, 0.0), (1010, 40.0), (1020, 100.0)):
        foe = _foe((0.0, away - nearer, 500.0 - nearer), los=0)
        obs = {**game.cur, "world_frame": frame, "nearby": [foe]}
        reach.observe(game, obs)
    assert (trip.coming(game, obs) == "FF00186E") is counts


def test_shot_at_from_a_ledge_she_keeps_moving_while_she_can_bear_it():
    # The user: "the enemy is hostile, sees us, wants to kill us but can't reach us".
    ledge = dict(_foe((0.0, 2400.0, 700.0)), hostile=0, hostile_game=1, away=reach.NO_WAY)
    game = _Game(("hp_drop", _at(2000, hp=180.0, nearby=[ledge])), ("hp_drop", _at(3000, hp=165.0)),
                 ("arrived", _at(5950)))
    assert game.run()["outcome"] == "arrived"
    game = _Game(("hp_drop", _at(2000, hp=180.0, nearby=[ledge])), ("hp_drop", _at(3000, hp=130.0)))
    assert game.run()["outcome"] == "hp_drop"  # a third of her health on one trip: ask
    assert _Game(("hp_drop", _at(2000, hp=180.0))).run()["outcome"] == "hp_drop"  # hurt by what?
    far = dict(ledge, pos=[0.0, 5000.0, 700.0])
    assert _Game(("hp_drop", _at(2000, hp=180.0, nearby=[far]))).run()["outcome"] == "hp_drop"


@pytest.mark.parametrize("outcome", ["stuck", "fell", "locked_door", "wrong_floor", "menu_opened"])
def test_a_real_obstacle_ends_the_trip(outcome):
    assert _Game((outcome, _at(2000))).run()["outcome"] == outcome


def test_a_person_who_went_out_of_sight_is_followed_to_where_they_were_last_seen():
    went = []

    def go(at):
        went.append(at)
        return {"outcome": "arrived", "steps": 20, "frames": 200}

    lost = {"result": {"last_seen": [0.0, 2500.0, 0.0]}}
    game = _Game(("lost", {**_at(2000), **lost}), ("arrived", _at(3000)))
    out = game.run(go=go)
    assert out["outcome"] == "arrived" and went == [[0.0, 2500.0, 0.0]] and out["steps"] == 116
    lost = {"result": {"last_seen": [0.0, 2500.0, 0.0]}}
    game = _Game(("lost", {**_at(2000), **lost}), ("lost", {**_at(2500), "result": dict(lost["result"])}))
    out = game.run(go=go)
    assert out["outcome"] == "lost" and out["last_seen"] and len(went) == 2  # once, not for ever
    for stop, told in (("menu_opened", "menu_opened"), ("stuck", "lost")):
        game = _Game(("lost", {**_at(2000), "result": dict(lost["result"])}))
        out = game.run(go=lambda at, stop=stop: {"outcome": stop, "steps": 5, "frames": 50})
        assert out["outcome"] == told and out["last_seen"] and out["steps"] == 53


def test_the_walk_to_where_someone_was_last_seen_is_a_trip_like_any_other():
    # A trap warning on the way there ended it as "lost", 1,500 units short.
    seen = {"last_seen": [0.0, 2500.0, 0.0]}
    parts = [{"outcome": "hazard_near", "hazard": {"name": "Spiddal Stick"}, "steps": 5, "frames": 50},
             {"outcome": "arrived", "steps": 5, "frames": 50}]
    game = _Game(("lost", {**_at(2000), "result": dict(seen)}), ("arrived", _at(3000)))
    out = game.run(go=lambda at: parts.pop(0))
    assert out["outcome"] == "arrived" and out["went_on_after"] == ["lost", "hazard_near"]
    game = _Game(("lost", {**_at(2000), "result": dict(seen)}))
    out = game.run(go=lambda at: {"outcome": "quest_moved_on", "steps": 5, "frames": 50})
    assert out["outcome"] == "quest_moved_on"
    # Nobody there: the second look finds no one, and has no place of its own to name.
    game = _Game(("lost", {**_at(2000), "result": dict(seen)}), ("lost", _at(2500)))
    out = game.run(go=lambda at: {"outcome": "arrived", "steps": 5, "frames": 50})
    assert out["outcome"] == "lost" and out["last_seen"] == seen["last_seen"]


def test_the_walkers_own_timer_rests_on_a_trip_and_comes_back():
    game, seen = _Game(), []
    game.walk_frames = 1800

    def leg():
        seen.append(game.walk_frames)
        raise RuntimeError("the wall limit")

    with pytest.raises(RuntimeError):
        trip.run(game, leg, lambda: GOAL)
    assert seen == [trip.LONGEST] and game.walk_frames == 1800 and game._trip is None


def _walk(game, *spots, frames=60, where=lambda: GOAL):
    """One leg over these spots, a second each, asking at every one."""
    news = []

    def leg():
        for spot in spots:
            game.cur = {**game.cur, "world_frame": game.cur["world_frame"] + frames, "pos": list(spot)}
            if heard := trip.heed(game, game.cur):
                news.append(heard)
                break
        return {**(news[-1] if news else {"outcome": "arrived"}), "steps": 1, "frames": frames}

    return trip.run(game, leg, where), game.cur["world_frame"] - 1000


def test_progress_is_judged_on_the_way():
    ahead = [(0.0, 340.0 * i, 0.0) for i in range(1, 18)]
    assert _walk(_Game(), *ahead)[0]["outcome"] == "arrived"
    # Before a wall, to and fro: eight seconds, like the old timer.
    out, took = _walk(_Game(), *[(40.0 * (i % 2), 100.0, 0.0) for i in range(60)])
    assert out["outcome"] == "timeout" and took == trip.PATIENCE + 60
    # A way round that leads off for 20 seconds first: the wall in the reviewer's probe, 2,000 units aside.
    aside = [(340.0 * i, 0.0, 0.0) for i in range(1, 21)]
    back = [(6800.0 - 340.0 * i, 300.0 * i, 0.0) for i in range(1, 20)]
    assert _walk(_Game(), *aside, *back)[0]["outcome"] == "arrived"
    out, took = _walk(_Game(), *[(340.0 * i, 0.0, 0.0) for i in range(1, 60)])
    assert out["outcome"] == "timeout" and took == trip.NO_GAIN + trip.NO_GAIN_FAR * 6000
    # nat_01_zzc: about a town for 50 seconds before she got nearer to a door 12,400 off, and she arrived.
    door, about = [0.0, 12400.0, 0.0], [(300.0 * i, -60.0 * i, 0.0) for i in range(1, 51)]
    game = _Game()
    out, took = _walk(game, *about, (9000.0, 6000.0, 0.0), (0.0, 12300.0, 0.0), where=lambda: door)
    assert out["outcome"] == "arrived" and took == 52 * 60
    # Someone who keeps his distance, over ever new ground: ten seconds.
    game = _Game()
    out, took = _walk(game, *ahead, where=lambda: [0.0, game.cur["pos"][1] + 900.0, 0.0])
    assert out["outcome"] == "timeout" and took == trip.NO_GAIN_MOVING and "keeps its distance" in out["hint"]
    # life_01_012: a bandit strolled about at under half her speed while the way led round a bend.
    game = _Game()
    away = [(0.0, -300.0 * i, 0.0) for i in range(1, 21)]
    on = [(300.0 * i, -6000.0, 0.0) for i in range(1, 9)]
    stroll = game.cur["world_frame"]
    out, _ = _walk(game, *away, *on, (2400.0, 1500.0, 0.0),
                   where=lambda: [2400.0 + 2.0 * (game.cur["world_frame"] - stroll), 1500.0, 0.0])
    assert out["outcome"] == "arrived"


@pytest.mark.parametrize("before,ends", [(100.0, "low_breath"), (20.0, "arrived")])
def test_she_is_asked_once_when_her_air_runs_out(before, ends):
    # Only `travel` looked at it. In a probe she reached a chest on a lake bed with 1.3 of 30 seconds left.
    game = _Game()

    def body(pct):
        return dict(underwater=1, breath=0.3 * pct, breath_max=30.0)

    game.cur["body"] = body(before)

    def leg():
        game.cur = {**game.cur, "body": body(20.0)}
        return {**(trip.heed(game, game.cur) or {"outcome": "arrived"}), "steps": 1, "frames": 60}

    assert trip.run(game, leg, lambda: GOAL)["outcome"] == ends


def test_a_trap_is_passed_without_a_stop_and_told_afterwards():
    game, plant = _Game(), {"name": "Spiddal Stick"}
    asked = []

    def leg():
        asked.append(trip.past(game, game.cur, plant))
        asked.append(trip.past(game, game.cur, {"name": "Spike Pit"}))
        asked.append(trip.past(game, {**game.cur, "hp": 100.0}, plant))
        asked.append(trip.past(game, {**game.cur, "nearby": [_foe((0.0, 500.0, 0.0))]}, plant))
        return {"outcome": "arrived", "steps": 1, "frames": 60}

    out = trip.run(game, leg, lambda: GOAL)
    assert asked == [True, False, False, False] and out["went_on_after"] == ["hazard_near"]
    assert not trip.past(game, game.cur, plant)  # a single walk stops for it as before


def test_an_enemy_far_off_that_stands_there_does_not_end_the_trip():
    idle = _foe((0.0, 1100.0, 0.0))
    game = _Game(("timeout", _at(900, 900, nearby=[idle])), ("arrived", _at(5950)), nearby=[idle])
    assert game.run()["outcome"] == "arrived" and game.walked == 2


def test_running_out_of_air_on_the_way_to_a_last_seen_place_is_told():
    lost = {"result": {"last_seen": [0.0, 2500.0, 0.0]}}
    game = _Game(("lost", {**_at(2000), **lost}))
    out = game.run(go=lambda at: {"outcome": "low_breath", "steps": 5, "frames": 50})
    assert out["outcome"] == "low_breath" and out["last_seen"]


def test_a_walk_past_an_enemy_or_under_fire_is_a_single_walk_as_before(monkeypatch):
    game = _Game(("timeout", _at(2000)), nearby=[_foe((0.0, 600.0, 0.0))])
    assert game.run()["outcome"] == "timeout" and game.walked == 1
    game = _Game(("timeout", _at(2000)))
    game._walk_under_fire = True
    assert game.run()["outcome"] == "timeout" and game.walked == 1
    game = _Game(("timeout", _at(2000)), new_game=False)
    assert game.run()["outcome"] == "timeout" and game.walked == 1
    monkeypatch.setattr(trip, "ON", False)
    assert _Game(("timeout", _at(2000))).run()["outcome"] == "timeout"


def test_a_walk_inside_a_trip_is_one_leg_of_it():
    inner = []

    def outer():
        inner.append(trip.run(game, lambda: {"outcome": "timeout", "steps": 1, "frames": 480}, lambda: GOAL))
        return {"outcome": "arrived", "steps": 1, "frames": 10}

    game = _Game()
    trip.run(game, outer, lambda: GOAL)
    assert inner == [{"outcome": "timeout", "steps": 1, "frames": 480}]


def test_both_walkers_make_trips_and_an_escape_does_not(monkeypatch):
    calls = []
    monkeypatch.setattr(trip, "run", lambda s, leg, where, go=None, goal=None: calls.append(where()) or {
        "outcome": "timeout", "steps": 0, "frames": 0})
    monkeypatch.setattr(skills, "_go_to", lambda *a, **k: {"outcome": "timeout", "steps": 0, "frames": 0})
    monkeypatch.setattr(skills, "_travel", lambda *a, **k: {"outcome": "timeout", "steps": 0, "frames": 0})
    who = dict(ref="0x234", ft=35, pos=[5.0, 6.0, 7.0])
    s = SimpleNamespace(cur={"pos": [0.0, 0.0, 0.0], "nearby": [who]})
    skills.go_to(s, "00000234")
    skills.travel(s, GOAL)
    assert calls == [[5.0, 6.0, 7.0], GOAL]
    skills.follow(s, "00000234")
    skills.go_to(s, "00000234", escape_from=set())
    skills.travel(s, GOAL, escape_from=set())
    assert len(calls) == 2


def test_a_quest_that_moves_on_ends_the_trip():
    game, seen = _Game(), []
    game.cur.update(active_quest="0x000224E1", active_quest_stage=20)

    def leg():
        seen.append(trip.heed(game, game.cur))
        seen.append(trip.heed(game, {**game.cur, "active_quest_stage": 30}))
        return {**seen[-1], "steps": 5, "frames": 50}

    out = trip.run(game, leg, lambda: GOAL)
    assert seen[0] is None and out["outcome"] == "quest_moved_on" and "same request" in out["hint"]


class _Stroll:
    """An errand past a chest. `_spot` and `take` stand for wayside.py."""

    def __init__(self, monkeypatch, *, frames=300, outcome="done", errand=True, foe=None, hp=200.0):
        self.game, self.takes, self.legs = _Game(hp=hp), [], 0
        self.game._errand = errand
        self.game.cur["nearby"] = [foe] if foe else []
        monkeypatch.setattr(wayside, "spot", lambda s, obs, tried, goal=None: next(
            (r for r in ({"ref": "00000001", "type": "CONT"}, {"ref": "00000002", "type": "FLOR"})
             if r["ref"] not in tried), None))
        monkeypatch.setattr(wayside, "take", lambda s, row: self.takes.append(row["ref"]) or {
            "outcome": outcome, "steps": 10, "frames": frames, "took": {"Gold": 5}})

    def leg(self):
        self.legs += 1
        self.game.cur["world_frame"] += 60
        self.game.cur["pos"] = [0.0, 500.0 * self.legs, 0.0]
        news = trip.heed(self.game, self.game.cur)
        return {**(news or {"outcome": "arrived"}), "steps": 6, "frames": 60}

    def run(self, goal=None):
        return trip.run(self.game, self.leg, lambda: GOAL, goal=goal)


def test_she_takes_what_lies_beside_the_way_and_walks_on(monkeypatch):
    # The user: "will she grab those too? or will she just mindlessly seek the destination".
    stroll = _Stroll(monkeypatch)
    out = stroll.run()
    assert out["outcome"] == "arrived" and stroll.takes == ["00000001", "00000002"]
    assert out["stops_on_the_way"] == 2 and out["took_on_the_way"] == {"Gold": 10}
    assert out["legs"] == 3 and out["frames"] == 3 * 60 + 2 * 300 and out["went_on_after"] == []
    stroll.legs = 0  # and the next trip along the same way passes them by
    assert "stops_on_the_way" not in stroll.run()


@pytest.mark.parametrize("change,takes", [
    (dict(errand=False), 0),  # a walk of a fight, a flight or a search
    (dict(foe=_foe((0.0, 900.0, 900.0), los=0)), 0),  # an enemy about, even one that does not come
    (dict(hp=100.0), 0),  # hurt
    (dict(frames=wayside.SPEND), 1)])  # the quest comes first: no more than so much on one trip
def test_when_she_does_not_stop(monkeypatch, change, takes):
    stroll = _Stroll(monkeypatch, **change)
    assert stroll.run()["outcome"] == "arrived" and len(stroll.takes) == takes


@pytest.mark.parametrize("dead,takes", [(0, 0), (1, 2)])
def test_someone_who_can_walk_off_comes_before_what_lies_beside_the_way(monkeypatch, dead, takes):
    # meet_b_3 had a guard under the crosshair at 92 units and turned back to a shelf, three times.
    guard = dict(ref="0x00023506", base="0x00023499", ft=35, pos=[0.0, 900.0, 0.0], dead=dead, hostile=0)
    stroll = _Stroll(monkeypatch, foe=guard)
    stroll.run(goal="00023506")
    assert len(stroll.takes) == takes


def test_the_goal_itself_is_no_stop_and_a_menu_that_stays_open_ends_the_trip(monkeypatch):
    stroll = _Stroll(monkeypatch)
    assert stroll.run(goal="00000001")["outcome"] == "arrived" and stroll.takes == ["00000002"]
    stroll = _Stroll(monkeypatch, outcome="menu_opened")
    take = wayside.take
    monkeypatch.setattr(wayside, "take", lambda s, row: s.cur.update(mode=2) or take(s, row))
    out = stroll.run()
    assert out["outcome"] == "menu_opened" and out["took_on_the_way"] == {"Gold": 5}


def test_an_enemy_that_ends_a_stop_is_named(monkeypatch):
    # shara_kv_tr2 t46: "hostile_near" without saying who, so nobody drew it to a better place.
    stroll = _Stroll(monkeypatch, outcome="hostile_near")
    take = wayside.take
    monkeypatch.setattr(wayside, "take", lambda s, row: s.cur.update(
        nearby=[_foe((0.0, 1100.0, 0.0))]) or take(s, row))
    out = stroll.run()
    assert out["outcome"] == "hostile_near" and out["hostile"] == "FF00186E" and stroll.legs == 1


def test_after_a_fall_nothing_is_decided_until_she_has_landed():
    game, heights = _Game(("fell", _at(2000, z=1500.0))), [900.0, 300.0, 290.0, 290.0]

    def step(tf, kind):
        game.cur = {**game.cur, "pos": [0.0, 2000.0, heights.pop(0)], "frames_run": tf.frames}
        return game.cur

    game.step = step
    out = game.run()
    assert out["outcome"] == "fell" and heights == [290.0] and out["frames"] == 480 + 30


def _wild(**more):
    chest = dict(ref="0x00000001", base="0x000000B1", ft=23, pos=[300.0, 0.0, 0.0])
    obs = {"mode": 1, "pos": [0.0, 0.0, 0.0], "rot": [0.0, 0.0], "cell_id": "0x1", "nearby": [chest],
           "possessions": {}, "cflags": 1, **more}
    # A crossroads: ground along both axes, and nothing known between them.
    pts = [(0.0, -600.0, 0.0), (0.0, 0.0, 0.0), (0.0, 600.0, 0.0), (600.0, 0.0, 0.0)]
    grid = navgrid.NavGrid(pts=pts, adj=[[1], [0, 2, 3], [1], [1]])
    return SimpleNamespace(cur=obs, world=None, nav=SimpleNamespace(for_cell=lambda cell: grid)), obs, chest


def test_no_step_aside_over_a_shaft():
    # stop_a_s2: on the ramp round a tower's shaft, a chest on her level 430 away, on the other side.
    ring = [(330.0 * math.cos(a), 330.0 * math.sin(a), 1500.0 + 40.0 * k)
            for k, a in enumerate(math.radians(20.0 * k) for k in range(18))]
    adj = [[j for j in (k - 1, k + 1) if 0 <= j < 18] for k in range(18)]
    grid = navgrid.NavGrid(pts=ring, adj=adj)
    s = SimpleNamespace(nav=SimpleNamespace(for_cell=lambda cell: grid), world=None)
    obs = {"cell_id": "0x1", "cflags": 1, "pos": list(ring[2])}
    assert not wayside.footing(s, obs, [*ring[10][:2], ring[2][2]])
    assert wayside.footing(s, obs, [ring[4][0] * 0.9, ring[4][1] * 0.9, ring[4][2]])


def test_what_is_in_reach_needs_no_ground():
    # meet_b_3 stood at a shelf, off the path network, and went back to the path between any two things on it.
    grid = navgrid.NavGrid(pts=[(500.0, y, 0.0) for y in (0.0, 300.0)], adj=[[1], [0]], z_tol=100.0)
    s = SimpleNamespace(cur={"cell_id": "0x1", "cflags": 1}, nav=SimpleNamespace(for_cell=lambda c: grid))
    obs = {**s.cur, "pos": [600.0, 100.0, 0.0]}
    assert wayside.footing(s, obs, [660.0, 140.0, 50.0]) and not wayside.footing(s, obs, [760.0, 140.0, 50.0])


def test_open_country_is_ground_when_it_is_gentle_and_other_worlds_are_not():
    main = navgrid.NavGrid(pts=[(90000.0, 90000.0, 0.0), (90100.0, 90000.0, 0.0)], adj=[[1], [0]])
    s = SimpleNamespace(nav=main, world=None)
    obs = {"cell_id": "0x1", "cflags": 0, "pos": [0.0, 0.0, 0.0]}
    assert wayside.footing(s, obs, [400.0, 0.0, 60.0]) and not wayside.footing(s, obs, [200.0, 0.0, 95.0])
    s.nav = SimpleNamespace(for_world=lambda space: main)  # an Oblivion world: lava where nothing is mapped
    s.world = SimpleNamespace(worldspace=lambda cell: "00021066")
    assert not wayside.footing(s, obs, [400.0, 0.0, 60.0])


def test_a_fall_is_noticed_while_aiming():
    ref = "00000001"
    chest = dict(ref="0x00000001", ft=23, pos=[0.0, 100.0, 0.0])
    s = SimpleNamespace(new_game=True, seq=0)
    body = {"in_water": 0, "swimming": 0}
    s.cur = {"mode": 1, "pos": [0.0, 0.0, 0.0], "rot": [0.0, 1.0], "cell_id": "0x1", "hp": 200.0,
             "world_frame": 100, "body": body, "nearby": [chest]}

    def step(tf, kind):
        s.cur = {**s.cur, "world_frame": s.cur["world_frame"] + 10, "frames_run": 10,
                 "pos": [0.0, 0.0, s.cur["pos"][2] - 120.0]}
        return s.cur

    s.step = step
    out = skills._aim(s, ref, s.cur, 0, 0, lambda outcome, **extra: {"outcome": outcome, **extra})
    assert out["outcome"] == "fell" and out["steps"] == 1


def test_a_thing_counts_when_she_is_beside_it_and_can_get_to_it(monkeypatch):
    monkeypatch.setattr(loot, "places", lambda s, ref=None, obs=None, reach=None: [
        r for r in P.nearby_raw(obs) if r["type"] == "CONT"])
    monkeypatch.setattr(wayside, "plants", lambda s, obs, reach=None: [])
    s, obs, chest = _wild()
    assert wayside.spot(s, obs, set())["ref"] == "00000001"
    assert wayside.spot(s, obs, {"00000001"}) is None
    for pos, counts in (([0.0, 400.0, 0.0], False),  # still ahead: when she gets there
                        ([0.0, 150.0, 0.0], True), ([600.0, 0.0, 0.0], False),
                        ([300.0, 0.0, 180.0], False)):  # on the floor above
        chest["pos"] = pos
        assert bool(wayside.spot(s, obs, set())) is counts, pos
    chest["pos"] = [300.0, 0.0, 0.0]
    trap = dict(name="Spiddal Stick", type="FLOR", base="000000A1", effect="trap")
    s.world = SimpleNamespace(hazards={"00000009": trap})
    plant = next(n for n, t in P.FORM_TYPES.items() if t == "FLOR")
    obs["nearby"].append(dict(ref="0x00000009", base="0x000000A1", ft=plant, pos=[400.0, 0.0, 0.0]))
    assert wayside.spot(s, obs, set()) is None  # beside a plant that strikes


def test_what_lies_at_the_goal_is_no_stop():
    # travel knows only a place: it took the surveyed hammer in passing, and then missed it there.
    s, obs, chest = _wild()
    s.goal = None
    with pytest.MonkeyPatch.context() as m:
        m.setattr(loot, "places", lambda s, ref=None, obs=None, reach=None: P.nearby_raw(obs))
        m.setattr(wayside, "plants", lambda s, obs, reach=None: [])
        assert wayside.spot(s, obs, set(), [900.0, 0.0, 0.0])
        assert wayside.spot(s, obs, set(), [320.0, 10.0, 0.0]) is None


def test_no_step_aside_past_a_trap():
    # A Harrada Root 130 aside, a hammer 460 aside: far enough from each other, and she passed it at 26.
    pos = [0.0, 0.0, 0.0]
    assert not wayside._clear_of([130.0, 20.0, 0.0], pos, [460.0, 0.0, 0.0])
    assert wayside._clear_of([-310.0, 0.0, 0.0], pos, [460.0, 0.0, 0.0])


@pytest.mark.parametrize("skipped,open_still", [({"out of reach": 1}, True), ({"locked": 1}, False)])
def test_a_thing_she_could_not_get_to_in_passing_stays_open_for_a_search(monkeypatch, skipped, open_still):
    s = SimpleNamespace(cur={}, walk_frames=None, _stash=None)

    def search(session, ref):
        assert session.walk_frames == wayside.WALK and session.in_passing
        loot.unreached(session)[ref] = 0.0
        return {"outcome": "done", "skipped": skipped, "steps": 1, "frames": 1}

    monkeypatch.setattr(loot, "loot", search)
    wayside.take(s, {"ref": "00000001", "type": "CONT"})
    assert ("00000001" not in loot.unreached(s)) is open_still and s.walk_frames is None


@pytest.mark.parametrize("walk,open_still", [("stuck", True), ("arrived", False)])
def test_and_so_does_a_plant(monkeypatch, walk, open_still):
    s = SimpleNamespace(cur={}, walk_frames=None, _stash=None, gathered_plants=set())

    def pick(session, ref):
        session.gathered_plants.add("00000001")
        return {"outcome": "none_left", "visited": [{"ref": ref, "walk": walk}], "gained": {"Aloe": 1}}

    monkeypatch.setattr(wayside.gather, "pick", pick)
    assert wayside.take(s, {"ref": "00000001", "type": "FLOR"})["took"] == {"Aloe": 1}
    assert (not s.gathered_plants) is open_still


def test_an_enemy_that_was_let_go_is_no_friendly_person():
    # A Dremora on a ledge is an NPC_, and its `hostile` is cleared: each walk began by sheathing the sword.
    row = dict(_foe((0.0, 900.0, 900.0)), ft=35, hostile=0, hostile_game=1, away=reach.STANDS_OFF)
    s = SimpleNamespace(new_game=True, seq=0, cur={
        "mode": 1, "pos": [0.0, 0.0, 0.0], "cell_id": "0x1", "body": {"weapon_out": 1}, "nearby": [row]})
    s.step = lambda tf, kind: pytest.fail("put the weapon away")
    assert skills.sheathe_if_peaceful(s) is None


def test_only_plants_she_has_a_use_for(monkeypatch):
    plant = next(n for n, t in P.FORM_TYPES.items() if t == "FLOR")
    rows = [dict(ref=f"0x{i:08X}", base=f"0x{i + 160:08X}", ft=plant, pos=[10.0 * i, 0.0, 0.0])
            for i in (1, 2, 3)]
    magic = SimpleNamespace(
        harvests={f"{i + 160:08X}": (f"{i + 176:08X}", "plant") for i in (1, 2, 3)},
        ingredients={"000000B1": ("Aloe", []), "000000B2": ("Ham", []), "000000B3": ("Ginseng", [])})
    s = SimpleNamespace(magic=magic, gathered_plants=set())
    monkeypatch.setattr(wayside.preparation, "useful_ingredients", lambda s: {"Aloe", "Ginseng"})
    monkeypatch.setattr(wayside.belongings, "_ingredient_counts", lambda p: {"000000B3": 20})
    found = wayside.plants(s, {"pos": [0.0, 0.0, 0.0], "nearby": rows})
    assert [r["ref"] for r in found] == ["00000001"]  # ham is of no use, and of ginseng there is plenty
    here = {"pos": [0.0, 0.0, 0.0], "nearby": [dict(rows[0], destroyed=1)]}
    assert not wayside.plants(s, here)  # picked in an earlier session
    assert not P.nearby_of(dict(here, rot=[0.0, 0.0, 0.0]), lambda ref, base: "Aloe")
    assert P.nearby_of(dict(here, nearby=rows, rot=[0.0, 0.0, 0.0]), lambda ref, base: "Aloe")


def test_only_a_walk_she_asked_for_is_an_errand():
    s, seen = SimpleNamespace(), []
    assert trip.errand(s, lambda: seen.append(s._errand) or {"outcome": "arrived"}) == {"outcome": "arrived"}
    assert seen == [True] and s._errand is False


def test_routes_keep_to_the_safe_side_of_a_plant_that_strikes_at_a_touch():
    marked = []
    grid = SimpleNamespace(mark_risk=lambda pos, radius: marked.append((pos[1], radius)))
    rows, near = {}, []
    for i, (name, kind, distance) in enumerate((
            ("Spiddal Stick", "FLOR", None), ("Harrada Root", "FLOR", 250), ("Mine", "ACTI", 330),
            ("Rocks", "ACTI", 750), ("Trigger", "ACTI", None)), 1):
        row = rows[f"{i:08X}"] = dict(name=name, type=kind, base=f"{i + 160:08X}", effect="impact")
        if distance:
            row["proximity_check"] = distance
        ft = next(n for n, t in P.FORM_TYPES.items() if t == kind)
        near.append(dict(ref=f"{i:08X}", base=row["base"], ft=ft, pos=[0.0, float(i), 0.0]))
    s = SimpleNamespace(new_game=True, world=SimpleNamespace(hazards=rows))
    hazards.prepare(s, {"pos": [0.0, 0.0, 0.0], "nearby": near}, grid)
    assert marked == [(1.0, 242), (2.0, 300), (3.0, 380)]


def test_a_broken_trap_is_no_trap():
    broken = "scn X\nbegin gameMode\nset fTrapDamage to 1\nset fTrapPushBack to 25\nend"
    assert hazards.classify(broken) == {}
    assert hazards.classify(broken.replace("to 1", "to 35"))["effect"] == "impact"


class _Jail(_Game):
    """A locked door, and the jailor, who walks towards it at so many units in half a second."""

    def __init__(self, *legs, pace, opens=True):
        super().__init__(*legs)
        self.far, self.pace, self.opens, self.waited = 600.0, pace, opens, 0
        self.cur.update(pos=[0.0, 0.0, 0.0], nearby=self.about(3))

    def about(self, state):
        return [dict(ref="0x000517D2", base="0x1", ft=24, pos=[0.0, 60.0, 0.0], open_state=state),
                dict(ref="0x000549B3", base="0x2", ft=35, pos=[0.0, 60.0 + self.far, 0.0], dead=0, hostile=0)]

    def step(self, tf, kind):
        assert kind == "let_in"
        self.waited += 1
        self.far = max(60.0, self.far - self.pace)
        self.there = getattr(self, "there", 0) + (self.far == 60.0)
        self.cur = {**self.cur, "frames_run": tf.frames,
                    "nearby": self.about(1 if self.opens and self.there > 3 else 3)}
        return self.cur


@pytest.mark.parametrize("pace, opens, outcome, looks", [
    (60.0, True, "arrived", 13), (60.0, False, "locked_door", 15), (0.0, True, "locked_door", 3)])
def test_somebody_on_the_way_to_a_locked_door_opens_it(pace, opens, outcome, looks):
    # The jailor of Bruma got up to let shara_after_048 in, and she had left again after six seconds.
    locked = ("locked_door", {"result": {"blocked_by": "000517D2"}})
    game = _Jail(locked, ("arrived", {}), pace=pace, opens=opens)
    out = game.run()
    assert out["outcome"] == outcome and abs(game.waited - looks) <= 1
    assert (out.get("went_on_after") == ["somebody opened the door"]) is (outcome == "arrived")


def test_an_open_door_that_still_ends_the_walk_ends_the_trip():
    # batch1_knight_173 set out for the same open door for ever, and no frame of the game went by.
    game = _Jail(pace=60.0)
    game.cur["nearby"] = game.about(1)
    game.leg = lambda: {"outcome": "locked_door", "steps": 0, "frames": 0, "blocked_by": "000517D2"}
    out = game.run()
    assert out["outcome"] == "locked_door" and out["went_on_after"] == ["somebody opened the door"]


@pytest.mark.parametrize("change, falls, outcome", [
    ({}, 1, "arrived"), ({}, 4, "fell"),  # the fourth time on one walk it is no flight of steps
    ({"hp": 180.0}, 1, "fell"), ({"pos": [0.0, 2000.0, -900.0]}, 1, "fell"),
    ({"nearby": [_foe((0.0, 1300.0, 0.0))]}, 1, "fell")])
def test_steep_steps_are_no_fall(change, falls, outcome):
    # shara_after_047 in Bruma: 11 units from the path and unhurt, and the walk was over.
    legs = [("fell", _at(1000 + 300 * k)) for k in range(falls)]
    game = _Game(*legs, ("arrived", _at(3000)))
    ledge, leg = (0.0, 9000.0, 0.0), game.leg
    path = navgrid.NavGrid(pts=[(0.0, y, 0.0) for y in (0.0, 1500.0, 3000.0)], adj=[[1], [0, 2], [1]])
    game.nav, game.world = SimpleNamespace(for_cell=lambda cell: path), None
    game.cur["cflags"], game.fall_spots = 1, {"0x1": [ledge]}

    def noted():
        out = leg()
        if out["outcome"] == "fell":
            game.fall_spots["0x1"].append(game.cur["pos"])
        return out

    def step(tf, kind):
        game.cur = {**game.cur, "frames_run": tf.frames, **change}
        return game.cur

    game.step, game.leg = step, noted
    out = game.run()
    # What she knew before the trip stays, and of its falls only the one that ended it.
    spots = game.fall_spots["0x1"]
    assert out["outcome"] == outcome and spots[0] == ledge and len(spots) == 1 + (outcome == "fell")


def test_no_trap_but_a_pit_ends_a_flight():
    game, darts = _Game(), {"name": "NDBulwark02DartsDEADLY01"}
    game._running_from = {"FF008832"}
    chased = {**game.cur, "hp": 100.0, "nearby": [_foe((0.0, 300.0, 0.0))]}
    assert trip.past(game, chased, darts) and not trip.past(game, chased, {"name": "Spike Pit"})
    game._running_from = set()
    assert not trip.past(game, chased, darts)
