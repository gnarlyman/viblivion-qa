"""Tests for multi-verb ChurnDetector, QuarantineLedger drain, and throttled Lead alerts."""

from __future__ import annotations

import json
import threading
from pathlib import Path

from PIL import Image

from tests import test_rt_play_life as life
from tests.test_rt_play_life import _Mind
from vibqa.ops.store import OpsStore
from vibqa.play.results import ActionCause, ActionResult, ActionStatus, StateDelta
from vibqa.play.soak import ChurnDetector, QuarantineLedger, StuckLoopAlert, notify_play_incident
from vibqa.rt_play import minds, moves

pilot_factory = life.flying


def _attempt(p, result, action, turn=1):
    move = moves.Move("plan_1", "Step", action, "plan")
    p._go({}, turn, "", move, minds.Choice("plan_1"), "obvious")
    p._hear({"last": {"action": action["type"], "result": result}})
    p._judge(turn)


def _obs(cell="0x01002277", *, nearby=(), items=None):
    data = {"cell_id": cell, "nearby": list(nearby)}
    if items is not None:
        data["possessions"] = {"items_complete": True, "items": items}
    return data


def _result(status=ActionStatus.DONE, outcome="searched", *, goal_met=None, effect=StateDelta()):
    return ActionResult(status, ActionCause.NONE, effect=effect, goal_met=goal_met,
                        detail={"outcome": outcome})


def test_churn_detector_catches_multiverb_loop_and_ignores_one_turn_door_pop():
    det = ChurnDetector()
    base_obs = _obs("0x01002277", items=[{"id": "0x01000EDF", "count": 1}])
    sequence = [
        ("survey", "Priory Basement", _result(outcome="searched")),
        ("travel", "01002281", _result(ActionStatus.FAILED, "timeout")),
        ("go_to", "01002281", _result(ActionStatus.FAILED, "timeout")),
        ("survey", "Floor", _result(outcome="searched")),
        ("survey", "Crest", _result(outcome="searched")),
        ("survey", "Seal", _result(outcome="searched")),
        ("survey", "activator", _result(outcome="searched")),
        ("go_to", "01002281", _result(ActionStatus.FAILED, "no_safe_route")),
        ("travel", "Cuirass", _result(ActionStatus.FAILED, "timeout")),
    ]
    alert = None
    for i in range(18):
        kind, target, res = sequence[i % len(sequence)]
        # Pop outside to Tamriel on turn 8 and step right back in on turn 9.
        cell = "0x0003C000" if i == 8 else "0x01002277"
        out = det.observe(
            turn=i,
            kind=kind,
            target=target,
            result=res,
            obs=_obs(cell, items=[{"id": "0x01000EDF", "count": 1}]),
            quest_stage_hash="q1",
            place="Priory of the Nine",
            frame_path=f"frames/t{i:04d}.png",
        )
        if i < 17:
            assert out is None
        else:
            alert = out
    assert alert is not None
    assert alert.anchor_cell == "0x01002277"
    assert alert.start_frame == "frames/t0000.png"
    assert alert.dry_turns == 18
    assert alert.fail_turns >= 4
    assert alert.survey_turns >= 6
    assert alert.dedupe_key.startswith("churn:0x01002277:q1:")
    # Alert fires once per dry window until progress resets it.
    assert det.observe(
        turn=18, kind="survey", target="More", result=_result(outcome="searched"),
        obs=base_obs, quest_stage_hash="q1",
    ) is None


def test_churn_detector_resets_on_real_progress_but_not_wear_or_repair():
    det = ChurnDetector(dry_threshold=6, min_failures=2, min_surveys=2)
    items_v1 = [{"id": "0x00012345", "count": 1}]
    items_v2 = [{"id": "0x00012345", "count": 1}, {"id": "0x00067890", "count": 1}]

    for i in range(4):
        det.observe(
            turn=i, kind="survey", target="x", result=_result(outcome="searched"),
            obs=_obs(items=items_v1), quest_stage_hash="q1",
        )
    assert det.dry_turns == 4

    # Wear/repair shuffle must not clear dry_turns even if item count appears higher.
    det.observe(
        turn=4, kind="wear", target="Ring",
        result=_result(outcome="worn", effect=StateDelta(items={"0x00099999": 1})),
        obs=_obs(items=items_v2), quest_stage_hash="q1",
    )
    assert det.dry_turns == 5

    det.observe(
        turn=5, kind="repair", target="Hammer",
        result=_result(outcome="complete", effect=StateDelta(items={"0x00088888": 1})),
        obs=_obs(items=[*items_v2, {"id": "0x00088888", "count": 1}]), quest_stage_hash="q1",
    )
    assert det.dry_turns == 6

    # Quest stage change resets.
    assert det.observe(
        turn=6, kind="listen", target="", result=_result(outcome="done"),
        obs=_obs(items=items_v2), quest_stage_hash="q2",
    ) is None
    assert det.dry_turns == 0

    # Hostile kill resets.
    det.observe(
        turn=7, kind="survey", target="a", result=_result(outcome="searched"),
        obs=_obs(nearby=[{"ref": "0xFF001111", "hostile": True, "dead": False}]),
        quest_stage_hash="q2",
    )
    assert det.dry_turns == 1
    det.observe(
        turn=8, kind="attack", target="0xFF001111", result=_result(outcome="killed"),
        obs=_obs(nearby=[{"ref": "0xFF001111", "hostile": True, "dead": True}]),
        quest_stage_hash="q2",
    )
    assert det.dry_turns == 0

    # Genuine item pickup resets.
    det.observe(
        turn=9, kind="survey", target="a", result=_result(outcome="searched"),
        obs=_obs(items=[*items_v2, {"id": "0x00088888", "count": 1}]), quest_stage_hash="q2",
    )
    assert det.dry_turns == 1
    det.observe(
        turn=10, kind="loot", target="Chest",
        result=_result(outcome="done", effect=StateDelta(items={"0x000AAAAA": 1})),
        obs=_obs(items=[*items_v2, {"id": "0x00088888", "count": 1}, {"id": "0x000AAAAA", "count": 1}]),
        quest_stage_hash="q2",
    )
    assert det.dry_turns == 0

    # Sustained 3-turn stay in a new cell resets.
    for offset, expected in ((1, 1), (2, 2), (3, 0)):
        det.observe(
            turn=10 + offset, kind="survey", target="room", result=_result(outcome="searched"),
            obs=_obs("0x01001A82"), quest_stage_hash="q2",
        )
        assert det.dry_turns == expected


def test_stuck_loop_alert_submits_and_dedupes_in_ops_store(tmp_path):
    store = OpsStore(tmp_path / "db" / "ops.sqlite")
    alert = StuckLoopAlert(
        turn=17,
        anchor_cell="0x01002277",
        place="Priory of the Nine",
        quest_stage_hash="abc123",
        dry_turns=18,
        fail_turns=6,
        survey_turns=8,
        top_actions=(("go_to:01002281->timeout", 2), ("survey:Floor->searched", 2)),
        start_frame="frames/t0000.png",
    )
    first = alert.submit(store, session_id="batch1_knight_129", build_id=407, evidence_path="E:/s")
    second = alert.submit(store, session_id="batch1_knight_130", build_id=407, evidence_path="E:/s2")
    assert first["id"] == second["id"]
    assert first["source"] == "play.churn"
    assert first["kind"] == "stuck_loop"
    assert second["hit_count"] == 2


def test_notify_play_incident_dedupe_cooldown_env_and_errors(tmp_path, monkeypatch):
    ops_db = tmp_path / "db" / "ops.sqlite"
    ops_db.parent.mkdir(parents=True)
    sent = []

    def ok_send(**kw):
        sent.append(kw)

    monkeypatch.setenv("VIBQA_OPS_AUTO_NOTIFY", "0")
    assert not notify_play_incident(
        ops_db, dedupe_key="k1", session_id="s1", incident_id=1, kind="stuck_loop",
        summary="msg", evidence_path="p", send_fn=ok_send, now_epoch=1000.0,
    )
    assert not sent

    monkeypatch.setenv("VIBQA_OPS_AUTO_NOTIFY", "1")
    assert notify_play_incident(
        ops_db, dedupe_key="k1", session_id="s1", incident_id=1, kind="stuck_loop",
        summary="msg", evidence_path="p", cooldown_s=300.0, send_fn=ok_send, now_epoch=1000.0,
    )
    assert len(sent) == 1
    assert sent[0]["target_lead"] == "claude-lead"

    # Duplicate key suppressed even after cooldown.
    assert not notify_play_incident(
        ops_db, dedupe_key="k1", session_id="s1", incident_id=2, kind="stuck_loop",
        summary="msg", evidence_path="p", cooldown_s=300.0, send_fn=ok_send, now_epoch=2000.0,
    )
    # Different key inside cooldown suppressed.
    assert not notify_play_incident(
        ops_db, dedupe_key="k2", session_id="s1", incident_id=3, kind="stuck_loop",
        summary="msg", evidence_path="p", cooldown_s=300.0, send_fn=ok_send, now_epoch=1100.0,
    )
    # Failing sender returns False and does not poison the ledger.
    def boom(**kw):
        raise RuntimeError("offline")

    assert not notify_play_incident(
        ops_db, dedupe_key="k2", session_id="s1", incident_id=3, kind="stuck_loop",
        summary="msg", evidence_path="p", cooldown_s=300.0, send_fn=boom, now_epoch=1500.0,
    )
    # Same k2 succeeds once transport recovers.
    assert notify_play_incident(
        ops_db, dedupe_key="k2", session_id="s1", incident_id=3, kind="stuck_loop",
        summary="msg", evidence_path="p", cooldown_s=300.0, send_fn=ok_send, now_epoch=1501.0,
    )
    assert len(sent) == 2


def test_pilot_publish_drains_repeated_quarantine_anomalies(pilot_factory, tmp_path, monkeypatch):
    ops_db = tmp_path / "db" / "ops.sqlite"
    store = OpsStore(ops_db)
    monkeypatch.setenv("VIBQA_OPS_DB", str(ops_db))
    s, p = pilot_factory(_Mind())
    s.build = {"id": 407}
    now = 0.0
    p.quarantine = QuarantineLedger(clock=lambda: now)
    p.quarantine.fail("go_to", "01002281", "q1", "timeout")
    now += 11.0
    p.quarantine.fail("go_to", "01002281", "q1", "timeout")
    p._publish()
    assert p.quarantine.anomalies.empty()
    rows = store.list_raw_incidents(limit=10)
    assert len(rows) == 1
    assert rows[0]["source"] == "play.soak"
    assert rows[0]["kind"] == "AIPlayAnomaly"
    assert rows[0]["build_id"] == 407


def test_pilot_churn_alert_logs_submits_and_starts_vision(pilot_factory, tmp_path, monkeypatch):
    ops_db = tmp_path / "db" / "ops.sqlite"
    store = OpsStore(ops_db)
    monkeypatch.setenv("VIBQA_OPS_DB", str(ops_db))
    monkeypatch.setenv("VIBQA_OPS_AUTO_NOTIFY", "0")
    s, p = pilot_factory(_Mind())
    s.build = {"id": 407}
    s.opt.driver_images = True
    s.cur.update(cell_id="0x01002277", pos=[10.0, 20.0, 30.0])
    img_path = Path(s.dir) / "frames" / "t0001.png"
    img_path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (8, 8), "red").save(img_path)
    s._latest_frame = lambda: "frames/t0001.png"

    called = threading.Event()

    def fake_diagnose(request):
        called.set()
        return None, ()

    p.minds.diagnose_visually = fake_diagnose

    for turn in range(18):
        if turn % 3 == 0:
            _attempt(p, {"outcome": "timeout"}, {"type": "go_to", "ref": "01002281"}, turn=turn)
        else:
            _attempt(p, {"outcome": "searched"}, {"type": "survey", "query": f"q{turn}"}, turn=turn)

    assert p._wish and "stuck loop" in p._wish
    assert p._diagnosing is not None
    assert called.wait(timeout=5.0)
    rows = store.list_raw_incidents(limit=10)
    assert any(r["source"] == "play.churn" and r["kind"] == "stuck_loop" for r in rows)
    logged = (Path(s.dir) / "situation" / "suspected_issues.jsonl").read_text(encoding="utf-8")
    parsed = [json.loads(line) for line in logged.splitlines()]
    assert any(r.get("source") == "play.churn" for r in parsed)
