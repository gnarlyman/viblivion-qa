"""AI-409: who keeps the game from allowing the map, brewing, repairs, waiting and sleep."""

from types import SimpleNamespace

import pytest

from vibqa.play import care, chores, foes, trip, world_map

BANDIT, BOAR, DEER, GUARD, SHEEP = "0x0009403F", "0x000BCD62", "0x0008B1A1", "0x00023F2A", "0x0001E841"
NAMES = {"0009403F": "Bandit", "000BCD62": "Boar", "0008B1A1": "Deer", "00023F2A": "Guard"}
TEMPERS = {"0009403F": (100, 30.0, 75), "000BCD62": (60, 7.5, 70), "0008B1A1": (100, 7.5, 5),
           "00023F2A": (5, 37.5, 60), "0001E841": (0, 7.5, 0)}


def _row(base, far, *, ft=35, **more):
    return {"ref": f"0xFF00{int(far):04X}", "base": base, "ft": ft, "pos": [far, 0.0, 0.0], "dead": 0,
            "hostile": 0, "hp": 50.0, **more}


def _session(*rows, indoors=False, **more):
    me = {"ref": "0x00000014", "base": "0x00000007", "ft": 35, "pos": [0.0, 0.0, 0.0], "dead": 0}
    cur = {"mode": 1, "pos": [0.0, 0.0, 0.0], "rot": [0.0, 0.0, 0.0], "cflags": 1 if indoors else 0,
           "nearby": [me, *rows], "nearby_ok": 1, "possessions": {}, **more}
    return SimpleNamespace(cur=cur, tempers=TEMPERS, saved_stats={"attributes": {"Personality": 40}},
                           name_of=lambda ref, base: NAMES.get(base), seq=1)


def test_one_who_has_not_noticed_her_blocks_only_waiting():
    # life_01_025 asked for the hour, the bed and the map beside a camp 860 to 2,950 units off.
    s = _session(_row(BANDIT, 1480))
    assert foes.blockers(s) == [] and foes.hint(s) is None
    [row] = foes.blockers(s, waiting=True)
    assert row["dist"] == 1480 and not row["fights"]
    seen = foes.view(s)
    assert seen["the_game_refuses"] == "wait_hour and sleep" and "has not noticed you" in seen["who"][0]
    assert "3000 units" in seen["first"]


@pytest.mark.parametrize("indoors, far, blocks", [
    (False, 2900, True), (False, 3100, False), (True, 1900, True), (True, 2100, False)])
def test_the_distance_is_the_games_own(indoors, far, blocks):
    assert bool(foes.blockers(_session(_row(BANDIT, far), indoors=indoors), waiting=True)) is blocks


@pytest.mark.parametrize("base, ft, blocks", [
    (BOAR, 36, True), (DEER, 36, True), (GUARD, 35, False), (SHEEP, 36, False)])
def test_who_would_attack_comes_from_the_master_file(base, ft, blocks):
    # A deer is as aggressive as a troll, it only lacks the courage. The game asks for the first alone.
    assert bool(foes.blockers(_session(_row(base, 1500, ft=ft)), waiting=True)) is blocks


def test_a_boar_with_no_way_to_her_still_blocks_everything():
    # "there a boar nearby, i thinks it can't reach it": the harness had taken it off the list of enemies.
    s = _session(_row(BOAR, 620, ft=36, hostile_game=1, away="no_way"))
    seen = foes.view(s)
    assert "fast_travel" in seen["the_game_refuses"] and "no way between you" in seen["who"][0]
    assert "Walk on" in seen["first"] and "Boar" in foes.hint(s)
    # AI-421: Shara read this at 100 of 255 health, with full magicka, and went through a door into a ruin
    s.cur.update(hp=100.0, possessions={"max_hp": 255.0})
    assert "Use heal now, which works. Then walk on" in foes.view(s)["first"]


def test_who_cannot_come_may_still_shoot(monkeypatch):
    """batch1_good_041 read "heal now, which works" for twelve turns while it was hit (AI-809)."""
    s = _session(_row(BOAR, 1200, ft=36, hostile_game=1, away="no_way"))
    s.cur.update(hp=120.0, possessions={"max_hp": 369.0})
    monkeypatch.setattr(foes.danger, "assess", lambda obs, turns: {"recent_damage_hp": 40.0})
    first = foes.view(s)["first"]
    assert "do not stay to heal. Walk on, out of their sight" in first and "heal now" not in first


def test_in_combat_counts_at_any_distance_and_the_dead_do_not():
    assert foes.blockers(_session(_row(BOAR, 3900, ft=36, hostile=1)))[0]["fights"]
    assert not foes.blockers(_session(_row(BOAR, 200, ft=36, hostile=1, dead=1)), waiting=True)
    near, far = _row(DEER, 900, ft=36, calm=1), _row(DEER, 1600, ft=36, calm=1)
    assert foes.blockers(_session(near)) and not foes.blockers(_session(far))


def test_what_the_game_would_refuse_is_not_even_tried(monkeypatch):
    s = _session(_row(BOAR, 620, ft=36, hostile_game=1, away="no_way"))
    monkeypatch.setattr(world_map._Pages, "open", lambda self: pytest.fail("the map was opened"))
    monkeypatch.setattr(care, "_refill", lambda *a, **k: pytest.fail("the wait menu was opened"))
    monkeypatch.setattr(chores, "recipes", lambda *a: pytest.fail("looked for a recipe"))
    monkeypatch.setattr(chores, "_mend_round", lambda *a: pytest.fail("looked for a hammer"))
    ride = world_map.travel(s, "Chorrol")
    assert ride["outcome"] == "refused_by_game" and ride["enemies_near"]
    assert care.wait_hour(s)["outcome"] == "wait_blocked"
    assert chores.brew(s)["outcome"] == chores.repair(s)["outcome"] == "hostile_near"
    for out in (ride, care.wait_hour(s), chores.brew(s), chores.repair(s)):
        assert "Boar" in out["hint"] and out["steps"] == 0


def test_a_wait_near_somebody_unaware_is_tried_and_then_explained(monkeypatch):
    s = _session(_row(BANDIT, 1480))
    monkeypatch.setattr(care, "_refill", lambda *a, **k: {"outcome": "wait_blocked", "steps": 1, "frames": 5})
    monkeypatch.setattr(care, "_close_message", lambda _: 1)
    out = care.wait_hour(s)
    assert out["steps"] == 2 and "Bandit" in out["hint"] and "has not noticed you" in out["hint"]
    s.cur["nearby"] = []
    assert "out of your sight" in care.wait_hour(s)["hint"]


@pytest.mark.parametrize("rows, hud, says", [
    ([_row(BANDIT, 1480)], ["You cannot wait when enemies are near by."], "Bandit"),
    ([], ["You cannot wait when enemies are near by."], "within 3000 units, out of your sight"),
    ([], ["Iron Key added", "You cannot wait while trespassing."], '"You cannot wait while trespassing."'),
])
def test_a_wait_until_an_hour_says_who_is_in_the_way(monkeypatch, rows, hud, says):
    """batch1_good_232 was told to "try somewhere else" five times, and ran from house to house all night."""
    s = _session(*rows)
    s.cur.update(hud=hud, game_hour=2.0)
    monkeypatch.setattr(chores.loot._Search, "step", lambda *a, **k: None)
    monkeypatch.setattr(chores.loot, "_menu", lambda session: {})
    out = chores.wait_until(s, 10)
    assert out["outcome"] == "wait_blocked" and says in out["hint"]


def test_nobody_opens_the_wait_menu_in_a_fight(monkeypatch):
    s = _session(_row(BOAR, 620, ft=36, hostile_game=1, away="no_way"))
    s.cur["game_hour"] = 2.0
    monkeypatch.setattr(chores.loot._Search, "step", lambda *a, **k: pytest.fail("the wait menu was opened"))
    assert "Boar" in chores.wait_until(s, 10)["hint"]


def test_the_map_is_not_looked_at_again_while_someone_is_after_her(monkeypatch):
    monkeypatch.setattr(trip, "coming", lambda *a, **k: None)
    monkeypatch.setattr(trip, "_quest", lambda obs: None)
    monkeypatch.setattr(trip, "_about", lambda obs: False)
    monkeypatch.setattr(trip, "_short_of_air", lambda obs: False)
    s = _session(_row(BOAR, 1900, ft=36, hostile_game=1, away="no_way"))
    s._trip = SimpleNamespace(fit=lambda *a: True, busy=False, quest=None, breathless=False,
                              stalled=lambda *a: False, rooted=lambda obs: False,
                              sees_something=lambda obs: False)
    s._map_refused_at = ([-9000.0, 0.0, 0.0], trip.AWAY)
    assert trip.heed(s, s.cur) is None
    s.cur["nearby"] = []
    assert trip.heed(s, s.cur)["outcome"] == trip.MAP_AGAIN


@pytest.mark.parametrize("other, joins", [
    (_row(BANDIT, 1480), True), (_row(BANDIT, 2400), False), (_row(BOAR, 1900, ft=36, hostile=1), True),
    (_row(DEER, 700, ft=36), False), (_row(GUARD, 700), False), (None, False)])
def test_no_practice_weapon_with_another_enemy_about(monkeypatch, other, joins):
    # shara_after_041 fled from the shrine and fought each lone pursuer with an axe, not her katana.
    foe = _row(BANDIT, 300, hostile=1, hp_base=57.0)
    s = _session(*[r for r in (foe, other) if r], hp=230.0, possessions={"max_hp": 238.0})
    s.goal = {"success": {"ready": True}}
    ref = foe["ref"].replace("0x", "")
    assert foes.company(s, ref, chores.JOINS) is joins
    assert chores.practice_fight(s, ref) is not joins


@pytest.mark.parametrize("left, others, hp, drawn, strong", [
    (4.0, 0, 230.0, "Iron Mace", 170.0),  # the next rank is eight blows away, and it would end the level
    (4.0, 0, 230.0, "Katana", 200.0),  # a match for her: AI-716
    (4.0, 4, 230.0, "Katana", 170.0),  # five guards at once: shara_after_041 fought them with the axe
    (4.0, 0, 90.0, "Katana", 170.0),  # hurt
    (16.0, 0, 230.0, "Katana", 170.0)])  # no rank can come of this fight
def test_danger_comes_before_the_level(monkeypatch, left, others, hp, drawn, strong):
    from vibqa.play import apparel, leveling, loot

    gear = {f: apparel.Weapon(name, skill, False, rating, 1.0, 200, 10, False) for f, name, skill, rating in (
        ("000000B1", "Katana", "Blade", 15), ("000000B2", "Iron Mace", "Blunt", 10))}
    guards = [_row(BANDIT, 300 + 200 * n, hostile=1, hp_base=strong) for n in range(others + 1)]
    s = _session(*guards, hp=hp, possessions={"max_hp": 238.0, "items": [
        dict(id=f, ft=33, count=1, equipped=False) for f in gear]})
    s.goal, s.apparel = {"success": {"ready": True}}, apparel.Catalog({}, gear)
    s.training = SimpleNamespace(points_left=lambda saved, skill: left)
    monkeypatch.setattr(leveling, "current", lambda session: {})
    monkeypatch.setattr(leveling, "plan", lambda saved: {"hold": True, "weapon": "Blunt"})
    monkeypatch.setattr(loot._Search, "wear", lambda self, names, blunt=False: names)
    assert chores.ready_weapon(s, guards[0]["ref"].replace("0x", "")) == drawn
