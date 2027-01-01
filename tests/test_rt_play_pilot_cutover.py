import io
import json
import threading
import time

import pytest
from PIL import Image

from tests import test_rt_play_life as life
from tests.test_rt_play_life import DOOR, _Mind
from vibqa.play.results import ActionCause, ActionResult, ActionStatus, StateDelta
from vibqa.play.soak import QuarantineLedger
from vibqa.rt_play import minds, moves, pilot

pilot_factory = life.flying
WALK = {"type": "go_to", "ref": DOOR["ref"]}
STUCK = {"outcome": "motion_blocked"}


def attempt(p, result=STUCK, action=WALK, turn=1):
    move = moves.Move("plan_1", "Approach", action, "plan")
    p._go({}, turn, "", move, minds.Choice("plan_1"), "obvious")
    p._hear({"last": {"action": action["type"], "result": result}})
    p._judge(turn)


@pytest.mark.parametrize(
    "result",
    [
        {"outcome": "landed"},
        {"outcome": "crossed"},
        {"outcome": "trusted"},
        {"outcome": "worn"},
        {"outcome": "already_active"},
        ActionResult(ActionStatus.DONE),
        ActionResult(ActionStatus.FAILED, goal_met=True),
    ],
)
def test_receipts_reach_plan_and_history(pilot_factory, result):
    s, p = pilot_factory(_Mind())
    action = {"type": "practice"}
    p.plan = pilot.Plan("Train", [pilot.Step(action, "")], journal=p._journal())
    attempt(p, result, action)
    assert p.plan.steps[0].state == "done"
    assert isinstance(p.lately[-1][1], ActionResult)
    assert not p._strikes


def test_attack_timeout_is_an_interruption_and_unknowns_still_fail(pilot_factory):
    s, p = pilot_factory(_Mind())
    action = {"type": "attack", "ref": "00001234"}
    p.plan = pilot.Plan("Fight", [pilot.Step(action, "")], journal=p._journal())
    attempt(p, {"outcome": "timeout"}, action)
    assert p.plan.steps[0].cut == 1 and not p._strikes
    attempt(p, {"outcome": "unregistered_result"}, action)
    assert p.plan.steps[0].tries == 1 and p.lately[-1][1].cause is ActionCause.UNKNOWN


def test_cooldown_keys_reset_and_live_snapshot(pilot_factory):
    s, p = pilot_factory(_Mind())
    now = 0
    p.quarantine = QuarantineLedger(clock=lambda: now)
    s.cur.update(active_quests=[{"id": "DEAD", "stage": 4}])
    attempt(p)
    attempt(p, action=dict(WALK, ref="0000EEEE"))
    assert not p.quarantine.snapshot()["cooldowns"]
    attempt(p, ActionResult(ActionStatus.FAILED, effect=StateDelta(moved=80)))
    attempt(p)
    assert not p.quarantine.snapshot()["cooldowns"]
    attempt(p, ActionResult(ActionStatus.IMPOSSIBLE, ActionCause.NO_ROUTE))
    path = s.dir / "quarantine.jsonl"

    def last():
        return json.loads(path.read_bytes().splitlines()[-1])

    (entry,) = last()["cooldowns"]
    assert entry["verb"] == "go_to" and entry["target_id"] == DOOR["ref"].lower()
    seen = {"nearby": [DOOR]}

    def offered():
        return any(m.action.get("ref") == DOOR["ref"] for m in p._moves(seen, lambda a: a))

    assert not offered()
    s.cur["active_quests"] = [{"id": "DEAD", "stage": 5}]
    assert offered()
    s.cur["active_quests"] = [{"id": "DEAD", "stage": 4}]
    now += 11
    assert offered()
    attempt(p)
    assert p.quarantine.remaining("go_to", entry["target_id"], entry["quest_stage_hash"]) == 20
    attempt(p, ActionResult(ActionStatus.DONE, goal_met=True))
    assert not last()["cooldowns"]


def test_quarantine_never_restores_last_blocked_move():
    (row,) = moves.available([moves.Move("only", "walk", WALK, "plan")], lambda move: True)
    assert row.action["type"] == "wait" and row.source == "idle"


def setup_vision(pilot_factory, monkeypatch):
    s, p = pilot_factory(_Mind())
    s.cur.update(cell_id="0000ABCD", rot=[0, 0, 0], pos=[0, 0, 0])
    s.opt.driver_images = True
    frames = s.dir / "frames"
    frames.mkdir()
    for i, color in enumerate(("red", "blue")):
        Image.new("RGB", (16, 16), color).save(frames / f"t{i}.webp")
    calls = []

    def writer(provider, model, prompt, **kw):
        calls.append((prompt, kw["frames"]))
        return json.dumps(
            dict(
                obstacle="cliff",
                tactic="shore_side",
                avoid_spot=[-10, 0, 0],
                steps=[dict(action="walk", owner="nav", target=DOOR["ref"])],
            )
        ), dict(input_tokens=921, output_tokens=47)

    s.driver.decision.ledger_at = None
    s.driver = p.minds = minds.RtMinds(
        s.driver.decision, minds.PlannerMind("gemini-api", "vision", write=writer)
    )
    monkeypatch.setattr(s, "_latest_frame", lambda: f"frames/t{s.turn_index}.png")
    monkeypatch.setattr(p, "_wake_planner", lambda *a: None)
    monkeypatch.setattr(p, "_look", lambda *a: None)
    return s, p, calls


def test_live_consult_takes_new_direction_avoids_spot_and_accounts_once(pilot_factory, monkeypatch):
    s, p, calls = setup_vision(pilot_factory, monkeypatch)
    accounted = []
    s._account = accounted.append
    attempt(p, {"outcome": "completed"})
    assert p._diagnosing is None and not calls
    s.turn_index = 1
    attempt(p, ActionResult(ActionStatus.DONE, goal_met=False), turn=2)
    assert p._diagnosing.done.wait(3)
    reply, dec = p.consult({"nearby": [DOOR]}, 3, "", nearby_refs={DOOR["ref"]})
    assert dec["source"] == "vision"
    assert reply["action"]["type"] == "move" and reply["action"]["dir"] == "right"
    ((prompt, images),) = calls
    assert "2 unsuccessful" in prompt and len(images) == 2
    a, b = [Image.open(io.BytesIO(image)) for image in images]
    assert a.format == b.format == "JPEG" and a.getpixel((0, 0))[0] > 230 and b.getpixel((0, 0))[2] > 230
    ((name, row),) = s.rows
    assert name == "driver_io.jsonl" and row["source"] == "vision" and row["valid"]
    assert row["screenshots"] == ["frames/t0.webp", "frames/t1.webp"]
    assert (s.dir / row["screenshot"]).is_file() and row["diagnosis"]["obstacle"] == "cliff"
    assert row["usage"] == accounted[0].usage == dict(input_tokens=921, output_tokens=47)
    p._take_vision()
    assert len(accounted) == len(calls) == 1


@pytest.mark.parametrize("disable", ["off", "unreadable"])
def test_no_images_no_inference(pilot_factory, monkeypatch, disable):
    s, p, calls = setup_vision(pilot_factory, monkeypatch)
    if disable == "off":
        s.opt.driver_images = False
        s._latest_frame = lambda: pytest.fail("should not read frames")
    else:
        s._latest_frame = lambda: "frames/missing.png"
    attempt(p)
    attempt(p)
    if p._diagnosing:
        assert p._diagnosing.done.wait(3)
        p._take_vision()
    assert not calls and not p._detour and not s.costs


def test_slow_diagnosis_cannot_steer_a_new_quest(pilot_factory, monkeypatch):
    s, p, calls = setup_vision(pilot_factory, monkeypatch)
    release = threading.Event()
    original = s.driver.planner._write

    def slow(*args, **kw):
        assert release.wait(3)
        return original(*args, **kw)

    s.driver.planner._write = slow
    try:
        attempt(p)
        attempt(p)
        assert not p._diagnosing.done.is_set()
        s.cur["active_quests"] = [{"id": "DEAD", "stage": 42}]
    finally:
        release.set()
    assert p._diagnosing.done.wait(3)
    p._take_vision()
    assert len(calls) == 1 and not p._detour and not s.rows[0][1]["valid"]


def test_no_visual_step_during_menu_or_fight(pilot_factory, monkeypatch):
    s, p, calls = setup_vision(pilot_factory, monkeypatch)
    attempt(p)
    attempt(p)
    assert p._diagnosing.done.wait(3)
    p._take_vision()
    assert p._detour, (s.rows, p._vision.decision.error)
    assert not p._visual_move({"menu": {"kind": "load_menu"}}, [], lambda a: a)
    assert not p._visual_move({"situation": {"hostiles": True}}, [], lambda a: a)
    assert not p._visual_move({}, [], lambda a: None)


def test_a_detour_she_may_not_walk_now_does_not_hold_up_the_planner(pilot_factory, monkeypatch):
    """batch1_neutral_196 stood beside a gnarl that Mirili had frozen: an enemy near, so no detour, and with a
    detour in hand no plan was asked for. 70 of its last 75 decisions were empty waits."""
    s, p, calls = setup_vision(pilot_factory, monkeypatch)
    attempt(p)
    attempt(p)
    assert p._diagnosing.done.wait(3)
    p._take_vision()
    assert p._detour
    woken = []
    monkeypatch.setattr(p, "_wake_planner", lambda seen, turn: woken.append(turn))
    monkeypatch.setattr(p, "_moves", lambda *a: moves.available([], lambda move: True))
    frozen = {"hostiles": [{"ref": "FF00B485"}]}
    p.consult({"nearby": [DOOR], "situation": frozen}, 3, "", nearby_refs={DOOR["ref"]})
    assert woken == [3] and p._detour
    p.consult({"nearby": [DOOR]}, 4, "", nearby_refs={DOOR["ref"]})
    assert woken == [3]  # free to walk it: first the way round, then a plan


@pytest.mark.parametrize(
    "action,result",
    [
        ({"type": "travel", "option": 0}, {"outcome": "no_route"}),
        ({"type": "travel", "query": "Cindanwe"}, {"outcome": "locked_door"}),
        ({"type": "travel", "option": 0}, {"outcome": "target_given_up"}),
        ({"type": "go_to", "ref": DOOR["ref"]}, {"outcome": "same_blocked_route"}),
        ({"type": "attack", "ref": "FF00461F", "style": "tactical"}, {"outcome": "refused"}),
    ],
)
def test_ai1150_refusals_quarantine_without_vision_or_obstacle_wait(
    pilot_factory, monkeypatch, action, result
):
    s, p, calls = setup_vision(pilot_factory, monkeypatch)
    sentinel = object()
    p.planning = sentinel
    attempt(p, result, action, turn=1)
    attempt(p, result, action, turn=2)
    assert p._diagnosing is None
    assert calls == []
    assert p.planning is sentinel
    assert p.quarantine.snapshot()["cooldowns"]
    assert p._visual_move({"nearby": [DOOR]}, [], lambda a: a) is None


def test_ai1150_obstacle_wait_only_offered_when_mover_is_ahead(pilot_factory, monkeypatch):
    s, p, calls = setup_vision(pilot_factory, monkeypatch)
    release = threading.Event()
    original = s.driver.planner._write

    def slow(*args, **kw):
        assert release.wait(3)
        return original(*args, **kw)

    s.driver.planner._write = slow
    try:
        attempt(p, STUCK, WALK, turn=1)
        attempt(p, STUCK, WALK, turn=2)
        assert p._diagnosing is not None and not p._diagnosing.done.is_set()

        # No mover ahead (and NPC behind her at yaw=0) -> no obstacle wait.
        behind = {
            "ref": "0000AAA9",
            "type": "NPC_",
            "name": "Bystander",
            "dist": 180.0,
            "pos": [0.0, -180.0, 0.0],
        }
        assert p._visual_move({"nearby": [DOOR, behind], "yaw_deg": 0.0}, [], lambda a: a) is None

        # Living NPC ahead in path -> obstacle wait offered.
        ahead = {
            "ref": "0000AAA8",
            "type": "NPC_",
            "name": "Traveler",
            "dist": 140.0,
            "pos": [0.0, 140.0, 0.0],
        }
        mv_npc = p._visual_move({"nearby": [DOOR, ahead], "yaw_deg": 0.0}, [], lambda a: a)
        assert mv_npc is not None and mv_npc.key == "observe"
        assert mv_npc.text == "Watch for changes at the obstacle"

        # Opening door nearby -> obstacle wait offered.
        opening = {**DOOR, "door_state": "opening"}
        mv_door = p._visual_move({"nearby": [opening], "yaw_deg": 0.0}, [], lambda a: a)
        assert mv_door is not None and mv_door.key == "observe"

        # Moving lift in transit -> obstacle wait offered.
        monkeypatch.setattr(p, "_lift_in_transit", lambda obs=None: {"lift": "0001", "dir": "up", "z": 10.0})
        mv_lift = p._visual_move({"nearby": [DOOR], "yaw_deg": 0.0}, [], lambda a: a)
        assert mv_lift is not None and mv_lift.key == "observe"
    finally:
        release.set()
    assert p._diagnosing.done.wait(3)


def test_quarantined_attack_in_sole_fast_duel_keeps_retreat_and_doors_instead_of_wait_500ms(pilot_factory):
    """batch1_knight_222 t=96: quarantined attack must not suppress retreat/doors or leave wait 500 ms."""
    s, p = pilot_factory(_Mind())
    now = 100.0
    p.quarantine = QuarantineLedger(clock=lambda: now)
    s.cur.update(cell_id="0009AB85", active_quests=[{"id": "DA02", "stage": 10}], hp=428.0, max_hp=428.0)
    chosen = {
        "ref": "00025644",
        "type": "NPC_",
        "name": "Boethia's Chosen",
        "dist": 204.0,
        "hostile": True,
    }
    portal = {
        "ref": "000A381A",
        "type": "DOOR",
        "name": "Portal",
        "leads_to": "Cyrodiil",
        "dist": 300.0,
    }
    attack = {"type": "attack", "ref": "00025644", "style": "tactical"}
    p.plan = pilot.Plan("Finish duel.", [pilot.Step(attack, "strike foe")], journal=p._journal())
    p.quarantine.fail("attack", "00025644", p._stage(), reason="stuck")
    seen = {
        "hp": 428.0,
        "max_hp": 428.0,
        "nearby": [chosen, portal],
        "situation": {"hostiles": [chosen], "options": []},
    }
    rows = p._moves(seen, lambda a: a)
    keys = [r.key for r in rows]
    assert "wait" not in keys
    assert any(r.action["type"] == "retreat" for r in rows)
    assert any(r.action["type"] == "go_to" and r.action.get("ref") == "000A381A" for r in rows)
    assert not any(r.action["type"] == "attack" for r in rows)
    assert p._wish is not None and "unreachable" in p._wish


def test_all_moves_quarantined_wakes_planner_immediately_and_stands_by_instead_of_wait_loop(
    pilot_factory, monkeypatch
):
    from vibqa.play import protocol as P

    gate = threading.Event()
    planner = life._Planner({"strategy": "Escape.", "steps": []})
    orig_plan = planner.plan

    def slow_plan(*args):
        assert gate.wait(3)
        return orig_plan(*args)

    planner.plan = slow_plan
    s, p = pilot_factory(_Mind("wait"), planner)
    now = 100.0
    p.quarantine = QuarantineLedger(clock=lambda: now)
    chosen = {
        "ref": "00025644",
        "type": "NPC_",
        "name": "Boethia's Chosen",
        "dist": 204.0,
        "hostile": True,
    }
    s.cur.update(
        cell_id="0009AB85",
        active_quests=[{"id": "DA02", "stage": 10}],
        hp=428.0,
        max_hp=428.0,
        nearby=[chosen],
    )
    p.plan = pilot.Plan(
        "Old plan.",
        [pilot.Step({"type": "attack", "ref": "00025644", "style": "tactical"}, "fight")],
        turn=10,
        journal=p._journal(),
    )
    p._plan_after = time.monotonic() + 60.0  # simulate PLAN_REST_S cooldown still active
    p._plan_failed = False
    p.quarantine.fail("attack", "00025644", p._stage(), reason="stuck")
    p.quarantine.fail("retreat", "00025644", p._stage(), reason="blocked")
    stood = []

    def fake_stand_by(*, until_unblocked=False):
        stood.append(until_unblocked)
        raise P.Overtaken("standing by for plan")

    monkeypatch.setattr(p, "_stand_by", fake_stand_by)
    monkeypatch.setattr(pilot.quest_spots, "waiting", lambda _s: [])
    seen = {
        "hp": 428.0,
        "max_hp": 428.0,
        "nearby": [chosen],
        "situation": {"hostiles": [chosen], "options": []},
    }
    try:
        reply1, _ = p.consult(seen, 11, "", nearby_refs={"00025644"})
        assert p.planning is not None
        assert reply1["action"] == {"type": "wait", "ms": 500.0}
        assert stood == []
        with pytest.raises(P.Overtaken, match="standing by"):
            p.consult(seen, 12, "", nearby_refs={"00025644"})
    finally:
        gate.set()
        if p.planning is not None and p.planning.done is not None:
            p.planning.done.wait(3)
    assert p.planning is not None
    assert stood == [True]


def test_ai1202_withdraw_via_skips_door_leading_back_to_enemies_just_left(pilot_factory):
    from types import SimpleNamespace

    from vibqa.play import duel, reach

    s, p = pilot_factory(_Mind())
    s.names_index = SimpleNamespace(load_doors={"000000D1", "000000D2"})
    s.world = SimpleNamespace(
        door_destination=lambda ref: "00000001" if "D1" in str(ref).upper() else "00000003",
        space_of=lambda cell: (0, int(str(cell), 16)),
    )

    def raw_foe(ref, x):
        return {
            "ref": ref,
            "base": "0x00000111",
            "ft": 36,
            "pos": [x, 0.0, 0.0],
            "hostile": 1,
            "dead": 0,
            "hp": 100.0,
        }

    # Leave 0x000000A2 behind in room 1 while 0x000000A1 follows into room 2.
    s.cur = {
        "mode": 1,
        "cell_id": "0x1",
        "cflags": 1,
        "pos": [0.0, 0.0, 0.0],
        "rot": [0.0, 0.0],
        "hp": 80.0,
        "possessions": {"max_hp": 300.0},
        "world_frame": 1000,
        "nearby": [raw_foe("0x000000A1", 300.0), raw_foe("0x000000A2", 600.0)],
    }
    reach.observe(s, s.cur)
    s.cur = {
        "mode": 1,
        "cell_id": "0x2",
        "cflags": 1,
        "pos": [0.0, 0.0, 0.0],
        "rot": [0.0, 0.0],
        "hp": 80.0,
        "possessions": {"max_hp": 300.0},
        "world_frame": 1100,
        "nearby": [raw_foe("0x000000A1", 200.0)],
    }
    reach.observe(s, s.cur)
    s.cur["world_frame"] = 1200

    foe_view = {"ref": "000000A1", "type": "CREA", "name": "Dread Zombie", "dist": 200.0, "hostile": True}
    door1 = {"ref": "000000D1", "type": "DOOR", "name": "Wood Door", "leads_to": "Vanua", "dist": 300.0}
    door2 = {"ref": "000000D2", "type": "DOOR", "name": "Stone Door", "leads_to": "Crypt", "dist": 400.0}
    opt_p2 = {
        "id": "withdraw_via_P2",
        "summary": "Leave through Crypt door",
        "action": {"type": "go_to", "ref": "000000D2", "past_enemies": True},
        "meta": {"spot_id": "P2", "spot_key": "door:000000D2"},
    }

    # 1. go_to withdraw_via_P1 back to room 1 is dropped without resurrecting door_000000D1.
    seen_go = {
        "hp": 80.0,
        "max_hp": 300.0,
        "nearby": [foe_view, door1, door2],
        "situation": {
            "hostiles": [foe_view],
            "options": [
                {
                    "id": "withdraw_via_P1",
                    "summary": "Leave through Vanua door",
                    "action": {"type": "go_to", "ref": "000000D1", "past_enemies": True},
                    "meta": {"spot_id": "P1", "spot_key": "door:000000D1"},
                },
                opt_p2,
            ],
        },
    }
    keys_go = [r.key for r in p._moves(seen_go, lambda a: a)]
    assert "withdraw_via_P1" not in keys_go
    assert not any(k.startswith("door_") and "000000D1" in k for k in keys_go)
    assert "withdraw_via_P2" in keys_go

    # 2. Crosshair activate withdraw_via_P1 (no ref in action) is also dropped.
    seen_act = {
        "hp": 80.0,
        "max_hp": 300.0,
        "target": {"ref": "000000D1", "type": "DOOR"},
        "nearby": [foe_view, door1, door2],
        "situation": {
            "hostiles": [foe_view],
            "options": [
                {
                    "id": "withdraw_via_P1",
                    "summary": "Leave through Vanua door under crosshair",
                    "action": {"type": "activate"},
                    "meta": {"spot_id": "P1", "spot_key": "door:000000D1"},
                },
                opt_p2,
            ],
        },
    }
    keys_act = [r.key for r in p._moves(seen_act, lambda a: a)]
    assert "withdraw_via_P1" not in keys_act
    assert "withdraw_via_P2" in keys_act

    # 3. After LEFT_THERE frames elapse, withdraw_via_P1 is offered again.
    s.cur["world_frame"] = 1100 + duel.LEFT_THERE
    keys_later = [r.key for r in p._moves(seen_go, lambda a: a)]
    assert "withdraw_via_P1" in keys_later
    assert "withdraw_via_P2" in keys_later
