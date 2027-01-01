"""AI-355. A hostile marker on a separate platform need not be a fight."""

import json
import math
from types import SimpleNamespace

import pytest

from vibqa.play import duel, navgrid
from vibqa.play.combat.healing import outweighed
from vibqa.play.nav import near
from vibqa.play.session import PlaySession
from vibqa.play.ui.memory import ui_memory

REF = "FF002057"
START = [0.0, 0.0, 0.0]
UPPER = [680.0, 0.0, 770.0]


def _grid():
    return navgrid.NavGrid(pts=[tuple(START), tuple(UPPER)], adj=[[], []])


def _obs(**foe):
    actor = dict(ref=REF, ft=36, base="0003E9CC", hp_base=75.0, hp=75.0, pos=UPPER,
                 dead=0, hostile=1, act=duel.ACT_NONE, strat=0, los=0)
    actor.update(foe)
    return dict(pos=START, cflags=0, mode=1, hp=176.0, body={"weapon_out": 1},
                nearby=[actor], rot=[0, 0], frames_run=10)


def _session(grid, **foe):
    return SimpleNamespace(cur=_obs(**foe), nav=grid, seq=0, peak_hp=176.0,
                           opt=SimpleNamespace(width=640, height=480))


def test_separate_platform_is_not_a_chase_even_with_direct_fallback():
    grid = _grid()
    assert grid.route(START, UPPER)
    assert not grid.anchored_route(START, UPPER)
    s = _session(grid)
    result = duel.duel(s, REF)
    assert result["outcome"] == "stuck" and result["disconnected_above"]
    assert result["foe_dz"] == 770 and not result["foe_sees_us"]
    assert result["steps"] == result["swings"] == 0


def test_a_shut_gate_between_them_ends_the_fight(monkeypatch):
    here = [1200.0, 0.0, 0.0]
    s = _session(navgrid.NavGrid(pts=[tuple(START), (1200.0, 0.0, 0.0)], adj=[[1], [0]]), pos=here)
    said = {"blocked_by": "000958E9", "hint": "The Gate between you is shut."}
    monkeypatch.setattr(duel.levers, "between", lambda session, foe, still: (True, said))
    result = duel.duel(s, REF)
    assert (result["outcome"], result["steps"]) == ("stuck", 0) and result["blocked_by"] == "000958E9"


def test_approach_damage_does_not_poison_fight_memory():
    s = _session(_grid(), los=1)

    def approach(turn, kind):
        assert kind == "duel_close_in"
        s.cur = {**_obs(), "hp": 161.0}
        return s.cur

    s.step = approach
    result = PlaySession._watch_fight(s, REF, lambda: duel.duel(s, REF))
    assert result["disconnected_above"] and result["steps"] == 1
    assert result["exchange"]["player_hp"] == [176.0, 161.0]
    assert not getattr(s, "_fight_ledger", {}) and not getattr(s, "too_strong", {})
    assert "fight_odds" not in result


def test_a_connected_climb_and_alternate_anchors_are_valid():
    pts = [(0.0, float(i * 200), float(i * 96)) for i in range(9)] + [tuple(UPPER)]
    adj = [[j for j in (i - 1, i + 1) if 0 <= j < len(pts)] for i in range(len(pts))]
    grid = navgrid.NavGrid(pts=pts, adj=adj)
    assert not duel._separate_level(grid, START, UPPER)
    # Isolated nearest node beside the real starting path.
    grid = navgrid.NavGrid(pts=[*pts, (80.0, 0.0, 0.0)], adj=[*adj, []])
    assert not duel._separate_level(grid, [80.0, 0.0, 0.0], UPPER)


@pytest.mark.parametrize("foe", [
    {"los": 1}, {"los": None}, {"strat": duel.STRAT_RANGED_WEAPON}, {"strat": None},
    {"act": duel.ACT_ATTACK}, {"pos": [680.0, 0.0, -770.0]}, {"pos": [680.0, 0.0, 80.0]},
])
def test_visible_active_downhill_and_unknown_cases_continue(foe):
    s = _session(_grid(), **foe)

    def advance(turn, kind):
        s.cur = _obs(dead=1, hp=0)
        return s.cur

    s.step = advance
    assert duel.duel(s, REF)["outcome"] == "killed"


@pytest.mark.parametrize("at, left", [
    ((0, 150, 0), 2),  # past the first point, on the line to the second
    ((0, -40, 0), 3),  # not there yet
    ((300, 150, 0), 3),  # beside the line: round the corner the first point may be the only way
    ((0, 150, 200), 3),  # the floor above
    ((0, 420, 0), 1)])  # past both
def test_a_chase_does_not_turn_back_for_a_point_already_passed(at, left):
    """life_01_023 turned round every second on a walkway, with the wizard straight ahead (AI-402)."""
    route = [[0, 0, 0], [0, 400, 0], [0, 800, 0]]
    assert duel._ahead(route, list(at)) == route[3 - left:]


def test_a_hide_keeps_away_from_outlaws_who_have_not_noticed():
    """Shara hid from Harrow by running up to two guards at peace, and they joined him (shara_after_036)."""
    guard = dict(ref="0x0001F159", base="0x00097CAF", ft=35, pos=[0.0, 900.0, 0.0], hostile=0, dead=0)
    monk = {**guard, "ref": "0x000000A1", "base": "0x000000B1"}
    away = {**guard, "ref": "0x000000A2", "pos": [0.0, 2600.0, 0.0]}
    s = SimpleNamespace(outlaws={"00097CAF": frozenset({1})})
    seen = duel._bystanders(s, {"nearby": [guard, monk, away]}, [0.0, 0.0, 0.0], "0003391B", {})
    assert seen == [[0.0, 900.0, 0.0]]
    assert duel._bystanders(s, {"nearby": [guard]}, [0.0, 0.0, 0.0], "0001F159", {}) == []


@pytest.mark.parametrize("foes, blamed", [(None, 238), (3.4, 70)])
def test_each_of_several_takes_its_share_of_a_loss(monkeypatch, foes, blamed):
    """Harrow and three guards killed her, and then he was "too strong" when he stood alone."""
    monkeypatch.setattr(PlaySession, "_save_fight_memory", lambda *a: None)
    man = dict(ref="0x0003391B", base="0x00033905", ft=35, pos=[50.0, 0.0, 0.0], hostile=1, dead=0,
               hp=62.0, hp_base=62.0)
    s = SimpleNamespace(cur={"mode": 1, "pos": [0.0, 0.0, 0.0], "hp": 238.0, "nearby": [man]},
                        name_of=lambda ref, base: "Harrow", progress=None)

    def fight():
        s.cur = {**s.cur, "hp": 0.0, "nearby": [{**man, "hp": 20.0}]}
        return {"outcome": "hp_low", "swings": 12, **({"foes": foes} if foes else {})}

    PlaySession._watch_fight(s, "0003391B", fight)
    assert s.too_strong["00033905"]["you_lost"] == blamed
    s.cur = {**s.cur, "hp": 238.0, "nearby": [{**man, "hostile": 0}]}
    assert bool(PlaySession._known_too_strong(s, "0003391B")) is (foes is None)


@pytest.mark.parametrize("max_hp, seen, refused", [
    (277.0, {"you_lost": 52, "it_lost_pct": 0}, False),  # Shara and the Flame Atronach of the Bruma Gate
    (160.0, {"you_lost": 52, "it_lost_pct": 0}, True),
    (277.0, {"you_lost": 90, "it_lost_pct": 12}, True),
    (None, {"you_lost": 52, "it_lost_pct": 0}, True),
    (277.0, {"regenerates": True, "you_lost": 0, "it_lost_pct": 0}, True),
])
def test_a_scratch_is_no_proof_that_a_kind_is_too_strong(max_hp, seen, refused):
    foe = dict(ref="0xFF002B49", base="0x0001E5EF", ft=36, pos=[90.0, 0.0, 0.0], hostile=0, dead=0,
               hp=150.0, hp_base=150.0)
    s = SimpleNamespace(cur={"mode": 1, "pos": [0.0, 0.0, 0.0], "hp": max_hp or 277.0, "nearby": [foe],
                             "possessions": {"max_hp": max_hp}},
                        name_of=lambda ref, base: "Flame Atronach", progress=None,
                        too_strong={"0001E5EF": {"name": "Flame Atronach", **seen}})
    assert bool(PlaySession._known_too_strong(s, "FF002B49")) is refused


@pytest.mark.parametrize("outcome, before, after, beaten, stored", [
    ("lost", 219.0, 120.0, {}, True),
    ("unreachable", 219.0, 120.0, {}, False),  # what shot at her was somebody else
    ("lost", 219.0, 120.0, {"0001E5EF": {"name": "Flame Atronach", "hp_base": 150.0, "you_lost": 90}}, False),
    ("hp_low", 219.0, 0.0, {"0001E5EF": {"name": "Flame Atronach", "hp_base": 150.0, "you_lost": 90}}, True),
])
def test_a_kind_she_has_killed_is_not_too_strong_after_one_bad_exchange(
        monkeypatch, outcome, before, after, beaten, stored):
    monkeypatch.setattr(PlaySession, "_save_fight_memory", lambda *a: None)
    foe = dict(ref="0xFF0021BD", base="0x0001E5EF", ft=36, pos=[90.0, 0.0, 0.0], hostile=1, dead=0,
               hp=17.5, hp_base=150.0)
    s = SimpleNamespace(cur={"mode": 1, "pos": [0.0, 0.0, 0.0], "hp": before, "nearby": [foe]},
                        name_of=lambda ref, base: "Flame Atronach", progress=None, beaten=dict(beaten))

    def fight():
        s.cur = {**s.cur, "hp": after}
        return {"outcome": outcome, "swings": 6}

    PlaySession._watch_fight(s, "FF0021BD", fight)
    assert bool(getattr(s, "too_strong", {})) is stored


@pytest.mark.parametrize("did, stored", [
    ({"swings": 0, "shots": 0}, False),  # batch1_knight_039: her staff never went off (AI-811)
    ({"swings": 4}, True), ({"swings": 0, "casts": 2}, True), ({}, True)])
def test_a_fight_without_one_blow_says_nothing_about_the_foe(tmp_path, monkeypatch, did, stored):
    """It ran from every Clannfear after that, the last time to its death (AI-825)."""
    foe = dict(ref="0xFF002D3C", base="0x00034EA3", ft=36, pos=[90.0, 0.0, 0.0], hostile=1, dead=0,
               hp=180.0, hp_base=180.0)
    saved = []
    monkeypatch.setattr(PlaySession, "_save_fight_memory", lambda self, *row: saved.append(row))
    s = SimpleNamespace(cur={"mode": 1, "pos": [0.0, 0.0, 0.0], "hp": 308.0, "nearby": [foe]},
                        name_of=lambda ref, base: "Clannfear", progress=None)

    def fight():
        s.cur = {**s.cur, "hp": 0.0}
        return {"outcome": "hp_low", **did}

    odds = PlaySession._watch_fight(s, "FF002D3C", fight)["fight_odds"]
    assert odds["verdict"] == "losing" and bool(odds.get("no_blow")) is not stored
    assert bool(getattr(s, "too_strong", {})) is bool(saved) is stored


@pytest.mark.parametrize("more, kept", [
    ({"it_lost_pct": 0}, False), ({"it_lost_pct": 0, "blows": 4}, True), ({"it_lost_pct": 12}, True),
    ({"it_lost_pct": 0, "regenerates": True, "weapon": "00035DD0"}, True), ({"regenerates": True}, True)])
def test_an_old_note_that_may_come_from_such_a_fight_is_not_read(tmp_path, monkeypatch, more, kept):
    path = tmp_path / "fight_memory.json"
    note = {"name": "Clannfear", "you_lost": 308, "level": 13, **more}
    path.write_text(json.dumps({"me/x": {"00034EA3": note}}))
    s = SimpleNamespace(initial_level=13)
    monkeypatch.setattr(PlaySession, "_fight_memory_file", lambda self: (path, "me/x"))
    PlaySession._load_fight_memory(s)
    assert ("00034EA3" in s.too_strong) is kept


def test_one_killed_in_somebody_elses_fight_is_beaten_too(monkeypatch):
    gone = []
    monkeypatch.setattr(PlaySession, "_save_fight_memory", lambda self, *row: gone.append(row))
    scamp = dict(ref="0xFF0021BA", base="0x0002D802", ft=36, pos=[90.0, 0.0, 0.0], hostile=1, dead=0,
                 hp=80.0, hp_base=80.0)
    other = {**scamp, "ref": "0xFF0021BD", "base": "0x0001E5EF", "hp": 17.5, "hp_base": 150.0}
    s = SimpleNamespace(cur={"mode": 1, "pos": [0.0, 0.0, 0.0], "hp": 166.0, "nearby": [scamp, other]},
                        name_of=lambda ref, base: "Flame Atronach", progress=None,
                        too_strong={"0001E5EF": {"name": "Flame Atronach", "you_lost": 52, "it_lost_pct": 0}})

    def fight():
        s.cur = {**s.cur, "hp": 143.0, "nearby": [{**e, "dead": 1, "hp": 0.0} for e in (scamp, other)]}
        return {"outcome": "killed", "swings": 6, "also_killed": ["FF0021BD"]}

    PlaySession._watch_fight(s, "FF0021BA", fight)
    assert s.too_strong == {} and ("0001E5EF", None) in gone and s.beaten["0001E5EF"]["hp_base"] == 150.0


@pytest.mark.parametrize("guards, worn, hp, refused", [
    (4, 0, 238.0, "4 of their friends"),  # shara_after_038: he and four guards, and she died
    (1, 0, 238.0, None), (4, 5, 238.0, None),  # the loss was one in a robe
    (0, 0, 100.0, None)])
def test_a_first_blow_counts_everyone_it_brings(guards, worn, hp, refused):
    row = dict(ft=35, hostile=0, dead=0, hp=62.0, hp_base=62.0)
    near = [dict(row, ref="0x0003391B", base="0x00033905", pos=[50.0, 0.0, 0.0]),
            dict(row, ref="0x000000C1", base="0x000000C2", pos=[60.0, 0.0, 0.0]),  # of another band
            *(dict(row, ref=f"0x0001F15{n}", base="0x0001F14B", pos=[700.0 * n, 0.0, 0.0])
              for n in range(1, guards + 1))]
    items = [dict(id=f"0000000{n}", ft=20, count=1, equipped=True) for n in range(worn)]
    s = SimpleNamespace(
        cur={"mode": 1, "pos": [0.0, 0.0, 0.0], "hp": hp, "nearby": near, "possessions": {"items": items}},
        outlaws={"00033905": frozenset({1, 2}), "0001F14B": frozenset({1}), "000000C2": frozenset({3})},
        name_of=lambda ref, base: "Harrow",
        too_strong={"00033905": {"name": "Harrow", "you_lost": 63, "it_lost_pct": 100, "armor": 0}})
    said = PlaySession._known_too_strong(s, "0003391B")
    assert (refused in said["hint"]) if refused else said is None


def test_missing_graph_or_unmapped_ground_is_inconclusive():
    assert not duel._separate_level(None, START, UPPER)
    assert not duel._separate_level(_grid(), [-1000.0, 0.0, 0.0], UPPER)


def test_lab_does_not_read_overwrite_or_erase_shared_fight_memory(tmp_path):
    cfg = SimpleNamespace(artifacts_root=tmp_path)
    driver = SimpleNamespace(name="external", model="external")
    normal = SimpleNamespace(cfg=cfg, driver=driver, initial_level=8, id="normal")
    lab = SimpleNamespace(cfg=cfg, driver=driver, opt=SimpleNamespace(lab=True), id="trial", too_strong={})
    base = "0003E9CC"
    PlaySession._save_fight_memory(normal, base, {"name": "Clannfear Runt", "you_lost": 16})
    path, _ = PlaySession._fight_memory_file(normal)
    original = path.read_bytes()
    PlaySession._load_fight_memory(lab)
    assert lab.too_strong == {}
    PlaySession._save_fight_memory(lab, base, {"name": "Clannfear Runt", "you_lost": 99})
    assert path.read_bytes() == original
    PlaySession._save_fight_memory(lab, base, None)
    assert path.read_bytes() == original


@pytest.mark.parametrize("initial_action", [11, duel.ACT_ATTACK, *duel.ACT_BOW])
def test_waits_for_idle_evidence_but_remembers_a_real_attack(initial_action):
    s = _session(_grid(), act=initial_action, strat=None, los=None)
    observations = iter([_obs(act=11, strat=duel.STRAT_NONE), _obs(act=0), _obs(), _obs(dead=1, hp=0)])

    def advance(turn, kind):
        s.cur = next(observations)
        return s.cur

    s.step = advance
    result = duel.duel(s, REF)
    if initial_action == 11:  # creature loading at duel_chase_cc2_on t5
        assert result["steps"] == 3 and result["disconnected_above"]
    else:
        assert result["outcome"] == "killed"


def _archer_session(our_act, hp, mp=80.0, d=300.0):
    s = _session(_grid(), pos=[d, 0.0, 0.0], strat=duel.STRAT_RANGED_WEAPON, los=1, act=duel.ACT_NONE)
    s.cur.update(hp=hp, mp=mp, body={"weapon_out": 1, "act": our_act})
    sent = []

    def advance(turn, kind):
        sent.append((kind, list(turn.lines)))
        s.cur = _obs(dead=1, hp=0)
        return s.cur

    s.step = advance
    return s, sent


def test_an_archer_is_run_down_through_our_own_follow_through():
    # sig_p48 t2090: after a cast we walked through the follow-through; Scout 3478 backed 292 -> 444.
    run = f"key_down 0x{duel.P.KEY_DIK['run']:02X}"
    s, sent = _archer_session(duel.ACT_FOLLOW, hp=120.0)
    duel.duel(s, REF)
    assert sent[0][0] == "duel_swing_follow" and any(run in ln for ln in sent[0][1])


def _swinging(monkeypatch, acts, gap, *, hp=120.0, on=True, more=(), foe_act=duel.ACT_ATTACK):
    """What she does in each of these states of her own arm, `gap` past her reach, as the foe winds up."""
    monkeypatch.setattr(duel, "SWING_THROUGH", on)
    s, sent = _archer_session(acts[0], hp=hp)
    d = duel.Reach().ours + gap
    states = iter(acts[1:])

    def foe(act):
        near = _obs(pos=[0.0, d, 0.0], strat=0, los=1, act=foe_act)
        near["nearby"] += more
        return {**near, "hp": hp, "fatigue": 200.0, "body": {"weapon_out": 1, "act": act}}

    def advance(turn, kind):
        sent.append((kind, list(turn.lines)))
        act = next(states, None)
        s.cur = _obs(dead=1, hp=0) if act is None else foe(act)
        return s.cur

    s.cur, s.step = foe(acts[0]), advance
    duel.duel(s, REF)
    down = {k: f"key_down 0x{duel.P.KEY_DIK[k]:02X}" for k in ("forward", "back", "run")}
    return [(kind, {k for k, key in down.items() if any(key in ln for ln in lines)}) for kind, lines in sent]


def test_she_stays_with_the_foe_until_her_blow_has_come_down(monkeypatch):
    # AI-787: the foe steps back while she winds up. She stepped back too, and struck the air.
    up, down = duel.ACT_ATTACK, duel.ACT_FOLLOW
    assert _swinging(monkeypatch, [up], -10.0) == [("duel_swing_follow", {"forward"})]
    assert _swinging(monkeypatch, [up], 5.0) == [("duel_swing_follow", {"forward", "run"})]
    assert _swinging(monkeypatch, [up], -60.0) == [("duel_swing_follow", set())]  # near enough: stand
    # Once it has come down she steps out of the foe's own blow, as before.
    assert _swinging(monkeypatch, [down], -10.0) == [("duel_swing_follow", {"back"})]


def test_nearly_dead_she_steps_back_even_with_her_arm_raised(monkeypatch):
    assert _swinging(monkeypatch, [duel.ACT_ATTACK], -10.0, hp=15.0) == [("duel_swing_follow", {"back"})]


def test_without_the_rule_she_steps_back_with_her_arm_raised(monkeypatch):
    assert _swinging(monkeypatch, [duel.ACT_ATTACK], -10.0, on=False) == [("duel_swing_follow", {"back"})]


def test_a_second_foe_that_strikes_makes_her_step_back(monkeypatch):
    # AI-787: with two near she stayed with the first, and the second one's blows cost her nearly double.
    second = dict(ref="FF00BEEF", ft=36, base="0003E9CC", hp_base=75.0, hp=75.0, dead=0, hostile=1, strat=0,
                  los=1, act=duel.ACT_ATTACK, pos=[60.0, 90.0, 0.0])
    up = [duel.ACT_ATTACK]
    assert _swinging(monkeypatch, up, -10.0, more=[second]) == [("duel_swing_follow", {"back"})]
    waits = {**second, "act": duel.ACT_NONE}
    assert _swinging(monkeypatch, up, -10.0, more=[waits]) == [("duel_swing_follow", {"forward"})]


def test_after_her_blow_she_steps_out_unless_the_foe_reels(monkeypatch):
    down = [duel.ACT_FOLLOW]
    assert _swinging(monkeypatch, down, -30.0, foe_act=duel.ACT_NONE) == [("duel_swing_follow", {"back"})]
    assert "back" not in _swinging(monkeypatch, down, -30.0, foe_act=duel.ACT_RECOIL)[0][1]
    monkeypatch.setattr(duel, "STEP_OUT", False)
    assert _swinging(monkeypatch, down, -30.0, foe_act=duel.ACT_NONE) == [("duel_swing_follow", set())]


def test_no_heal_while_running_an_archer_down_unless_nearly_dead(monkeypatch):
    # The same duel: a heal at 275 with 52.7 of 176 froze the chase. Below a fifth of health it still heals.
    heal = {"name": "Heal Minor Wounds", "kind": "spell", "effects": [
        {"effect": "Restore Health", "code": "REHE", "range": "self", "magnitude": 8, "duration": 0,
         "area": 0, "hostile": False, "detrimental": False}]}
    monkeypatch.setattr(duel, "_select_spell", lambda *a, **k: True)
    kinds = {}
    for hp in (52.7, 30.0):
        s, sent = _archer_session(duel.ACT_NONE, hp=hp)
        s.magic = SimpleNamespace(describe=lambda sid: heal if sid == "00047ADE" else {})
        s.cur["possessions"] = {"spells": [{"id": "00047ADE", "selected": True}],
                                "selected_spell": "00047ADE", "max_hp": 176.0, "max_mp": 88.0}
        duel.duel(s, REF)
        kinds[hp] = sent[0][0]
    assert kinds[52.7] != "duel_mend"
    assert kinds[30.0] == "duel_mend"


_HEAL = {"name": "Heal Minor Wounds", "kind": "spell", "effects": [
    {"effect": "Restore Health", "code": "REHE", "range": "self", "magnitude": 8, "duration": 0,
     "area": 0, "hostile": False, "detrimental": False}]}


def _first_kind(monkeypatch, our_hp, foe_hp, act=duel.ACT_RECOIL, d=120.0):
    """The first thing the duel does against one blade at d, with a heal in hand."""
    monkeypatch.setattr(duel, "_select_spell", lambda *a, **k: True)
    s = _session(_grid(), pos=[0.0, d, 0.0], strat=1, los=1, act=act, hp=foe_hp, hp_base=84.0)
    s.cur.update(hp=our_hp, mp=80.0)
    s.magic = SimpleNamespace(describe=lambda sid: _HEAL if sid == "00047ADE" else {})
    s.cur["possessions"] = {"spells": [{"id": "00047ADE", "selected": True}],
                            "selected_spell": "00047ADE", "max_hp": 176.0, "max_mp": 88.0}
    sent = []

    def advance(turn, kind):
        sent.append(kind)
        s.cur = _obs(dead=1, hp=0)
        return s.cur

    s.step = advance
    duel.duel(s, REF)
    return sent[0]


def test_a_nearly_dead_foe_in_its_recoil_is_struck_not_healed_against(monkeypatch):
    # sig_c06 Sigillum: 10 heals into the recoil or stagger of a foe under 30 health; 20B0 sat at 37, then 29.
    assert _first_kind(monkeypatch, our_hp=60.0, foe_hp=70.0) == "duel_mend"
    assert _first_kind(monkeypatch, our_hp=60.0, foe_hp=25.0) in ("duel_punish", "duel_power")
    # Near death ourselves the heal still comes first.
    assert _first_kind(monkeypatch, our_hp=15.0, foe_hp=25.0) == "duel_mend"
    monkeypatch.setattr(duel, "FINISH_FIRST", False)
    assert _first_kind(monkeypatch, our_hp=60.0, foe_hp=25.0) == "duel_mend"


def test_no_heal_into_a_foe_coming_in_but_in_its_recoil_or_when_low(monkeypatch):
    # sig_c35 vs Scamp 20D7: 12 heals with it following in at 196-235, each -3 to -11 over the next 25 ticks;
    # the 9 in its recoil were +7 each.
    assert _first_kind(monkeypatch, our_hp=60.0, foe_hp=70.0, act=duel.ACT_FOLLOW, d=220.0) != "duel_mend"
    assert _first_kind(monkeypatch, our_hp=60.0, foe_hp=70.0, act=duel.ACT_RECOIL, d=120.0) == "duel_mend"
    assert _first_kind(monkeypatch, our_hp=40.0, foe_hp=70.0, act=duel.ACT_FOLLOW, d=220.0) == "duel_mend"
    monkeypatch.setattr(duel, "MEND_CLOSING", False)  # control: the old gate heals into it
    assert _first_kind(monkeypatch, our_hp=60.0, foe_hp=70.0, act=duel.ACT_FOLLOW, d=220.0) == "duel_mend"


def test_a_nearly_dead_foe_that_keeps_away_does_not_starve_our_heals(monkeypatch):
    # sig_p55 seq 2171-2433: Scamp 206C sat at 6-30 health 200-300 away for 260 ticks; finish-first refused
    # every heal from 67 to 17 health with 60-83 magicka, and we died. Only a kill window now outranks a heal.
    assert _first_kind(monkeypatch, our_hp=27.0, foe_hp=14.0, act=duel.ACT_NONE, d=230.0) == "duel_mend"
    assert _first_kind(monkeypatch, our_hp=60.0, foe_hp=14.0, act=duel.ACT_FOLLOW, d=300.0) == "duel_mend"


_COLD = {"name": "Cold Touch", "kind": "spell", "effects": [
    {"effect": "Frost Damage", "code": "FRDG", "range": "touch", "magnitude": 15, "duration": 0,
     "area": 0, "hostile": True, "detrimental": True}]}


@pytest.mark.parametrize("mp,surplus,want", [
    (80.0, True, "duel_zap"),  # 80 covers the zap and two heals: the spell, not a tap
    (40.0, True, "duel_punish"),  # one heal's worth spare: the tap
    (80.0, False, "duel_punish"),  # off: the exchange alone decides (tap prior 4/1.2 beats 10.8/3.5)
])
def test_spare_magicka_goes_into_a_recoil_instead_of_a_tap(monkeypatch, mp, surplus, want):
    # sig_p55, sig_p58: both died to Scamps with 60-83 magicka unspent; 3 zaps in 16 duels.
    monkeypatch.setattr(duel, "_select_spell", lambda *a, **k: True)
    monkeypatch.setattr(duel, "ZAP_SURPLUS", surplus)
    s = _session(_grid(), pos=[0.0, 120.0, 0.0], strat=1, los=1, act=duel.ACT_RECOIL, hp=70.0, hp_base=80.0)
    s.cur.update(hp=170.0, mp=mp, fatigue=5.0)  # too tired for a power attack: a tap is the sword's offer
    s.magic = SimpleNamespace(describe=lambda sid: {"00047ADE": _HEAL, "000A97B5": _COLD}.get(sid, {}))
    s.cur["possessions"] = {"spells": [{"id": "00047ADE", "selected": True}, {"id": "000A97B5"}],
                            "selected_spell": "00047ADE", "max_hp": 176.0, "max_mp": 88.0}
    sent = []

    def advance(turn, kind):
        sent.append(kind)
        s.cur = _obs(dead=1, hp=0)
        return s.cur

    s.step = advance
    duel.duel(s, REF)
    assert sent[0] == want


_SLNC = {"code": "SLNC", "state": "timed", "active": True, "magnitude": 1, "duration_s": 30,
         "remaining_s": 29.9, "spell_id": "00009320", "source_id": "0003E9C2"}


@pytest.mark.parametrize("guard", [True, False])
def test_while_silenced_no_spell_is_tried_and_the_sword_fights_on(monkeypatch, guard):
    # sig_c31 t4455-4644: Silenced by Caitiff 209F, 21 duel_zap and 1 duel_mend went nowhere.
    monkeypatch.setattr(duel, "_select_spell", lambda *a, **k: True)
    monkeypatch.setattr(duel, "SILENCE", guard)

    def first(hp, mp, effects):
        s = _session(_grid(), pos=[0.0, 120.0, 0.0], strat=1, los=1, act=duel.ACT_RECOIL, hp=70.0,
                     hp_base=80.0)
        s.cur.update(hp=hp, mp=mp, fatigue=5.0)
        s.magic = SimpleNamespace(describe=lambda sid: {"00047ADE": _HEAL, "000A97B5": _COLD}.get(sid, {}))
        s.cur["possessions"] = {"spells": [{"id": "00047ADE", "selected": True}, {"id": "000A97B5"}],
                                "selected_spell": "00047ADE", "max_hp": 176.0, "max_mp": 88.0,
                                "effects": effects}
        sent = []

        def advance(turn, kind):
            sent.append(kind)
            s.cur = _obs(dead=1, hp=0)
            return s.cur

        s.step = advance
        duel.duel(s, REF)
        return sent[0]

    # Not silenced: the spare magicka goes into a zap, and at 60 health into a heal.
    assert first(170.0, 80.0, []) == "duel_zap"
    assert first(60.0, 80.0, []) == "duel_mend"
    # An expired Silence does not count.
    assert first(170.0, 80.0, [{**_SLNC, "remaining_s": 0.0}]) == "duel_zap"
    if guard:
        assert first(170.0, 80.0, [_SLNC]) == "duel_punish"
        assert first(60.0, 80.0, [_SLNC]) not in ("duel_mend", "duel_zap")
    else:  # control: the old duel casts into the Silence
        assert first(170.0, 80.0, [_SLNC]) == "duel_zap"
        assert first(60.0, 80.0, [_SLNC]) == "duel_mend"


def test_no_heal_begun_into_a_blade_mid_attack_just_beyond_the_old_gate(monkeypatch):
    # 220 away is beyond the old 175+20 gate but within its swing's reach plus a step.
    assert _first_kind(monkeypatch, our_hp=100.0, foe_hp=70.0, act=duel.ACT_ATTACK, d=220.0) != "duel_mend"
    assert _first_kind(monkeypatch, our_hp=100.0, foe_hp=70.0, act=duel.ACT_NONE, d=220.0) == "duel_mend"


def _draw_case(monkeypatch, *, planner=True, second_pos=(0.0, 700.0, 0.0), second_los=1, route=None,
               lead_d=200.0, lead_hp=84.0):
    """Melee foe lead_d ahead (+y), a second foe at second_pos; our trail runs back down -y."""
    from vibqa.play import engagement

    second = dict(ref="FF002058", ft=36, base="00092D9A", hp_base=74.0, hp=74.0, pos=list(second_pos),
                  dead=0, hostile=1, act=duel.ACT_NONE, strat=8, los=second_los)
    s = _session(None, pos=[0.0, lead_d, 0.0], los=1, strat=1, act=duel.ACT_FOLLOW, hp=lead_hp, hp_base=84.0)
    s.cur["nearby"].append(second)
    s.goal = {"finish_targets": ["Sigil Stone"]}
    monkeypatch.setenv("VIBQA_DUEL_ENGAGEMENT", "1" if planner else "0")
    monkeypatch.setattr(engagement, "anchor", lambda session, obs: None)
    asked = []

    def retreat_path(session, obs):
        asked.append(list(obs["pos"]))
        return [[0.0, 0.0, 0.0], [0.0, -400.0, 0.0]] if route is None else route

    monkeypatch.setattr(engagement, "retreat_path", retreat_path)
    sent = []

    def advance(turn, kind):
        sent.append((kind, list(turn.lines)))
        s.cur = _obs(dead=1, hp=0)
        return s.cur

    s.step = advance
    result = duel.duel(s, REF)
    return sent, asked, result


def test_a_second_foe_committing_draws_us_back_the_way_we_came(monkeypatch):
    # sig_c06 Sigillum: summoner 20B1 and Dremora 20B0 on us together, held there 156 -> 46 HP.
    back = f"key_down 0x{duel.P.KEY_DIK['back']:02X}"
    sent, asked, result = _draw_case(monkeypatch)
    assert asked and sent[0][0] == "duel_draw"
    assert any(back in ln for ln in sent[0][1]) and any("mouse_button 1 down" in ln for ln in sent[0][1])


def test_no_draw_without_a_committed_second_foe_or_a_route_or_the_planner(monkeypatch):
    # Out of sight and beyond DRAW_NEAR: not committed.
    sent, asked, _ = _draw_case(monkeypatch, second_pos=(0.0, 1100.0, 0.0), second_los=0)
    assert not asked and sent[0][0] != "duel_draw"
    # No safe way back (the planner returns nothing): fight here.
    sent, asked, _ = _draw_case(monkeypatch, route=[])
    assert asked and sent[0][0] != "duel_draw"
    # Planner off and VIBQA_DUEL_DRAW unset: the old behaviour.
    sent, asked, _ = _draw_case(monkeypatch, planner=False)
    assert not asked and sent[0][0] != "duel_draw"
    monkeypatch.setattr(duel, "DRAW", "1")
    sent, asked, _ = _draw_case(monkeypatch, planner=False)
    assert asked and sent[0][0] == "duel_draw"


def test_a_draw_keeps_going_while_a_healthy_lead_follows_just_out_of_reach(monkeypatch):
    from vibqa.play import engagement

    second = dict(ref="FF002058", ft=36, base="00092D9A", hp_base=74.0, hp=74.0, pos=[0.0, 700.0, 0.0],
                  dead=0, hostile=1, act=duel.ACT_NONE, strat=8, los=1)

    def obs_at(lead_d, **extra):
        o = _obs(pos=[0.0, lead_d, 0.0], los=1, strat=1, act=duel.ACT_FOLLOW, hp=84.0, hp_base=84.0, **extra)
        o["nearby"].append(dict(second))
        return o

    s = _session(None)
    s.cur = obs_at(200.0)
    s.goal = {"finish_targets": ["Sigil Stone"]}
    monkeypatch.setenv("VIBQA_DUEL_ENGAGEMENT", "1")
    monkeypatch.setattr(engagement, "anchor", lambda session, obs: None)
    route = [[0.0, -400.0, 0.0], [0.0, -800.0, 0.0]]
    monkeypatch.setattr(engagement, "retreat_path", lambda session, obs: route)
    frames = iter([obs_at(235.0), obs_at(235.0, dead=1), obs_at(235.0, dead=1)])  # last: shield lowered
    kinds = []

    def advance(turn, kind):
        kinds.append(kind)
        s.cur = next(frames)
        return s.cur

    s.step = advance
    duel.duel(s, REF)
    assert kinds[:2] == ["duel_draw", "duel_draw"]


@pytest.mark.parametrize("fresh", [True, False])
def test_a_draw_route_toward_the_second_foe_is_refused(monkeypatch, fresh):
    # sig_c51 seq 320-351: backing off while the second closed 662 -> 454, then both were on us.
    monkeypatch.setattr(duel, "DRAW_FRESH", fresh)
    sent, asked, _ = _draw_case(monkeypatch, second_pos=(0.0, -500.0, 0.0))  # behind us, past the next point
    assert asked
    assert (sent[0][0] != "duel_draw") if fresh else (sent[0][0] == "duel_draw")
    # The second ahead, beyond the lead: the route leads away from both, so it draws either way.
    sent, asked, _ = _draw_case(monkeypatch)
    assert asked and sent[0][0] == "duel_draw"


@pytest.mark.parametrize("fresh", [True, False])
def test_an_unwalked_draw_route_goes_stale_and_is_planned_again(monkeypatch, fresh):
    # sig_c51 seq 297-351: a route planned at 297 stayed queued through ~50 ticks it was not walked.
    from vibqa.play import engagement

    second = dict(ref="FF002058", ft=36, base="00092D9A", hp_base=74.0, hp=74.0, pos=[0.0, 700.0, 0.0],
                  dead=0, hostile=1, act=duel.ACT_NONE, strat=8, los=1)

    def obs_at(lead_d, **extra):
        o = _obs(pos=[0.0, lead_d, 0.0], los=1, strat=1, act=duel.ACT_FOLLOW, hp=84.0, hp_base=84.0, **extra)
        o["nearby"].append(dict(second))
        return o

    monkeypatch.setattr(duel, "DRAW_FRESH", fresh)
    monkeypatch.setattr(duel, "DRAW_STALE", -1)  # stale at once (the stub runs no frames)
    s = _session(None)
    s.cur = obs_at(200.0)
    s.goal = {"finish_targets": ["Sigil Stone"]}
    monkeypatch.setenv("VIBQA_DUEL_ENGAGEMENT", "1")
    monkeypatch.setattr(engagement, "anchor", lambda session, obs: None)
    asked = []

    def retreat_path(session, obs):
        asked.append(1)
        return [[0.0, -400.0, 0.0], [0.0, -800.0, 0.0]]

    monkeypatch.setattr(engagement, "retreat_path", retreat_path)
    frames = iter([obs_at(200.0), obs_at(200.0, dead=1), obs_at(200.0, dead=1)])  # the lead still on us

    def advance(turn, kind):
        s.cur = next(frames)
        return s.cur

    s.step = advance
    duel.duel(s, REF)
    assert len(asked) == (2 if fresh else 1)


@pytest.mark.parametrize("second_y,fresh,draws", [
    (-900.0, True, False),  # arrived at -400; the next point -800 is 100 from the second, 410 from us
    (-900.0, False, True),  # control: flag off, the old route walks on toward it
    (600.0, True, True),  # control: the second behind the lead; the next point leads away from both
])
def test_a_queued_draw_checks_the_next_point_once_one_is_reached(monkeypatch, second_y, fresh, draws):
    # Codex review (synthetic, not a c51 event): the check ran on the point we stood on, then pruned it and
    # walked a tick toward an unchecked second point.
    from vibqa.play import engagement

    def obs_at(py, lead_y, dead=0):
        o = _obs(pos=[0.0, lead_y, 0.0], los=1, strat=1, act=duel.ACT_FOLLOW, hp=84.0, hp_base=84.0,
                 dead=dead)
        o["pos"] = [0.0, py, 0.0]
        o["nearby"].append(dict(ref="FF002058", ft=36, base="00092D9A", hp_base=74.0, hp=74.0,
                                pos=[0.0, second_y, 0.0], dead=0, hostile=1, act=duel.ACT_NONE, strat=8,
                                los=1))
        return o

    monkeypatch.setattr(duel, "DRAW_FRESH", fresh)
    s = _session(None)
    s.cur = obs_at(0.0, 200.0)
    s.goal = {"finish_targets": ["Sigil Stone"]}
    monkeypatch.setenv("VIBQA_DUEL_ENGAGEMENT", "1")
    monkeypatch.setattr(engagement, "anchor", lambda session, obs: None)
    monkeypatch.setattr(engagement, "retreat_path",
                        lambda session, obs: [[0.0, -400.0, 0.0], [0.0, -800.0, 0.0]])
    frames = iter([obs_at(-390.0, -190.0), obs_at(-390.0, -190.0, dead=1), obs_at(-390.0, -190.0, dead=1)])
    kinds = []

    def advance(turn, kind):
        kinds.append(kind)
        s.cur = next(frames)
        return s.cur

    s.step = advance
    duel.duel(s, REF)
    if second_y < 0:  # the route's first point was safe when planned
        assert kinds[0] == "duel_draw"
    assert (kinds[1] == "duel_draw") is draws


def test_draw_into_second_compares_the_next_point_with_each_second_foe():
    class V:
        def __init__(self, pos):
            self.e = {"pos": pos}

    route = [[0.0, -400.0, 0.0]]
    assert duel._draw_into_second(route, [0.0, 0.0, 0.0], [V([0.0, -500.0, 0.0])])
    assert not duel._draw_into_second(route, [0.0, 0.0, 0.0], [V([0.0, 700.0, 0.0])])
    assert not duel._draw_into_second([], [0.0, 0.0, 0.0], [V([0.0, -500.0, 0.0])])
    assert not duel._draw_into_second(route, [0.0, 0.0, 0.0], [])


@pytest.mark.parametrize("lead_d,lead_hp", [(520.0, 84.0), (341.0, 84.0), (234.0, 84.0), (200.0, 25.0)])
def test_no_draw_from_a_foe_keeping_its_distance_or_one_about_to_die(monkeypatch, lead_d, lead_hp):
    # sig_p59/p60 t41-140: drew from Scamps 500-760 off that cast at us, and from one at 25 health;
    # sig_p62 seq 50: from a Scamp casting at 341.
    sent, asked, _ = _draw_case(monkeypatch, lead_d=lead_d, lead_hp=lead_hp, second_pos=(0.0, 900.0, 0.0))
    assert not asked and sent[0][0] != "duel_draw"


@pytest.mark.parametrize("planner,los,act,leashed", [
    (True, 0, duel.ACT_NONE, True),
    (False, 0, duel.ACT_NONE, False),  # planner off: the old chase
    (True, 1, duel.ACT_NONE, False),  # it sees us: it comes, or shoots
    (True, 0, duel.ACT_ATTACK, False),
])
def test_an_unseen_idle_foe_far_off_is_handed_back_not_chased(monkeypatch, planner, los, act, leashed):
    # sig_p57 t1504-2032: the duel chased Runt 2057 from 2400 to 7000 away and met two new foes on the way.
    from vibqa.play import engagement

    s = _session(None, pos=[0.0, 3000.0, 0.0], los=los, strat=1, act=act)
    s.goal = {"finish_targets": ["Sigil Stone"]}
    monkeypatch.setenv("VIBQA_DUEL_ENGAGEMENT", "1" if planner else "0")
    monkeypatch.setattr(engagement, "anchor", lambda session, obs: None)

    def advance(turn, kind):
        s.cur = _obs(dead=1, hp=0)
        return s.cur

    s.step = advance
    result = duel.duel(s, REF)
    assert (result["outcome"] == "stuck" and result.get("leash")) is leashed
    if leashed:
        assert result["far"] == 3000 and result["swings"] == 0


def _tether_case(monkeypatch, *, anchor, foe_pos=(0.0, 600.0, 0.0), **foe):
    """One Runt ahead (+y), the planner's rockfall staging point at `anchor`."""
    from vibqa.play import engagement

    kw = dict(los=0, strat=1, act=duel.ACT_FOLLOW)
    kw.update(foe)
    s = _session(None, pos=list(foe_pos), **kw)
    s.goal = {"finish_targets": ["Sigil Stone"]}
    monkeypatch.setenv("VIBQA_DUEL_ENGAGEMENT", "1")
    monkeypatch.setattr(engagement, "anchor", lambda session, obs: None)
    monkeypatch.setattr(engagement, "retreat_path", lambda session, obs: None)
    monkeypatch.setattr(engagement, "ramp_anchor", lambda session, obs: anchor)
    sent = []

    def advance(turn, kind):
        sent.append((kind, list(turn.lines)))
        s.cur = _obs(dead=1, hp=0)
        return s.cur

    s.step = advance
    result = duel.duel(s, REF)
    return sent, result


def test_near_the_rockfall_we_walk_back_to_the_staging_point_and_wait(monkeypatch):
    # AI-352 p52/c02/c07: the rockfall in 0x00021083 knocked us off the ramp mid-fight.
    monkeypatch.setattr(duel, "RETREAT_FIRST", True)
    fwd = f"key_down 0x{duel.P.KEY_DIK['forward']:02X}"
    sent, result = _tether_case(monkeypatch, anchor=[0.0, -400.0, 0.0])
    assert sent[0][0] == "duel_tether" and result.get("tethered")
    sent, _ = _tether_case(monkeypatch, anchor=[0.0, -60.0, 0.0])  # already there: hold, do not advance
    assert sent[0][0] == "duel_tether" and not any(fwd in ln for ln in sent[0][1])


def test_no_tether_without_a_rockfall_or_against_a_foe_shooting_at_us(monkeypatch):
    sent, result = _tether_case(monkeypatch, anchor=None)
    assert sent[0][0] != "duel_tether" and "tethered" not in result
    sent, _ = _tether_case(monkeypatch, anchor=[0.0, -400.0, 0.0], strat=duel.STRAT_RANGED_WEAPON, los=1)
    assert sent[0][0] != "duel_tether"


def test_a_block_does_not_step_back_away_from_the_staging_point(monkeypatch):
    # c11: deliberate backsteps away from the staging point began the fall.
    monkeypatch.setattr(duel, "RETREAT_FIRST", True)
    back = f"key_down 0x{duel.P.KEY_DIK['back']:02X}"
    near = dict(foe_pos=(0.0, 60.0, 0.0), act=duel.ACT_ATTACK, los=1)
    sent, _ = _tether_case(monkeypatch, anchor=[0.0, 500.0, 0.0], **near)  # anchor ahead, past the foe
    assert sent[0][0] == "duel_block" and not any(back in ln for ln in sent[0][1])
    sent, _ = _tether_case(monkeypatch, anchor=[0.0, -500.0, 0.0], **near)  # anchor behind: back is toward it
    assert sent[0][0] == "duel_block" and any(back in ln for ln in sent[0][1])


def _two_on_us(monkeypatch, engaged_on):
    """Two foes in reach, our health low against them both, and a way out offered."""
    from vibqa.play import engagement

    second = dict(ref="FF002058", ft=36, base="0003E9CC", hp_base=80.0, hp=80.0, pos=[0.0, 110.0, 0.0],
                  dead=0, hostile=1, act=duel.ACT_NONE, strat=1, los=1)
    s = _session(None, pos=[110.0, 0.0, 0.0], los=1, strat=1, hp=80.0, hp_base=80.0)
    s.cur["hp"] = 70.0
    s.cur["nearby"].append(second)
    s.goal = {"finish_targets": ["Sigil Stone"]}
    monkeypatch.setenv("VIBQA_DUEL_ENGAGEMENT", "1" if engaged_on else "0")
    monkeypatch.setattr(engagement, "exit_door", lambda session, obs: "0001D0E3")
    monkeypatch.setattr(duel, "escape_door", lambda session, obs: "0001D11A")
    kinds = []

    def advance(turn, kind):
        kinds.append(kind)
        s.cur = _obs(dead=1, hp=0)
        return s.cur

    s.step = advance
    return duel.duel(s, REF)


def test_under_the_planner_two_on_us_is_fought_not_fled(monkeypatch):
    # AI-352 c01 t2290: the escape took both followers along (4-50 frames apart, and they outrun plate).
    assert _two_on_us(monkeypatch, engaged_on=False)["outcome"] == "outnumbered"
    assert _two_on_us(monkeypatch, engaged_on=True)["outcome"] == "killed"


def test_two_in_reach_the_weaker_dies_first_under_the_planner():
    from test_play_duel import _view

    strong, weak = _view(d=120.0), _view(d=140.0)
    weak.ref, weak.hp = "FF000002", 30.0
    assert duel._pick_opponent([strong, weak], strong, None).ref == strong.ref
    assert duel._pick_opponent([strong, weak], strong, None, focus=True).ref == "FF000002"
    # Engaged on one that is still in reach: no switching every tick.
    assert duel._pick_opponent([strong, weak], strong, strong.ref, focus=True).ref == strong.ref


def _ambush_case(monkeypatch, *, opp_los):
    """A Scamp 235 ahead following us; a second caster round the corner, out of sight."""
    unseen = dict(ref="FF002058", ft=36, base="0002D802", hp_base=47.0, hp=47.0, pos=[0.0, 900.0, 0.0],
                  dead=0, hostile=1, act=duel.ACT_NONE, strat=duel.STRAT_RANGED_MAGIC, los=0)
    s = _session(None, pos=[0.0, 235.0, 0.0], los=opp_los, strat=duel.STRAT_RANGED_MAGIC,
                 act=duel.ACT_FOLLOW, base="0002D802", hp=47.0, hp_base=47.0)
    s.cur["nearby"].append(unseen)
    monkeypatch.setattr(duel, "HIDE", True)
    sent = []

    def advance(turn, kind):
        sent.append(kind)
        s.cur = _obs(dead=1, hp=0)
        return s.cur

    s.step = advance
    duel.duel(s, REF)
    return sent[0]


def test_no_ambush_while_the_foe_in_front_of_us_can_see_us(monkeypatch):
    # sig_p68 t89/90, t183/184 and sig_p58 t55/115: Scamp 2039 in sight at 213-314, a second caster round
    # the corner; every ambush hit point lost (20 + 20) was to a foe that could see us waiting for it.
    assert _ambush_case(monkeypatch, opp_los=1) != "duel_ambush"
    assert _ambush_case(monkeypatch, opp_los=0) == "duel_ambush"


def _lure_case(monkeypatch, *, foe_d, route=((0.0, -300.0, 0.0), (0.0, -700.0, 0.0)), planner=True,
               lure_env=None, steps=1):
    """An alerted Dremora foe_d ahead (+y), out of sight; the planner's lure runs back down -y."""
    from vibqa.play import engagement

    def obs_at(dead=0):
        return _obs(pos=[0.0, foe_d, 0.0], los=0, strat=1, act=duel.ACT_FOLLOW, base="0001E89C",
                    hp=110.0, hp_base=110.0, dead=dead)

    s = _session(None)
    s.cur = obs_at()
    s.goal = {"finish_targets": ["Sigil Stone"]}
    monkeypatch.setenv("VIBQA_DUEL_ENGAGEMENT", "1" if planner else "0")
    if lure_env is not None:
        monkeypatch.setattr(duel, "LURE_ON", lure_env != "0")
    monkeypatch.setattr(engagement, "anchor", lambda session, obs: None)
    monkeypatch.setattr(engagement, "ramp_anchor", lambda session, obs: None, raising=False)
    asked = []

    def lure_path(session, obs, ref):
        asked.append(ref)
        return None if route is None else [list(p) for p in route]

    monkeypatch.setattr(engagement, "lure_path", lure_path, raising=False)
    frames = iter([obs_at() for _ in range(steps - 1)] + [obs_at(dead=1)] * 3)
    sent = []

    def advance(turn, kind):
        sent.append((kind, list(turn.lines)))
        s.cur = next(frames)
        return s.cur

    s.step = advance
    result = duel.duel(s, REF)
    return sent, asked, result


def _pressed(lines, key):
    return any(f"key_down 0x{duel.P.KEY_DIK[key]:02X}" in ln for ln in lines)


def test_an_alerted_guard_out_of_sight_is_lured_back_before_the_fight(monkeypatch):
    # sig_c13 t3364-3372, c14 Rending Halls: Dremora 2092 alert 886 off out of sight, 2093 idle at 1535; the
    # chase ran up to them, 2093 joined and both runs died to the pair.
    sent, asked, result = _lure_case(monkeypatch, foe_d=886.0, steps=3)
    assert asked == [REF]  # asked once, at the start
    assert [k for k, _ in sent[:3]] == ["duel_lure"] * 3
    first = sent[0][1]
    assert any("mouse_dx" in ln or "mouse_move" in ln for ln in first)  # turns to run, back to it
    assert not any("mouse_button 1 down" in ln for ln in first)
    assert result.get("lured")


def test_a_lure_backs_away_shield_up_once_the_guard_is_near(monkeypatch):
    sent, _, _ = _lure_case(monkeypatch, foe_d=350.0)
    kind, lines = sent[0]
    assert kind == "duel_lure" and _pressed(lines, "back") and not _pressed(lines, "run")
    assert any("mouse_button 1 down" in ln for ln in lines)


@pytest.mark.parametrize("foe_d,route,planner,lure_env", [
    (200.0, ((0.0, -300.0, 0.0),), True, None),  # already in reach: fight
    (886.0, None, True, None),  # the planner declines
    (886.0, (), True, None),
    (886.0, ((0.0, -300.0, 0.0),), True, "0"),  # switched off
    (886.0, ((0.0, -300.0, 0.0),), False, None),  # no planner
])
def test_no_lure_in_reach_without_a_route_or_switched_off(monkeypatch, foe_d, route, planner, lure_env):
    sent, asked, result = _lure_case(monkeypatch, foe_d=foe_d, route=route, planner=planner,
                                     lure_env=lure_env)
    assert sent and sent[0][0] != "duel_lure" and not result.get("lured")
    if not planner or lure_env == "0":
        assert not asked


def test_no_input_once_we_are_dead(monkeypatch):
    # sig_c15 seq 3314-3354 and c16 t3983: at 0 health the duel went on healing, closing in and walking.
    s = _session(_grid(), pos=[0.0, 150.0, 0.0], strat=1, los=1, act=duel.ACT_ATTACK, hp=80.0, hp_base=80.0)
    s.cur.update(hp=0.0)
    sent = []
    s.step = lambda turn, kind: sent.append(kind) or s.cur
    result = duel.duel(s, REF)
    assert not sent and result["outcome"] == "hp_low" and result.get("dead")

    s = _session(_grid(), pos=[0.0, 150.0, 0.0], strat=1, los=1, act=duel.ACT_ATTACK, hp=80.0, hp_base=80.0)
    s.cur.update(hp=6.0)

    def killed_by_the_blow(turn, kind):
        sent.append(kind)
        s.cur = dict(s.cur, hp=0.0)
        return s.cur

    s.step = killed_by_the_blow
    result = duel.duel(s, REF)
    assert len(sent) == 1 and result["outcome"] == "hp_low" and result.get("dead")
    assert duel._select_spell(s, s.cur, "00047ADE", "Heal Minor Wounds", {}) is False


def test_after_a_lure_we_fight_where_it_brought_us_not_back_at_the_old_anchor(monkeypatch):
    # sig_c18 t3448-3670: 207E lured to a corner with 207F idle 1744 away; the hold then walked us back to the
    # pre-lure anchor and 207F joined.
    from vibqa.play import engagement

    idle = dict(ref="FF002058", ft=36, base="0001E89C", hp_base=110.0, hp=110.0, pos=[0.0, 1744.0, 0.0],
                dead=0, hostile=1, act=duel.ACT_NONE, strat=0, los=0)

    def obs_at(d, dead=0):
        o = _obs(pos=[0.0, d, 0.0], los=1, strat=1, act=duel.ACT_FOLLOW, base="0001E89C", hp=110.0,
                 hp_base=110.0, dead=dead)
        o["nearby"].append(dict(idle))
        return o

    s = _session(None)
    s.cur = obs_at(886.0)
    s.goal = {"finish_targets": ["Sigil Stone"]}
    monkeypatch.setenv("VIBQA_DUEL_ENGAGEMENT", "1")
    monkeypatch.setattr(engagement, "anchor", lambda session, obs: [0.0, 2000.0, 0.0])  # by the others
    monkeypatch.setattr(engagement, "ramp_anchor", lambda session, obs: None, raising=False)
    monkeypatch.setattr(engagement, "lure_path", lambda session, obs, ref: [[0.0, -300.0, 0.0]],
                        raising=False)
    frames = iter([obs_at(200.0), obs_at(420.0), obs_at(420.0, dead=1), obs_at(420.0, dead=1)])
    kinds = []

    def advance(turn, kind):
        kinds.append(kind)
        s.cur = next(frames)
        return s.cur

    s.step = advance
    duel.duel(s, REF)
    assert kinds[0] == "duel_lure" and "duel_hold" not in kinds[1:3]


def _hold_case(monkeypatch, *, strat, los=1, unseen=True):
    """Two alert foes 600 and 700 ahead, the planner's anchor where we stand; no kite, no hiding."""
    from vibqa.play import engagement

    monkeypatch.setattr(duel, "KITE", False)
    monkeypatch.setattr(duel, "HIDE", False)
    monkeypatch.setattr(duel, "DODGE", False)
    monkeypatch.setattr(duel, "HOLD_UNSEEN", unseen)
    other = dict(ref="FF0020A0", ft=36, base="0002D802", hp_base=80.0, hp=80.0, pos=[50.0, 700.0, 0.0],
                 dead=0, hostile=1, act=duel.ACT_NONE, strat=strat, los=los)

    def obs_at(dead=0):
        o = _obs(pos=[0.0, 600.0, 0.0], los=los, strat=strat, act=duel.ACT_NONE, base="0002D802", hp=80.0,
                 hp_base=80.0, dead=dead)
        o["nearby"].append(dict(other))
        return o

    s = _session(None)
    s.cur = obs_at()
    s.goal = {"finish_targets": ["Sigil Stone"]}
    monkeypatch.setenv("VIBQA_DUEL_ENGAGEMENT", "1")
    monkeypatch.setattr(engagement, "anchor", lambda session, obs: list(START))
    monkeypatch.setattr(engagement, "ramp_anchor", lambda session, obs: None, raising=False)
    monkeypatch.setattr(engagement, "lure_path", lambda session, obs, ref: None, raising=False)
    frames = iter([obs_at(), obs_at(dead=1), obs_at(dead=1)])
    kinds = []

    def advance(turn, kind):
        kinds.append(kind)
        s.cur = next(frames)
        return s.cur

    s.step = advance
    duel.duel(s, REF)
    return kinds


def test_a_hold_waits_for_foes_that_must_come_but_not_under_a_casters_eye(monkeypatch):
    # sig_c34 seq 6749-6863: Scamps 209F and 20A0 kept 560-780 off in sight; the hold took 8 bolts, 80 HP.
    assert _hold_case(monkeypatch, strat=0)[0] == "duel_hold"  # blades must come to us: hold
    assert _hold_case(monkeypatch, strat=duel.STRAT_RANGED_MAGIC)[0] != "duel_hold"
    assert _hold_case(monkeypatch, strat=duel.STRAT_RANGED_MAGIC, los=0)[0] == "duel_hold"  # out of sight
    # Control: the old rule holds in their sight.
    assert _hold_case(monkeypatch, strat=duel.STRAT_RANGED_MAGIC, unseen=False)[0] == "duel_hold"


@pytest.mark.parametrize("trail_on", [True, False])
def test_with_no_cover_point_the_hide_goes_back_along_the_walked_ground(monkeypatch, trail_on):
    monkeypatch.setattr(duel, "_cover_route", lambda *a, **k: [])
    monkeypatch.setattr(duel, "HIDE_TRAIL", trail_on)
    monkeypatch.setattr(duel, "DODGE", False)
    s, sent, result = _kite_case(monkeypatch, on=False, other=None)  # a caster 700 ahead in sight
    kind, lines = sent[0]
    turning = any("mouse_move 8" in ln for ln in lines)
    if trail_on:  # back down the trail (it lies behind us): turn our back to it first
        assert kind == "duel_hide" and turning
    else:  # control: no route, so nothing turns us away and we stand in its sight
        assert not turning
    # Never from an archer: it follows and shoots our back (sig_c37/c39 vs Scout 00033478).
    s, sent, result = _kite_case(monkeypatch, on=False, other=None, strat=duel.STRAT_RANGED_WEAPON, steps=4)
    assert "duel_close_in" in [k for k, _ in sent[:4]]  # (9f27ff2a: hide, hide, hide, hide)


def _door_case(monkeypatch, *, second_d=1100.0, first_d=900.0, cell="0001D0C8", hold=True, steps=2,
               dz=0.0, held=None, later=None, second_hostile=1, second_act=duel.ACT_FOLLOW, los=0,
               cover=None):
    """A pull aborted at [0,-300] in the Blood Feast; we stand 300 in with Scamps first_d and second_d off."""
    from vibqa.play import engagement

    def obs_at(dead=0):
        o = _obs(pos=[0.0, first_d, dz], los=los, strat=duel.STRAT_RANGED_MAGIC, act=duel.ACT_FOLLOW,
                 base="0002D802", hp=80.0, hp_base=80.0, dead=dead)
        o["nearby"].append(dict(ref="FF00211A", ft=36, base="0002D802", hp_base=80.0, hp=80.0,
                                pos=[200.0, second_d, dz], dead=0, hostile=second_hostile, act=second_act,
                                strat=duel.STRAT_RANGED_MAGIC if second_hostile else 0, los=0))
        o["cell_id"] = "0001D0C8"
        return o

    s = _session(None)
    s.cur = obs_at()
    s.goal = {"finish_targets": ["Sigil Stone"]}
    monkeypatch.setenv("VIBQA_DUEL_ENGAGEMENT", "1")
    monkeypatch.setattr(duel, "DOOR_HOLD", hold)
    monkeypatch.setattr(engagement, "anchor", lambda session, obs: None)
    monkeypatch.setattr(engagement, "ramp_anchor", lambda session, obs: None, raising=False)
    monkeypatch.setattr(engagement, "lure_path", lambda session, obs, ref: [[0.0, -300.0, 0.0]],
                        raising=False)
    if cover is not None:
        from vibqa.play import navguide, skills
        monkeypatch.setattr(navguide, "cover_candidates",
                            lambda session, obs, limit=3: [{"node": list(n)} for n in cover])
        monkeypatch.setattr(skills, "nav_for", lambda session, obs: None)
    s.cur = dict(s.cur, pos=[0.0, -300.0, 0.0])
    duel._mark_door_hold(s)  # where the pull stopped
    s._door_hold["cell"] = cell
    if held is not None:
        s._door_hold["held"] = held
    s.cur = obs_at()
    tail = [obs_at() for _ in range(steps - 1)]
    if later is not None:
        tail = [later(o) for o in tail]
    frames = iter(tail + [obs_at(dead=1)] * 3)
    sent = []

    def advance(turn, kind):
        sent.append((kind, list(turn.lines)))
        s.cur = next(frames)
        return s.cur

    s.step = advance
    result = duel.duel(s, REF)
    return sent, result


def test_after_an_aborted_pull_we_hold_the_door_while_two_foes_wait_out_in_the_hall(monkeypatch):
    # sig_c19, c20: the pull stopped at the Blood Feast entry with two Scamps 900-1200 off on our floor; the
    # duel walked about 1100 into the hall and they caught us there together.
    sent, result = _door_case(monkeypatch)
    assert [k for k, _ in sent[:2]] == ["duel_door_hold"] * 2
    assert not any("mouse_button 0 down" in ln for ln in sent[0][1])  # no swing at nothing
    assert _pressed(sent[0][1], "back") or _pressed(sent[0][1], "forward") or any(
        "mouse_dx" in ln or "mouse_move" in ln for ln in sent[0][1])  # walks back to the spot
    assert result.get("door_held") and not result.get("lured")


@pytest.mark.parametrize("kw", [
    {"second_d": 300.0},  # one of them is near: the fight is here
    {"second_d": 60.0, "first_d": 70.0},  # in reach
    {"cell": "0001D0C7"},  # the hold was for another cell
    {"hold": False},  # switched off
    {"dz": 999.0},  # both above us, off our floor
])
def test_no_door_hold_with_a_foe_near_elsewhere_or_switched_off(monkeypatch, kw):
    sent, result = _door_case(monkeypatch, **kw)
    assert sent and sent[0][0] != "duel_door_hold" and not result.get("door_held")


def _moved(cell=None, near=None):
    def change(o):
        if cell is not None:
            o["cell_id"] = cell
        if near is not None:
            o["nearby"][0]["pos"] = [0.0, near, 0.0]
        return o
    return change


@pytest.mark.parametrize("kw,spent", [
    ({"held": 600}, True),  # the spot's frames are spent: no hold at all
    ({"held": 595, "steps": 4}, True),  # spent part way
    ({"steps": 3, "later": _moved(cell="00085E4F")}, True),  # we left the cell
    ({"steps": 3, "later": _moved(near=60.0)}, True),  # a foe reached us
])
def test_a_door_hold_is_bounded_by_its_frames_its_cell_and_contact(monkeypatch, kw, spent):
    # Codex: Scamps that only cast from range, or stay idle, would keep us at the door for good.
    sent, result = _door_case(monkeypatch, **kw)
    kinds = [k for k, _ in sent]
    if kw.get("held") == 600:
        assert kinds[0] != "duel_door_hold"
    else:
        assert kinds[0] == "duel_door_hold" and "duel_door_hold" not in kinds[1:]


def test_a_second_abort_at_the_same_door_keeps_the_frames_spent():
    s = SimpleNamespace(cur={"pos": [0.0, 0.0, 0.0], "cell_id": "0001D0C8"})
    duel._mark_door_hold(s)
    s._door_hold["held"] = 400
    s.cur = {"pos": [100.0, 0.0, 0.0], "cell_id": "0001D0C8"}
    duel._mark_door_hold(s)
    assert s._door_hold["held"] == 400 and s._door_hold["pos"] == [0.0, 0.0, 0.0]
    s.cur = {"pos": [900.0, 0.0, 0.0], "cell_id": "0001D0C8"}  # another door
    duel._mark_door_hold(s)
    assert "held" not in s._door_hold


def test_a_pull_aborted_at_its_door_remembers_the_spot():
    s = SimpleNamespace(cur={"pos": [1.0, 2.0, 3.0], "cell_id": "0001D0C8"})
    duel._mark_door_hold(s)
    assert s._door_hold == {"pos": [1.0, 2.0, 3.0], "cell": "0001D0C8"}
    s = SimpleNamespace(cur={"cell_id": "0001D0C8"})
    duel._mark_door_hold(s)
    assert not hasattr(s, "_door_hold")


def _rest_case(monkeypatch, *, foe_d=700.0, our_hp=113.0, mp=78.0, second_d=None, frames=None, safe=True):
    """A lone Scamp foe_d ahead out of sight while we stand hurt; what the duel does first."""
    monkeypatch.setattr(duel, "_select_spell", lambda *a, **k: True)
    monkeypatch.setattr(duel, "MEND_SAFE", safe)
    s = _session(_grid(), pos=[0.0, foe_d, 0.0], strat=duel.STRAT_RANGED_MAGIC, los=0, act=duel.ACT_NONE,
                 base="0002D802", hp=80.0, hp_base=80.0)
    if second_d is not None:
        s.cur["nearby"].append(dict(ref="FF002058", ft=36, base="0002D802", hp_base=80.0, hp=80.0,
                                    pos=[0.0, second_d, 0.0], dead=0, hostile=1, act=duel.ACT_NONE, strat=4,
                                    los=0))
    s.cur.update(hp=our_hp, mp=mp)
    s._mp_peak = 88.0
    s.heal_cost = 9.0
    s.magic = SimpleNamespace(describe=lambda sid: _HEAL if sid == "00047ADE" else {})
    s.cur["possessions"] = {"spells": [{"id": "00047ADE", "selected": True}],
                            "selected_spell": "00047ADE", "max_hp": 176.0, "max_mp": 88.0}
    seq = iter(frames or [])
    sent = []

    def advance(turn, kind):
        sent.append(kind)
        nxt = next(seq, None)
        s.cur = nxt(s) if nxt else _obs(dead=1, hp=0)
        return s.cur

    s.step = advance
    duel.duel(s, REF)
    return sent


def test_a_safe_moment_is_spent_healing(monkeypatch):
    # sig_c17 seq 6000-6020: in the ambush at 113 of 176, magicka 73-78, the lone Scamp 577-758 away out of
    # sight; no heal, then it killed us. Heals with every foe beyond 500 netted +3.7 to +8.9 (n 32).
    assert _rest_case(monkeypatch)[0] == "duel_mend"
    assert _rest_case(monkeypatch, safe=False)[0] != "duel_mend"


@pytest.mark.parametrize("kw", [
    {"foe_d": 400.0},  # within MEND_SAFE_D
    {"second_d": 1200.0},  # not alone
    {"mp": 20.0},  # magicka for fewer than three heals
    {"our_hp": 170.0},  # nothing to gain
])
def test_no_safe_heal_near_a_foe_with_company_short_of_magicka_or_unhurt(monkeypatch, kw):
    assert _rest_case(monkeypatch, **kw)[0] != "duel_mend"


def test_no_safe_heal_while_it_closes_faster_than_the_cast(monkeypatch):
    # Unhurt on the first tick; on the second it has covered 800 in 4 frames and is 600 off: it would be on
    # us before the heal lands.
    def closing(s):
        o = dict(s.cur, hp=113.0, frames_run=4)
        o["nearby"] = [dict(o["nearby"][0], pos=[0.0, 600.0, 0.0])]
        return o

    sent = _rest_case(monkeypatch, foe_d=1400.0, our_hp=176.0, frames=[closing])
    assert sent[0] != "duel_mend" and sent[1] != "duel_mend"


def _hidden_caster(monkeypatch, cycles):
    s = _session(_grid(), pos=[0.0, 580.0, 0.0], strat=duel.STRAT_RANGED_MAGIC, los=0, act=duel.ACT_NONE,
                 base="0002D802", hp=80.0, hp_base=80.0)
    monkeypatch.setattr(duel, "HIDE", True)
    s._hide_cycles = {duel.P.fmt_id(duel.P.parse_hex_id(REF)): cycles} if cycles else {}
    return s


@pytest.mark.parametrize("cycles,ambush", [(0, True), (1, True), (2, False)])
def test_we_stop_hiding_from_a_caster_that_never_comes_round(monkeypatch, cycles, ambush):
    # sig_c18 vs FF0020A9: 610 ambush and 180 hide ticks over three timeouts, it at full health 300-965 off.
    s = _hidden_caster(monkeypatch, cycles)
    sent = []

    def advance(turn, kind):
        sent.append(kind)
        s.cur = _obs(dead=1, hp=0)
        return s.cur

    s.step = advance
    duel.duel(s, REF)
    assert (sent[0] == "duel_ambush") is ambush


def test_she_learns_it_once_for_a_kind_and_not_anew_for_each(monkeypatch):
    # AI-625: rt_life_13 waited 154 seconds in Sancre Tor, for one ghost after the other. None came round.
    waited = []
    for seen in range(duel.HIDE_KIND + 1):
        s = _hidden_caster(monkeypatch, 0)
        s._duel_reach = {"0002D802": duel.Reach()}
        s._duel_reach["0002D802"].waits = [False] * seen
        sent = []

        def advance(turn, kind, s=s, sent=sent):
            sent.append((kind, turn.frames))
            if kind != "duel_ambush" or len(sent) > 200:
                s.cur = _obs(dead=1, hp=0)
            else:
                s.cur = dict(s.cur, frames_run=turn.frames)
            return s.cur

        s.step = advance
        duel.duel(s, REF)
        waited.append(sum(n for kind, n in sent if kind == "duel_ambush") / duel.P.SHIM_FPS)
        if waited[-1]:
            assert s._duel_reach["0002D802"].waits == [False] * (seen + 1)
    assert all(2.5 <= w <= 3.5 for w in waited[:-1]) and waited[-1] == 0


def test_no_waiting_round_the_corner_for_an_archer(monkeypatch):
    # life_01_018 decision 119: 24 of 33 seconds behind a post, and the two bowmen stayed where they were.
    s = _hidden_caster(monkeypatch, 0)
    for foe in s.cur["nearby"]:
        foe["strat"] = duel.STRAT_RANGED_WEAPON
    sent = []

    def advance(turn, kind):
        sent.append(kind)
        s.cur = _obs(dead=1, hp=0)
        return s.cur

    s.step = advance
    duel.duel(s, REF)
    assert sent[0] not in ("duel_ambush", "duel_hide")


@pytest.mark.parametrize("ally,ambush", [
    ({}, False), ({"hostile": 1}, True), ({"dead": 1}, True), ({"after": "00000014"}, True)])
def test_no_hiding_while_somebody_fights_the_same_foe_beside_us(monkeypatch, ally, ambush):
    # shara_after_026 decision 6: 240 steps behind a corner while Savlian Matius fought all five alone.
    s = _hidden_caster(monkeypatch, 0)
    s.cur["nearby"].append(dict(ref="FF00AA01", ft=35, base="0001FC54", hp_base=80.0, hp=80.0,
                                pos=[0.0, 500.0, 0.0], dead=0, hostile=0, act=duel.ACT_NONE, strat=1, los=0,
                                after=REF) | ally)
    sent = []

    def advance(turn, kind):
        sent.append(kind)
        s.cur = _obs(dead=1, hp=0)
        return s.cur

    s.step = advance
    duel.duel(s, REF)
    assert (sent[0] in ("duel_ambush", "duel_hide")) is ambush


def test_with_nobody_in_reach_the_foe_an_ally_is_on_comes_first():
    from test_play_duel import _view

    asked, theirs, near = _view(d=600.0), _view(d=800.0), _view(d=120.0)
    theirs.ref, near.ref = "FF000002", "FF000003"
    assert duel._pick_opponent([asked, theirs], asked, None).ref == asked.ref
    assert duel._pick_opponent([asked, theirs], asked, None, shared={"FF000002"}).ref == "FF000002"
    # One in our face comes before it, and so does the one already engaged.
    assert duel._pick_opponent([asked, theirs, near], asked, None, shared={"FF000002"}).ref == "FF000003"
    far = _view(d=1500.0)
    far.ref = "FF000004"
    assert duel._pick_opponent([asked, far], asked, None, shared={"FF000004"}).ref == asked.ref


def test_an_ambush_that_runs_out_counts_a_cycle(monkeypatch):
    s = _hidden_caster(monkeypatch, 0)
    still = dict(s.cur)
    n = {"steps": 0}

    def advance(turn, kind):
        n["steps"] += 1
        s.cur = dict(still, frames_run=duel.TICK) if n["steps"] < 400 else _obs(dead=1, hp=0)
        return s.cur

    s.step = advance
    duel.duel(s, REF)
    assert s._hide_cycles.get(duel.P.fmt_id(duel.P.parse_hex_id(REF)), 0) >= 1


def test_no_heal_begun_into_a_spell_wound_up_at_us(monkeypatch):
    # c06, c13-c21: 9 heals begun while a caster beyond blade reach wound up at us netted -1.7 each; 41 begun
    # just after a release +2.2.
    assert _rest_case(monkeypatch, foe_d=700.0)[0] == "duel_mend"
    monkeypatch.setattr(duel._View, "cast_threat", property(lambda self: True))
    assert _rest_case(monkeypatch, foe_d=700.0)[0] != "duel_mend"


def test_the_leash_hands_back_a_foe_far_out_of_sight_also_when_it_attacked_before(monkeypatch):
    # sig_c18 seq 2082-2192: Scamp 2059 cast at us from 845 above (MP 50 -> 40, aimed 3 degrees off);
    # the chase up its long route reached 4463 away. It used to go on for any attacker. The quest comes first.
    from vibqa.play import engagement

    def run(ours, observed=None):
        s = _session(None, pos=[0.0, 3000.0, 0.0], los=0, strat=4, act=duel.ACT_NONE)
        s.goal = {"finish_targets": ["Sigil Stone"]}
        s._duel_attackers = dict(ours)
        if observed is not None:
            s._attackers = dict(observed)  # attackers.observe's record: ref -> dict
        monkeypatch.setenv("VIBQA_DUEL_ENGAGEMENT", "1")
        monkeypatch.setattr(engagement, "anchor", lambda session, obs: None)

        def advance(turn, kind):
            s.cur = _obs(dead=1, hp=0)
            return s.cur

        s.step = advance
        return duel.duel(s, REF)

    ref = duel.P.fmt_id(duel.P.parse_hex_id(REF))
    assert run({}).get("leash")
    assert run({ref: "cast"}).get("leash")
    assert run({}, {ref: {"reason": "aimed_cast", "dead": False}}).get("leash")


def test_an_aimed_release_marks_the_caster_as_an_attacker(monkeypatch):
    s = _session(_grid(), pos=[0.0, 900.0, 0.0], strat=4, los=1, act=duel.ACT_ATTACK, base="0002D802",
                 hp=80.0, hp_base=80.0, mp=50.0, yaw=3.14159)  # facing back down -y at us
    frames = iter([_obs(pos=[0.0, 900.0, 0.0], strat=4, los=1, act=duel.ACT_FOLLOW, base="0002D802", hp=80.0,
                        hp_base=80.0, mp=40.0, yaw=3.14159), _obs(dead=1, hp=0)])

    def advance(turn, kind):
        s.cur = next(frames)
        return s.cur

    s.step = advance
    duel.duel(s, REF)
    assert s._duel_attackers.get(duel.P.fmt_id(duel.P.parse_hex_id(REF))) == "cast"


def test_the_duel_and_attackers_observe_share_a_session(monkeypatch):
    # sig_bait3b t164: the duel wrote "cast" into attackers.observe's session._attackers (ref -> dict) and the
    # next observe failed on str.update.
    from vibqa.play import attackers

    s = _session(_grid(), pos=[0.0, 900.0, 0.0], strat=4, los=1, act=duel.ACT_ATTACK, base="0002D802",
                 hp=80.0, hp_base=80.0, mp=50.0, yaw=3.14159)
    attackers.observe(s, s.cur)
    frames = iter([_obs(pos=[0.0, 900.0, 0.0], strat=4, los=1, act=duel.ACT_FOLLOW, base="0002D802", hp=80.0,
                        hp_base=80.0, mp=40.0, yaw=3.14159), _obs(dead=1, hp=0)])

    def advance(turn, kind):
        s.cur = next(frames)
        attackers.observe(s, s.cur)  # as PlaySession.step does
        return s.cur

    s.step = advance
    duel.duel(s, REF)
    attackers.observe(s, _obs(pos=[0.0, 900.0, 0.0], strat=4, los=1, act=duel.ACT_FOLLOW))
    assert all(isinstance(e, dict) for e in s._attackers.values())


def test_the_trace_records_why_a_draw_did_or_did_not_start(monkeypatch, tmp_path):
    # c15/c19 died two and three on one with 0 draw legs and no record of why.
    from vibqa.play import engagement

    second = dict(ref="FF002058", ft=36, base="00092D9A", hp_base=74.0, hp=74.0, pos=[0.0, 400.0, 0.0],
                  dead=0, hostile=1, act=duel.ACT_NONE, strat=8, los=1)
    s = _session(None, pos=[0.0, 200.0, 0.0], los=1, strat=1, act=duel.ACT_FOLLOW, hp=84.0, hp_base=84.0)
    s.cur["nearby"].append(second)
    s.dir = tmp_path
    s.goal = {"finish_targets": ["Sigil Stone"]}
    monkeypatch.setenv("VIBQA_DUEL_ENGAGEMENT", "1")
    monkeypatch.setattr(engagement, "anchor", lambda session, obs: None)
    monkeypatch.setattr(engagement, "retreat_path", lambda session, obs: None)  # no way back
    monkeypatch.setattr(engagement, "lure_path", lambda session, obs, ref: None, raising=False)

    def advance(turn, kind):
        s.cur = _obs(dead=1, hp=0)
        return s.cur

    s.step = advance
    duel.duel(s, REF)
    rows = [json.loads(ln) for ln in (tmp_path / "duel_trace.jsonl").read_text(encoding="utf-8").splitlines()]
    row = next(r for r in rows if "k" in r)
    # no route, one committed second, lead in melee, route just refused
    assert row["draw"][:4] == [0, 1, 1, 1]


_FLARE = {"name": "Flare", "kind": "spell", "effects": [
    {"effect": "Fire Damage", "code": "FIDG", "range": "target", "magnitude": 6, "duration": 0,
     "area": 0, "hostile": True, "detrimental": True}]}


def _last_case(monkeypatch, *, d, fhp=1.4, act=duel.ACT_ATTACK, los=1, our_hp=95.0, mp=40.0, flare=True,
               on=True):
    """A Dremora at fhp health d ahead (sig_c18 207A at 1.4); the first step the duel takes."""
    monkeypatch.setattr(duel, "_select_spell", lambda *a, **k: True)
    monkeypatch.setattr(duel, "LAST_HIT", on)
    s = _session(_grid(), pos=[0.0, d, 0.0], strat=1, los=los, act=act, base="0001E89C", hp=fhp,
                 hp_base=110.0)
    s.cur.update(hp=our_hp, mp=mp, fatigue=200.0)
    book = {"00047ADE": _HEAL, "000A97DF": _FLARE}
    s.magic = SimpleNamespace(describe=lambda sid: book.get(sid, {}))
    spells = [{"id": "00047ADE", "selected": True}] + ([{"id": "000A97DF"}] if flare else [])
    s.cur["possessions"] = {"spells": spells, "selected_spell": "00047ADE", "max_hp": 176.0, "max_mp": 88.0}
    sent = []

    def advance(turn, kind):
        sent.append((kind, list(turn.lines)))
        s.cur = _obs(dead=1, hp=0)
        return s.cur

    s.step = advance
    result = duel.duel(s, REF)
    return sent, result


@pytest.mark.parametrize("act", [duel.ACT_ATTACK, duel.ACT_FOLLOW, duel.ACT_NONE])
def test_a_foe_one_blow_from_death_in_reach_is_struck_at_once(monkeypatch, act):
    # sig_c18 seq 9599-9750: 207A at 1.4 health, often 42-72 off; we guarded, closed in, hid and healed, and
    # it fled through a load door alive.
    sent, _ = _last_case(monkeypatch, d=120.0, act=act)
    kind, lines = sent[0]
    assert kind == "duel_last_hit" and any("mouse_button 0 down" in ln for ln in lines)


@pytest.mark.parametrize("kw", [
    {"fhp": 30.0},  # not one blow from death
    {"act": duel.ACT_BLOCK},  # its shield is up in front of us
    {"our_hp": 15.0},  # dire
    {"on": False},
])
def test_no_last_hit_with_health_left_behind_a_shield_dire_or_switched_off(monkeypatch, kw):
    sent, _ = _last_case(monkeypatch, d=120.0, **kw)
    assert sent and sent[0][0] != "duel_last_hit"


def test_a_foe_one_bolt_from_death_out_of_reach_gets_a_flare(monkeypatch):
    sent, result = _last_case(monkeypatch, d=600.0, act=duel.ACT_FOLLOW)
    assert sent[0][0] == "duel_bolt" and result.get("bolts") == 1
    assert any("key_down" in ln for ln in sent[0][1])  # the cast key


@pytest.mark.parametrize("kw", [
    {"flare": False},  # no bolt known
    {"mp": 4.0},  # no magicka for it
    {"fhp": 5.0},  # more than 0.6 of 6 left: it may live through the bolt
    {"los": 0},  # out of sight
    {"on": False},
])
def test_no_bolt_without_the_spell_magicka_sight_or_a_kill(monkeypatch, kw):
    sent, result = _last_case(monkeypatch, d=600.0, act=duel.ACT_FOLLOW, **kw)
    assert sent and sent[0][0] != "duel_bolt" and not result.get("bolts")


def test_flare_is_a_bolt_and_touch_spells_are_not():
    assert duel._bolt_damage(_FLARE["effects"]) == 6
    assert duel._bolt_damage(_COLD["effects"]) == 0
    assert duel._bolt_damage(_HEAL["effects"]) == 0


@pytest.mark.parametrize("fhp,ambush", [(80.0, True), (1.4, False)])
def test_no_ambush_or_hiding_from_a_foe_one_blow_from_death(monkeypatch, fhp, ambush):
    # sig_c18 seq 9682-9703: 22 hide ticks from 207A at 1.4 health; it got away.
    s = _hidden_caster(monkeypatch, 0)
    s.cur["nearby"][0]["hp"] = fhp
    sent = []

    def advance(turn, kind):
        sent.append(kind)
        s.cur = _obs(dead=1, hp=0)
        return s.cur

    s.step = advance
    duel.duel(s, REF)
    assert (sent[0] in ("duel_ambush", "duel_hide")) is ambush


def test_one_alert_foe_out_in_the_hall_and_an_unaware_one_still_hold_the_door(monkeypatch):
    # sig_bait5a: FF00208E alerted alone; FF00208F, unaware (hostile 0, act -1) on our floor, was not in the
    # duel's views. No hold started, and the hide went about 450 back into the hall.
    sent, result = _door_case(monkeypatch, second_hostile=0, second_act=duel.ACT_NONE)
    assert sent[0][0] == "duel_door_hold" and result.get("door_held")
    sent, _ = _door_case(monkeypatch, second_hostile=0, second_act=duel.ACT_FOLLOW)  # not idle: no
    assert sent[0][0] != "duel_door_hold"


def test_a_caster_in_sight_at_the_door_is_hidden_from_near_the_door_not_out_in_the_hall(monkeypatch):
    # sig_bait5a seq 209-227: holding in a Scamp's sight 990 off cost 174 -> 154.
    hall = (0.0, 500.0, 0.0)  # cover out in the hall, toward them
    side = (180.0, -250.0, 0.0)  # a step aside at the door
    sent, result = _door_case(monkeypatch, los=1, cover=[hall, side], steps=2)
    assert sent[0][0] == "duel_door_cover" and result.get("door_covers") == 1
    sent, _ = _door_case(monkeypatch, los=1, cover=[hall])  # only cover out there: hold the door instead
    assert sent[0][0] == "duel_door_hold"


CELL = "0001D0C8"


def _trail(*legs):
    """A walked trail: (cell, [x, y, z]) every 60 units along each leg from its first to its last point."""
    out = []
    for cell, a, b in legs:
        n = max(1, int(math.dist(a, b) // 60))
        for i in range(n + 1):
            out.append((cell, [a[k] + (b[k] - a[k]) * i / n for k in range(3)]))
    return out


def _kite_case(monkeypatch, *, foe_d=700.0, los=1, other=(300.0, 1200.0, 0.0), trail=None, on=True,
               steps=2, act=duel.ACT_FOLLOW, other_hostile=0, strat=duel.STRAT_RANGED_MAGIC, contact=True,
               pelt=0.0, foe_z=0.0, carry=None):
    """We stand at the origin in the Blood Feast, having walked up from y -1600; a Scamp foe_d ahead comes for
    us while another (unaware: hostile 0) waits further in."""
    from vibqa.play import engagement

    monkeypatch.setattr(duel, "KITE", on)
    monkeypatch.setattr(duel, "KITE_CONTACT", contact)
    monkeypatch.setattr(duel, "_select_spell", lambda *a, **k: True)

    def obs_at(dead=0, i=0):
        o = _obs(pos=[0.0, foe_d, foe_z], los=los, strat=strat, act=act, base="0002D802",
                 hp=80.0, hp_base=80.0, dead=dead)
        o["hp"] = 176.0 - pelt * i  # `pelt`: health a caster takes off us each step
        if other is not None:
            o["nearby"].append(dict(ref="FF00208F", ft=36, base="0002D802", hp_base=80.0, hp=80.0,
                                    pos=list(other), dead=0, hostile=other_hostile, act=duel.ACT_NONE,
                                    strat=0, los=0))
        o.update(cell_id=CELL, cflags=1, world_frame=1000 + 10 * i)  # Blood Feast interior
        return o

    s = _session(None)
    s.cur = obs_at()
    s.goal = {"finish_targets": ["Sigil Stone"]}
    s._trail = _trail((CELL, [0.0, -1600.0, 0.0], [0.0, 0.0, 0.0])) if trail is None else trail
    if carry is not None:
        s._kite_carry = carry
    monkeypatch.setenv("VIBQA_DUEL_ENGAGEMENT", "1")
    monkeypatch.setattr(engagement, "anchor", lambda session, obs: None)
    monkeypatch.setattr(engagement, "ramp_anchor", lambda session, obs: None, raising=False)
    monkeypatch.setattr(engagement, "lure_path", lambda session, obs, ref: None, raising=False)
    frames = iter([obs_at(i=i + 1) for i in range(steps - 1)] + [obs_at(dead=1, i=steps)] * 3)
    sent = []

    def advance(turn, kind):
        sent.append((kind, list(turn.lines)))
        s.cur = next(frames)
        return s.cur

    s.step = advance
    return s, sent, duel.duel(s, REF)


def test_a_foe_coming_for_us_with_its_kin_near_is_led_back_along_our_trail(monkeypatch):
    # The user, after c22-c24: "i still don't see it pulling enemies away to already cleared areas". c15/c16,
    # c19-c24 died in the Blood Feast fighting where the first Scamp met us, in reach of the others.
    s, sent, result = _kite_case(monkeypatch)
    assert [k for k, _ in sent[:2]] == ["duel_kite", "duel_kite"]
    first = sent[0][1]
    # Far behind: turn our back to it (the trail lies behind us) to run; no swing, no shield.
    assert any("mouse_move 8" in ln for ln in first) and not any("mouse_button" in ln for ln in first)
    assert result["kite"]["end"] == "clear" and result["kite"]["frames"] > 0


def test_a_kite_backs_off_shield_up_once_the_pursuer_is_near(monkeypatch):
    s, sent, _ = _kite_case(monkeypatch, foe_d=350.0)
    kind, lines = sent[0]
    assert kind == "duel_kite" and _pressed(lines, "back") and not _pressed(lines, "run")
    assert any("mouse_button 1 down" in ln for ln in lines)


def test_a_kite_waits_where_the_pursuer_lost_sight_of_us(monkeypatch):
    s, sent, _ = _kite_case(monkeypatch, foe_d=900.0, los=0)
    kind, lines = sent[0]
    assert kind == "duel_kite_wait" and not _pressed(lines, "forward") and not _pressed(lines, "back")


@pytest.mark.parametrize("kw", [
    {"other": None},  # nobody to separate from
    {"on": False},
    {"foe_d": 100.0, "other": (300.0, 1700.0, 0.0)},  # on us, the other too far to join: fight
    {"foe_d": 100.0, "contact": False},  # on us, kiting in contact switched off: fight
    {"trail": []},  # no walked ground
    {"other": (300.0, 4000.0, 0.0)},  # the other is far: nothing to gain
])
def test_no_kite_alone_on_us_without_a_trail_or_switched_off(monkeypatch, kw):
    s, sent, result = _kite_case(monkeypatch, **kw)
    assert sent and not sent[0][0].startswith("duel_kite") and "kite" not in result


def test_the_kite_route_never_passes_a_point_nearer_the_others_and_ends_where_clear():
    s = SimpleNamespace(_trail=_trail((CELL, [0.0, -1600.0, 0.0], [0.0, 0.0, 0.0])))
    obs = {"cell_id": CELL, "cflags": 1}
    route, end = duel._kite_route(s, obs, [0.0, 0.0, 0.0], [[300.0, 1200.0, 0.0]])
    assert end == "clear" and route[-1][1] < -250.0 and all(p[1] <= 0.0 for p in route)
    gap = math.dist([0.0, 0.0, 0.0], [300.0, 1200.0, 0.0])
    assert math.dist(route[-1], [300.0, 1200.0, 0.0]) >= 1500.0 > gap
    # The trail back runs toward another foe standing behind us: stop before it.
    route, end = duel._kite_route(s, obs, [0.0, 0.0, 0.0], [[0.0, -900.0, 0.0]])
    assert not route and end == ""
    # We came in by a door 400 back, short of clear: the route ends at the entry.
    s = SimpleNamespace(_trail=_trail(("00085E4F", [0.0, -3000.0, 0.0], [0.0, -2500.0, 0.0]),
                                      (CELL, [0.0, -400.0, 0.0], [0.0, 0.0, 0.0])))
    route, end = duel._kite_route(s, obs, [0.0, 0.0, 0.0], [[300.0, 900.0, 0.0]])
    assert end == "entry" and route[-1][1] == pytest.approx(-400.0)
    # A drop we came down is not walked back up.
    s = SimpleNamespace(_trail=_trail((CELL, [0.0, -1600.0, 400.0], [0.0, -700.0, 400.0]),
                                      (CELL, [0.0, -640.0, 0.0], [0.0, 0.0, 0.0])))
    route, end = duel._kite_route(s, obs, [0.0, 0.0, 0.0], [[300.0, 600.0, 0.0]])
    assert end == "better" and min(p[1] for p in route) > -700.0


def test_a_pursuer_on_us_with_its_kin_near_is_backed_away_from_shield_up(monkeypatch):
    # sig_c29 seq 4401-5422: Caitiff 20C2 reached us with 20C3 800 off; the kite only ran while the pursuer
    # was out of reach, so we stood and fought both, 176 -> 0, with the cleared way to the door behind us.
    s, sent, result = _kite_case(monkeypatch, foe_d=100.0)
    kind, lines = sent[0]
    assert kind == "duel_kite" and _pressed(lines, "back") and not _pressed(lines, "run")
    assert any("mouse_button 1 down" in ln for ln in lines)  # shield up
    assert not any("mouse_button 0" in ln for ln in lines)  # no swing into it
    s, sent, result = _kite_case(monkeypatch, foe_d=100.0, contact=False)  # control: the old rule fights
    assert not sent[0][0].startswith("duel_kite")


def _c29_trail():
    """sig_c29's way into the Rending Halls (seq 4332-4413, coarsened): from the Blood Feast door north up a
    ramp, east up a second, a hop at [755,1257], then 360 on to where 20C2 met us, and the fight's own
    back-and-forth."""
    legs = [("0001D0C8", [0.0, -1000.0, 6.0], [13.0, -384.0, 6.0]),
            (CELL2, [13.0, -384.0, 6.0], [-88.0, -302.0, 7.0]),
            (CELL2, [-88.0, -302.0, 7.0], [-90.0, 874.0, 112.0]),
            (CELL2, [-90.0, 874.0, 112.0], [-88.0, 1199.0, 262.0]),
            (CELL2, [-88.0, 1199.0, 262.0], [567.0, 1278.0, 516.0]),
            (CELL2, [567.0, 1278.0, 516.0], [752.0, 1275.0, 506.0])]
    t = _trail(*legs)
    t += [(CELL2, [757.0, 1250.0, 509.0]), (CELL2, [733.0, 1249.0, 593.0]), (CELL2, [755.0, 1257.0, 587.0]),
          (CELL2, [754.0, 1267.0, 506.0])]
    t += _trail((CELL2, [754.0, 1267.0, 506.0], [1116.0, 1281.0, 519.0]),
                (CELL2, [1116.0, 1281.0, 519.0], [1003.0, 1263.0, 519.0]),
                (CELL2, [1003.0, 1263.0, 519.0], [1116.0, 1281.0, 519.0]))
    return t


CELL2 = "0x0001D0C7"


def test_the_kite_route_hops_and_loops_do_not_end_the_way_back_to_the_door():
    trail = _c29_trail()
    obs = {"cell_id": CELL2, "cflags": 1}
    me, other = [1003.0, 1263.0, 519.0], [[1282.0, 1351.0, 510.0]]
    route, end = duel._kite_route(SimpleNamespace(_trail=trail), obs, me, other)
    assert end == "entry" and route[-1] == pytest.approx([13.0, -384.0, 6.0])
    assert max(p[2] for p in route) < 560.0  # the hop's apex is not on it
    assert route[0][0] < me[0]  # straight down the way we came, not first back east over the fight's ground
    # (On this trail the frozen consistent_7 duel walks back over the fight toward 20C3 and stops: no route.)
    back, entered = duel._trail_back(trail, CELL2, me)
    assert entered and all(p[2] < 560.0 for p in back)
    assert duel._trail_back([], CELL2, me) == ([], False)


ENTRY = _trail(("00085E4F", [0.0, -3000.0, 0.0], [0.0, -2500.0, 0.0]),
               (CELL, [0.0, -40.0, 0.0], [0.0, 0.0, 0.0]))


def _crossings(monkeypatch):
    crossed = []
    monkeypatch.setattr(duel, "_kite_door", lambda session, obs, eng: "0001D0E3")

    def escape(session, door, **kw):
        crossed.append((door, kw))
        return {"outcome": "pulled", "first": REF, "steps": 3, "frames": 30}

    monkeypatch.setattr(duel, "escape", escape)
    return crossed


def test_at_the_door_we_came_in_by_the_pursuer_is_taken_through_once_close(monkeypatch):
    crossed = _crossings(monkeypatch)
    s, sent, result = _kite_case(monkeypatch, foe_d=400.0, other=(300.0, 900.0, 0.0), trail=ENTRY)
    assert [d for d, _ in crossed] == ["0001D0E3"] and "kited_from" in result
    # The planner's check at the door is for the one we lead; beyond it we wait long enough for it to come.
    assert crossed[0][1] == {"ref": REF, "wait": duel.KITE_FOLLOW_WAIT, "chased": False}


def test_a_second_foe_already_chasing_us_does_not_hold_the_kite_at_the_door(monkeypatch):
    # sig_c31 seq 4279-4580: 209F led 2800 back to door 0001D118 with Dremora 20A2 chasing too, from
    # [1080,1281] to [-53,413]; the veto held us at the door mouth, 2v1, 176 -> 0.
    first = {"FF00208F": [300.0, 1200.0, 0.0]}
    obs = {"nearby": [dict(ref="FF00208F", ft=36, hostile=1, dead=0, pos=[100.0, 500.0, 0.0])]}
    assert duel._all_chasing(obs, [0.0, 0.0, 0.0], REF, first)
    # It stood still (an alert guard by its post), or we never saw where it started: the planner decides.
    assert not duel._all_chasing(obs, [0.0, 0.0, 0.0], REF, {"FF00208F": [150.0, 600.0, 0.0]})
    assert not duel._all_chasing(obs, [0.0, 0.0, 0.0], REF, {})
    # Nobody else alert: nothing for the veto to weigh, and the planner's door check stands.
    assert not duel._all_chasing({"nearby": []}, [0.0, 0.0, 0.0], REF, first)
    # Live in the duel: the other alert foe closes 700 while we kite; the crossing goes ahead with chased.
    crossed = _crossings(monkeypatch)
    pos = iter([[300.0, 1600.0, 0.0]] + [[300.0, 900.0, 0.0]] * 20)
    real = duel._alert_others
    monkeypatch.setattr(duel, "_alert_others", lambda o, p: {k: next(pos) for k in real(o, p)})
    s, sent, result = _kite_case(monkeypatch, foe_d=400.0, other=(300.0, 900.0, 0.0), other_hostile=1,
                                 trail=ENTRY, steps=3)
    assert crossed and crossed[0][1]["chased"] is True and result["kited_from"]["kite"]["chased"]


def test_an_alert_pursuer_far_behind_is_still_taken_through_the_door(monkeypatch):
    # sig_bait5b: crossed with FF00208F 1675 back, which came through 5.75 s later and died outside alone.
    # sig_bait7b: waited at the door for 208E to come within 500; it hovered at 1640 by its kin, and the
    # duel went back in to them (died).
    crossed = _crossings(monkeypatch)
    s, sent, result = _kite_case(monkeypatch, foe_d=1600.0, los=1, other=(300.0, 2000.0, 0.0), trail=ENTRY)
    assert [d for d, _ in crossed] == ["0001D0E3"]
    crossed.clear()
    monkeypatch.setattr(duel, "KITE_CROSS_FAR", 1000.0)  # control: the old rule waits at the door
    s, sent, result = _kite_case(monkeypatch, foe_d=1600.0, los=1, other=(300.0, 2000.0, 0.0), trail=ENTRY)
    assert not crossed and sent[0][0] == "duel_kite_door"


def test_waiting_at_the_door_keeps_the_door_plan_past_a_replan(monkeypatch):
    # sig_bait7b seq 213-221: 80 frames at the door, then a replan from the door point dropped "entry" and the
    # duel hid its way back into the hall.
    crossed = _crossings(monkeypatch)
    monkeypatch.setattr(duel, "KITE_CROSS_FAR", 1000.0)
    monkeypatch.setattr(duel, "KITE_REPLAN", 1)
    s, sent, result = _kite_case(monkeypatch, foe_d=1600.0, los=1, other=(300.0, 2000.0, 0.0), trail=ENTRY,
                                 steps=6)
    assert [k for k, _ in sent[:5]] == ["duel_kite_door"] * 5 and not crossed


def test_bound_for_the_door_we_do_not_stop_where_it_lost_sight_of_us(monkeypatch):
    # sig_bait7c: kite_wait 450 short of the door, 208E never came round, and the kite was given up.
    door_far = _trail(("00085E4F", [0.0, -3000.0, 0.0], [0.0, -2500.0, 0.0]),
                      (CELL, [0.0, -900.0, 0.0], [0.0, 0.0, 0.0]))
    s, sent, _ = _kite_case(monkeypatch, foe_d=900.0, los=0, trail=door_far)
    assert sent[0][0] == "duel_kite"
    s, sent, _ = _kite_case(monkeypatch, foe_d=900.0, los=0)  # no door on the trail: wait for it
    assert sent[0][0] == "duel_kite_wait"


def test_the_kite_route_goes_on_past_clear_ground_to_the_door_we_came_in_by():
    # sig_bait7a: the route stopped on clear ground 280 short of the door; 208E hovered 1650 off, never came.
    s = SimpleNamespace(_trail=_trail(("00085E4F", [0.0, -3000.0, 0.0], [0.0, -2500.0, 0.0]),
                                      (CELL, [0.0, -1600.0, 0.0], [0.0, 0.0, 0.0])))
    obs = {"cell_id": CELL, "cflags": 1}
    route, end = duel._kite_route(s, obs, [0.0, 0.0, 0.0], [[300.0, 1200.0, 0.0]])
    assert end == "entry" and route[-1][1] == pytest.approx(-1600.0)
    # Already clear of them, the door near: through it all the same.
    route, end = duel._kite_route(s, obs, [0.0, 0.0, 0.0], [[300.0, 2400.0, 0.0]])
    assert end == "entry"
    # The door past KITE_WALK: stop at clear ground, as before.
    far = SimpleNamespace(_trail=_trail(("00085E4F", [0.0, -8000.0, 0.0], [0.0, -7500.0, 0.0]),
                                        (CELL, [0.0, -6000.0, 0.0], [0.0, 0.0, 0.0])))
    route, end = duel._kite_route(far, obs, [0.0, 0.0, 0.0], [[300.0, 1200.0, 0.0]])
    assert end == "clear" and route[-1][1] > -1000.0
    route, end = duel._kite_route(far, obs, [0.0, 0.0, 0.0], [[300.0, 2400.0, 0.0]])
    assert not route and end == ""


@pytest.mark.parametrize("kw, held", [
    ({}, True),  # 900 past the end of the trail, kin further in: hold the edge
    ({"other": None}, False),  # nobody else near: go and get it
    ({"foe_d": 350.0}, False),  # it stands on (near) walked ground: close in
    ({"frontier": False}, False),  # switched off
])
def test_a_foe_off_the_walked_ground_with_others_near_is_awaited_at_its_edge(monkeypatch, kw, held):
    # sig_c30 seq 4910-4964: `chase` followed 209B 650 past our trail onto its level, into three more; died.
    monkeypatch.setattr(duel, "FRONTIER", kw.pop("frontier", True))
    s, sent, result = _kite_case(monkeypatch, on=False, los=1, strat=0, foe_d=kw.pop("foe_d", 900.0), **kw)
    kind, lines = sent[0]
    assert (kind == "duel_frontier") is held
    if held:
        assert not _pressed(lines, "forward") and result.get("frontier")
    else:
        assert kind in ("duel_close_in", "duel_chase") and _pressed(lines, "forward")


def test_off_the_walked_ground_ourselves_we_go_back_onto_it(monkeypatch):
    # The trail runs along x = 600; we stand at the origin, 600 off it, the foe 900 ahead.
    trail = _trail((CELL, [600.0, -1600.0, 0.0], [600.0, 0.0, 0.0]))
    s, sent, _ = _kite_case(monkeypatch, on=False, los=1, strat=0, foe_d=900.0, trail=trail)
    kind, lines = sent[0]
    assert kind == "duel_frontier" and not any("mouse_button 1 down" in ln for ln in lines)
    assert duel._off_walked([[600.0, 0.0, 0.0]], [0.0, 0.0, 400.0]) == math.inf  # another level: not walked


def test_a_hide_never_goes_toward_any_foe(monkeypatch):
    # sig_bait7a seq 173-237: from the door the kite reached, `hide` walked 1600 back into the hall.
    from vibqa.play import navguide, skills

    hall = {"node": [0.0, 500.0, 0.0]}  # toward the Scamp at 700 and the other in the hall
    side = {"node": [250.0, -150.0, 0.0]}
    monkeypatch.setattr(navguide, "cover_candidates", lambda session, obs, limit=3: [hall, side])
    monkeypatch.setattr(skills, "nav_for", lambda session, obs: None)
    foes = [[0.0, 700.0, 0.0], [300.0, 1200.0, 0.0]]
    assert duel._cover_route(SimpleNamespace(), {}, [0.0, 0.0, 0.0], foes=foes) == [side["node"]]
    monkeypatch.setattr(navguide, "cover_candidates", lambda session, obs, limit=3: [hall])
    assert duel._cover_route(SimpleNamespace(), {}, [0.0, 0.0, 0.0], foes=foes) == []
    assert duel._cover_route(SimpleNamespace(), {}, [0.0, 0.0, 0.0]) == [hall["node"]]  # control: unfiltered


def test_with_the_kite_on_a_door_pull_does_not_dash_ahead_of_its_pursuer(monkeypatch):
    # bait6b: out of the door 17 frames after the alert, the Scamp 1600 behind never followed.
    monkeypatch.setattr(duel, "pull_plan", lambda session, obs, ref: {"door": "0001D0E3", "crowd": []})
    s = SimpleNamespace(cur={"cell_id": CELL}, _trail=[(CELL, [0.0, 0.0, 0.0])])
    assert duel.pull(s, REF) is None


@pytest.mark.parametrize("strat", [duel.STRAT_RANGED_MAGIC, 0])
def test_a_foe_below_a_drop_out_of_sight_is_reported_unreachable(monkeypatch, strat):
    # AI-358 sig_c48: Scamp 2039 stood 264 below the ledge off the pathgrid, out of sight; seven attacks each
    # held the ledge and returned a bare "stuck", because a foe with a combat style got no hint.
    monkeypatch.setattr(duel, "HIDE", False)
    below = [200.0, 0.0, -264.0]
    s = _session(_grid(), pos=below, strat=strat, los=0, act=duel.ACT_NONE, base="0002D802",
                 hp=58.5, hp_base=80.0)
    kinds = []

    def advance(turn, kind):
        kinds.append(kind)
        s.cur = _obs(pos=below, strat=strat, los=0, act=duel.ACT_NONE, base="0002D802", hp=58.5, hp_base=80.0)
        return s.cur

    s.step = advance
    result = duel.duel(s, REF)
    assert result["outcome"] == "stuck" and result["foe_dz"] == -264 and result["swings"] == 0
    assert "duel_hold_ledge" in kinds and not {"duel_close_in", "duel_chase"} & set(kinds)
    assert "below you" in result["hint"]
    # A styled foe gets the new, explicit result; the old no-style hint is unchanged.
    assert bool(result.get("unreachable_below")) is bool(strat)


def test_with_another_one_on_her_she_fights_on_when_the_first_is_out_of_reach():
    # shara_after_059: the fight with the goblin shaman ended with its zombie 99 units away.
    far, dead = dict(pos=[900.0, 0.0, 0.0], hostile=0, hostile_game=1, away="no_way", hp=99.0), [0]
    s = _session(_grid(), **far)
    zombie = dict(ref="FF002913", ft=36, base="0002D802", hp_base=175.0, hp=30.0, pos=[100.0, 0.0, 0.0],
                  dead=0, hostile=1, act=duel.ACT_NONE, strat=0, los=1)
    s.cur["nearby"].append(zombie)
    kinds = []

    def advance(turn, kind):
        kinds.append(kind)
        s.cur = _obs(**far)
        dead[0] = int(len(kinds) >= 5)
        s.cur["nearby"].append(dict(zombie, dead=dead[0], hp=0.0 if dead[0] else 30.0))
        return s.cur

    s.step = advance
    result = duel.duel(s, REF)
    assert len(kinds) >= 5 and result["outcome"] == "unreachable" and result["also_killed"] == ["FF002913"]


# AI-360 sig_c47 seq 9142: up the lower floor to the Runed Portal 000C529F, which set us down 1268 higher
# on the Blood Feast ring by its other half 000C6C2F; a short way along the ring, Scamp 209B came for us.
PORTAL_LOW, PORTAL_HIGH = [-433.0, -365.0, 3007.0], [-359.0, -359.0, 4275.0]
RING = _trail((CELL, [-700.0, 300.0, 2640.0], PORTAL_LOW), (CELL, PORTAL_HIGH, [-650.0, -190.0, 4272.0]))
HOP = {"cell": CELL, "door": "000C6C2F", "used": "000C529F", "landing": PORTAL_HIGH, "from": PORTAL_LOW}


@pytest.mark.parametrize("on", [True, False])
def test_the_kite_ends_at_a_same_cell_door_that_brought_us_in(monkeypatch, on):
    monkeypatch.setattr(duel, "SAME_CELL_ENTRY", on)
    s = SimpleNamespace(_trail=list(RING), _door_hops=[dict(HOP)])
    obs = {"cell_id": CELL, "cflags": 1}
    me, caitiff = [-650.0, -190.0, 4272.0], [[-135.0, 652.0, 4272.0]]  # 209C 1,000 in, idle
    route, end = duel._kite_route(s, obs, me, caitiff)
    if on:
        assert end == "entry" and math.dist(route[-1], PORTAL_HIGH) < duel.DOOR_HOP_R
        assert all(p[2] > 4200.0 for p in route)  # along the ring only, never down the jump
        assert duel._kite_door(s, obs, None) == "000C6C2F"  # our side of the pair, not the door we used
    else:  # control: the jump just ends the trail, as in c47
        assert end != "entry"
    # A hop in another cell, or far from where the trail breaks, is not our way back.
    monkeypatch.setattr(duel, "SAME_CELL_ENTRY", True)
    for hop in ({**HOP, "cell": "0001D0C7"}, {**HOP, "landing": [-359.0, 900.0, 4275.0]}):
        s = SimpleNamespace(_trail=list(RING), _door_hops=[hop])
        assert duel._kite_route(s, obs, me, caitiff)[1] != "entry"


def test_a_same_cell_door_teleport_is_remembered_with_its_other_half():
    from vibqa.play import navguide

    world = SimpleNamespace(door_link=lambda ref: {"000C529F": "000C6C2F"}.get(ref))
    s = SimpleNamespace(world=world)
    before = {"cell_id": CELL, "pos": PORTAL_LOW, "target": {"ref": "0x000C529F", "form_type": 24}}
    navguide.note_door_hop(s, before, {"cell_id": CELL, "pos": PORTAL_HIGH})
    assert s._door_hops == [HOP]
    assert navguide.door_hop_at(s, CELL, [-370.0, -350.0, 4276.0]) == HOP
    assert navguide.door_hop_at(s, CELL, [-650.0, -190.0, 4272.0]) is None
    # Not a hop: a walk, a load door to another cell, a non-door target, or a door with no same-cell pair.
    for b, a in (
        (before, {"cell_id": CELL, "pos": [-433.0, -300.0, 3007.0]}),
        (before, {"cell_id": "0001D0C7", "pos": PORTAL_HIGH}),
        ({**before, "target": {"ref": "0x000C529F", "form_type": 36}}, {"cell_id": CELL, "pos": PORTAL_HIGH}),
        ({**before, "target": {"ref": "0x00012345", "form_type": 24}}, {"cell_id": CELL, "pos": PORTAL_HIGH}),
    ):
        t = SimpleNamespace(world=world)
        navguide.note_door_hop(t, b, a)
        assert not getattr(t, "_door_hops", None)


# AI-361 sig_c49 seq 9026-9046: Caitiff 2089 (74 HP) 1,258 off and in sight, its summoned Clannfear 20D2
# (180 HP, base 000C8BCD) idle 1,212 off. close_in walked us to it; it woke at 330 and killed us.
CLANNFEAR = dict(ref="FF0020D2", ft=36, base="0x000C8BCD", hp_base=180.0, hp=180.0, pos=[60.0, 1212.0, 0.0],
                 dead=0, hostile=1, act=duel.ACT_NONE, strat=0, los=1)


def _summon_case(monkeypatch, *, on=True, seen_s_ago=None, summon=None):
    s = _session(None, ref="FF002089", base="0x00092D9A", hp_base=74.0, hp=74.0, pos=[0.0, 1258.0, 0.0],
                 los=1, strat=1, act=duel.ACT_NONE)
    s.cur["world_frame"] = 102_400
    s.cur["nearby"].append(dict(CLANNFEAR, **(summon or {})))
    if seen_s_ago is not None:
        s._summon_seen = {"FF0020D2": 102_400 - seen_s_ago * duel.P.SHIM_FPS}
    monkeypatch.setattr(duel, "SUMMON_WAIT", on)
    sent = []

    def advance(turn, kind):
        sent.append(kind)
        s.cur = _obs(ref="FF002089", dead=1, hp=0)
        return s.cur

    s.step = advance
    duel.duel(s, "FF002089")
    return sent


def test_a_fresh_strong_summon_is_waited_out_not_walked_into(monkeypatch):
    assert _summon_case(monkeypatch)[0] == "duel_summon_wait"  # never seen before: just cast
    assert _summon_case(monkeypatch, seen_s_ago=31.7)[0] == "duel_summon_wait"  # 13 s left
    assert _summon_case(monkeypatch, on=False)[0] == "duel_close_in"  # c49's controller


@pytest.mark.parametrize("why", ["expired", "on_us", "attacking", "weak"])
def test_no_wait_for_an_expired_engaged_or_weak_summon(monkeypatch, why):
    case = {
        "expired": dict(seen_s_ago=45.5),
        "on_us": dict(summon={"pos": [0.0, 400.0, 0.0]}),
        "attacking": dict(summon={"act": duel.ACT_ATTACK}),
        # A summoned Scamp is fought.
        "weak": dict(summon={"base": "0x000C8924", "hp_base": 16.0, "hp": 16.0}),
    }[why]
    assert _summon_case(monkeypatch, **case)[0] != "duel_summon_wait"


def test_a_summon_is_timed_from_when_it_was_first_seen():
    from vibqa.play import navguide

    s = SimpleNamespace()
    caitiff = dict(CLANNFEAR, ref="FF002089", base="0x00092D9A")
    obs = {"world_frame": 1000, "nearby": [dict(CLANNFEAR), caitiff]}
    navguide.note_summons(s, obs)
    assert s._summon_seen == {"FF0020D2": 1000.0}  # the Caitiff is no summon
    navguide.note_summons(s, {**obs, "world_frame": 1600})  # already known: first sighting kept
    later = {"world_frame": 1000 + 30 * duel.P.SHIM_FPS}
    assert navguide.summon_left(s, later, CLANNFEAR) == pytest.approx(15.0)
    assert navguide.summon_left(s, later, dict(CLANNFEAR, ref="FF0020D3")) == 45.0  # unseen: just cast
    assert navguide.summon_left(s, later, {"ref": "FF002089", "base": "0x00092D9A"}) is None


@pytest.mark.parametrize("on", [True, False])
def test_with_its_summon_on_us_the_caster_is_struck_first(monkeypatch, tmp_path, on):
    # sig_c31 seq 4358: Clannfear 20A2 at 149 swinging, its Caitiff 209F at 285 coming in. Most blows went to
    # the Clannfear; the Caitiff, whose death ends both, kept 59.5 of 74.
    s = _session(None, ref="FF0020A2", base="0x000C8BCD", hp_base=180.0, hp=180.0, pos=[0.0, 149.0, 0.0],
                 los=1, strat=0, act=duel.ACT_ATTACK)
    s.cur["world_frame"] = 64_900
    s.cur["nearby"].append(dict(ref="FF00209F", ft=42, base="0x00092D9A", hp_base=74.0, hp=74.0,
                                pos=[40.0, 285.0, 0.0], dead=0, hostile=1, act=duel.ACT_FOLLOW,
                                strat=1, los=1))
    s.dir = tmp_path
    monkeypatch.setattr(duel, "CASTER_FIRST", on)

    def advance(turn, kind):
        s.cur = _obs(ref="FF0020A2", dead=1, hp=0)
        return s.cur

    s.step = advance
    duel.duel(s, "FF0020A2")
    rows = [json.loads(line) for line in (tmp_path / "duel_trace.jsonl").read_text().splitlines()]
    assert rows[0]["opp"] == ("FF00209F" if on else "FF0020A2")


def _vetoed_crossings(monkeypatch):
    crossed = []
    monkeypatch.setattr(duel, "_kite_door", lambda session, obs, eng: "0001D118")
    monkeypatch.setattr(duel, "_cover_route", lambda *a, **k: [])

    def escape(session, door, **kw):
        crossed.append(door)
        duel._mark_door_hold(session)  # what escape() does on a second_alert veto
        return {"outcome": "escape_aborted", "steps": 3, "frames": 30}

    monkeypatch.setattr(duel, "escape", escape)
    return crossed


@pytest.mark.parametrize("on", [True, False])
def test_a_vetoed_crossing_holds_the_door_instead_of_walking_back_in(monkeypatch, on):
    # AI-363 sig_c53 seq 4190-4489: at door 0001D118 the crossing was vetoed (three Caitiffs alert 1300-1600
    # off); one saw us, the tether lapsed and close_in walked back into all four (176 -> 0).
    crossed = _vetoed_crossings(monkeypatch)
    monkeypatch.setattr(duel, "VETO_HOLD", on)
    monkeypatch.setattr(duel, "KITE_CHASED", False)
    monkeypatch.setattr(duel, "DOOR_HOLD_FRAMES", 40)
    s, sent, result = _kite_case(monkeypatch, foe_d=1400.0, los=1, other=(300.0, 1500.0, 0.0),
                                 other_hostile=1, trail=ENTRY, steps=40)
    kinds = [k for k, _ in sent]
    assert crossed == ["0001D118"]
    if on:
        assert "duel_close_in" not in kinds and "duel_door_hold" in kinds
        assert result["outcome"] == "held_door" and result["door"] == "0001D118"
        assert result["kite"]["veto_hold"] and "Go through the door" in result["hint"]
    else:
        assert "duel_door_hold" not in kinds and result["outcome"] != "held_door"


@pytest.mark.parametrize("on", [True, False])
def test_a_kite_in_contact_that_sheds_nobody_turns_to_fight(monkeypatch, on):
    # AI-363 sig_c54 seq 3517-4277: Scamp 209B on us for 288 kite ticks while 209C kept pace 550-980 behind;
    # the kite dealt nothing and lost 89. Here the other stays 1237 off while the pursuer is on us.
    monkeypatch.setattr(duel, "KITE_FUTILE", on)
    s, sent, result = _kite_case(monkeypatch, foe_d=120.0, other=(300.0, 1200.0, 0.0), other_hostile=1,
                                 steps=90)
    kinds = [k for k, _ in sent]
    assert kinds[0] == "duel_kite" and result["kite"]["contact"] > 0
    if on:
        assert result["kite"]["futile"] == 1237
        first = next(i for i, k in enumerate(kinds) if k != "duel_kite")
        assert "duel_kite" not in kinds[first:]
        assert result["kite"]["contact"] >= duel.KITE_FUTILE_FRAMES
    else:
        assert "futile" not in result["kite"]
        assert set(kinds) - {"duel_kite", "duel_lower_shield"} == set()  # backs off in contact throughout


@pytest.mark.parametrize("on", [True, False])
def test_a_vetoed_door_is_held_with_the_second_foe_on_another_floor(monkeypatch, on):
    # sig_c57 seq 5801-5804: the veto hold lasted 3 ticks, then hide/close_in walked in to both Scamps
    # (176 -> 36). With the other foe above DOOR_HOLD_DZ only the one we lead counts as on our floor.
    crossed = _vetoed_crossings(monkeypatch)
    monkeypatch.setattr(duel, "VETO_HOLD", on)
    monkeypatch.setattr(duel, "KITE_CHASED", False)
    monkeypatch.setattr(duel, "DOOR_HOLD_FRAMES", 40)
    s, sent, result = _kite_case(monkeypatch, foe_d=1400.0, los=1, other=(300.0, 1500.0, 200.0),
                                 other_hostile=1, trail=ENTRY, steps=40)
    kinds = [k for k, _ in sent]
    assert crossed == ["0001D118"]
    if on:
        assert "duel_door_hold" in kinds and result["outcome"] == "held_door"
    else:
        assert "duel_door_hold" not in kinds


@pytest.mark.parametrize("case,kites", [
    ("on", False),  # c81: the caster at 246, in sight, only its own Scamp beside it: fight
    ("off", True),
    ("far", True),  # begun beyond KITE_OWN_D: the long kites in c74, c77 and c78 stay
    ("permanent", True),  # a second lasting foe: separate them (c77's Sigillum split)
    ("strong", True),  # a Clannfear is no weak summon
    ("upstairs", True),
    ("unseen", True),
    ("not_a_summoner", True),
])
def test_no_kite_from_a_close_caster_over_its_own_summon(monkeypatch, case, kites):
    # AI-363 sig_c81 seq 10557-10902: Scamp 20F4 started a 21-point kite from Caitiff 20D2, 246 off and alone.
    monkeypatch.setattr(duel, "KITE", True)
    monkeypatch.setattr(duel, "KITE_OWN_SUMMON", case != "off")
    monkeypatch.setattr(duel, "_select_spell", lambda *a, **k: True)
    from vibqa.play import engagement

    monkeypatch.setenv("VIBQA_DUEL_ENGAGEMENT", "1")
    for name in ("anchor", "ramp_anchor"):
        monkeypatch.setattr(engagement, name, lambda session, obs: None, raising=False)
    monkeypatch.setattr(engagement, "lure_path", lambda session, obs, ref: None, raising=False)

    def at(dead=0):
        d = 700.0 if case == "far" else 350.0
        o = _obs(pos=[0.0, d, 200.0 if case == "upstairs" else 0.0], los=0 if case == "unseen" else 1,
                 strat=duel.STRAT_RANGED_MAGIC, act=duel.ACT_FOLLOW, dead=dead, hp=74.0, hp_base=74.0,
                 base="0002D802" if case == "not_a_summoner" else "00092D9A")
        scamp = dict(ref="FF0020F4", ft=36, base="000C8924", hp=80.0, hp_base=80.0, pos=[100.0, 900.0, 0.0],
                     dead=0, hostile=1, act=duel.ACT_NONE, strat=0, los=0)
        if case == "strong":
            scamp.update(base="000C8BCD", hp=180.0, hp_base=180.0)
        o["nearby"].append(scamp)
        if case == "permanent":
            o["nearby"].append(dict(scamp, ref="FF0020D1", base="0002D802"))
        o.update(cell_id=CELL, cflags=1, world_frame=1000)
        return o

    s = _session(None)
    s.cur = at()
    s.goal = {"finish_targets": ["Sigil Stone"]}
    s._trail = _trail((CELL, [0.0, -1600.0, 0.0], [0.0, 0.0, 0.0]))
    frames = iter([at(), at(dead=1), at(dead=1), at(dead=1)])
    sent = []

    def advance(turn, kind):
        sent.append(kind)
        s.cur = next(frames)
        return s.cur

    s.step = advance
    result = duel.duel(s, REF)
    assert (sent[0] == "duel_kite") is kites, sent
    assert ("own_summon" in result.get("kite", {})) is (not kites)


@pytest.mark.parametrize("latched,company,expected", [
    (False, "scamp", False),  # 445 off, 302 up, unseen (c81 seq 11612): not close enough to begin with
    (True, "scamp", True),  # but once we stayed to fight it, stepping away starts no kite
    (True, "permanent", False),  # until a lasting foe appears
    (True, "alone", False),
])
def test_a_fight_with_a_caster_over_its_own_summon_stays_a_fight(latched, company, expected):
    caster = dict(ref=REF, ft=36, base="00092D9A", hp=74.0, hp_base=74.0, pos=[0.0, 327.0, 302.0], dead=0,
                  hostile=1, act=duel.ACT_NONE, strat=0, los=0)
    scamp = dict(caster, ref="FF0020F4", base="000C8924", hp=80.0, hp_base=80.0)
    near = {"scamp": [scamp], "permanent": [scamp, dict(scamp, ref="FF0020D1", base="0002D802")],
            "alone": []}[company]
    view = SimpleNamespace(e=caster, ref=REF, d=445.0, los=0)
    obs = {"nearby": [caster, *near]}
    assert duel._own_summons_only(obs, [0.0, 0.0, 0.0], view, {}, latched=latched) is expected


@pytest.mark.parametrize("visitor", [True, False])
def test_a_lasting_foe_ends_the_stay_even_after_it_leaves(monkeypatch, visitor):
    # Codex review: the latch only paused while a lasting foe was near, and came back once it had gone.
    from vibqa.play import engagement

    monkeypatch.setattr(duel, "KITE", True)
    monkeypatch.setattr(duel, "KITE_OWN_SUMMON", True)
    monkeypatch.setattr(duel, "KITE_REPLAN", -1)
    monkeypatch.setattr(duel, "_select_spell", lambda *a, **k: True)
    monkeypatch.setenv("VIBQA_DUEL_ENGAGEMENT", "1")
    for name in ("anchor", "ramp_anchor"):
        monkeypatch.setattr(engagement, name, lambda session, obs: None, raising=False)
    monkeypatch.setattr(engagement, "lure_path", lambda session, obs, ref: None, raising=False)
    planned = []
    monkeypatch.setattr(duel, "_kite_route", lambda *a: planned.append(1) or ([], ""))

    def at(d, visit=False, dead=0):
        o = _obs(pos=[0.0, d, 0.0], los=1, strat=1, act=duel.ACT_FOLLOW, dead=dead,  # not casting: no hide
                 hp=74.0, hp_base=74.0, base="00092D9A")
        scamp = dict(ref="FF0020F4", ft=36, base="000C8924", hp=80.0, hp_base=80.0, pos=[100.0, 900.0, 0.0],
                     dead=0, hostile=1, act=duel.ACT_NONE, strat=0, los=0)
        o["nearby"].append(scamp)
        if visit:
            o["nearby"].append(dict(scamp, ref="FF0020D1", base="0002D802", pos=[0.0, 1500.0, 0.0]))
        o.update(cell_id=CELL, cflags=1, world_frame=1000)
        return o

    s = _session(None)
    s.cur = at(350.0)
    s.goal = {"finish_targets": ["Sigil Stone"]}
    s._trail = _trail((CELL, [0.0, -1600.0, 0.0], [0.0, 0.0, 0.0]))
    # stays at 350; then a lasting foe passes (or not); then the caster stands 700 off with only its Scamp
    frames = iter([at(350.0, visit=visitor), at(700.0), at(700.0, dead=1), at(700.0, dead=1)])
    seen = []

    def advance(turn, kind):
        seen.append(len(planned))
        s.cur = next(frames)
        return s.cur

    s.step = advance
    duel.duel(s, REF)
    assert seen[0] == 0  # close, its own Scamp only: no plan
    assert (seen[2] > seen[1]) is visitor  # 700 off: a kite is planned again only if the stay was ended


@pytest.mark.parametrize("case", ["on", "off", "stale", "other_cell"])
def test_the_next_duel_walks_on_to_the_door_a_fallen_pursuer_was_kited_toward(monkeypatch, case):
    # AI-363 sig_c75 seq 8599-8700: summon 20C6 expired 7 points short of the entry; the next duel, on its
    # Caitiff 20C3 1588 off and out of sight, held where we stood, and three came on us there.
    monkeypatch.setattr(duel, "KITE_CARRY", case != "off")
    carry = {"cell": "0x00099999" if case == "other_cell" else CELL,
             "route": [[0.0, -300.0, 0.0], [0.0, -600.0, 0.0]], "wf": -10_000 if case == "stale" else 990}
    s, sent, result = _kite_case(monkeypatch, foe_d=1588.0, los=0, act=duel.ACT_NONE, other=None, steps=3,
                                 carry=carry)
    kinds = [k for k, _ in sent]
    if case == "on":
        assert kinds[0] == "duel_kite" and result["kite"]["carried"] == 2
    else:
        assert kinds[0] != "duel_kite" and "carried" not in result.get("kite", {})
    if case == "on":  # it died short of the door again: the rest goes on to the next duel
        assert s._kite_carry["route"]
    else:
        assert not hasattr(s, "_kite_carry")  # read once, and nothing to pass on


@pytest.mark.parametrize("on", [True, False])
def test_a_kite_toward_the_entry_that_ends_in_a_kill_keeps_its_route(monkeypatch, on):
    monkeypatch.setattr(duel, "KITE_CARRY", on)
    far_entry = _trail(("00085E4F", [0.0, -3000.0, 0.0], [0.0, -2500.0, 0.0]),
                       (CELL, [0.0, -600.0, 0.0], [0.0, 0.0, 0.0]))
    s, sent, result = _kite_case(monkeypatch, trail=far_entry, steps=2)
    assert sent[0][0] == "duel_kite" and result["outcome"] == "killed" and result["kite"]["end"] == "entry"
    carry = s.__dict__.get("_kite_carry")
    if on:
        assert carry["cell"] == CELL and carry["route"] and carry["wf"] is not None
    else:
        assert carry is None


@pytest.mark.parametrize("sticky", [True, False])
def test_a_vetoed_door_is_held_with_both_foes_off_our_floor(monkeypatch, sticky):
    # Codex, sig_c57 seq 5786-5804: both Scamps 165-355 above or below us. No foe on our floor bound the
    # tether, so close_in walked toward them before (and after) a three-tick hold.
    crossed = _vetoed_crossings(monkeypatch)
    monkeypatch.setattr(duel, "VETO_HOLD", True)
    monkeypatch.setattr(duel, "VETO_STICKY", sticky)
    monkeypatch.setattr(duel, "KITE_CHASED", False)
    monkeypatch.setattr(duel, "DOOR_HOLD_FRAMES", 40)
    s, sent, result = _kite_case(monkeypatch, foe_d=1400.0, los=1, other=(300.0, 1500.0, 215.0),
                                 other_hostile=1, trail=ENTRY, steps=40, foe_z=-200.0)
    kinds = [k for k, _ in sent]
    assert crossed == ["0001D118"] and result["kite"]["veto_hold"]
    if sticky:
        assert "duel_door_hold" in kinds and result["outcome"] == "held_door"
        assert "duel_close_in" not in kinds
    else:  # control: marked, never held
        assert "duel_door_hold" not in kinds


@pytest.mark.parametrize("on", [True, False])
def test_a_door_hold_under_fire_with_no_cover_ends_early(monkeypatch, on):
    # AI-363 sig_c63 seq 5890-5989: held door 00085FA0 while Scamp 20A3 cast from 800-1000; 176 -> 137,
    # no swing, all 600 frames. No cover route (none found in any of 17 sig_* holds).
    crossed = _vetoed_crossings(monkeypatch)
    monkeypatch.setattr(duel, "VETO_HOLD", True)
    monkeypatch.setattr(duel, "HOLD_PELTED", on)
    monkeypatch.setattr(duel, "KITE_CHASED", False)
    monkeypatch.setattr(duel, "DOOR_HOLD_FRAMES", 400)
    s, sent, result = _kite_case(monkeypatch, foe_d=1400.0, los=1, other=(300.0, 1500.0, 0.0),
                                 other_hostile=1, trail=ENTRY, steps=60, pelt=2.0)
    kinds = [k for k, _ in sent]
    assert crossed == ["0001D118"] and result["outcome"] == "held_door"
    if on:
        assert result["pelted"] >= duel.HOLD_PELT_LOSS and result["hold_pelted"] == result["pelted"]
        assert "break their sight" in result["hint"]
        assert result["held"] < 400
    else:
        assert "pelted" not in result and "hold_pelted" not in result
        assert result["held"] >= 400 and "none of them came" in result["hint"]
    assert "duel_close_in" not in kinds


@pytest.mark.parametrize("on", [True, False])
def test_a_foe_hovering_on_the_engage_line_is_guarded_into_a_power_blow(monkeypatch, on):
    # AI-363 sig_c65 seq 3520-3627: Caitiff 2093 hovered 139-145 about the engage line (142); each tick
    # flipped guard -> close_in -> guard, close_in zeroed idle_frames, and no power or bash came in 100 ticks.
    monkeypatch.setattr(duel, "GUARD_HYST", on)
    if not on:
        monkeypatch.setattr(duel, "HELD", 10**9)  # nor does she strike because she stands still (AI-723)
    monkeypatch.setattr(duel, "_select_spell", lambda *a, **k: True)
    line = duel.OUR_REACH0 - duel.ENGAGE_SLACK

    def at(i, dead=0):
        d = line - 3.0 if i % 2 == 0 else line + 3.0
        o = _obs(pos=[0.0, d, 0.0], strat=1, los=1, act=duel.ACT_NONE, base="00047389", hp=40.0,
                 hp_base=84.0, dead=dead)
        o.update(fatigue=200.0)
        return o

    s = _session(_grid())
    s.cur = at(0)
    frames = iter([at(i) for i in range(1, 30)] + [at(30, dead=1)] * 3)
    sent = []

    def advance(turn, kind):
        sent.append(kind)
        s.cur = next(frames)
        return s.cur

    s.step = advance
    duel.duel(s, REF)
    # Both start with three exploratory lunges (an unlearnt kind); then the ledger rules lunges out.
    assert sent[:6] == ["duel_guard", "duel_lunge"] * 3
    if on:
        assert sent[6:12] == ["duel_guard", "duel_power"] * 3
    else:
        assert "duel_power" not in sent and "duel_bash" not in sent
        assert sent[6:12] == ["duel_guard", "duel_close_in"] * 3


def _shed_case(monkeypatch, *, on=True, seen_s_ago=None, summon=None, door="0001D4F0", outcome="escaped"):
    """AI-363 sig_c64 t117: summoned Clannfear on us at 150 swinging, its Caitiff 950 off; a door in reach."""
    from vibqa.play import engagement

    s = _session(None, ref="FF002094", base="0x00092D9A", hp_base=74.0, hp=74.0, pos=[0.0, 950.0, 0.0],
                 los=1, strat=1, act=duel.ACT_NONE)
    s.cur["world_frame"] = 80_000
    s.goal = {"finish_targets": ["Sigil Stone"]}
    s.cur["nearby"].append({**CLANNFEAR, "ref": "FF0020C0", "pos": [0.0, 150.0, 0.0], "act": duel.ACT_ATTACK,
                            **(summon or {})})
    if seen_s_ago is not None:
        s._summon_seen = {"FF0020C0": 80_000 - seen_s_ago * duel.P.SHIM_FPS}
    monkeypatch.setenv("VIBQA_DUEL_ENGAGEMENT", "1")
    monkeypatch.setattr(engagement, "anchor", lambda session, obs: None)
    monkeypatch.setattr(engagement, "ramp_anchor", lambda session, obs: None, raising=False)
    monkeypatch.setattr(engagement, "lure_path", lambda session, obs, ref: None, raising=False)
    monkeypatch.setattr(duel, "SUMMON_SHED", on)
    monkeypatch.setattr(duel, "_select_spell", lambda *a, **k: True)
    monkeypatch.setattr(duel, "_shed_door", lambda session, obs, eng: door)
    crossed = []

    def escape(session, d, **kw):
        crossed.append((d, kw))
        return {"outcome": outcome, "steps": 3, "frames": 30}

    monkeypatch.setattr(duel, "escape", escape)
    sent = []

    def advance(turn, kind):
        sent.append(kind)
        s.cur = _obs(ref="FF002094", dead=1, hp=0)
        return s.cur

    s.step = advance
    return crossed, sent, duel.duel(s, "FF002094")


@pytest.mark.parametrize("on", [True, False])
def test_a_strong_summon_on_us_is_shed_through_a_door(monkeypatch, on):
    crossed, sent, result = _shed_case(monkeypatch, on=on)
    if on:
        assert crossed == [("0001D4F0", {"ref": None, "wait": duel.KITE_FOLLOW_WAIT, "chased": True})]
        assert result["outcome"] == "kited_away" and result["summon_shed"]["summon"] == "FF0020C0"
        assert result["summon_shed"]["left"] == pytest.approx(45.0) and "may still come" in result["hint"]
    else:
        assert not crossed and result["outcome"] != "kited_away"


@pytest.mark.parametrize("why", ["nearly_gone", "weak", "far", "no_door"])
def test_no_shed_for_a_summon_about_to_go_weak_far_or_without_a_door(monkeypatch, why):
    case = {
        "nearly_gone": dict(seen_s_ago=40.0),  # 5 s left: outlast it here
        "weak": dict(summon={"base": "0x000C8924", "hp_base": 16.0, "hp": 16.0}),
        "far": dict(summon={"pos": [0.0, 900.0, 0.0], "act": duel.ACT_NONE}),
        "no_door": dict(door=None),
    }[why]
    crossed, _, _ = _shed_case(monkeypatch, **case)
    assert not crossed


def test_a_failed_shed_crossing_fights_on_here(monkeypatch):
    crossed, sent, result = _shed_case(monkeypatch, outcome="escape_stuck")
    assert len(crossed) == 1 and sent and result["outcome"] != "kited_away"


def _race_kinds(monkeypatch, frames):
    """Kinds sent against one Scamp at 120 whose action, our health and maybe its own follow `frames`
    [(act, our_hp, its hp)]."""
    monkeypatch.setattr(duel, "_select_spell", lambda *a, **k: True)

    def obs_at(act, our_hp, its=40.0, dead=0):
        o = _obs(pos=[0.0, 120.0, 0.0], strat=1, los=1, act=act, hp=its, hp_base=80.0, base="0002D802",
                 dead=dead)
        o.update(hp=our_hp, mp=80.0, possessions={"spells": [{"id": "00047ADE", "selected": True}],
                                                  "selected_spell": "00047ADE", "max_hp": 176.0,
                                                  "max_mp": 88.0})
        return o

    s = _session(_grid())
    s.cur = obs_at(*frames[0])
    s.magic = SimpleNamespace(describe=lambda sid: _HEAL if sid == "00047ADE" else {})
    rest = iter([obs_at(*f) for f in frames[1:]] + [obs_at(duel.ACT_NONE, frames[-1][1], dead=1)] * 3)
    sent = []

    def advance(turn, kind):
        sent.append(kind)
        s.cur = next(rest)
        return s.cur

    s.step = advance
    result = duel.duel(s, REF)
    return sent, result


@pytest.mark.parametrize("on", [True, False])
def test_a_window_goes_to_the_blow_when_heals_cannot_keep_up(monkeypatch, on):
    # AI-363 sig_c55 vs Scamp 20C1: all 6 recoil windows below half health went to a heal (+7); it died with
    # the Scamp at 31.5 of 80 (48.5 dealt, 244.2 lost). Here two windows cost 60 between them.
    monkeypatch.setattr(duel, "MEND_RACE", on)
    R, A = duel.ACT_RECOIL, duel.ACT_ATTACK
    sent, result = _race_kinds(monkeypatch, [(A, 120.0), (R, 100.0), (A, 100.0), (A, 75.0), (R, 60.0)])
    last = sent[4]
    if on:
        assert last in ("duel_punish", "duel_power", "duel_zap") and result["race_struck"] == 1  # one window
    else:
        assert last == "duel_mend" and "race_struck" not in result


def test_a_window_still_goes_to_the_heal_while_heals_keep_up(monkeypatch):
    # sig_p13: 165 -> 27 against one Caitiff with every window to the sword and no heal. Cheap windows heal.
    monkeypatch.setattr(duel, "MEND_RACE", True)
    R, A = duel.ACT_RECOIL, duel.ACT_ATTACK
    sent, result = _race_kinds(monkeypatch, [(A, 72.0), (R, 70.0), (A, 70.0), (A, 68.0), (R, 66.0)])
    # (The second window falls inside MEND_GAP of the first heal, with or without MEND_RACE.)
    assert sent[1] == "duel_mend" and "race_struck" not in result


@pytest.mark.parametrize("ours, its, heals", [
    (84.0, 40.0, True),  # it has got nothing back
    (84.0, 75.0, False),  # it heals itself: each heal of ours is time for one more of its own
    (55.0, 75.0, True),  # but low on health we heal all the same
])
def test_no_heal_at_half_health_for_a_foe_that_heals_itself(monkeypatch, ours, its, heals):
    """Veyra cast 27 heals above 220 of 488 health, and Mankar Camoran got back 910 of his (AI-899)."""
    A, R = duel.ACT_ATTACK, duel.ACT_RECOIL
    sent, _ = _race_kinds(monkeypatch, [(A, ours, 30.0), (A, ours, its), (A, ours, its), (R, ours, its)])
    assert (sent[3] == "duel_mend") == heals


@pytest.mark.parametrize("ours, its, per_blow, heals", [
    (84.0, 40.0, 4.0, True),  # her blows do little
    (84.0, 40.0, 22.0, False),  # one of them spares her more than the heal gives
    (20.0, 40.0, 22.0, True),  # near death she heals: she does not strike then
])
def test_the_small_heal_gives_way_to_a_blow_that_is_worth_more(monkeypatch, ours, its, per_blow, heals):
    """Veyrala at 90 of 295 health cast five small heals at a Daedroth with 40 left. Each gave 12 and cost a
    bite of 30."""
    monkeypatch.setattr(duel.Reach, "per_strike", property(lambda self: per_blow))
    A, R = duel.ACT_ATTACK, duel.ACT_RECOIL
    sent, result = _race_kinds(monkeypatch, [(A, ours, its)] * 3 + [(R, ours, its)])
    assert (sent[3] == "duel_mend") == heals


@pytest.mark.parametrize("gain, per_blow, dealt, lost, more", [
    (8.0, 22.0, 240.0, 330.0, True), (8.0, 22.0, 400.0, 50.0, False),  # a blow spares little where she wins
    (8.0, 0.0, 0.0, 0.0, False),  # nothing known of her blows yet
    (8.0, 9.0, 0.0, 0.0, True)])
def test_a_blow_is_worth_what_it_spares_her(gain, per_blow, dealt, lost, more):
    assert outweighed(gain, per_blow, dealt, lost) is more


SHAFT_CELL = "0x0001D0C8"


@pytest.mark.parametrize("yaw,pos,refused", [
    (180.0, [0.0, 660.0, 4299.0], {"forward"}),  # facing the center from the walkway
    (90.0, [0.0, 660.0, 4299.0], {"right"}),  # facing along the ring: the inward side
    (0.0, [0.0, 660.0, 4299.0], {"back"}),  # facing out: back is the drop
    (180.0, [0.0, 900.0, 4299.0], set()),  # well back from the lip
    (180.0, [0.0, 660.0, 3001.0], set()),  # the floor below
])
def test_shaft_keys_refuse_only_the_steps_over_the_upper_ring_shaft(yaw, pos, refused):
    obs = {"cell_id": SHAFT_CELL, "pos": pos}
    assert duel._shaft_keys(obs, pos, yaw) == refused
    assert duel._shaft_keys({"cell_id": "0x0001D4D5", "pos": pos}, pos, yaw) == frozenset()


@pytest.mark.parametrize("on", [True, False], ids=["on", "off"])
def test_a_blow_beside_the_shaft_lip_does_not_step_over_it(monkeypatch, on):
    # AI-363 sig_c67 seq 7991-8021: a blow held forward beside the lip of the upper Blood Feast ring and we
    # fell to z 2463 (123.7 -> 67.2, then 23.3 HP) with the Sigil key in hand.
    monkeypatch.setattr(duel, "SHAFT_GUARD", on)
    here = [0.0, 630.0, 4299.0]
    foe = [-140.0, 600.0, 4299.0]  # on the lip, a step inside our reach; the chord to it clips the hole
    yaw = math.degrees(math.atan2(foe[0] - here[0], foe[1] - here[1])) % 360.0

    def at(dead=0):
        o = _obs(pos=foe, strat=1, los=1, act=duel.ACT_RECOIL, hp=75.0, dead=dead)
        o.update(pos=here, cell_id=SHAFT_CELL, rot=[0.0, math.radians(yaw)])
        return o

    s = _session(None)
    s.cur = at()
    frames = iter([at(), at(dead=1), at(dead=1)])
    turns = []

    def advance(turn, kind):
        turns.append((kind, list(turn.lines)))
        s.cur = next(frames)
        return s.cur

    s.step = advance
    duel.duel(s, REF)
    kind, lines = turns[0]
    assert kind == "duel_punish"
    fwd = f"key_down 0x{duel.P.KEY_DIK['forward']:02X}"
    assert any(fwd in ln for ln in lines) is (not on)


@pytest.mark.parametrize("on", [True, False], ids=["on", "off"])
def test_a_dire_duel_with_no_heal_ready_still_takes_the_last_hit(monkeypatch, on):
    # AI-363 sig_c68 seq 7374-7418: 208E at 2.5 HP in reach for 23 ticks, we at 12.1 (dire) with no heal
    # castable; no last hit came and we died with it alive.
    monkeypatch.setattr(duel, "LAST_DIRE", on)

    def at(dead=0):
        o = _obs(pos=[0.0, 140.0, 0.0], strat=1, los=1, act=duel.ACT_NONE, base="00047389", hp=2.5,
                 hp_base=84.0, dead=dead)
        o.update(hp=12.1)
        return o

    s = _session(None)
    s.cur = at()
    frames = iter([at(), at(dead=1), at(dead=1)])
    sent = []

    def advance(turn, kind):
        sent.append(kind)
        s.cur = next(frames)
        return s.cur

    s.step = advance
    duel.duel(s, REF)
    assert (sent[0] == "duel_last_hit") is on


@pytest.mark.parametrize("hangs", [True, False])
def test_an_arm_that_hangs_in_a_cut_off_blow_puts_the_weapon_away_once(hangs):
    """rt_shara_40 tapped 48 times at a Clannfear with 3 health left. No blow began, and she died (AI-660)."""
    s = _session(None)

    def at(act=duel.ACT_NONE, **foe):
        o = _obs(pos=[0.0, 106.0, 0.0], strat=0, los=1, act=duel.ACT_NONE, base="00047389", hp=2.8,
                 hp_base=180.0, **foe)
        o["body"]["act"] = act
        return o

    s.cur, sent = at(), []

    def advance(turn, kind):
        sent.append((kind, list(turn.lines)))
        if hangs:  # it lets go once the weapon is out again, and the next blow ends it
            over = [k for k, _ in sent].count("duel_rearm") == 2 and kind == "duel_last_hit"
        else:
            over = len(sent) > 12
        s.cur = at(dead=1) if over else at(duel.ACT_NONE if hangs or len(sent) % 3 else duel.ACT_ATTACK)
        return s.cur

    s.step = advance
    assert duel.duel(s, REF)["outcome"] == "killed"
    kinds = [kind for kind, _ in sent]
    if hangs:
        assert kinds[:9] == ["duel_last_hit"] * duel.DEAD_TAPS + ["duel_rearm"] * 2 + ["duel_last_hit"]
        ready = f"0 key_down 0x{duel.P.KEY_DIK['ready']:02X}"
        assert all(ready in lines for kind, lines in sent if kind == "duel_rearm")
    else:
        assert "duel_rearm" not in kinds


@pytest.mark.parametrize("on", [True, False], ids=["on", "off"])
def test_a_kite_that_cannot_move_ends(monkeypatch, on):
    # AI-363 sig_c71 seq 7308-7404: one point short of the ring's tower door, forward refused by the ledge
    # probe every tick; we stood still kiting for 96 ticks, then went on kiting a lone Caitiff in contact.
    monkeypatch.setattr(duel, "KITE_STUCK", on)
    s, sent, result = _kite_case(monkeypatch, steps=10)  # the stub never moves us
    kinds = [k for k, _ in sent]
    assert kinds[0] == "duel_kite"
    if on:
        assert "duel_kite" not in kinds[6:]  # 40 still frames (five 10-frame ticks), then no more kite
        assert result["kite"]["stuck"] == 1
    else:
        assert kinds[:9] == ["duel_kite"] * 9
        assert "stuck" not in result["kite"]


@pytest.mark.parametrize("on", [True, False], ids=["on", "off"])
def test_a_kite_stuck_short_of_the_entry_goes_on_to_the_door(monkeypatch, on):
    # sig_c71: the stalled leg was the last one before the door we came in by.
    crossed = []

    def escape(session, door, **kw):
        crossed.append(door)
        return {"outcome": "escaped", "steps": 1, "frames": 10}

    monkeypatch.setattr(duel, "escape", escape)
    monkeypatch.setattr(duel, "_kite_door", lambda session, obs, eng: "000C6C2F")
    monkeypatch.setattr(duel, "KITE_STUCK", on)
    trail = _trail(("00085E4F", [0.0, -3000.0, 0.0], [0.0, -2500.0, 0.0]),
                   (CELL, [0.0, -400.0, 0.0], [0.0, 0.0, 0.0]))
    s, sent, result = _kite_case(monkeypatch, steps=10, trail=trail)
    assert result["kite"]["end"] == "entry"
    if on:
        assert crossed == ["000C6C2F"] and result["outcome"] == "kited_away"
    else:
        assert not crossed and [k for k, _ in sent] == ["duel_kite"] * 10


@pytest.mark.parametrize("yaw,pos,refused", [
    (0.0, [0.0, 760.0, 4272.0], {"forward"}),  # facing the outer wall from the walkway's edge
    (180.0, [0.0, 760.0, 4272.0], {"back"}),
    (90.0, [0.0, 760.0, 4272.0], {"left"}),  # along the ring: forward/back end at 777; left is outward
    (0.0, [0.0, 600.0, 4272.0], set()),  # well inside
    (180.0, [0.0, 880.0, 4250.0], {"back", "left", "right"}),  # out on the slope: only the step back in
    (0.0, [0.0, 760.0, 5090.0], set()),  # a level above
    (64.0, [7.0, 671.0, 5281.0], {"forward", "left"}),  # sig_c84: the lunge that slid off the narrow bridge
    (280.0, [0.0, 676.0, 5260.0], {"right"}),  # along the bridge is fine
    (0.0, [-740.0, 0.0, 5232.0], set()),  # the flat part of the same storey is wide
])
def test_rim_keys_keep_us_on_the_upper_ring_walkway(yaw, pos, refused):
    assert duel._rim_keys({"cell_id": SHAFT_CELL}, pos, yaw) == refused
    assert duel._rim_keys({"cell_id": "0x0001D4D5"}, pos, yaw) == frozenset()


@pytest.mark.parametrize("on", [True, False], ids=["on", "off"])
def test_a_blow_at_the_walkway_edge_does_not_step_off_it(monkeypatch, on):
    # AI-363 sig_c70 seq 10030-10036: a lunge from radius 775 to 884, down onto the slope where we wedged.
    monkeypatch.setattr(duel, "RIM_GUARD", on)
    here = [0.0, 770.0, 4272.0]
    foe = [0.0, 910.0, 4272.0]  # just outward, at the edge of our reach

    def at(dead=0):
        o = _obs(pos=foe, strat=1, los=1, act=duel.ACT_RECOIL, hp=75.0, dead=dead)
        o.update(pos=here, cell_id=SHAFT_CELL, rot=[0.0, 0.0])
        return o

    s = _session(None)
    s.cur = at()
    frames = iter([at(), at(dead=1), at(dead=1)])
    turns = []

    def advance(turn, kind):
        turns.append((kind, list(turn.lines)))
        s.cur = next(frames)
        return s.cur

    s.step = advance
    duel.duel(s, REF)
    kind, lines = turns[0]
    assert kind == "duel_punish"
    fwd = f"key_down 0x{duel.P.KEY_DIK['forward']:02X}"
    assert any(fwd in ln for ln in lines) is (not on)


def _walkway(floor_z=0.0):
    """A north-south walkway at x 0, z 2000, with a mapped floor beside and below it."""
    return navgrid.NavGrid(pts=[(0.0, -300.0, 2000.0), (0.0, 300.0, 2000.0), (250.0, 0.0, floor_z)],
                           adj=[[1], [0], []])


@pytest.mark.parametrize("x,yaw,floor_z,refused", [
    (67.0, 270.0, 0.0, {"back"}),  # facing the path, the drop behind: c80's backsteps
    (67.0, 90.0, 0.0, set()),  # facing the drop: a backstep is toward the path (forward is not covered)
    (67.0, 0.0, 0.0, {"right"}),  # along the path, the drop to the right
    (10.0, 270.0, 0.0, set()),  # mid path: a step stays within EDGE_OFF
    (67.0, 270.0, 1900.0, set()),  # only a small step down
    (900.0, 270.0, 0.0, set()),  # unmapped ground: no opinion
])
def test_edge_keys_refuse_only_steps_off_the_path_above_a_drop(x, yaw, floor_z, refused):
    assert duel._edge_keys(_walkway(floor_z), [x, 0.0, 2000.0], yaw) == refused


@pytest.mark.parametrize("on,cell", [(True, "0x00033B5E"), (False, "0x00033B5E"), (True, CELL)],
                         ids=["on", "off", "blood_feast"])
def test_a_backstep_from_a_blow_does_not_leave_the_walkway(monkeypatch, on, cell):
    # AI-363 sig_c80 seq 6959-6976: `recover` backed off the Reapers Sprawl walkway; we fell 2,800 units.
    from vibqa.play import skills

    monkeypatch.setattr(duel, "EDGE_GUARD", on)
    monkeypatch.setattr(duel, "EVADE", "back")
    monkeypatch.setattr(skills, "nav_for", lambda session, obs: _walkway())
    monkeypatch.setattr(duel, "CORNER", False)  # it would circle instead (AI-509)

    def at(dead=0):
        o = _obs(pos=[-40.0, 0.0, 2000.0], strat=1, los=1, act=duel.ACT_ATTACK, hp=75.0, dead=dead,
                 rot=[0.0, 0.0, math.pi / 2])
        o.update(pos=[67.0, 0.0, 2000.0], rot=[0.0, 3 * math.pi / 2], cell_id=cell)
        return o

    s = _session(None)
    s.cur = at()
    frames = iter([at(), at(dead=1), at(dead=1)])
    turns = []

    def advance(turn, kind):
        turns.append((kind, list(turn.lines)))
        s.cur = next(frames)
        return s.cur

    s.step = advance
    duel.duel(s, REF)
    back = f"key_down 0x{duel.P.KEY_DIK['back']:02X}"
    assert any(back in ln for ln in turns[0][1]) is (not on or cell == CELL), turns[0]


@pytest.mark.parametrize("dest,on", [("0001D127", True), ("0001D127", False), (None, True)],
                         ids=["other_cell", "off", "same_cell"])
def test_a_pelted_door_hold_crosses_to_break_their_sight(monkeypatch, dest, on):
    # AI-363 sig_c76 t50-t53: two Caitiffs cast at us at 0001D0E3 from 535-880 and would not come; the veto
    # held us three times, then the model walked in on both and died, 152 -> 0.
    crossed = []
    monkeypatch.setattr(duel, "_kite_door", lambda session, obs, eng: "0001D118")
    monkeypatch.setattr(duel, "_cover_route", lambda *a, **k: [])

    def escape(session, door, **kw):
        crossed.append((door, kw.get("chased")))
        if not kw.get("chased"):
            duel._mark_door_hold(session)  # the veto, as in escape()
            return {"outcome": "escape_aborted", "steps": 3, "frames": 30}
        return {"outcome": "escaped", "steps": 3, "frames": 30}

    monkeypatch.setattr(duel, "escape", escape)
    monkeypatch.setattr(duel, "VETO_HOLD", True)
    monkeypatch.setattr(duel, "HOLD_PELTED", True)
    monkeypatch.setattr(duel, "CROSS_PELTED", on)
    monkeypatch.setattr(duel, "KITE_CHASED", False)
    monkeypatch.setattr(duel, "DOOR_HOLD_FRAMES", 400)
    import sys

    cell = CELL  # _kite_case's Blood Feast

    class World:
        def door_destination(self, ref):
            return (dest or cell) if ref == "0001D118" else None

    real = _session

    def with_world(grid, **foe):
        s = real(grid, **foe)
        s.world = World()
        return s

    monkeypatch.setattr(sys.modules[__name__], "_session", with_world)
    s, sent, result = _kite_case(monkeypatch, foe_d=1400.0, los=1, other=(300.0, 1500.0, 0.0),
                                 other_hostile=1, trail=ENTRY, steps=60, pelt=2.0)
    if on and dest:
        assert crossed == [("0001D118", False), ("0001D118", True)]
        assert result["outcome"] == "kited_away" and result["kite"]["cross_pelted"] >= duel.HOLD_PELT_LOSS
    else:
        assert crossed == [("0001D118", False)]
        assert result["outcome"] == "held_door" and "break their sight" in result["hint"]


@pytest.mark.parametrize("on,hp,foe_hp,total,seconds,expected", [
    (True, 30.0, 10.0, 39.0, 13.0, 1),  # nearly dead (17%), the foe almost beaten: one covers it
    (True, 30.0, 10.0, 5.0, 5.0, 4),  # weak ones: the game allows four at once
    (True, 30.0, 10.0, 60.0, 0.0, 1),  # an instant one
    (True, 60.0, 90.0, 39.0, 13.0, 1),  # 34%, and 90 of foe left at even exchange: predicted to die by 30
    (True, 60.0, 40.0, 39.0, 13.0, 0),  # as hurt, but this fight will be won
    (True, 79.0, 300.0, 39.0, 13.0, 0),  # 45%: hurt and outmatched, too early for the last resort
    (False, 30.0, 10.0, 39.0, 13.0, 0),
])
def test_healing_potions_are_a_last_resort(monkeypatch, on, hp, foe_hp, total, seconds, expected):
    from vibqa.play import combat_magic

    monkeypatch.setattr(duel, "DRINK_HEALTH", on)
    left = {"n": 9}
    potion = dict(id="FF000002", name="Aloe Brew", total=total, seconds=seconds)
    monkeypatch.setattr(combat_magic, "healing_potions",
                        lambda session, obs: [dict(potion, count=left["n"])] if left["n"] else [])

    def drink_health(session):
        left["n"] -= 1
        left["gained"] = left.get("gained", 0.0) + (0.0 if seconds else total)  # an instant one lands now
        return dict(potion, count=left["n"] + 1), 3, 0

    monkeypatch.setattr(combat_magic, "drink_health", drink_health)

    def at(dead=0):
        o = _obs(pos=[0.0, 160.0, 0.0], strat=1, los=1, act=duel.ACT_NONE, hp=foe_hp, hp_base=foe_hp,
                 dead=dead)
        o.update(pos=[0.0, 0.0, 0.0], hp=hp + left.get("gained", 0.0), frames_run=4,
                 possessions={"max_hp": 176.0})
        return o

    s = _session(None)
    s.cur = at()
    frames = (at(dead=int(n >= 6)) for n in range(9))  # made as they are asked for: health moves

    def advance(turn, kind):
        s.cur = next(frames)
        return s.cur

    s.step = advance
    result = duel.duel(s, REF)
    assert 9 - left["n"] == expected
    assert result.get("drank", []) == ["Aloe Brew"] * expected
    assert result.get("drank_health", 0) == round(total * expected)


@pytest.mark.parametrize("left, foe_hp, outcome, drew", [
    ("Steel War Axe", 75.0, "killed", ["Steel War Axe"]),
    (None, 75.0, "weapon_broke", None),  # with nothing else, the fight ends, and she can think
    (None, 2.0, "killed", None),  # one more blow does it, with the fist too
])
def test_a_weapon_that_breaks_in_the_fight_is_replaced(monkeypatch, left, foe_hp, outcome, drew):
    def arms(*held):
        return {"max_hp": 176.0, "items_complete": True, "items": [
            dict(id=f"0x{f}", ft=33, count=1, equipped=f in held) for f in ("00025220", "000229BD")]}

    def at(*held, dead=0):
        o = _obs(pos=[0.0, 160.0, 0.0], strat=1, los=1, act=duel.ACT_NONE, hp=foe_hp, dead=dead)
        o.update(pos=[0.0, 0.0, 0.0], hp=150.0, possessions=arms(*held))
        return o

    s = _session(None)
    s.cur = at("00025220")
    asked = []

    def another(session, base, broke):
        asked.append(broke)
        if left:
            state["held"] = ("000229BD",)
            session.cur = at(*state["held"])
        return left, 2, 12

    monkeypatch.setattr(duel.immunity, "another", another)
    state, seen = {"held": ("00025220",)}, iter(range(12))

    def advance(turn, kind):
        n = next(seen)
        if n == 2:
            state["held"] = ()
        s.cur = at(*state["held"], dead=int(n >= 6))
        return s.cur

    s.step = advance
    out = duel.duel(s, REF)
    assert out["outcome"] == outcome and out.get("drew_after_break") == drew and asked == ["00025220"]
    assert ("Bare hands" in out.get("hint", "")) is (outcome == "weapon_broke")


def test_three_failed_drinks_end_it_for_the_fight(monkeypatch):
    """One used to: onward_try died with 31 healing potions in the pack (AI-504)."""
    from vibqa.play import combat_magic

    monkeypatch.setattr(duel, "DRINK_HEALTH", True)
    brew = dict(id="FF000002", name="Brew", count=3, total=39.0, seconds=13.0)
    monkeypatch.setattr(combat_magic, "healing_potions", lambda session, obs: [brew])
    tries = []
    monkeypatch.setattr(combat_magic, "drink_health", lambda session: tries.append(1) or (None, 2, 0))

    def at(dead=0):
        o = _obs(pos=[0.0, 160.0, 0.0], strat=1, los=1, act=duel.ACT_NONE, hp=75.0, dead=dead)
        o.update(pos=[0.0, 0.0, 0.0], hp=35.0, possessions={"max_hp": 176.0})
        return o

    s = _session(None)
    s.cur = at()
    frames = iter([at() for _ in range(5)] + [at(dead=1)] * 3)

    def advance(turn, kind):
        s.cur = next(frames)
        return s.cur

    s.step = advance
    duel.duel(s, REF)
    assert tries == [1] * duel.DRINK_FAILS


def test_four_potions_at_work_are_no_failed_drink(monkeypatch):
    """The game refused a fifth three times within six seconds. That ended it for the fight, and 35 seconds
    later batch1_good_057 was dead, with 24 healing potions (AI-840)."""
    from vibqa.play import combat_magic

    monkeypatch.setattr(duel, "DRINK_HEALTH", True)
    monkeypatch.setattr(duel, "DRINK_FULL", 12)
    brew = dict(id="FF000002", name="Brew", count=3, total=39.0, seconds=13.0)
    monkeypatch.setattr(combat_magic, "healing_potions", lambda session, obs: [brew])
    tries = []

    def drink_health(session):
        tries.append(len(seen))
        ui_memory(session).potions_full = len(tries) <= duel.DRINK_FAILS + 1
        return (None if ui_memory(session).potions_full else brew), 2, 0

    monkeypatch.setattr(combat_magic, "drink_health", drink_health)
    seen = []

    def at(dead=0):
        o = _obs(pos=[0.0, 160.0, 0.0], strat=1, los=1, act=duel.ACT_NONE, hp=75.0, dead=dead)
        o.update(pos=[0.0, 0.0, 0.0], hp=35.0, possessions={"max_hp": 176.0}, frames_run=4)
        return o

    s = _session(None)
    s.cur = at()

    def advance(turn, kind):
        seen.append(kind)
        s.cur = at(dead=int(len(seen) >= 30))
        return s.cur

    s.step = advance
    result = duel.duel(s, REF)
    assert result["drank"][0] == "Brew" and len(tries) > duel.DRINK_FAILS + 1
    waits = [b - a for a, b in zip(tries, tries[1:], strict=False)][:duel.DRINK_FAILS]
    assert min(waits) >= 3  # not at once again: 12 frames, four at a time


@pytest.mark.parametrize("sight", [0, None])
def test_a_fight_ends_at_a_shut_door_instead_of_swinging_at_it(sight):
    """shara_kv_set2 t2345: the foe stood 115 units off behind a door, and she swung at the door for 24 s."""
    s = _session(None, pos=[0.0, 200.0, 0.0], can_reach=1, los=sight)
    door = dict(ref="0x00000D01", ft=24, open_state=3, pos=[0.0, 300.0, 200.0],
                mid=[0.0, 80.0, 60.0], rad=190.0)
    s.names_index = SimpleNamespace(load_doors=set())
    s.cur.update(pos=[0.0, 0.0, 0.0])
    s.cur["nearby"].append(door)
    s.step = lambda turn, kind: s.cur
    result = duel.duel(s, REF)
    assert result["outcome"] == "door_shut" and result["blocked_by"] == "00000D01"
    assert result["frames"] <= duel.DOOR_FRAMES + 20


@pytest.mark.parametrize("buttons,pressed", [(4, 1), (None, 1), (0, 4)])
def test_a_shield_that_is_not_really_up_is_raised_again(buttons, pressed):
    """shara_kv_rt1: the button had been let go, and she stood on guard without a shield."""
    s = _session(None, pos=[0.0, 170.0, 0.0], los=1, act=duel.ACT_ATTACK, yaw=3.14159)
    s.cur["pos"] = [0.0, 0.0, 0.0]
    sent = []

    def step(turn, kind):
        sent.append("0 mouse_button 1 down" in turn.lines)
        s.cur = dict(s.cur, world_frame=len(sent) * 4, **({} if buttons is None else {"buttons": buttons}))
        if len(sent) == 4:
            s.cur["nearby"][0].update(dead=1, hp=0)
        return s.cur

    s.step = step
    duel.duel(s, REF)
    assert sum(sent) == pressed


def _standoff(monkeypatch, acts, ledger=None, ticks=140):
    """A foe in reach that goes through `acts` over and over and loses nothing. Returns the kinds of step."""
    monkeypatch.setattr(duel, "_select_spell", lambda *a, **k: True)

    def at(i, dead=0):
        o = _obs(pos=[0.0, 120.0, 0.0], strat=1, los=1, act=acts[i % len(acts)], base="000696B4", hp=65.0,
                 hp_base=160.0, dead=dead)
        o.update(fatigue=270.0)
        return o

    s = _session(_grid())
    s.cur = at(0)
    frames = iter([at(i) for i in range(1, ticks)] + [at(ticks, dead=1)] * 3)
    sent = []
    if ledger:
        plain = duel.Reach.__init__

        def known(self, *a, **k):
            plain(self, *a, **k)
            self.ledger = {cls: list(row) for cls, row in ledger.items()}

        monkeypatch.setattr(duel.Reach, "__init__", known)

    def advance(turn, kind):
        sent.append(kind)
        s.cur = next(frames)
        return s.cur

    s.step = advance
    duel.duel(s, REF)
    return sent


STRIKES = {"duel_power", "duel_lunge", "duel_bash"}
SHAMAN = [duel.ACT_BLOCK] * 3 + [duel.ACT_NONE] * 6 + [duel.ACT_ATTACK] * 4 + [duel.ACT_FOLLOW] * 8


def test_a_foe_that_raised_its_guard_now_and_then_is_still_struck(monkeypatch):
    # AI-582, rt_life_03 turns 5349-6900: three ticks behind a guard, and no blow for 150 s.
    shaman = {"lunge_idle": [3, 44.9, 20.0], "lunge_follow": [5, 88.8, 50.0], "power_idle": [2, 37.5, 23.0],
              "bash": [2, 9.7, 0.0]}
    sent = _standoff(monkeypatch, SHAMAN, shaman)
    assert sum(k in STRIKES for k in sent) >= 3


def test_with_every_blow_ruled_out_one_comes_now_and_then(monkeypatch):
    lost = {cls: [8, 8.0, 80.0] for cls in duel.STRIKE_PRIOR}
    sent = _standoff(monkeypatch, SHAMAN, lost, ticks=400)
    first = next(i for i, k in enumerate(sent) if k in STRIKES)
    assert first * duel.TICK >= duel.DRY_FRAMES * 0.6  # not at once: the ledger still says no
    assert 1 < sum(k in STRIKES for k in sent) <= 400 * 2 * duel.TICK / duel.DRY_FRAMES


def test_a_swimmer_does_not_turn_back_for_the_point_that_is_less_deep():
    """rt_life_09 swam in circles for 90 s in Wellspring Cave: the point behind her was 92 below, near enough
    to count, and the one before her 118 (AI-592)."""
    grid = navgrid.NavGrid(pts=[(0.0, 0.0, -92.0), (300.0, 0.0, -118.0), (900.0, 0.0, -118.0)],
                           adj=[[1], [0, 2], [1]], z_tol=100.0)
    at = [200.0, 0.0, 0.0]
    obs = dict(pos=at, cell_id="000352A9", body={"swimming": 1})
    s = SimpleNamespace(cur=obs, nav=grid)
    assert duel._route_to(s, obs, at, [900.0, 0.0, -118.0])[0][:2] == [300.0, 0.0]
    assert near.from_level(grid, obs) == [200.0, 0.0, -118.0]
    assert near.from_level(grid, {**obs, "body": {"swimming": 0}}) == at


@pytest.mark.parametrize("gives", [True, False])
def test_held_up_by_a_solid_thing_she_goes_round_it_to_the_foe(monkeypatch, gives):
    """AI-696: rt_life_41 ran against one side of a bridge for 40 s, 302 units from Kathutet on the other."""
    monkeypatch.setattr(duel, "HIDE", False)
    foe, looks, seen = [302.0, 0.0, 0.0], [], []

    def round_to(session, obs, ppos, goal):
        looks.append(list(goal))
        return [[0.0, 400.0, 0.0], [302.0, 400.0, 0.0]] if gives else []

    monkeypatch.setattr(duel, "_round_to", round_to)
    monkeypatch.setattr(duel, "_route_to", lambda *a: [])  # the paths of the game lead nowhere
    s = _session(_grid(), pos=foe, strat=0, los=1, act=duel.ACT_NONE)

    def advance(turn, kind):
        seen.append(kind)
        s.cur = _obs(pos=foe, strat=0, los=1, act=duel.ACT_NONE)
        return s.cur

    s.step = advance
    assert duel.duel(s, REF)["outcome"] == "stuck"  # nothing moves her here
    assert looks and all(goal == foe for goal in looks) and len(looks) <= 3
    assert ("duel_chase" in seen) is gives and seen[0] == "duel_close_in"


def test_a_blow_in_the_air_is_not_carried_to_a_foe_far_away():
    """fall_lab_3 killed its foe with the blow, and ran on at the next one 840 away (AI-787)."""
    def foe(d):
        return SimpleNamespace(d=d, b=0.0, reach=SimpleNamespace(ours=175.0, theirs=147.0))

    for d, stays in ((160.0, True), (300.0, True), (840.0, False)):
        assert duel.stay_with(foe(d), faced=True, hp=200.0, bites=[]) is stays


def _after_a_heal(monkeypatch, d, acts, strat=0):
    """What she does in each of these states of her own arm once a heal is cast at a foe `d` off."""
    monkeypatch.setattr(duel, "_select_spell", lambda *a, **k: True)
    pack = {"spells": [{"id": "00047ADE", "selected": True}], "selected_spell": "00047ADE", "max_hp": 176.0,
            "max_mp": 88.0}

    def seen(act):
        return {**_obs(pos=[0.0, d, 0.0], strat=strat, los=1, act=duel.ACT_NONE), "hp": 30.0, "mp": 80.0,
                "fatigue": 200.0, "possessions": pack, "body": {"weapon_out": 1, "act": act}}

    s, sent, states = _session(_grid()), [], iter(acts)
    s.cur, s.magic = seen(duel.ACT_NONE), SimpleNamespace(
        describe=lambda sid: _HEAL if sid == "00047ADE" else {})

    def advance(turn, kind):
        sent.append((kind.removeprefix("duel_"), {k for k in ("forward", "back", "run") if any(
            f"key_down 0x{duel.P.KEY_DIK[k]:02X}" in ln for ln in turn.lines)}))
        act = next(states, None)
        s.cur = _obs(dead=1, hp=0) if act is None else seen(act)
        return s.cur

    s.step = advance
    duel.duel(s, REF)
    assert sent[0][0] == "mend"
    return sent[1:]


def test_she_does_not_run_in_while_a_heal_holds_her_hands(monkeypatch):
    """The game shows a cast as it shows a blow. She ran in to land it, and was struck (AI-869)."""
    up, down, free = duel.ACT_ATTACK, duel.ACT_FOLLOW, duel.ACT_NONE
    assert _after_a_heal(monkeypatch, 250.0, [up, down]) == [("casting", {"back", "run"})] * 2
    assert _after_a_heal(monkeypatch, 600.0, [up]) == [("casting", set())]  # it comes to her
    assert _after_a_heal(monkeypatch, 1500.0, [up]) == [("casting", {"forward", "run"})]
    # An archer backs off while she stands: that one is run down as before.
    assert _after_a_heal(monkeypatch, 300.0, [up], strat=duel.STRAT_RANGED_WEAPON)[0][0] == "swing_follow"
    # With her hands free again an arm that goes up is a blow.
    kinds = [k for k, _ in _after_a_heal(monkeypatch, 250.0, [up, free, up])]
    assert kinds[0] == "casting" and kinds[2] == "swing_follow"


@pytest.mark.parametrize("near, d, since, way", [
    (289.0, 289.0, 0, "back"), (291.0, 291.0, 0, ""), (400.0, 400.0, 90, "forward"), (400.0, 400.0, 60, ""),
    (250.0, 2000.0, 0, "back")])  # another one is near
def test_where_she_goes_while_casting(near, d, since, way):
    assert duel.while_casting(near, 190.0, d, 190.0, since) == way
