"""Step-bound wait_hour resume tests (vanilla_new_good_073 Kishashi / locked house)."""

from __future__ import annotations

import threading

from tests import test_rt_play_life as life
from tests.test_rt_play_life import _Mind, _Planner
from vibqa.play.drivers import Decision
from vibqa.play.results import ActionCause, ActionResult, ActionStatus
from vibqa.rt_play import minds, moves, pilot

pilot_factory = life.flying

KISHASHI_DOOR_REF = "00016BB6"
KISHASHI_REF = "00017840"
RANARR_REF = "00017850"
CELL_FELLMOOR = "00001001"
ASK_KISHASHI = {"type": "ask", "query": "Kishashi", "topic": "Pod Pits"}
LOCKED_DOOR = {
    "ref": KISHASHI_DOOR_REF,
    "type": "DOOR",
    "form_type": 24,
    "name": "Wooden door to Kishashi's House",
    "leads_to": "Kishashi's House",
    "dist": 93.0,
    "locked": True,
    "lock_prompt": "Easy",
    "lock_note": (
        "To pick this lock is a crime. Look for its key, or for another way. "
        "By the game data it is open 00:00-07:00 and 09:00-21:00: "
        "wait_hour with until 0."
    ),
}
UNLOCKED_DOOR = {
    "ref": KISHASHI_DOOR_REF,
    "type": "DOOR",
    "form_type": 24,
    "name": "Wooden door to Kishashi's House",
    "leads_to": "Kishashi's House",
    "dist": 91.0,
    "locked": False,
}
KISHASHI = {
    "ref": KISHASHI_REF,
    "type": "NPC_",
    "form_type": 35,
    "name": "Kishashi",
    "dist": 42.0,
}
RANARR = {
    "ref": RANARR_REF,
    "type": "NPC_",
    "form_type": 35,
    "name": "Ranarr-Jo",
    "dist": 95.0,
}
KISHASHI_SURVEY = [
    {"i": 0, "name": "Kishashi", "type": "NPC_", "ref": KISHASHI_REF, "dist": 120.0}
]


def _setup_kishashi_session(s, p, monkeypatch):
    monkeypatch.setattr(pilot.belongings, "lacks", lambda _s, _item: False)
    s.cur.update(cell_id=CELL_FELLMOOR, mode=1, hp=100.0, max_hp=100.0, hud=[], nearby=[])
    s.name_of = lambda ref, _b=None: {
        KISHASHI_REF: "Kishashi",
        RANARR_REF: "Ranarr-Jo",
        KISHASHI_DOOR_REF: "Wooden door to Kishashi's House",
    }.get(ref)


def _issue_wait_until_0(p, seen_locked, turn=77):
    wait_move = moves.Move(
        "wait_until_0",
        "This is locked: wait until 00:00",
        {"type": "wait_hour", "until": 0},
        "here",
    )
    p._go(seen_locked, turn, "", wait_move, minds.Choice("wait_until_0"), "decision")
    p._hear({"last": {"action": "wait_hour", "result": {"outcome": "waited"}}})
    p._judge(turn, seen_locked)


def test_wait_for_lock_retires_prewait_schedule_wait_after_drop(pilot_factory, monkeypatch):
    """After wait_until_0, dropping gear while over-encumbered finishes first, then
    Plan 12's pre-wait `wait_hour 15` is retired and `ask Kishashi Pod Pits` runs."""
    planner = _Planner()
    mind = _Mind("plan_1", "plan_1")
    s, p = pilot_factory(mind, planner)
    _setup_kishashi_session(s, p, monkeypatch)

    step_drop = pilot.Step({"type": "drop", "item": "Repair Hammer"}, "Drop extra weight")
    step_wait15 = pilot.Step({"type": "wait_hour", "until": 15}, "Wait for afternoon schedule")
    step_survey = pilot.Step({"type": "survey", "query": "Kishashi"}, "Find Kishashi")
    step_ask = pilot.Step(dict(ASK_KISHASHI), "Give her five pits", needs="Water Root Pod Pit")
    p.plan = pilot.Plan(
        "Wait until 15:00 for Kishashi",
        [step_drop, step_wait15, step_survey, step_ask],
        turn=77,
        journal=p._journal(),
    )

    # Record pre-wait locked_door failure and wait_until_0.
    s.cur["target"] = LOCKED_DOOR
    s.cur["nearby"] = [LOCKED_DOOR, RANARR]
    s.cur["hud"] = ["Easy", "Kishashi's House"]
    seen_locked = {
        "cell": CELL_FELLMOOR,
        "locked_door": KISHASHI_DOOR_REF,
        "target": LOCKED_DOOR,
        "nearby": [LOCKED_DOOR, RANARR],
        "hp": 100.0,
        "max_hp": 100.0,
    }
    _issue_wait_until_0(p, seen_locked, turn=77)
    assert p._waited_for is not None
    assert p._waited_for.door_ref == KISHASHI_DOOR_REF
    assert p._waited_for.person_name == "Kishashi"

    # At 00:02: Kishashi is right beside her, still over-encumbered -> drop first.
    s.cur["target"] = KISHASHI
    s.cur["nearby"] = [KISHASHI, UNLOCKED_DOOR, RANARR]
    s.cur["hud"] = []
    seen_heavy = {
        "cell": CELL_FELLMOOR,
        "target": KISHASHI,
        "nearby": [KISHASHI, UNLOCKED_DOOR, RANARR],
        "over_encumbered": {"over_by": 10},
        "hp": 100.0,
        "max_hp": 100.0,
    }
    reply1, _ = p.consult(seen_heavy, 78, "", nearby_refs={KISHASHI_REF, KISHASHI_DOOR_REF, RANARR_REF})
    assert reply1["action"] == {"type": "drop", "item": "Repair Hammer"}

    # At 00:04: no longer over-encumbered, door unlocked -> wait_hour 15 retired, ask Kishashi runs.
    seen_ready = {
        "cell": CELL_FELLMOOR,
        "target": UNLOCKED_DOOR,
        "nearby": [UNLOCKED_DOOR, RANARR],
        "survey_query": "Kishashi",
        "survey": KISHASHI_SURVEY,
        "hp": 100.0,
        "max_hp": 100.0,
        "last": {"action": "drop", "result": {"outcome": "done"}},
    }
    s.cur["target"] = UNLOCKED_DOOR
    s.cur["nearby"] = [UNLOCKED_DOOR, RANARR]
    reply2, dec2 = p.consult(seen_ready, 79, "", nearby_refs={KISHASHI_DOOR_REF, RANARR_REF})
    assert step_wait15.state == "done"
    assert reply2["action"] in (
        {"type": "travel", "option": 0},
        {"type": "travel", "query": "Kishashi"},
        {"type": "ask", "ref": KISHASHI_REF, "topic": "Pod Pits"},
    )
    assert dec2["source"] == "obvious"


def test_wait_for_lock_clears_prewait_visual_detour_when_person_arrives(pilot_factory, monkeypatch):
    """A pre-wait visual detour (`move back 650 ms`) must be cleared by wait_hour so it
    cannot preempt asking Kishashi once she appears at the crosshair."""
    planner = _Planner()
    mind = _Mind()
    s, p = pilot_factory(mind, planner)
    _setup_kishashi_session(s, p, monkeypatch)
    s.opt.driver_images = True

    step_ask = pilot.Step(dict(ASK_KISHASHI), "Give her five pits", needs="Water Root Pod Pit")
    p.plan = pilot.Plan("Give Kishashi Pod Pits", [step_ask], turn=75, journal=p._journal())

    # Simulate pre-wait strike + visual detour diagnosis while locked.
    key = ("go_to", KISHASHI_DOOR_REF.casefold(), p._stage())
    strike = pilot.Strike(
        moves.same({"type": "go_to", "ref": KISHASHI_DOOR_REF}),
        True,
        2,
        CELL_FELLMOOR,
        (0.0, 0.0, 0.0),
        None,
    )
    p._strikes[key] = strike
    p._vision = pilot.Diagnosis(
        key,
        strike,
        pilot.PlannerRequest(76, pilot.WorldSnapshot.from_obs(s.cur), "quest"),
        (),
        Decision(None, cost_usd=None),
        p.planner.epoch,
    )
    p._detour.append(pilot.PlanStep("move", "nav", "back", approach="alternate_entry"))

    s.cur["target"] = LOCKED_DOOR
    s.cur["nearby"] = [LOCKED_DOOR, RANARR]
    s.cur["hud"] = ["Easy", "Kishashi's House"]
    seen_locked = {
        "cell": CELL_FELLMOOR,
        "locked_door": KISHASHI_DOOR_REF,
        "target": LOCKED_DOOR,
        "nearby": [LOCKED_DOOR, RANARR],
        "hp": 100.0,
        "max_hp": 100.0,
    }
    _issue_wait_until_0(p, seen_locked, turn=82)
    assert not p._detour

    # After wait: Kishashi is directly under the crosshair alongside Ranarr-Jo.
    s.cur["target"] = KISHASHI
    s.cur["nearby"] = [KISHASHI, RANARR, UNLOCKED_DOOR]
    s.cur["hud"] = []
    seen_here = {
        "cell": CELL_FELLMOOR,
        "target": KISHASHI,
        "nearby": [KISHASHI, RANARR, UNLOCKED_DOOR],
        "hp": 100.0,
        "max_hp": 100.0,
    }
    reply, dec = p.consult(seen_here, 83, "", nearby_refs={KISHASHI_REF, RANARR_REF, KISHASHI_DOOR_REF})
    assert reply["action"] == {"type": "ask", "ref": KISHASHI_REF, "topic": "Pod Pits"}
    assert dec["source"] == "obvious"


def test_wait_for_lock_drops_inflight_stuck_loop_plan_and_clears_lately_lock_strikes(
    pilot_factory, monkeypatch
):
    """An in-flight `stuck loop (...)` plan requested before wait_until_0 targeting Ranarr-Jo
    is dropped when the locked door unlocks, and prior locked_door entries in `lately` do not
    suppress option 0."""
    stuck_plan = {
        "strategy": "Ask Ranarr-Jo instead",
        "steps": [
            {"action": {"type": "survey", "query": "Ranarr-Jo"}, "why": "Fallback"},
            {"action": {"type": "ask", "ref": RANARR_REF, "topic": "Kishashi"}, "why": "Fallback"},
        ],
    }
    planner = _Planner(stuck_plan)
    mind = _Mind()
    s, p = pilot_factory(mind, planner)
    _setup_kishashi_session(s, p, monkeypatch)

    step_ask = pilot.Step(dict(ASK_KISHASHI), "Give her five pits", needs="Water Root Pod Pit")
    p.plan = pilot.Plan("Give Kishashi Pod Pits", [step_ask], turn=84, journal=p._journal())
    # Record 2 prior locked_door failures on travel option 0 in self.lately.
    opt0_key = moves.same({"type": "travel", "option": 0})
    lock_fail = ActionResult(ActionStatus.FAILED, ActionCause.LOCKED, detail={"outcome": "locked_door"})
    p.lately.append((opt0_key, lock_fail))
    p.lately.append((opt0_key, lock_fail))

    # Simulate an in-flight `stuck loop (...)` planner request from turn 84 (before wait at 86).
    done = threading.Event()
    done.set()
    p._asked = (
        84,
        "stuck loop (18 decisions without progress: travel:kishashi->locked_door (2x))",
        p._journal(),
    )
    p._asked_in = CELL_FELLMOOR
    p._asked_step_idx = 0
    p._asked_locked_ref = KISHASHI_DOOR_REF
    p.planning = type(
        "_ReadyJob",
        (),
        {"done": done, "result": Decision(reply=stuck_plan, cost_usd=0.01), "error": None},
    )()

    s.cur["target"] = LOCKED_DOOR
    s.cur["nearby"] = [LOCKED_DOOR]
    s.cur["hud"] = ["Easy", "Kishashi's House"]
    seen_locked = {
        "cell": CELL_FELLMOOR,
        "locked_door": KISHASHI_DOOR_REF,
        "target": LOCKED_DOOR,
        "nearby": [LOCKED_DOOR],
        "hp": 100.0,
        "max_hp": 100.0,
    }
    _issue_wait_until_0(p, seen_locked, turn=86)

    # After wait: door is under the crosshair and unlocked (`lock_prompt=None`).
    s.cur["target"] = UNLOCKED_DOOR
    s.cur["nearby"] = [UNLOCKED_DOOR]
    s.cur["hud"] = []
    seen_open = {
        "cell": CELL_FELLMOOR,
        "target": UNLOCKED_DOOR,
        "nearby": [UNLOCKED_DOOR],
        "survey_query": "Kishashi",
        "survey": KISHASHI_SURVEY,
        "last": {"action": "survey", "result": {"outcome": "searched"}},
        "hp": 100.0,
        "max_hp": 100.0,
    }
    reply, dec = p.consult(seen_open, 87, "", nearby_refs={KISHASHI_DOOR_REF})
    assert p.plan.strategy == "Give Kishashi Pod Pits"
    assert reply["action"] == {"type": "travel", "option": 0}
    assert dec["source"] == "obvious"
    assert not any(
        isinstance(r, ActionResult) and r.cause is ActionCause.LOCKED for _, r in p.lately
    )


def test_wait_does_not_force_step_when_still_locked_or_hostile_present(pilot_factory, monkeypatch):
    """When the door is still locked after wait_hour, do not resume prematurely; and when a
    hostile is nearby even if the door opens, do not override combat via `_obvious`."""
    planner = _Planner()
    mind = _Mind("wait_until_9")
    s, p = pilot_factory(mind, planner)
    _setup_kishashi_session(s, p, monkeypatch)

    step_ask = pilot.Step(dict(ASK_KISHASHI), "Give her five pits", needs="Water Root Pod Pit")
    p.plan = pilot.Plan("Give Kishashi Pod Pits", [step_ask], turn=75, journal=p._journal())
    s.cur["target"] = LOCKED_DOOR
    s.cur["nearby"] = [LOCKED_DOOR]
    s.cur["hud"] = ["Easy", "Kishashi's House"]
    seen_locked = {
        "cell": CELL_FELLMOOR,
        "locked_door": KISHASHI_DOOR_REF,
        "target": LOCKED_DOOR,
        "nearby": [LOCKED_DOOR],
        "hp": 100.0,
        "max_hp": 100.0,
    }
    _issue_wait_until_0(p, seen_locked, turn=77)
    p._resume_waited_step(seen_locked, 78)
    assert p._resumed_wait_step is None

    # Door unlocks, but a live hostile is right beside her -> `_obvious` must return None.
    bandit = {"ref": "0000AAAA", "type": "NPC_", "name": "Bandit", "dist": 180.0, "hostile": True}
    s.cur["target"] = UNLOCKED_DOOR
    s.cur["nearby"] = [UNLOCKED_DOOR, bandit]
    s.cur["hud"] = []
    seen_danger = {
        "cell": CELL_FELLMOOR,
        "target": UNLOCKED_DOOR,
        "nearby": [UNLOCKED_DOOR, bandit],
        "situation": {"hostiles": [bandit], "options": []},
        "hp": 100.0,
        "max_hp": 100.0,
    }
    p._resume_waited_step(seen_danger, 79)
    assert p._resumed_wait_step is not None
    rows = [moves.Move("plan_1", "ask Kishashi", {"type": "travel", "query": "Kishashi"}, "plan")]
    assert p._obvious(seen_danger, rows) is None
