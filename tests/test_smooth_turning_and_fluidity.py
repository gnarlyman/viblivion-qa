"""Tests for H-541 smooth turning, FlowTurnFile grace, FluidDecisionStatsCollector,
cancellable PlanJob, safe glide gating, onward survey reuse, and off-thread turns writer."""

from __future__ import annotations

import threading
import time
from types import SimpleNamespace

import pytest

from vibqa.play import onward
from vibqa.play import protocol as P
from vibqa.play import session as S
from vibqa.play.nav import motor, walker
from vibqa.rt_play import minds, pilot
from vibqa.rt_play.fluidity import FluidDecisionStatsCollector, extract_turn_metrics


def test_spread_smooth_exact_sums_across_angles_and_eases() -> None:
    for ease in (0.0, 0.25, 0.55, 1.0):
        for n in (1, 2, 4, 10, 21, 42):
            for total in (-1571, -785, -393, -101, -13, -1, 0, 1, 13, 101, 393, 785, 1571):
                parts = motor._spread_smooth(total, n, ease=ease)
                assert len(parts) == n
                assert sum(parts) == total


def test_walk_step_smooth_tiers_preserve_invariants() -> None:
    # Default (smooth=False) unchanged
    raw = motor.walk_step(1, 10.0)
    assert raw.frames == motor.STEP_FRAMES
    assert sum(1 for ln in raw.lines if "mouse_move" in ln) == 1

    # < 20 deg: spread across ALL 10 frames (AI-1263 swings window preserved, no frame-0 snap)
    tf_gentle = motor.walk_step(2, 12.0, smooth=True, grace=14)
    assert isinstance(tf_gentle, motor.FlowTurnFile)
    assert tf_gentle.frames == 10
    mm_g = [ln for ln in tf_gentle.lines if "mouse_move" in ln]
    assert len(mm_g) == 10
    assert sum(int(ln.split()[2]) for ln in mm_g) == P.look_counts(12.0, 0.0)[0]
    assert max(abs(int(ln.split()[2])) for ln in mm_g) <= 12
    assert "grace 14\n" not in tf_gentle.text()  # hold=True: no flow grace emitted
    tf_gentle_flow = motor.FlowTurnFile(
        seq=tf_gentle.seq, frames=tf_gentle.frames, stop_on_target=False, lines=tf_gentle.lines, hold=False
    )
    tf_gentle_flow.grace = 14
    assert "hold 0\ngrace 14\n" in tf_gentle_flow.text()

    # 20..45 deg: finish within ~4 frames (sideways arc error bounded)
    tf_bend = motor.walk_step(3, 35.0, smooth=True)
    assert tf_bend.frames == 10
    mm_b = [ln for ln in tf_bend.lines if "mouse_move" in ln]
    assert max(int(ln.split()[0]) for ln in mm_b) <= 3
    assert sum(int(ln.split()[2]) for ln in mm_b) == P.look_counts(35.0, 0.0)[0]
    assert "key_down 0x11" in tf_bend.text()

    # > 45 deg: turn in place with raised-cosine ease, zero forward key
    tf_turn = motor.walk_step(4, 120.0, smooth=True)
    assert "key_down 0x11" not in tf_turn.text()
    mm_t = [ln for ln in tf_turn.lines if "mouse_move" in ln]
    assert len(mm_t) >= 10
    assert sum(int(ln.split()[2]) for ln in mm_t) == P.look_counts(120.0, 0.0)[0]
    # Ease-in/ease-out: middle step >= edge step
    first_dx = abs(int(mm_t[0].split()[2]))
    mid_dx = abs(int(mm_t[len(mm_t) // 2].split()[2]))
    assert mid_dx >= first_dx


def test_open_book_and_close_step_untouched() -> None:
    book_obs = {"mode": 1, "target": {"form_type": 21, "ref": "00011111"}}
    activate = P.TurnFile(5, 10, False, ["0 key_down 0x39", "2 key_up 0x39"])
    flicked = P.open_book(activate, book_obs)
    assert flicked.lines[0] == "0 mouse_move 400 0"
    assert flicked.lines[1] == "3 mouse_move -400 0"

    cs = motor.close_step(6, 5.0, 40.0, run=True)
    assert cs.frames > 2
    assert not any("grace " in ln for ln in cs.text().splitlines())
    assert "carry " not in cs.text()


def test_walker_multi_segment_corner_lookahead() -> None:
    w = walker.Walker.__new__(walker.Walker)
    w.points = [[100.0, 0.0, 0.0], [250.0, 80.0, 0.0]]
    w.left_from = [0.0, 0.0, 0.0]
    w.strict = False
    w.exact = False
    w.indoors = False
    w.session = SimpleNamespace()
    w._tight = lambda _pos: False
    aim = w.aim({"pos": [60.0, 0.0, 0.0]}, w.points[-1])
    # Carrot advances past p0 onto p0->p1 instead of collapsing onto [100, 0, 0].
    assert aim[0] > 100.0
    assert aim[1] > 0.0


def test_extract_turn_metrics_and_fluid_collector() -> None:
    tf_lines = [f"{i} mouse_move 4 0" for i in range(10)]
    active, peak, net = extract_turn_metrics(tf_lines)
    assert (active, peak, net) == (10, 4, 40)

    t = [100.0]
    ds = FluidDecisionStatsCollector("s1", "rt-play", "m", clock=lambda: t[0])
    # Step with gap=8 bridged by grace=14 -> must NOT count as carry_drop!
    ds.on_step(
        phase="go_to", actor="skill", kind="walk", total_frames=18, gap_frames=8,
        had_carry=True, step_wall_ms=300.0,
        turn_frames_active=10, peak_turn_counts=4, net_yaw_counts=40, grace_frames=14,
    )
    # Reversed yaw step with gap=0
    ds.on_step(
        phase="go_to", actor="skill", kind="walk", total_frames=10, gap_frames=0,
        had_carry=True, step_wall_ms=167.0,
        turn_frames_active=10, peak_turn_counts=5, net_yaw_counts=-50, grace_frames=14,
    )
    # Moving think glide credit
    ds.on_step(
        phase="think", actor="harness", kind="wait", total_frames=6, gap_frames=0,
        had_carry=True, step_wall_ms=100.0, glide_frames=6,
    )
    snap = ds.snapshot()
    assert snap["window_60s"]["loop"]["carry_drops"] == 0
    assert snap["window_60s"]["loop"]["think_frames"] == 0
    fl = snap["fluidity"]["window_60s"]
    assert fl["zero_gap_steps"] == 2
    assert fl["smooth_turn_pct"] == 100.0
    assert fl["yaw_sign_flips"] == 1
    assert fl["glide_think_s"] == pytest.approx(0.1, abs=0.01)

    # Planner ready timestamp freezes planner_wait_ms before _take_plan runs
    ds.on_planner_event("request", epoch=1, reason="test")
    t[0] += 5.0
    ds.on_planner_ready()
    t[0] += 10.0
    assert ds.snapshot()["live"]["planner_wait_ms"] == pytest.approx(5000.0, abs=1.0)
    ds.on_planner_event("done", epoch=1, latency_ms=5000.0, queue_wait_ms=120.0)
    assert ds.snapshot()["live"]["planner_wait_ms"] == 0.0
    assert ds.snapshot()["window_60s"]["layers"]["planner"]["queue_wait_p50_ms"] == pytest.approx(120.0)


def test_plan_job_cancel_sets_event_and_skips_mock_kwargs() -> None:
    seen_cancel = threading.Event()
    called_args = []

    class MockLegacyPlanner:
        def plan(self, goal, recent, strategy, about, turn):
            called_args.append((goal, turn))
            return minds.Decision(reply={"strategy": "s", "steps": []}, error=None)

    class CancelAwarePlanner:
        supports_cancel = True

        def plan(self, goal, recent, strategy, about, turn, *, cancel=None):
            assert callable(cancel)
            if cancel():
                seen_cancel.set()
            return minds.Decision(reply=None, error="cancelled")

    # Legacy 5-arg mock works without TypeError
    job_legacy = pilot.PlanJob(MockLegacyPlanner(), [], "", {}, 1)
    req_legacy = pilot.PlannerRequest(1, pilot.WorldSnapshot.from_obs({}), goal="g", context=job_legacy)
    try:
        pilot._plan(req_legacy)
    except ValueError:
        pass
    assert called_args == [("g", 1)]

    # Cancel-aware planner receives cancel callable
    job_c = pilot.PlanJob(CancelAwarePlanner(), [], "", {}, 2)
    job_c.cancel_event.set()
    req_c = pilot.PlannerRequest(2, pilot.WorldSnapshot.from_obs({}), goal="g", context=job_c)
    try:
        pilot._plan(req_c)
    except ValueError:
        pass
    assert seen_cancel.is_set()


def test_session_off_thread_turn_writer_flushes_cleanly() -> None:
    s = object.__new__(S.PlaySession)
    written: list[int] = []
    lock = threading.Lock()

    class FakeChapters:
        def append(self, stream: str, row: dict) -> None:
            assert stream == "turns"
            time.sleep(0.005)
            with lock:
                written.append(row["turn"])

    s._chapters = FakeChapters()
    s._chapter_error = None
    s._turn_io_q = None
    s._turn_io_thread = None
    s._turn_io_err = None
    s.trail = None
    s.new_game = False
    s.tally = None
    s.flows = lambda: True

    for i in range(10):
        s._append_turn({"turn": i})
    s._flush_turn_writer()
    s._stop_turn_writer()
    assert written == list(range(10))


def test_onward_reuses_matching_survey_only_when_same_cell_and_query(monkeypatch: pytest.MonkeyPatch) -> None:
    plan = {
        "next": "through",
        "door": "00001001",
        "cells": ["00000001"],
        "floors": [],
        "passed": [],
        "beyond": True,
        "then": None,
        "foot": {},
        "quest": None,
        "steps": 0,
        "hp": 100.0,
        "warned": False,
        "at": [0.0, 0.0, 0.0],
        "to": {"query": "Sundercliff", "type": "CELL", "cell": "00000099"},
    }
    monkeypatch.setattr(onward, "onward_state", lambda _s: SimpleNamespace(plan=plan, crouched=False))
    monkeypatch.setattr(onward.trip, "_quest", lambda _o: None)
    monkeypatch.setattr(onward, "_both_sides", lambda _s, _d: ["00001001"])
    monkeypatch.setattr(onward, "_drawn", lambda *_a: None)
    monkeypatch.setattr(onward, "is_here", lambda *_a: False)
    monkeypatch.setattr(onward, "told", SimpleNamespace(refused_doors=lambda _s: ()))
    monkeypatch.setattr(onward, "prospects", SimpleNamespace(hopeless=lambda _s: {}))
    monkeypatch.setattr(onward, "revisits", SimpleNamespace(in_vain=lambda *_a: False))
    monkeypatch.setattr(onward, "_unseen", lambda *_a: None)
    monkeypatch.setattr(onward, "_leads_back", lambda *_a: False)
    monkeypatch.setattr(onward, "_door", lambda _s, h: h.get("ref"))
    monkeypatch.setattr(onward, "_found", lambda surv, *_a: 0 if surv else None)
    monkeypatch.setattr(onward, "_is_in", lambda *_a: False)
    monkeypatch.setattr(onward, "_kept", lambda h: h)

    hit = {"ref": "00002002", "name": "Next Door", "getting_there": ["00002002"]}
    sess = SimpleNamespace(
        survey=[hit],
        survey_cell="00000002",
        survey_query="Sundercliff",
        world=SimpleNamespace(same_space=lambda a, b: False),
        progress=SimpleNamespace(alert=None),
    )
    obs = {
        "cell_id": "00000002",
        "pos": [100.0, 0.0, 0.0],
        "mode": 1,
        "hp": 100.0,
        "possessions": {"max_hp": 100.0},
    }
    seen_ok = {"mode": "game", "survey": [hit]}
    res = onward._goes_on(sess, obs, plan, seen_ok)
    assert res is not None and res["action"]["type"] == "travel" and res["action"]["option"] == 0

    # Different cell -> must fall back to explicit survey (_look)
    plan2 = {
        **plan,
        "cells": ["00000001"],
        "passed": [],
        "next": "through",
        "to": {"query": "Sundercliff", "type": "CELL", "cell": "00000099"},
    }
    monkeypatch.setattr(onward, "onward_state", lambda _s: SimpleNamespace(plan=plan2, crouched=False))
    sess.survey_cell = "00000001"
    res2 = onward._goes_on(sess, obs, plan2, seen_ok)
    assert res2 is not None and res2["action"]["type"] == "survey"


def test_run_go_to_resets_cut_walk_clear_ahead_on_arrival() -> None:
    s = object.__new__(S.PlaySession)
    s.cur = {"mode": 1, "pos": [0.0, 0.0, 0.0]}
    s.turn_index = 0
    s.attempt = 0
    s.opt = SimpleNamespace(real_time=True)
    s._running = False
    s.turns = []
    s.cell_counter = None
    s._latest_frame = lambda: None
    s.stand_still = lambda: None
    s._cut_walk_clear_ahead = 350.0

    def walk_arrive() -> dict:
        return {"outcome": "arrived"}

    s._run_go_to(
        {"type": "go_to", "ref": "00012345"}, actor="model", decision={}, model_obs={}, fn=walk_arrive
    )
    assert s._cut_walk_clear_ahead == 0.0

    def walk_cut_short() -> dict:
        s._cut_walk_clear_ahead = 280.0
        return {"outcome": "quest_moved_on"}

    s._run_go_to(
        {"type": "travel", "option": 0}, actor="model", decision={}, model_obs={}, fn=walk_cut_short
    )
    assert s._cut_walk_clear_ahead == 280.0

    def walk_budget_does_not_glide() -> dict:
        s._cut_walk_clear_ahead = 280.0
        return {"outcome": "walk_budget"}

    s._run_go_to(
        {"type": "travel", "option": 0}, actor="model", decision={}, model_obs={},
        fn=walk_budget_does_not_glide,
    )
    assert s._cut_walk_clear_ahead == 0.0

    def walk_timeout_does_not_glide() -> dict:
        s._cut_walk_clear_ahead = 280.0
        return {"outcome": "timeout"}

    s._run_go_to(
        {"type": "go_to", "ref": "00012345"}, actor="model", decision={}, model_obs={},
        fn=walk_timeout_does_not_glide,
    )
    assert s._cut_walk_clear_ahead == 0.0


def test_flow_turn_file_survives_dataclasses_replace_and_close_step_deducts_carry() -> None:
    from dataclasses import replace

    tf = motor.walk_step(10, 8.0, smooth=True, grace=14)
    assert isinstance(tf, motor.FlowTurnFile)
    tf_flow = replace(tf, hold=False, shot=False)
    assert tf_flow.grace == 14
    assert "hold 0\ngrace 14\n" in tf_flow.text()

    # If carry is stripped (e.g. by lava/edges), grace must be omitted.
    tf_no_carry = replace(tf_flow, lines=["0 mouse_move 2 0"])
    assert "grace " not in tf_no_carry.text()

    # close_step(run=True) emits deduct_carry 1 when flow mode is active.
    cs = motor.close_step(11, 2.0, 40.0, run=True)
    assert isinstance(cs, motor.FlowTurnFile)
    cs_flow = replace(cs, hold=False, shot=False)
    assert "hold 0\ndeduct_carry 1\n" in cs_flow.text()


def test_edges_mind_returns_trimmed_turn_and_records_seq(monkeypatch: pytest.MonkeyPatch) -> None:
    from vibqa.play import edges

    tf = P.TurnFile(5, 10, False, ["0 key_down 0x11", "9 key_up 0x11", "0 key_down 0x2A", "9 key_up 0x2A"])
    monkeypatch.setattr(edges, "_judge", lambda *_a: (lambda keys, _reach: 0x11 in keys))
    logged: list[tuple[str, dict]] = []
    sess = SimpleNamespace(seq=42, _append=lambda name, row: logged.append((name, row)))
    obs = {"cell_id": "00000001", "pos": [0.0, 0.0, 0.0], "rot": [0.0, 0.0]}
    out = edges.mind(sess, obs, tf, kind="walk")
    assert out is not None
    assert edges.last_intervened_seq(sess) == 42
    assert sess._edge_stop == 42
    assert "key_down 0x11" not in out.text()
    assert logged and logged[0][0] == "edges.jsonl"


def test_blades_about_suppresses_extra_grace_and_glide(monkeypatch: pytest.MonkeyPatch) -> None:
    # 1) Falling blade hazard (not returned by swings.look) within swings.NEAR triggers blades_about.
    sess = SimpleNamespace(
        seq=10,
        world=SimpleNamespace(hazards={"0000B1AD": {"swings": True, "name": "ARTrapBridgeBlade01"}}),
        cur={
            "mode": 1,
            "pos": [0.0, 0.0, 0.0],
            "hp": 100.0,
            "max_hp": 100.0,
            "world_frame": 100,
            "nearby": [{"ref": "0x0000B1AD", "pos": [0.0, 400.0, 100.0]}],
        },
        _cut_walk_clear_ahead=350.0,
        _last_step_carried_run=True,
    )
    monkeypatch.setattr(walker.swings, "look", lambda *_a: [])
    assert walker.blades_about(sess, sess.cur) is True
    far_obs = {**sess.cur, "nearby": [{"ref": "0x0000B1AD", "pos": [0.0, 900.0, 0.0]}]}
    assert walker.blades_about(sess, far_obs) is False

    # 2) RtPilot._stance(glide=True) refuses to glide when a blade is within swings.NEAR.
    p = object.__new__(pilot.RtPilot)
    p.session = sess
    tf = p._stance(glide=True)
    assert "0 key_down 0x11" not in tf.lines

    # 3) Swinging blade returned by swings.look also blocks glide.
    monkeypatch.setattr(walker.swings, "look", lambda *_a: [object()])
    assert walker.blades_about(sess, {**sess.cur, "nearby": []}) is True
    assert "0 key_down 0x11" not in p._stance(glide=True).lines

    # 4) Clear area allows glide again.
    monkeypatch.setattr(walker.swings, "look", lambda *_a: [])
    sess.cur["nearby"] = []
    assert walker.blades_about(sess, sess.cur) is False
    assert "0 key_down 0x11" in p._stance(glide=True).lines

    # 5) Walker._pace caps grace <= 6 and clears _cut_walk_clear_ahead near a blade.
    seen_grace: list[int] = []
    w = walker.Walker.__new__(walker.Walker)
    w.session = sess
    w.points = [[0.0, 350.0, 0.0]]
    w.left_from = [0.0, 0.0, 0.0]
    w.strict = w.exact = w.indoors = w.aloft = False
    w.ref = None
    w.gains = []
    w._tight = lambda _pos: False
    w._lets_go = lambda _obs: False
    w.pitch = lambda *_a: 0.0
    sess.cur["nearby"] = [{"ref": "0x0000B1AD", "pos": [0.0, 400.0, 100.0]}]
    monkeypatch.setattr(walker.swings, "pause", lambda *_a: None)
    monkeypatch.setattr(walker.swings, "halt", lambda *_a: None)
    monkeypatch.setattr(walker.climb, "step_ahead", lambda *_a: False)
    monkeypatch.setattr(walker.leaps, "along", lambda _s, _o, tf, _w: tf)
    def _fake_walk(seq, _turn, _pitch, **kw):
        seen_grace.append(kw.get("grace", 0))
        return P.TurnFile(seq, 10, False, [])

    monkeypatch.setattr(walker, "walk_step", _fake_walk)
    w.step = lambda _tf, _k: {"mode": 1, "pos": [0.0, 60.0, 0.0]}
    w._pace(sess.cur, [0.0, 350.0, 0.0], 0.0)
    assert seen_grace == [0]
    assert sess._cut_walk_clear_ahead == 0.0


def test_fluid_collector_second_rollover_and_decision_grace() -> None:
    # Advance clock across an integer-second boundary between super().on_step() and subclass follow-up.
    ticks = iter([100.99, 101.01, 101.01, 101.01])
    ds = FluidDecisionStatsCollector("s-roll", "rt-play", "m", clock=lambda: next(ticks, 101.01))
    ds.on_step(
        phase="go_to", actor="skill", kind="walk", total_frames=18, gap_frames=8,
        had_carry=True, step_wall_ms=300.0, grace_frames=14,
    )
    snap = ds.snapshot()
    assert snap["window_60s"]["loop"]["carry_drops"] == 0
    assert snap["session"]["loop"]["carry_drops"] == 0

    # on_decision respects effective grace (gap=8 < grace=14 -> NOT dropped)
    ds.on_decision(turn=1, layer="decision", action={"type": "wait"}, gap_frames=8)
    assert snap["recent_decisions"] == []
    assert ds.snapshot()["recent_decisions"][-1]["carry_dropped"] is False
    # gap=14 >= grace=14 -> dropped
    ds.on_decision(turn=2, layer="decision", action={"type": "wait"}, gap_frames=14)
    assert ds.snapshot()["recent_decisions"][-1]["carry_dropped"] is True


def test_ai_1269_spell_unlock_all_sites(monkeypatch: pytest.MonkeyPatch) -> None:
    from vibqa.rt_play import moves

    spell = SimpleNamespace(name="Minor Latch Crack", scroll=False)
    picks = [0]
    monkeypatch.setattr(onward.locks, "picks_carried", lambda _s: picks[0])
    monkeypatch.setattr(onward.locks, "opener", lambda _s, lvl: spell if lvl == "Very Easy" else None)

    seen_locked = {"target": {"ref": "0002BA0B", "lock_prompt": "Very Easy"}}
    assert onward._open_lock_action(SimpleNamespace(), seen_locked) == {
        "type": "cast", "item": "Minor Latch Crack"
    }
    picks[0] = 3
    assert onward._open_lock_action(SimpleNamespace(), seen_locked) == {"type": "activate"}

    # Site 1: onward.py locked_door branch (no key, may_pick=True)
    picks[0] = 0
    plan1 = {
        "next": "walk", "door": "0002BA0B", "cells": ["00000001"], "floors": [], "passed": [],
        "beyond": True, "then": None, "foot": {}, "quest": None, "steps": 0, "hp": 100.0,
        "warned": False, "at": [0.0, 0.0, 0.0], "to": {"query": "Guard"}, "asked": {"type": "travel"},
    }
    monkeypatch.setattr(onward, "onward_state", lambda _s: SimpleNamespace(plan=plan1, crouched=False))
    monkeypatch.setattr(onward.trip, "_quest", lambda _o: None)
    monkeypatch.setattr(onward.locks, "to_fetch", lambda *_a: None)
    monkeypatch.setattr(onward.skills, "key_held", lambda *_a: None)
    monkeypatch.setattr(onward, "_may_pick", lambda *_a: True)
    obs = {
        "cell_id": "00000001", "pos": [0.0, 0.0, 0.0], "mode": 1, "hp": 100.0,
        "target": {"ref": "0002BA0B"},
    }
    seen1 = {
        **seen_locked,
        "mode": "game",
        "last": {"result": {"outcome": "locked_door", "blocked_by": "0002BA0B"}},
    }
    sess = SimpleNamespace(cur=obs)
    res1 = onward._goes_on(sess, obs, plan1, seen1)
    assert res1 is not None and res1["action"] == {"type": "cast", "item": "Minor Latch Crack"}

    # Site 2: onward.py arrived-at-locked-door branch (`not _free`)
    plan2 = {**plan1, "next": "walk", "door": "0002BA0B", "tried": None}
    monkeypatch.setattr(onward, "onward_state", lambda _s: SimpleNamespace(plan=plan2, crouched=False))
    monkeypatch.setattr(onward.skills, "_target_ref", lambda _o: "0002BA0B")
    monkeypatch.setattr(onward.vision, "stand_in", lambda *_a: None)
    monkeypatch.setattr(onward.told, "refusal", lambda _s: None)
    monkeypatch.setattr(onward, "_only_watched", lambda *_a: False)
    monkeypatch.setattr(onward, "_free", lambda *_a: False)
    seen2 = {**seen_locked, "mode": "game", "last": {"result": {"outcome": "arrived"}}}
    res2 = onward._goes_on(sess, obs, plan2, seen2)
    assert res2 is not None and res2["action"] == {"type": "cast", "item": "Minor Latch Crack"}

    # Site 3: onward._hide branch (crouched at locked door)
    plan3 = {**plan1, "next": "hide", "door": "0002BA0B", "hid": 1}
    monkeypatch.setattr(onward.alignment, "watcher", lambda _s: None)
    monkeypatch.setattr(onward.skills, "locked_target", lambda _o: "0002BA0B")
    res3 = onward._hide(sess, {**obs, "body": {"sneaking": 1}}, seen_locked, plan3)
    assert res3 is not None and res3["action"] == {"type": "cast", "item": "Minor Latch Crack"}

    # Site 4: rt_play.moves.listed ("Pick the lock of ...") via lock_action and lock_note fallback
    seen_mv = {
        "mode": "game",
        "target": {
            "ref": "0002BA0B",
            "name": "Door",
            "lock_prompt": "Very Easy",
            "lock_note": 'Your spell "Minor Latch Crack" opens it at once: cast with that name as item.',
        },
        "situation": {
            "options": [
                {"id": "activate_target", "summary": "Open Door", "action": {"type": "activate"}}
            ]
        },
    }
    listed_fallback = moves.listed(seen_mv)
    act_rows = [m for m in listed_fallback if m.key == "activate_target"]
    assert act_rows and act_rows[0].action == {"type": "cast", "item": "Minor Latch Crack"}
    listed_explicit = moves.listed(seen_mv, lock_action={"type": "cast", "item": "Open Sesame"})
    assert [m for m in listed_explicit if m.key == "activate_target"][0].action == {
        "type": "cast", "item": "Open Sesame"
    }
    # When lock_note mentions Auto Attempt (picks carried), keep {"type": "activate"}
    seen_picks = {
        **seen_mv,
        "target": {
            **seen_mv["target"],
            "lock_note": (
                'Your spell "Minor Latch Crack" opens it at once: cast with that name as item, '
                "or Auto Attempt, which then uses it."
            ),
        },
    }
    listed_picks = moves.listed(seen_picks)
    assert [m for m in listed_picks if m.key == "activate_target"][0].action == {"type": "activate"}


def test_a_hurried_turn_takes_no_longer_than_the_mouse_needs() -> None:
    # Three smooth corners of 20 frames each let Bat of Vitharn finish his spell on Brienne.
    hurried = motor.walk_step(5, 84.0, frames=1, hurry=True)
    smooth = motor.walk_step(5, 84.0, smooth=True)
    assert hurried.frames <= 9 < 16 <= smooth.frames
    assert any("key_down" in line for line in hurried.lines)  # and she runs on through the bend
    assert not any("key_down" in line for line in motor.walk_step(5, 170.0, frames=1, hurry=True).lines)


def test_walker_smooth_turns_when_midair_tight_slow_submerged_or_edge_recent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(walker.swings, "pause", lambda *_a: None)
    monkeypatch.setattr(walker.swings, "halt", lambda *_a: None)
    monkeypatch.setattr(walker.swings, "look", lambda *_a: [])
    monkeypatch.setattr(walker.climb, "step_ahead", lambda *_a: False)
    monkeypatch.setattr(walker.leaps, "along", lambda _s, _o, tf, _w: tf)

    def run_case(*, aloft=False, tight=False, dist_pt=350.0, turn=12.0, subm=False, edge_recent=False):
        sent: list[P.TurnFile] = []
        sess = SimpleNamespace(
            seq=10,
            world=SimpleNamespace(hazards={}),
            _edge_stop=9 if edge_recent else -99,
            _cut_walk_clear_ahead=0.0,
        )
        w = walker.Walker.__new__(walker.Walker)
        w.session = sess
        w.points = [[0.0, dist_pt, 0.0]]
        w.left_from = [0.0, 0.0, 0.0]
        w.strict = w.exact = w.indoors = False
        w.aloft = aloft
        w.ref = None
        w.gains = []
        w._tight = lambda _pos: tight
        w._lets_go = lambda _obs: False
        w.pitch = lambda *_a: 0.0
        w.step = lambda tf, _k: (sent.append(tf) or {"mode": 1, "pos": [0.0, 60.0, 0.0]})
        obs = {
            "mode": 1,
            "pos": [0.0, 0.0, 0.0],
            "body": {"underwater": int(subm), "submerged": int(subm)},
            "nearby": [],
        }
        w._pace(obs, [0.0, dist_pt, 0.0], turn)
        assert len(sent) == 1
        return sent[0], sess

    # Midair (jumping / slight fall): all 10 frames spread, grace=0, no glide credit
    tf_air, s_air = run_case(aloft=True, turn=12.0)
    mm_air = [ln for ln in tf_air.lines if "mouse_move" in ln]
    assert len(mm_air) == 10
    assert max(abs(int(ln.split()[2])) for ln in mm_air) <= 15
    assert "grace " not in tf_air.text()
    assert s_air._cut_walk_clear_ahead == 0.0

    # Midair 38 deg: spread over >= 6 frames
    tf_air38, _ = run_case(aloft=True, turn=38.0)
    assert len([ln for ln in tf_air38.lines if "mouse_move" in ln]) >= 6

    # Tight corridor 12 deg & >45 deg turn-in-place
    tf_tight, s_tight = run_case(tight=True, turn=12.0)
    assert 3 <= len([ln for ln in tf_tight.lines if "mouse_move" in ln]) <= 4
    assert s_tight._cut_walk_clear_ahead == 0.0
    tf_tight_big, _ = run_case(tight=True, turn=90.0)
    assert len([ln for ln in tf_tight_big.lines if "mouse_move" in ln]) >= 10
    assert "key_down 0x11" not in tf_tight_big.text()

    # Slow approach (tight <= 105u, run=False)
    tf_slow, s_slow = run_case(tight=True, dist_pt=80.0, turn=12.0)
    assert len([ln for ln in tf_slow.lines if "mouse_move" in ln]) >= 3
    assert "key_down 0x2A" not in tf_slow.text()
    assert s_slow._cut_walk_clear_ahead == 0.0

    # Submerged & post-edge
    tf_sub, s_sub = run_case(subm=True, turn=12.0)
    assert len([ln for ln in tf_sub.lines if "mouse_move" in ln]) == 10
    assert s_sub._cut_walk_clear_ahead == 0.0
    tf_edge, s_edge = run_case(edge_recent=True, turn=12.0)
    assert 3 <= len([ln for ln in tf_edge.lines if "mouse_move" in ln]) <= 4
    assert s_edge._cut_walk_clear_ahead == 0.0


def test_edges_last_intervened_seq_scoped_to_world_memory(monkeypatch: pytest.MonkeyPatch) -> None:
    from vibqa.play import edges
    from vibqa.play.state.memory import world_memory

    tf = P.TurnFile(5, 10, False, ["0 key_down 0x11", "9 key_up 0x11"])
    monkeypatch.setattr(edges, "_judge", lambda *_a: (lambda keys, _reach: 0x11 in keys))
    s1 = SimpleNamespace(seq=120)
    s2 = SimpleNamespace(seq=1)
    obs = {"cell_id": "00000001", "pos": [0.0, 0.0, 0.0], "rot": [0.0, 0.0]}
    edges.mind(s1, obs, tf, kind="walk")
    assert edges.last_intervened_seq(s1) == 120
    assert edges.last_intervened_seq(s2) == -99

    # Preserved when edge_backs evicts >200 entries
    mem = world_memory(s1)
    for k in range(205):
        mem.edge_backs[(0, 0, k, 0, 0, 0, 0, 0)] = True
    fake_floors = SimpleNamespace(x0=0, y0=0, way=lambda *_a: None)
    edges._back_up(s1, fake_floors, [1.0, 2.0, 3.0], [4.0, 5.0, 6.0])
    assert edges.last_intervened_seq(s1) == 120


def test_climb_hop_and_land_smooth_mouse_moves(monkeypatch: pytest.MonkeyPatch) -> None:
    from vibqa.play import climb

    sent: list[P.TurnFile] = []
    sess = SimpleNamespace(
        seq=3,
        cur={"mode": 1, "pos": [0.0, 0.0, 0.0], "rot": [0.0, 0.0, 0.0], "body": {"support": 0}},
    )
    sess.step = lambda tf, _k: (sent.append(tf) or sess.cur)

    hop = climb._hop(sess, sess.cur, [200.0, 0.0, 60.0], 0, None)
    mm_hop = [ln for ln in hop.lines if "mouse_move" in ln]
    assert len(mm_hop) >= 4
    assert sum(int(ln.split()[2]) for ln in mm_hop) == P.look_counts(90.0, 0.0)[0]

    monkeypatch.setattr(climb, "LANDS", 1)
    climb._land(sess, [100.0, 400.0, 0.0], {"steps": 0, "frames": 0})
    assert len(sent) == 1
    mm_land = [ln for ln in sent[0].lines if "mouse_move" in ln]
    assert len(mm_land) >= 4


def test_duel_mouse_lines_spreads_tracking_without_lengthening_tick() -> None:
    from vibqa.play import duel

    dx, dy = P.look_counts(18.0, 4.0)
    ml, n = duel._duel_mouse_lines(dx, dy, duel.TICK, urgent=False)
    assert n == 2 and len(ml) == 4
    assert sum(int(ln.split()[2]) for ln in ml) == dx
    assert sum(int(ln.split()[3]) for ln in ml) == dy

    ml_u, n_u = duel._duel_mouse_lines(dx, dy, duel.TICK, urgent=True)
    assert n_u == 2 and len(ml_u) == 2
    assert sum(int(ln.split()[2]) for ln in ml_u) == dx

    dx_far, dy_far = P.look_counts(45.0, 0.0)
    ml_f, n_f = duel._duel_mouse_lines(dx_far, dy_far, duel.FAR_TICK)
    assert n_f == 4 and len(ml_f) == 6
    assert sum(int(ln.split()[2]) for ln in ml_f) == dx_far

    # Zero delta stays empty with min_n=1
    assert duel._duel_mouse_lines(0, 0, duel.TICK) == ([], 1)
