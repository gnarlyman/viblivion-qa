import ast
import math
import sys
from dataclasses import FrozenInstanceError, replace
from pathlib import Path

import pytest

from vibqa.play import combat
from vibqa.play.combat import AllyView, CharacterPace, FightModel, FightWorld, Opponent

FOE = Opponent("foe", 60, archetype="melee", form="rat", incoming_dps=1)
WORLD = FightWorld(5, 200, 200, (FOE,), mp=120, level=9)


def assess(world=WORLD, pace=CharacterPace(), **kwargs):
    return FightModel.assess(world, pace=pace, **kwargs)


def test_package_is_pure():
    for source in Path(combat.__file__).parent.glob("*.py"):
        for node in ast.walk(ast.parse(source.read_text(encoding="utf8"))):
            if isinstance(node, ast.Import):
                assert all(name.name.split(".")[0] in sys.stdlib_module_names for name in node.names)
            if isinstance(node, ast.ImportFrom):
                # Only movement consumes the pure action-result contract.
                if source.name == "movement.py" and node.level == 0 and node.module == "vibqa.play.results":
                    assert all(n.name in {"ActionResult", "ActionCause", "ActionStatus"} for n in node.names)
                    continue
                if node.level:
                    assert node.level == 1 or (node.level == 2 and node.module in {"ipc", "state"})
                else:
                    assert node.module.split(".")[0] in sys.stdlib_module_names or node.module in {
                        "vibqa.play.ipc",
                        "vibqa.play.state",
                    }


def test_pace_strict_time_form_pooling_and_immutability():
    cold = CharacterPace()
    pace = cold.observe(turn=4, seconds=2, dealt=24, taken=12, healed=6, archetype="melee", form="rat")
    assert cold.dealt.count == 0 and pace.dealt.mean == 12
    assert pace.rates("melee", "rat", 1)[0] > pace.rates("melee", "wolf", 1)[0] > 1
    assert pace.rates("ranged", None, 1) == (1, 0)
    assert pace.rates("melee", "rat", 1)[1] == 3
    assert pace.fork().last_turn == -1 and pace.fork().dealt == pace.dealt
    with pytest.raises(FrozenInstanceError):
        pace.last_turn = 5
    for turn in (4, 3):
        with pytest.raises(ValueError):
            assess(replace(WORLD, turn=turn), pace)
        with pytest.raises(ValueError):
            pace.observe(turn=turn, seconds=1, archetype="melee")
    with pytest.raises(ValueError):
        pace.observe(turn=6, seconds=0, archetype="melee")
    with pytest.raises(ValueError):
        pace.observe(turn=6, seconds=1, archetype="melee", taken=math.nan)


def test_damage_and_cold_priors():
    view = assess()
    low, mid, high = view.foes[0].seconds_to_kill
    assert 0 < low < mid < high and 0 < view.p_win < 1
    assert view.verdict == "fight" and view.exit is None
    assert assess(replace(WORLD, mp=0, level=1)).foes[0].seconds_to_kill[1] > mid
    assert assess(replace(WORLD, weapon_out=True)).foes[0].seconds_to_kill[1] < mid
    fast = CharacterPace().observe(turn=3, seconds=5, dealt=85, archetype="melee")
    assert assess(pace=fast).foes[0].seconds_to_kill[1] < mid
    assert assess(replace(WORLD, foes=(replace(FOE, hp=None),))).foes[0].killable == "unknown"
    assert assess(replace(WORLD, foes=())).p_win == 1


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        (dict(reachable=False), "out_of_reach"),
        (dict(immune=True), "immune"),
        (dict(healing_dps=100), "heals_itself"),
    ],
)
def test_no_exit_unless_verified(changes, reason):
    w = replace(WORLD, foes=(replace(FOE, **changes),))
    result = assess(w)
    assert result.verdict == "no_way_out" and result.p_win == 0
    assert result.foes[0].killable == "no" and result.foes[0].why_not == reason
    assert assess(w, exit_route=()).verdict == "leave"


def test_healing_and_ally_lifetime():
    healed = CharacterPace().observe(turn=3, seconds=2, healed=20, archetype="melee")
    assert assess(pace=healed).foes[0].why_not == "heals_itself"
    ally = AllyView("guard", attacked_by=("foe",), dps=10, seconds_left=20)
    view = assess(replace(WORLD, allies=(ally,)))
    assert view.total_cost == 0 and view.foes[0].killed_by == "both"
    assert view.foes[0].seconds_to_kill[1] < assess().foes[0].seconds_to_kill[1]
    w = replace(WORLD, foes=(replace(FOE, immune=True),), allies=(ally,))
    assert assess(w).foes[0].killed_by == "ally"
    assert assess(replace(w, allies=(replace(ally, seconds_left=1),))).verdict == "no_way_out"
    short = assess(replace(WORLD, allies=(replace(ally, seconds_left=1),)))
    assert 0 < short.total_cost < assess().total_cost and short.verdict == "help"
    assert 0 < short.foes[0].aggro_share < 1


def test_heal_and_choke():
    assert assess(replace(WORLD, hp=30, can_heal=True)).verdict == "heal_first"
    crowd = replace(WORLD, foes=(FOE, replace(FOE, ref="other", incoming_dps=10)), choke_available=True)
    assert assess(crowd).verdict == "fight_at_choke"


def test_geometric_work_rate_symmetric_and_zero_safe():
    pace = CharacterPace()
    for turn, value in enumerate((2, 32)):
        pace = pace.observe(turn=turn, seconds=1, archetype="a", dealt=value, taken=0, healed=0)
    assert pace.dealt.mean == pytest.approx(8)
    assert pace.dealt.estimate(prior=2, strength=2) == pytest.approx(4)
    assert pace.rates("a", None, 5) == (3, 0)
    zero = pace.observe(turn=2, seconds=1, archetype="a", dealt=0)
    assert zero.dealt == pace.dealt
    for turn in range(3, 7):
        pace = pace.observe(turn=turn, seconds=1, archetype="a", dealt=8)
    pace = pace.observe(turn=7, seconds=1, archetype="a", dealt=8 * 64)
    assert pace.dealt.mean == pytest.approx(16)
    with pytest.raises(ValueError):
        pace.observe(turn=8, seconds=1, combat_seconds=0, archetype="a", dealt=1)


def test_forward_and_observed_work_match_at_range():
    from vibqa.play.combat.model import approach_time, effective_work
    from vibqa.play.soak.benchmarks import _advance

    foe = replace(FOE, distance=630, hp=160)
    world = replace(WORLD, hp=140, foes=(foe,))
    pace = CharacterPace()
    assert approach_time(foe) == 2
    work = effective_work(world)
    assert work != foe.hp
    dps = pace.dps(level=world.level, max_hp=world.max_hp, weapon_out=world.weapon_out, mp=world.mp)
    duration = assess(world, pace).foes[0].seconds_to_kill[1]
    assert duration == pytest.approx(work / dps + 2)
    observed = _advance(
        pace, world, dict(frames=duration * 60, outcome="killed"), dict(outcome="killed", hp=120)
    )
    assert observed.dealt.mean == pytest.approx(dps)
    assert observed.rates("melee", None, 0)[0] == pytest.approx(20 / duration / 4)
    quick = _advance(pace, world, dict(frames=60, outcome="killed"), None)
    assert quick.dealt.mean == pytest.approx(work)


def test_unreachable_secondary_foe_does_not_poison_fight_cost_or_verdict():
    far_lich = Opponent("lich", 175, distance=2038, archetype="creature_melee", form="000C8C2C",
                        reachable=False, incoming_dps=5)
    world = FightWorld(5, 470, 475, (FOE, far_lich), mp=260, level=34, weapon_out=True)
    result = assess(world)
    assert result.foes[0].killable == "yes"
    assert result.foes[1].killable == "no" and result.foes[1].why_not == "out_of_reach"
    assert math.isfinite(result.total_cost) and result.total_cost > 0
    assert result.p_win > 0
    assert result.verdict == "fight"
