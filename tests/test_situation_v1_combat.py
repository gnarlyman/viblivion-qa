"""Live situation inputs, online calibration and typed commitment boundaries."""

import json
import math
from types import SimpleNamespace

import pytest

from vibqa.play import protocol as P
from vibqa.play.results import ActionCause, ActionResult, ActionStatus, Retry
from vibqa.play.situation_v1 import reflex
from vibqa.play.situation_v1.belief import SituationState
from vibqa.play.situation_v1.dynamics import PriorRegistry, predict_exchange
from vibqa.play.situation_v1.runner import SituationController
from vibqa.play.situation_v1.tracking import SituationTracker


def sample(frame, hp=60, target=80, base="0x0003e9cc", **changes):
    raw = dict(
        world_frame=frame,
        cell_id="00000001",
        pos=[0, 0, 0],
        hp=hp,
        mp=40,
        mode=1,
        nearby=[dict(ref="0xFF00000A", base=base, pos=[10, 0, 0], ft=36, hp=target, hostile=1)],
        possessions={
            "max_hp": 120,
            "level": 6,
            "stacks": [dict(id="12", ft=33, worn=True, count=1, **changes)],
        },
    )
    seen = dict(
        mode="game",
        hp=hp,
        nearby=[dict(ref="FF00000A", type="CREA", name="Clannfear Runt", hostile=True, dist=10)],
    )
    return raw, seen


def controller(tmp_path):
    session = SimpleNamespace(dir=tmp_path, cur={}, build={}, goal={}, rules="")
    return SituationController(session)


def prepare(ctrl, raw, seen):
    ctrl.session.cur = raw
    return ctrl.prepare_observation(raw, seen)[0]["situation"]["fight"]


ATTACK = {"type": "attack", "ref": "FF00000A", "style": "guarded"}


def test_base_id_arrives_late_and_survives_a_missing_field():
    tracker = SituationTracker()
    t = tracker.update(*sample(10, base=None))
    assert t.live_hostiles()[0].base_id is None
    for frame, base in [(30, "0x3e9cc"), (50, None)]:
        raw, seen = sample(frame, base=base)
        seen["nearby"][0]["ref"] = "0xFF00000A"
        state = tracker.update(raw, seen)
        assert state.to_summary_dict()["hostiles"][0]["base_id"] == "0003E9CC"
    priors = PriorRegistry({"0x0003e9cc": {"reach": 999}})
    assert priors.lookup("0003E9CC", "generic_melee").reach == 999


def test_uses_only_the_preceding_exposure_and_resets_on_reload(tmp_path):
    ctrl = controller(tmp_path)
    cold = prepare(ctrl, *sample(60))
    assert cold["pace"]["samples"] == 0
    ctrl.last_action = ATTACK
    live = prepare(ctrl, *sample(180, hp=55, target=60))
    assert live["foes"][0]["base_id"] == "0003E9CC"
    assert live["pace"]["last_turn"] == 1
    assert live["pace"]["samples"] == 1
    assert live["pace"]["dps"] > cold["pace"]["dps"]
    assert ctrl.pace.opponents[-1].key == "form:0003E9CC"
    assert ctrl.pace.opponents[-1].taken.mean == pytest.approx(5 * P.SHIM_FPS / 120)
    assert ctrl.pace.last_turn < ctrl.fight_world.turn
    saved = ctrl.pace
    prepare(ctrl, *sample(180, target=35))
    assert ctrl.pace == saved
    prepare(ctrl, *sample(1, target=80))
    assert ctrl.pace.last_turn == -1 and not ctrl.pace.opponents
    records = [json.loads(line) for line in (ctrl.out_dir / "forecasts.jsonl").read_text().splitlines()]
    assert records[1]["fight"] == live
    assert records[1]["exchange"]["focus_order"] == ["FF00000A"]


def test_anomalous_interval_does_not_leak_to_next_sample(tmp_path):
    ctrl = controller(tmp_path)
    prepare(ctrl, *sample(60))
    ctrl.last_action = ATTACK
    for frame, target in [(61, 70), (121, 60)]:
        raw, seen = sample(frame, target=target)
        raw["pos"] = [9999, 10, 10]
        prepare(ctrl, raw, seen)
    assert ctrl.recent_anomalies and ctrl.pace.last_turn == -1


@pytest.mark.parametrize("traits, expected", [({"health": 0}, "broken"), ({"charge": 0}, "depleted")])
def test_impaired_weapon_never_trains_normal_damage(tmp_path, traits, expected):
    ctrl = controller(tmp_path)
    assert prepare(ctrl, *sample(60, **traits))["weapon"] == expected
    ctrl.last_action = ATTACK
    prepare(ctrl, *sample(120, target=60, **traits))
    assert ctrl.pace.dealt.count == 0
    prepare(ctrl, *sample(180, target=66, **traits))
    assert ctrl.pace.opponents[-1].healing.mean > 0


def test_companion_aggro_and_target_are_joined_to_raw_actor(tmp_path):
    ctrl = controller(tmp_path)
    raw, seen = sample(60)
    raw["nearby"][0]["after"] = "0x123"
    raw["nearby"].append(dict(ref="0x123", after="0xFF00000A", hp=100, ft=35))
    seen["goes_with_you"] = {"who": [dict(ref="00000123", dps=10)]}
    record = prepare(ctrl, raw, seen)
    ally = record["allies"][0]
    assert ally["target"] == "FF00000A" and ally["attacked_by"] == ["FF00000A"]
    assert record["foes"][0]["aggro_share"] < 1
    assert record["foes"][0]["ally_dps"] > 0


def test_immunity_and_verified_exit(tmp_path, monkeypatch):
    ctrl = controller(tmp_path)
    monkeypatch.setattr("vibqa.play.situation_v1.runner.immunity.refusal", lambda *_: {"outcome": "refused"})
    for frame, locked in [(60, True), (120, False)]:
        raw, seen = sample(frame)
        seen["nearby"].append(dict(ref="000000FF", name="Door to Town", type="DOOR", dist=50, locked=locked))
        record = prepare(ctrl, raw, seen)
        assert record["verdict"] == ("no_way_out" if locked else "leave")
        assert record["foes"][0]["why_not"] == "immune"
        assert record["foes"][0]["seconds_to_kill"] == [None] * 3
        assert not any(o.action["type"] == "attack" for o in ctrl.last_options)
        json.dumps(record, allow_nan=False)
        exchange = predict_exchange(ctrl.tracker.state, pace=ctrl.pace, world=ctrl.fight_world)
        assert exchange.p_win_before_reserve == 0 and math.isfinite(exchange.ttk_p50_s)


def test_typed_reflex_overrides_stale_legacy_label():
    state = SituationState()
    state.active_commitment = reflex.arm_commitment(state, ATTACK)
    result = ActionResult(ActionStatus.INTERRUPTED, ActionCause.MENU, goal_met=False, retry=Retry.NOW)
    verdict = reflex.evaluate_reflex(None, state, last_result=result, last_outcome="killed")
    assert not verdict.continue_reflex and verdict.expect_met is False
    done = ActionResult(ActionStatus.DONE, goal_met=True)
    assert reflex.evaluate_reflex(None, state, last_result=done).expect_met is True


def test_duel_exchange_precedes_restored_health_and_deadline(tmp_path):
    # Testing Hall restores both HP readings in the post-combat wait.
    ctrl = controller(tmp_path)
    prepare(ctrl, *sample(282, hp=176, target=75))
    ctrl.last_action = ATTACK
    state = ctrl.tracker.state
    state.active_commitment = reflex.arm_commitment(state, ATTACK)
    raw, seen = sample(1619, hp=176, target=75)
    for row in (raw["nearby"][0], seen["nearby"][0]):
        row.update(hostile=False, dead=True)
    result = {
        "outcome": "killed",
        "frames": 1074,
        "exchange": {"player_hp": [176.0, 96.1], "opponent_hp": [75.0, -0.6]},
    }
    seen["last"] = {"action": "attack", "ref": ATTACK["ref"], "result": result}
    ctrl.session.cur = raw
    ctrl.prepare_observation(raw, seen)
    pace = ctrl.pace
    assert pace.dealt.count == 1 and pace.last_turn == state.revision
    assert pace.opponents[-1].taken.mean == pytest.approx(79.9 * P.SHIM_FPS / 1074)
    verdict = reflex.evaluate_reflex(
        state, ctrl.tracker.state, last_result=ActionResult.from_legacy("attack", result)
    )
    assert verdict.reason == "terminal_outcome:killed" and verdict.expect_met


def test_attack_with_invalid_sample_is_not_learned(tmp_path):
    ctrl = controller(tmp_path)
    prepare(ctrl, *sample(60))
    ctrl.last_action = ATTACK
    raw, seen = sample(180, hp=40, target=5)
    seen["last"] = {"action": "attack", "ref": ATTACK["ref"], "result": {"outcome": "invalid_sample"}}
    prepare(ctrl, raw, seen)
    assert ctrl.pace.last_turn == -1


def test_immunity_interrupts_an_existing_attack_commitment():
    state = SituationState()
    state.active_commitment = reflex.arm_commitment(state, ATTACK)
    result = ActionResult(ActionStatus.INTERRUPTED, ActionCause.TIME, retry=Retry.NOW)
    decision = reflex.evaluate_reflex(None, state, last_result=result, immune={ATTACK["ref"]})
    assert not decision.continue_reflex and decision.reason == "target_immune"
