"""AI-352: the duel controller's reading of a foe (no game needed)."""

from __future__ import annotations

import json
import math
from types import SimpleNamespace

import pytest

from vibqa.play import care, duel
from vibqa.play.combat import combat_memory
from vibqa.rt_play import pilot

ME = [0.0, 0.0, 0.0]


def _facing_yaw(pos: list[float]) -> float:
    """Radians at which an actor at `pos` faces ME (found the same way the controller measures it)."""
    best = min(range(0, 3600), key=lambda t: duel.cone_err(pos, t / 10.0, ME))
    return math.radians(best / 10.0)


def _view(d: float = 120.0, act: int = 2, strat: int | None = None, los: int | None = 1,
          mp: float | None = None, reach: duel.Reach | None = None) -> duel._View:
    pos = [d, 0.0, 0.0]
    e = {"ref": "FF000001", "pos": pos, "yaw": _facing_yaw(pos), "act": act, "hp": 50.0, "hp_base": 84.0,
         "ft": 35}
    if strat is not None:
        e["strat"] = strat
    if los is not None:
        e["los"] = los
    if mp is not None:
        e["mp"] = mp
    return duel._View(e, ME, 0.0, set(), reach or duel.Reach())


def test_wind_up_in_reach_is_a_melee_threat():
    v = _view(d=120.0)
    assert v.aimed_at_us and v.melee_threat and not v.cast_threat


def test_far_wind_up_is_a_cast_unless_the_engine_says_it_fights_with_its_blade():
    assert _view(d=600.0).cast_threat
    # A melee-strategy Caitiff winding a lunge 1200 units off is not casting (rh3 trace seq 48).
    assert not _view(d=600.0, strat=duel.STRAT_MELEE_WEAPON).cast_threat


def test_an_archer_with_its_bow_up_is_open_to_a_blow():
    # p44: the Scout 00033478 never recoils from a blade it never meets; its draw is the open moment.
    for act in duel.ACT_BOW:
        assert _view(act=act, strat=duel.STRAT_RANGED_WEAPON).open
    assert not _view(act=duel.ACT_ATTACK, strat=duel.STRAT_RANGED_WEAPON).open
    assert not _view(act=5, strat=duel.STRAT_MELEE_WEAPON).open  # only an archer's bow
    assert duel.Reach().worth("power_bow") and duel.Reach().exchange("tap_bow") > duel.STRIKE_MIN


def test_ranged_magic_strategy_marks_a_caster_before_it_casts():
    v = _view(d=600.0, act=-1, strat=duel.STRAT_RANGED_MAGIC)
    assert v.ranged and v.los == 1 and v.strat == duel.STRAT_RANGED_MAGIC


def test_recoil_and_stagger_are_openings():
    assert _view(act=duel.ACT_RECOIL).open and _view(act=duel.ACT_STAGGER).open
    assert not _view(act=duel.ACT_BLOCK).open


def test_pick_opponent_keeps_the_engaged_foe_until_another_presses_in():
    cur = _view(d=300.0, act=-1)
    other = _view(d=100.0, act=-1)
    other.ref = "FF000002"
    assert duel._pick_opponent([cur, other], cur, cur.ref) is cur
    other.act = duel.ACT_ATTACK
    assert duel._pick_opponent([cur, other], cur, cur.ref) is other


def test_one_that_takes_health_back_waits_until_those_who_fall_sooner_are_down():
    # batch1_knight_032: 170 s at Gable the Traitor, who drains health, with two ghosts in reach (AI-803).
    gable, ghost, far = _view(d=110.0, act=-1), _view(d=120.0, act=-1), _view(d=900.0, act=-1)
    ghost.ref, far.ref, gable.takes_back = "FF000002", "FF000003", 4.0
    views, needs = [gable, ghost, far], {gable.ref: 60.0, ghost.ref: 28.0, far.ref: 5.0}
    pick = lambda current: duel._pick_opponent(views, gable, current, lasts=lambda v: needs[v.ref])  # noqa: E731
    assert pick(gable.ref) is ghost and pick(None) is ghost
    assert pick(ghost.ref) is ghost  # and stays with it
    needs[gable.ref] = 10.0
    assert pick(gable.ref) is gable  # nearly down: finish him
    needs[gable.ref] = None  # she cannot bring him down at all
    assert pick(gable.ref) is ghost
    gable.takes_back = 0.0
    assert pick(gable.ref) is gable
    assert duel._pick_opponent(views, gable, gable.ref) is gable


def test_a_backed_off_weak_foe_stays_the_target_over_a_fresh_one_pressing_in(monkeypatch):
    # sig_c61 seq 3506: Caitiff 2090 at 17/84 stepped back to 218, Scamp 208E (full) swinging from 181.
    def pair():
        cur = _view(d=218.0, act=-1)
        cur.hp, cur.frac = 17.0, 17.0 / 84.0
        fresh = _view(d=181.0, act=duel.ACT_ATTACK)
        fresh.ref = "FF000002"
        return cur, fresh

    cur, fresh = pair()
    assert fresh.melee_threat
    assert duel._pick_opponent([cur, fresh], cur, cur.ref) is fresh  # flag off: today's swap
    monkeypatch.setattr(duel, "FINISH_WEAK", True)
    cur, fresh = pair()
    assert duel._pick_opponent([cur, fresh], cur, cur.ref) is cur
    cur.d = 420.0  # well away: the one on us comes first again
    assert duel._pick_opponent([cur, fresh], cur, cur.ref) is fresh
    cur.d = 218.0  # only the one already engaged is held this far out
    assert duel._pick_opponent([cur, fresh], fresh, None) is fresh


def test_a_foe_under_one_landed_blow_is_finishable(monkeypatch):
    # sig_c65 seq 3443-3697: Caitiff 2093 at 6.8/84; landed blows that duel 9.6-10.8, but per_strike 6.6
    # (misses and weak bashes in) put the last-hit line at 3.3, and no tap was thrown for 250 ticks.
    v = _view(d=140.0)
    v.hp = 6.8
    v.reach.ledger = {"bash": [6.0, 22.1, 37.5], "power_recoil": [15.0, 178.5, 39.9],
                      "tap_recoil": [10.0, 4.9, 9.4]}
    blows = [9.6, 10.8, 10.6, 10.2, 10.3]
    assert round(v.reach.per_strike, 1) == 6.6
    assert not duel._finishable(v, blows)  # flag off: today's 3.3 line
    monkeypatch.setattr(duel, "LAST_LANDED", True)
    assert duel._finishable(v, blows)
    assert not duel._finishable(v, [10.3])  # one blow is not a measure
    v.hp = 9.0  # 0.8 x 10.2 = 8.2: one blow may not end it
    assert not duel._finishable(v, blows)
    v.hp = 2.0
    assert duel._finishable(v, [])  # LAST_HP still holds


def test_reach_learns_landed_blows():
    r = duel.Reach()
    for d in (120.0, 140.0, 160.0):
        r.landed(d)
    assert r.ours >= 140.0
    assert r.to_json()["our_hits"]


@pytest.mark.parametrize("case", [
    "kill", "zero_first", "unknown_hp", "other_kill", "other_gone", "other_live", "lost",
])
def test_lethal_power_requires_a_confirmed_death(monkeypatch, tmp_path, case):
    # nat_01_zf t3831: the foe's last 5.3 HP vanished with the live actor stats.
    monkeypatch.setattr(duel, "LEDGER", True)
    other = case.startswith("other")
    foe = dict(ref="FF000EBA", base="0003DC25", ft=35, pos=[0, 80, 0], dead=0, hostile=1,
               act=duel.ACT_RECOIL, hp_base=44, hp=None if case == "unknown_hp" else 8.6)
    far = dict(foe, ref="FF000EBB", base="00000007", pos=[0, 1200, 0], hp=44, act=duel.ACT_NONE)

    def obs(act, hp, *near):
        return dict(mode=1, pos=ME, rot=[0, 0], hp=hp, fatigue=219, frames_run=4,
                    body=dict(weapon_out=1, act=act), nearby=[*near, *([far] if other else [])])

    s = SimpleNamespace(cur=obs(duel.ACT_NONE, 100, foe), seq=0, dir=tmp_path)
    left = {"unknown_hp": None, "zero_first": 0.0}.get(case, 5.3)
    end = [] if case in ("other_gone", "lost") else [dict(foe, dead=1, hp=None)]
    if case == "other_live":
        end = [dict(foe, hostile=0, hp=left)]  # still present, no longer in the hostile views
    samples = iter([obs(duel.ACT_ATTACK, 99, dict(foe, hp=left, pos=[0, 107, 0])),
                    obs(duel.ACT_FOLLOW, 97, *end), dict(mode=2)])

    def step(turn, kind):
        if not s.seq:
            assert kind == "duel_power"
        s.seq += 1
        s.cur = next(samples)
        return s.cur

    s.step = step
    result = duel.duel(s, far["ref"] if other else foe["ref"])
    trace = json.loads((tmp_path / "duel_trace.jsonl").read_text().splitlines()[-1])
    reach = s._duel_reach[foe["base"]].to_json()
    if case == "lost":
        assert result["outcome"] == "lost" and not reach["our_hits"] and not trace["strikes"]
        assert trace["dealt_lost"] == [3.3, 1.0]
        return
    assert result["outcome"] == ("menu_opened" if other else "killed")
    assert result.get("also_killed", []) == ([foe["ref"]] if case == "other_kill" else [])
    damage = {"unknown_hp": 0.0, "other_gone": 3.3, "other_live": 3.3}.get(case, 8.6)
    assert trace["strikes"] == [["power_recoil", damage, 3.0]]
    assert trace["dealt_lost"] == [damage, 3.0]
    assert reach["ledger"] == {"power_recoil": [1, damage, 3.0]}
    assert reach["our_hits"] == ([107] if case in ("kill", "other_kill") else [])


class _Walkway:
    """A pathgrid along +y at z=500 (a narrow Oblivion walkway), with a lower floor off to the east."""

    def __init__(self):
        self.pts = [[0.0, float(y), 500.0] for y in range(-1200, 1201, 400)]
        self.pts += [[600.0, float(y), 0.0] for y in range(-1200, 1201, 400)]
        n = 7
        self.adj = [[j for j in (i - 1, i + 1) if 0 <= j < n] for i in range(n)]
        self.adj += [[n + j for j in (i - 1, i + 1) if 0 <= j < n] for i in range(n)]

    def near(self, x, y, radius):
        out = [(math.hypot(p[0] - x, p[1] - y), i) for i, p in enumerate(self.pts)]
        return sorted(o for o in out if o[0] <= radius)


def test_ledges_refuse_steps_off_a_walkway():
    grid = _Walkway()
    # On the walkway, 100 units east of its line, facing north (+y): east is the drop.
    assert duel._ledges(grid, [100.0, 0.0, 500.0], 0.0) == frozenset({"right"})
    # Facing east: back takes us toward the line, forward off the edge.
    assert duel._ledges(grid, [100.0, 0.0, 500.0], 90.0) == frozenset({"forward"})
    # Down on the lower floor: its own grid at z=0; the walkway above is no ground at this height.
    assert "left" not in duel._ledges(grid, [600.0, 0.0, 0.0], 0.0)


def test_ledges_off_the_walkway_above_a_drop_allow_only_steps_back_to_it():
    # sig_p43 t1207: dodges left us on an unmapped slope at z 463 beside the walkway, mapped floor 400
    # below; one recovery backstep slid us 383 units down. Here: 250 east of the walkway, facing north.
    grid = _Walkway()
    assert duel._ledges(grid, [250.0, 0.0, 440.0], 0.0) == frozenset({"back", "right"})
    # Without the floor far below, an unmapped yard beside a path is no drop: no opinion.
    high = _Walkway()
    high.pts, high.adj = high.pts[:7], high.adj[:7]
    assert duel._ledges(high, [250.0, 0.0, 440.0], 0.0) == frozenset()


def test_ledges_say_nothing_off_the_grid():
    assert duel._ledges(_Walkway(), [3000.0, 0.0, 500.0], 0.0) == frozenset()
    assert duel._ledges(None, [0.0, 0.0, 0.0], 0.0) == frozenset()


class _Idx:
    load_doors = {"0001D11A"}


class _Sess:
    names_index = _Idx()


def _row(ref, ft, pos, **kw):
    return {"ref": ref, "ft": ft, "pos": pos, **kw}


def _obs(second_hostile: int, first_at: float = 400.0):
    npc = next(k for k, v in duel.P.FORM_TYPES.items() if v == "NPC_")
    door = next(k for k, v in duel.P.FORM_TYPES.items() if v == "DOOR")
    return {"pos": [0.0, 0.0, 0.0], "nearby": [
        _row("FF0020B0", npc, [first_at, 0.0, 0.0], hostile=1, dead=0),
        _row("FF0020B1", npc, [950.0, 0.0, 0.0], hostile=second_hostile, dead=0),
        _row("0001D11A", door, [-150.0, 0.0, 0.0]),
    ]}


def test_pull_leads_a_foe_away_from_its_sleeping_kin():
    plan = duel.pull_plan(_Sess(), _obs(0), "FF0020B0")
    assert plan and plan["door"] == "0001D11A" and plan["quiet"] == ["FF0020B1"]


def test_pull_takes_an_alerted_pair_through_the_door_while_both_are_off():
    plan = duel.pull_plan(_Sess(), _obs(1), "FF0020B0")
    assert plan and plan["door"] == "0001D11A" and plan["crowd"] == ["FF0020B1"]


def test_do_not_bring_an_unseen_upstairs_foe_through_a_door(monkeypatch):
    # sig_p44, sig_p47. The second foe was far above us until both followed through a door.
    monkeypatch.setenv("VIBQA_DUEL_FLOOR_PULL", "1")
    obs = _obs(1)
    other = obs["nearby"][1]
    other.update(pos=[200, 0, 990], los=0)
    assert duel.pull_plan(_Sess(), obs, "FF0020B0") is None
    other["los"] = 1
    assert duel.pull_plan(_Sess(), obs, "FF0020B0")["door"] == "0001D11A"
    other["los"] = 0
    obs["nearby"].append(_row("FF0020B2", other["ft"], [0, 800, 0], hostile=1, dead=0, los=0))
    assert duel.pull_plan(_Sess(), obs, "FF0020B0")["door"] == "0001D11A"



def test_no_pull_once_one_of_the_pair_is_on_us():
    assert duel.pull_plan(_Sess(), _obs(1, first_at=150.0), "FF0020B0") is None


def test_strike_ledger_rules_out_a_losing_class_after_exploring():
    from vibqa.play.duel import Reach

    r = Reach()
    assert r.worth("lunge_idle")  # untried against this kind: explore
    r.book("lunge_idle", 4.0, 14.0)
    r.book("lunge_idle", 5.0, 12.0)
    assert not r.worth("lunge_idle")  # it struck back harder than we hit
    r.book("lunge_follow", 9.0, 0.0)
    r.book("lunge_follow", 8.0, 0.0)
    assert r.worth("lunge_follow")
    assert r.power_on_recoil()  # priors favour a power attack into a recoil
    for _ in range(4):
        r.book("power_recoil", 3.0, 6.0)
        r.book("tap_recoil", 4.0, 0.5)
    assert not r.power_on_recoil()


def test_a_tap_that_costs_nothing_does_not_rule_out_the_power_attack():
    # AI-497. onward_try_049 on zombies: 118 taps at 6.2 for 1.1, and not one power attack.
    r = duel.Reach()
    r.ledger["tap_recoil"] = [46, 314.6, 11.6]
    assert r.power_on_recoil()  # untried: try it
    r.ledger["power_recoil"] = [2, 40.0, 6.0]
    assert r.power_on_recoil()
    # The bandits: 15.5 for 0.8 against 1.9 for nothing at all.
    r.ledger = {"tap_recoil": [31, 58.9, 0.0], "power_recoil": [14, 217.0, 11.2]}
    assert r.power_on_recoil()
    # Ruma Camoran: 10.0 for 3.0 against 5.6 for nothing.
    r.ledger = {"tap_recoil": [15, 84.0, 0.0], "power_recoil": [15, 150.0, 45.0]}
    assert not r.power_on_recoil()


def test_a_long_weapon_reaches_farther():
    gear = SimpleNamespace(weapons={"000229B8": SimpleNamespace(reach=1.3), "00000002": SimpleNamespace(
        reach=0.6), "00000003": SimpleNamespace(reach=0.0)})
    s = SimpleNamespace(apparel=gear)

    def arm(form):
        return duel.arm_reach(s, {"possessions": {"items": [{"id": f"0x{form}", "equipped": True}]}})

    assert (arm("000229B8"), arm("00000002"), arm("00000003"), arm("00000004")) == (1.3, 0.6, 1.0, 1.0)


def test_one_lucky_lunge_teaches_no_longer_reach_than_the_game_has():
    # AI-618. rt_life_12 hit a skeleton while she ran in from 225 and then swung 20 times from 205 to 213.
    r = duel.Reach(ours=163.0, slack=25.0)
    r.holds(163.0 + duel.REACH_SPARE)
    r.landed(225.0)
    assert (r.ours, r.slack) == (171.0, 0.0) and r.our_hits == [225.0]
    r = duel.Reach(ours=150.0, slack=25.0)
    r.holds(171.0)
    assert (r.ours, r.slack) == (150.0, 21.0)
    r.landed(165.0)
    assert (r.ours, r.slack) == (165.0, 6.0)
    # What an earlier fight taught wrongly goes as soon as the rule for this body is known.
    r = duel.Reach()
    r.landed(500.0)
    assert r.ours == duel.REACH_MOST
    r.holds(171.0)
    assert r.ours == 171.0
    big = duel.Reach(ours=163.0)
    big.holds(240.0)  # an ogre is broader: its own rule
    big.landed(225.0)
    assert big.ours == 225.0


def test_a_short_weapon_keeps_the_reach_that_the_game_gives_it():
    """A dagger hit an ogre once from 216, and struck at it from 167 for the next whole fight (AI-865)."""
    ogre = "0007B7D6"
    r = duel.short_reach(SimpleNamespace(bodies={ogre: (76.0, 63.6)}), 0.6, f"0x{ogre}")
    r.landed(216.0)
    r.missed(120.0)
    r.missed(240.0)
    assert (r.ours, r.slack) == (158.0, 0.0)


def test_finish_margin_keeps_a_won_fight():
    # sig_p16: 24 HP left, the Scamp at 22.9, 57 dealt for 68 lost, 80 magicka of 10.9-cost heals.
    heals = (80 // 10.9) * duel.HEAL_PER
    assert duel.finish_margin(24.0, 22.9, 57.0, 68.0, heals) > 0
    # Out of magicka against a fresh Clannfear at 20 HP: leave.
    assert duel.finish_margin(20.0, 126.0, 0.0, 0.0, 0.0) < 0


def test_potions_counts_single_restore_effects():
    class Magic:
        def describe(self, fid):
            def fx(name, bad=False):
                return {"effects": [{"effect": name, "range": "self", "detrimental": bad}]}

            return {"000000A1": fx("Restore Magicka"), "000000A2": fx("Restore Fatigue"),
                    "000000A3": fx("Damage Health", True)}.get(fid, {})

    class S:
        magic = Magic()

    obs = {"possessions": {"items": [
        {"id": "000000A1", "ft": 40, "count": 2}, {"id": "000000A2", "ft": 40, "count": 1},
        {"id": "000000A3", "ft": 40, "count": 1}, {"id": "000000A1", "ft": 25, "count": 9},
    ]}}
    assert duel._potions(S(), obs) == {"Restore Magicka": 2, "Restore Fatigue": 1}


def test_restore_after_kill_waits_only_when_hurt_and_closes_a_refusal(monkeypatch):
    from types import SimpleNamespace

    from vibqa.play import care

    calls = []
    monkeypatch.setattr(care, "risk", lambda obs, *a, **k: None)
    monkeypatch.setattr(care, "_close_message", lambda s: 2)

    def fake_wait(session):
        calls.append(1)
        return {"outcome": "wait_blocked", "steps": 1, "frames": 5}

    monkeypatch.setattr(care, "wait_hour", fake_wait)
    full = {"mode": 1, "hp": 176.0, "mp": 88.0, "possessions": {"max_hp": 176.0, "max_mp": 88.0}}
    assert care.restore_after_kill(SimpleNamespace(cur=full)) is None and not calls
    hurt = dict(full, hp=92.0)
    out = care.restore_after_kill(SimpleNamespace(cur=hurt))
    assert calls == [1] and out["steps"] == 3 and out["message_closed"] is True


def test_a_foe_a_storey_above_does_not_block_the_crowd_pull():
    # sig_p26 (Rending Halls): a Dremora 194 across the floor but 1000 above read as "already on us".
    npc = next(k for k, v in duel.P.FORM_TYPES.items() if v == "NPC_")
    obs = _obs(1)
    obs["nearby"].append(_row("FF0020B2", npc, [150.0, 0.0, 1000.0], hostile=1, dead=0))
    plan = duel.pull_plan(_Sess(), obs, "FF0020B0")
    assert plan and plan["door"] == "0001D11A" and "FF0020B2" in plan["crowd"]
    # The same foe on our floor is on us: no walk to the door under its blade.
    obs["nearby"][-1]["pos"] = [150.0, 0.0, 0.0]
    assert duel.pull_plan(_Sess(), obs, "FF0020B0") is None


def test_escape_door_is_the_nearest_load_door_in_reach():
    obs = _obs(1, first_at=150.0)
    assert duel.escape_door(_Sess(), obs) == "0001D11A"
    obs["nearby"][-1]["pos"] = [-3000.0, 0.0, 0.0]  # beyond ESCAPE_DOOR
    assert duel.escape_door(_Sess(), obs) is None


def test_a_locked_door_is_no_way_out_of_a_fight(monkeypatch):
    """AI-467: four goblins at Odiil Farm, and each fight ended at the farmhouse in the lockpick menu."""
    from vibqa.play import skills

    obs, sess = _obs(1, first_at=150.0), _Sess()
    sess.keyed_doors = {"0001D11A"}
    assert duel.escape_door(sess, obs) is None
    monkeypatch.setattr(skills, "lock_key", lambda session, now, ref: {"carried": True})
    assert duel.escape_door(sess, obs) == "0001D11A"
    # The first time only the prompt at the door tells.
    monkeypatch.setattr(skills, "lock_key", lambda session, now, ref: None)
    monkeypatch.setattr(skills, "go_to", lambda s, door: {"outcome": "arrived", "steps": 4, "frames": 40})
    sess = _Sess()
    sess.cur = {"cell_id": "0x0001D0C8", "mode": 1, "pos": [0.0, 0.0, 0.0], "nearby": [], "hud": ["Easy"],
                "target": {"ref": "0x0001D11A", "form_type": 24}}
    sess.step = lambda *a: pytest.fail("the lock was tried")
    assert duel.escape(sess, "0001D11A")["outcome"] == "escape_locked"
    assert sess.keyed_doors == {"0001D11A"}


def test_an_escape_door_is_close_and_level_with_us(monkeypatch):
    # sig_p47 t3114: the escape door stood 250 up a ramp on our pathgrid part; the walk under fire wandered
    # to 793 away and lost 58 HP before timing out. Doors up a ramp or across the hall are not escapes.
    from types import SimpleNamespace

    from vibqa.play import floorroute

    monkeypatch.setattr(floorroute, "part_at", lambda grid, pos: 0)  # one connected part, ramp and all
    sess = _Sess()
    sess.nav = SimpleNamespace(for_cell=lambda cell: object())
    obs = dict(_obs(1, first_at=150.0), cell_id="0x0001D0C7")
    monkeypatch.setattr(duel.P, "is_interior", lambda o: True)
    obs["nearby"][-1]["pos"] = [-240.0, 0.0, 250.0]
    assert duel.escape_door(sess, obs) is None
    assert duel._same_floor(sess, obs, obs["nearby"][-1])  # still "same floor" for a pull, not an escape
    obs["nearby"][-1]["pos"] = [-1500.0, 0.0, 0.0]
    assert duel.escape_door(sess, obs) is None
    obs["nearby"][-1]["pos"] = [-1100.0, 0.0, 60.0]
    assert duel.escape_door(sess, obs) == "0001D11A"


def test_escape_fights_the_first_to_follow_and_rests_when_none_do(monkeypatch):
    """AI-352 sig_p35/p36: two or three on us and losing. Through the door, one at a time or a rest."""
    from vibqa.play import skills

    npc = next(k for k, v in duel.P.FORM_TYPES.items() if v == "NPC_")

    class S:
        def __init__(self, follower):
            self.cur = {"cell_id": "0x0001D0C8", "mode": 1, "pos": [0.0, 0.0, 0.0], "nearby": []}
            self.seq = 1
            self.follower = follower
            self.n = 0

        def step(self, tf, kind):
            self.n += 1
            if kind == "escape_door":
                self.cur = {"cell_id": "0x00021072", "mode": 1, "pos": [0.0, 0.0, 0.0], "nearby": [],
                            "frames_run": 5}
            elif self.follower and self.n >= 3:
                self.cur = dict(self.cur, nearby=[
                    _row("FF00209C", npc, [200.0, 0.0, 0.0], hostile=1, dead=0)])
            self.cur.setdefault("frames_run", 15)
            return self.cur

    monkeypatch.setattr(skills, "go_to", lambda s, door: {"outcome": "arrived", "steps": 4, "frames": 40})
    monkeypatch.setattr(duel.P, "compile_action", lambda a, seq, real=duel.P.compile_action: (
        real(a, seq) and None))
    out = duel.escape(S(True), "0001D11A")
    assert out["outcome"] == "pulled" and out["first"] == "FF00209C"
    s = S(False)
    out = duel.escape(s, "0001D11A")
    assert out["outcome"] == "escaped" and s._escapes == {"0x0001D0C8": 1}


def test_foes_that_follow_through_a_door_are_fought_not_fled_again(monkeypatch):
    # sig_p44 t5282-t5559: both Blood Feast beasts followed three escapes in a row; each follow-up duel
    # left "outnumbered" again and the ping-pong took 166 HP to 0. The one that came counts at once, the
    # other as soon as it is on this side too, and not where it was left (AI-871: batch1_knight_084).
    from types import SimpleNamespace

    from vibqa.play import care

    calls = []

    def fake_duel(session, ref):
        calls.append(ref)
        if len(calls) == 1:
            return {"outcome": "outnumbered", "door": "0001D11A", "engaged": ["FF0020D9", "FF0020DB"],
                    "steps": 1, "frames": 10}
        return {"outcome": "killed", "steps": 1, "frames": 10}

    monkeypatch.setattr(duel, "pull", lambda s, ref: None)
    monkeypatch.setattr(duel, "duel", fake_duel)
    monkeypatch.setattr(duel, "escape", lambda s, door: {"outcome": "pulled", "first": "FF0020D9", "steps": 2,
                                                          "frames": 20, "escape": door})
    monkeypatch.setattr(care, "_duel_mode", lambda s: True)
    monkeypatch.setattr(care, "_after_kill", lambda s, r: None)
    s = SimpleNamespace(cur={"cell_id": "0x0001D0C8", "mode": 1, "interior": 1},
                        _escapes={"0x0001D0C8": 3, "0x00000001": 2})
    monkeypatch.setattr(duel.P, "is_interior", lambda obs: bool(obs.get("interior")))
    out = care.attack(s, "FF0020D9", style="duel")
    assert out["outcome"] == "killed" and calls == ["FF0020D9", "FF0020D9"]
    assert combat_memory(s).door_followers == {"FF0020D9"} and s._escapes == {"0x00000001": 2}
    assert duel._followed(s, s.cur, "FF0020D9") and not duel._followed(s, s.cur, "FF0020DB")
    outside = {"cell_id": "0x00021072", "mode": 1}
    assert duel._followed(s, outside, "FF0020DB") and duel._followed(s, s.cur, "FF0020DB")


def test_who_stayed_outside_is_no_follower_in_the_next_square_of_the_land():
    from types import SimpleNamespace

    s, land = SimpleNamespace(), {"cell_id": "0x0005CF74", "interior": 0}
    duel.leave_behind(s, ["FF0049C7"], duel.space(land))
    assert not duel._followed(s, {**land, "cell_id": "0x0005CF72"}, "FF0049C7")


def test_an_escape_does_not_stop_for_the_next_of_the_pack(monkeypatch):
    from types import SimpleNamespace

    from vibqa.play import skills, trip

    seen = []
    monkeypatch.setattr(skills, "go_to", lambda s, door: seen.append(trip.rushing(s)) or {
        "outcome": "stuck", "steps": 1, "frames": 9})
    s = SimpleNamespace(cur={"cell_id": "0x0001D0C8", "mode": 1})
    assert duel.escape(s, "0001D11A")["outcome"] == "escape_stuck"
    assert seen == [True] and not trip.rushing(s)


def _failed_escape(monkeypatch, esc_outcome, after):
    from types import SimpleNamespace

    from vibqa.play import care

    npc = next(k for k, v in duel.P.FORM_TYPES.items() if v == "NPC_")
    calls = []
    s = SimpleNamespace(cur={"cell_id": "0x0001D0C7", "mode": 1, "pos": [0.0, 0.0, 0.0], "nearby": [
        _row("FF002089", npc, [300.0, 0.0, 0.0], hostile=1, dead=0),
        _row("FF002087", npc, [120.0, 0.0, 0.0], hostile=1, dead=0)]})

    def fake_duel(session, ref):
        calls.append(ref)
        if len(calls) == 1:
            return {"outcome": "outnumbered", "door": "0001D11A", "engaged": ["FF002087", "FF002089"],
                    "steps": 1, "frames": 10}
        return {"outcome": "killed", "steps": 1, "frames": 10}

    def fake_escape(session, door):
        session.cur.update(after)
        return {"outcome": esc_outcome, "steps": 2, "frames": 20, "escape": door}

    monkeypatch.setattr(duel, "pull", lambda s, ref: None)
    monkeypatch.setattr(duel, "duel", fake_duel)
    monkeypatch.setattr(duel, "escape", fake_escape)
    monkeypatch.setattr(care, "_duel_mode", lambda s: True)
    monkeypatch.setattr(care, "_after_kill", lambda s, r: None)
    monkeypatch.setattr(care, "restore_after_kill", lambda s: None)
    return s, care.attack(s, "FF002089", style="duel"), calls


def test_a_failed_escape_fights_on_against_the_nearest_foe(monkeypatch):
    # sig_p47 t3114-t3144: escape_timeout handed control back mid-fight; the model then walked through a
    # door with both foes on it. Still in the cell with them close: fight the nearest, and stop running.
    s, out, calls = _failed_escape(monkeypatch, "escape_timeout", {})
    assert out["outcome"] == "other_killed" and calls == ["FF002089", "FF002087"]
    assert out["also_killed"] == ["FF002087"] and out["steps"] == 4
    assert out["before"]["outcome"] == "outnumbered"
    assert combat_memory(s).door_followers == {"FF002087", "FF002089"}


def test_an_escape_through_a_cell_change_or_menu_does_not_fight_on(monkeypatch):
    for outcome, after in (("escape_arrived", {"cell_id": "0x0001D0C8"}),
                           ("escape_menu_opened", {"mode": 3}), ("escape_timeout", {"nearby": []})):
        s, out, calls = _failed_escape(monkeypatch, outcome, after)
        assert out["outcome"] == "outnumbered" and calls == ["FF002089"], outcome
        assert not combat_memory(s).door_followers


def test_hp_low_with_a_planned_exit_leaves_by_it_instead_of_handing_back(monkeypatch):
    # AI-352: hp_low (not cornered) under the planner carries the verified way back to cleared ground.
    from types import SimpleNamespace

    from vibqa.play import care

    used = []
    monkeypatch.setattr(duel, "pull", lambda s, ref: None)
    monkeypatch.setattr(duel, "duel", lambda s, ref: {"outcome": "hp_low", "door": "0001D0E3",
                                                     "engaged": ["FF00207D"], "steps": 1, "frames": 10})
    monkeypatch.setattr(duel, "escape", lambda s, door: used.append(door) or {
        "outcome": "escaped", "steps": 2, "frames": 20, "escape": door})
    monkeypatch.setattr(care, "_duel_mode", lambda s: True)
    monkeypatch.setattr(care, "_after_kill", lambda s, r: None)
    monkeypatch.setattr(care, "restore_after_kill",
                        lambda s: {"outcome": "restored", "steps": 3, "frames": 30})
    s = SimpleNamespace(cur={"cell_id": "0x0001D0C8", "mode": 1})
    out = care.attack(s, "FF00207D", style="duel")
    assert used == ["0001D0E3"] and out["escape"]["outcome"] == "escaped"
    assert out["wait"]["outcome"] == "restored"
    # Without a planned door, hp_low goes back to the model as before.
    monkeypatch.setattr(duel, "duel", lambda s, ref: {"outcome": "hp_low", "steps": 1, "frames": 10})
    used.clear()
    assert care.attack(s, "FF00207D", style="duel")["outcome"] == "hp_low" and not used


def test_at_the_door_a_second_alert_keeps_us_on_this_side(monkeypatch):
    # AI-352 c10 t1582-t2093: a second foe woke during the walk back to the entry door; we crossed and both
    # arrived 25 frames apart. The planner's last check at the door keeps the fight here, with the first.
    monkeypatch.setattr(duel, "RETREAT_FIRST", True)
    from vibqa.play import engagement, skills

    steps = []

    class S:
        goal = {"finish_targets": ["Sigil Stone"]}

        def __init__(self):
            self.cur = {"cell_id": "0x0001D0C8", "mode": 1, "pos": [0.0, 0.0, 0.0], "nearby": []}
            self.seq = 1

        def step(self, tf, kind):
            steps.append(kind)
            self.cur = dict(self.cur, frames_run=5)
            return self.cur

    monkeypatch.setenv("VIBQA_DUEL_ENGAGEMENT", "1")
    monkeypatch.setattr(skills, "go_to", lambda s, door: {"outcome": "arrived", "steps": 4, "frames": 40})
    monkeypatch.setattr(duel.P, "compile_action", lambda a, seq, real=duel.P.compile_action: (
        real(a, seq) and None))
    monkeypatch.setattr(engagement, "plan",
                        lambda s, obs, ref: {"door": "0001D0E3", "crowd": [], "quiet": []})
    monkeypatch.setattr(engagement, "safe_to_cross", lambda s, obs, ref: False, raising=False)
    out = duel.pull(S(), "FF002084")
    assert out["outcome"] == "pulled" and out["first"] == "FF002084" and out["abort"] == "second_alert"
    out = duel.escape(S(), "0001D0E3")
    assert out["outcome"] == "escape_aborted" and "pull_door" not in steps and "escape_door" not in steps
    # A check that fails vetoes too under the planner (never cross blind into a pack).
    monkeypatch.setattr(engagement, "safe_to_cross", lambda s, obs, ref: 1 / 0)
    assert duel.escape(S(), "0001D0E3")["outcome"] == "escape_aborted"
    # The planner says it is still safe: through the door as before.
    monkeypatch.setattr(engagement, "safe_to_cross", lambda s, obs, ref: True)
    duel.escape(S(), "0001D0E3")
    assert "escape_door" in steps
    # Without the planner nothing is vetoed.
    steps.clear()
    monkeypatch.setenv("VIBQA_DUEL_ENGAGEMENT", "0")
    monkeypatch.setattr(engagement, "safe_to_cross", lambda s, obs, ref: False)
    duel.escape(S(), "0001D0E3")
    assert "escape_door" in steps


def test_a_door_that_lifts_us_within_the_cell_is_a_crossing(monkeypatch):
    # AI-352 c06 t6032: 000C529F moved us dz +1267 inside Blood Feast; read as `pull_door_failed`.
    from vibqa.play import skills

    class S:
        def __init__(self, lift):
            self.cur = {"cell_id": "0x0001D0C8", "mode": 1, "pos": [0.0, 0.0, 0.0], "nearby": []}
            self.seq, self.lift = 1, lift

        def step(self, tf, kind):
            if kind == "escape_door":
                self.cur = dict(self.cur, pos=[0.0, 0.0, self.lift])
            self.cur = dict(self.cur, frames_run=15)
            return self.cur

    monkeypatch.setattr(skills, "go_to", lambda s, door: {"outcome": "arrived", "steps": 4, "frames": 40})
    monkeypatch.setattr(duel.P, "compile_action", lambda a, seq, real=duel.P.compile_action: (
        real(a, seq) and None))
    assert duel.escape(S(1267.0), "000C529F")["outcome"] == "escaped"
    assert duel.escape(S(0.0), "000C529F")["outcome"] == "escape_door_failed"


@pytest.mark.parametrize("hp, mp, used, strong", [
    (200, 146, False, True), (290, 146, False, False),  # not all of it is needed
    (200, 60, False, False), (200, 60, True, True), (200, 40, True, False)])  # no changing to and fro
def test_the_strong_heal_comes_first_above_half_health_too(hp, mp, used, strong):
    assert duel.strong_first(hp, 307, mp, {"gain": 25.0, "cost": 44.0}, used) is strong


def test_the_strong_heal_is_found_with_its_cost_at_her_skill():
    # Live (heal_live_03): Heal Major Wounds took 42 magicka at Restoration 59 and gave 25 health.
    heal = {"effect": "Restore Health", "code": "REHE", "range": "self", "duration": 0, "detrimental": False,
            "hostile": False}
    book = {"000A9822": {"kind": "spell", "name": "Heal Major Wounds", "effects": [dict(heal, magnitude=25)]},
            "00000136": {"kind": "spell", "name": "Heal Minor Wounds", "effects": [dict(heal, magnitude=8)]}}
    magic = SimpleNamespace(describe=lambda fid: book.get(fid, {}))
    her = SimpleNamespace(saved_stats={"skills": {"Restoration": 59}})
    known = [{"id": "00000136"}, {"id": "000A9822"}]
    found = duel.strong_heal(her, known, magic)
    assert found["id"] == "000A9822" and found["gain"] == 25 and found["cost"] == pytest.approx(42, abs=1.5)
    assert duel.fight_heal(known, magic, None)[0] == "00000136"
    assert duel.strong_heal(her, known[:1], magic) is None


@pytest.mark.parametrize("bites,near,worth", [
    ([], 1, True), ([9.0, 10.0], 1, True), ([9.0], 2, False), ([20.0], 1, False), ([4.0], 2, True),
    ([2.0], 3, False)])
def test_a_heal_with_a_foe_at_our_heels_has_to_outweigh_the_bites(bites, near, worth):
    assert duel.heal_pressed(25.0, bites, near) is worth


def test_what_berserk_lifted_is_no_measure_for_the_rest_of_the_session():
    # AI-502: 499 for a minute, and then 65% of that asked of a full bar of 284. No power attack came again.
    berserk = {"code": "FOFA", "active": True, "magnitude": 200, "remaining_s": 40.0, "spell_id": "00047AD3"}
    lasting = {"code": "FOAT", "active": True, "magnitude": 10, "remaining_s": None, "spell_id": "00022A40"}

    def seen(fatigue: float, *effects: dict) -> dict:
        return {"fatigue": fatigue, "possessions": {"effects": [lasting, *effects]}}

    s = SimpleNamespace()
    assert duel._power_floor(s, seen(284.0)) == pytest.approx(duel.FATIGUE_SHARE * 284.0)
    assert duel._power_floor(s, seen(499.0, berserk)) == pytest.approx(duel.FATIGUE_SHARE * 499.0)
    assert duel._power_floor(s, seen(120.0)) == pytest.approx(duel.FATIGUE_SHARE * 284.0)
    assert duel._full_fatigue(s, seen(200.0, {**berserk, "active": False})) == 284.0
    assert duel._power_floor(s, seen(120.0), sure=True) == pytest.approx(duel.SURE_SHARE * 284.0)
    s._practice_fight = True
    assert duel._power_floor(s, seen(284.0), sure=True) == float("inf")


class _Paths:
    """A mapped path from west to east along y = 0."""

    pts = [(x, 0.0, 0.0) for x in range(-600, 601, 100)]
    adj = [[j for j in (i - 1, i + 1) if 0 <= j < 13] for i in range(13)]

    def near(self, x, y, radius):
        found = ((math.hypot(p[0] - x, p[1] - y), i) for i, p in enumerate(self.pts))
        return sorted(f for f in found if f[0] <= radius)


def test_with_something_behind_her_she_circles_to_free_ground():
    paths, foe = _Paths(), [0.0, 0.0, 0.0]
    assert duel._way_round(paths, [], [130.0, 0.0, 0.0], foe) is None  # the path goes on behind her
    # North of it, nothing known behind her. Facing south, her right is west.
    assert duel._way_round(paths, [], [30.0, 126.0, 0.0], foe) == "left"
    assert duel._way_round(paths, [], [-30.0, 126.0, 0.0], foe) == "right"
    assert duel._way_round(paths, [], [30.0, 126.0, 0.0], foe, {"left"}) == "right"
    assert duel._way_round(paths, [], [30.0, 126.0, 0.0], foe, {"left", "right"}) is None
    # Somebody walked there: free ground, whatever the map says.
    assert duel._way_round(paths, [[50.0, 220.0, 5.0]], [30.0, 126.0, 0.0], foe) is None
    assert duel._way_round(paths, [[50.0, 220.0, 300.0]], [30.0, 126.0, 0.0], foe) == "left"  # a floor above
    # Nothing mapped: no opinion.
    assert duel._way_round(None, [], [30.0, 126.0, 0.0], foe) is None
    assert duel._way_round(paths, [], [30.0, 5126.0, 0.0], [0.0, 5000.0, 0.0]) is None


def test_each_patch_of_ground_is_noted_once():
    spots = {}
    duel._footing(spots, [0.0, 0.0, 0.0], [5.0, 5.0, 2.0], [60.0, 0.0, 0.0], None)
    assert len(spots) == 2


def _still(ref="000C5403", **more):
    return {"ref": ref, "base": "0x000C5401", "ft": 36, "pos": [0, 80, 0], "mid": [0, 80, 88], "rad": 38.0,
            "life": 0, "dead": 0, "hostile": 0, "hp": 198.0, "hp_base": 198.0, "yaw": 0.0, **more}


def _swinger(tmp_path, foe):
    """She strikes and strikes, and it never loses a point."""
    def obs(act):
        return dict(mode=1, pos=ME, rot=[0, 0], hp=400, fatigue=300, frames_run=4,
                    body=dict(weapon_out=1, act=act), nearby=[dict(foe)])

    s = SimpleNamespace(cur=obs(duel.ACT_NONE), seq=0, dir=tmp_path)

    def step(turn, kind):
        s.seq += 1
        s.cur = obs((duel.ACT_ATTACK, duel.ACT_FOLLOW, duel.ACT_NONE)[s.seq % 3])
        return s.cur

    s.step = step
    return s


@pytest.mark.parametrize("more, blows", [({}, duel.DRY_LIFELESS), ({"act": -1}, duel.DRY)])
def test_blows_that_do_nothing_end_the_fight(monkeypatch, tmp_path, more, blows):
    """Two wisps that the game had not brought to life took 172 blows (AI-889)."""
    monkeypatch.setattr(duel, "LEDGER", True)
    s = _swinger(tmp_path, foe := _still(**more))
    result = duel.duel(s, foe["ref"])
    trace = json.loads((tmp_path / "duel_trace.jsonl").read_text().splitlines()[-1])
    assert result["outcome"] == "no_hit" and len(trace["strikes"]) == blows and result["hint"]
    again = duel.refusal(s, foe["ref"])
    assert (again or {}).get("outcome") == (None if more else "no_hit")
    s.cur["nearby"][0]["act"] = -1  # it has come to life
    assert duel.refusal(s, foe["ref"]) is None


def test_a_body_is_not_attacked_again():
    s = SimpleNamespace(cur={"nearby": [_still(dead=1), _still("FF000002", act=-1)]})
    assert duel.refusal(s, "000C5403")["outcome"] == "already_dead"
    assert duel.refusal(s, "FF000002") is None and duel.refusal(s, "FF000003") is None
    assert "already_dead" in pilot.SETTLED


@pytest.mark.parametrize("asked, outcome, hint", [
    ({"hp": 114.3, "hp_base": 172.0}, "other_killed",
     "Caitiff is dead. Dremora, whom you attacked, is alive with 66 % of its health."),
    ({"dead": 1}, "killed", None),
    (None, "other_killed", "Caitiff is dead. Dremora, whom you attacked, is alive and out of sight.")])
def test_who_died_is_told_when_the_fight_went_on_with_another(monkeypatch, asked, outcome, hint):
    """batch1_good_076: "killed", and the Dremora she had been sent against stood there (AI-888)."""
    first, other = "FF004427", "FF004498"
    names = {first: "Dremora", other: "Caitiff"}
    rows = [_still(other, dead=1), *([_still(first, **asked)] if asked else [])]
    s = SimpleNamespace(cur={"nearby": rows, "mode": 1, "hp": 200.0}, name_of=lambda ref, base: names[ref])
    monkeypatch.setattr(care, "_attack", lambda *a: {"outcome": "killed", "steps": 1, "fought": other})
    out = care.attack(s, first)
    assert (out["outcome"], out.get("hint")) == (outcome, hint) and "fought" not in out
    assert out.get("also_killed", []) == ([other] if outcome == "other_killed" else [])
    monkeypatch.setattr(care, "_attack", lambda *a: {"outcome": "killed", "steps": 1, "fought": first})
    assert care.attack(s, first) == {"outcome": "killed", "steps": 1}
