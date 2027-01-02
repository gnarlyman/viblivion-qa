from pathlib import Path
from types import SimpleNamespace

import pytest

from vibqa.play import protocol as P
from vibqa.play.session import PlaySession


def make_obs(*, seq=0, frame=0, hp=76.333, wet=True):
    return {
        "seq": seq,
        "frame": frame,
        "world_frame": frame,
        "mode": 1,
        "cell_id": "0x00021084",
        "pos": [frame, 0, 0],
        "rot": [0, 0],
        "hp": hp,
        "body": {"in_water": int(wet), "swimming": int(wet)},
    }


def fake_session(mailbox: Path, *, wet=True, clean=True, replies=()):
    first = make_obs(wet=wet)
    saved = []
    responses = iter(replies)
    session = SimpleNamespace(
        cur=first,
        _shm_fallback_due=lambda: False,
        new_game=clean,
        opt=SimpleNamespace(hold_delays_s=[], obs_timeout_s=1),
        flows=lambda: False,
        mailbox=mailbox,
        seq=0,
        model_world0=None,
        turn_index=0,
        attempt=0,
        turns=[],
        _derive_body=lambda obs: None,
        _frame_png=lambda seq: f"frames/t{seq:04}.png",
        _honour_control=lambda: None,
        _check_wall=lambda: None,
        _append_turn=saved.append,
    )

    def respond(seq, timeout):
        script = (mailbox / f"act_{seq - 1:06d}.txt").read_text(encoding="ascii").splitlines()
        request_frames = int(script[1].split()[1])
        overrides = next(responses, {})
        frames_run = overrides.get("frames_run", request_frames)
        return {
            **make_obs(seq=seq, frame=session.cur["frame"] + frames_run + 1, wet=wet),
            "frames_run": frames_run,
            "settle_frames": 0,
            "stop_reason": "completed",
            "delivered": {"key_down": 1, "key_up": 1},
            **overrides,
        }

    session._wait_obs = respond
    return session, saved


def move(ms=3000):
    return {"type": "move", "dir": "back", "ms": ms, "stop_on_target": True}


def test_swimming_move_yields_after_damage_and_preserves_driver_request(tmp_path):
    session, saved = fake_session(tmp_path, replies=[{"hp": 68.333}])
    before = session.cur
    action = move()
    record = PlaySession.execute(session, action, actor="model", phase="play", defer=True)

    assert session.seq == 1
    assert record["action"] == action and record["compiled"] is record["seq"] is None
    assert record["result"]["skill_turns"] == [0, 0]
    assert record["result"]["stop_reason"] == "hp_drop"
    assert record["after"] is saved[0]["after"] is session.cur
    assert session.cur["stop_reason"] == "completed"
    assert saved == session.turns[:1]
    assert (
        saved[0]["compiled"] == "turn 0\nframes 15\nstop_on_target 1\n0 key_down 0x1F\n14 key_up 0x1F\nend\n"
    )
    last = P.last_summary(action, before, session.cur, movement=record["result"]["movement"])
    assert last["asked_ms"] == 3000 and last["frames"] == 15
    assert last["result"] == {"outcome": "hp_drop", "requested_frames": 180, "frames_run": 15}


def test_benign_swimming_finishes_full_key_hold_across_pulses(tmp_path):
    session, saved = fake_session(tmp_path)
    record = PlaySession.execute(session, move(750), actor="model", phase="play")

    assert record["result"]["stop_reason"] == "completed"
    assert record["result"]["skill_turns"] == [0, 3]
    pulses = saved[:-1]
    assert all(row["action"] == {"type": "skill_step", "kind": "move"} for row in pulses)
    assert [row["seq"] for row in pulses] == list(range(4))
    assert sum(row["after"]["frames_run"] - 1 for row in pulses) == 44
    assert max(row["after"]["frames_run"] for row in pulses) == 15


@pytest.mark.parametrize("reason", ["target_changed", "menu_opened", "completed+settle_timeout"])
def test_native_stop_is_preserved_and_no_further_pulses_are_sent(tmp_path, reason):
    session, _ = fake_session(tmp_path, replies=[{"frames_run": 4, "stop_reason": reason}])
    record = PlaySession.execute(session, move(), actor="model", phase="play")

    assert session.seq == 1
    assert record["result"]["movement"] == {"outcome": reason, "requested_frames": 180, "frames_run": 4}
    assert record["after"]["stop_reason"] == reason


def test_recent_damage_bounds_dry_move_and_detects_accumulated_loss(tmp_path):
    session, _ = fake_session(tmp_path, wet=False, replies=[{"hp": 74}, {"hp": 71}])
    earlier = make_obs(seq=-1, frame=-20, hp=90, wet=False)
    session.turns.append({"seq": -1, "before": earlier, "after": session.cur})
    session.turn_index = 1

    record = PlaySession.execute(session, move(), actor="model", phase="play")

    assert record["result"]["stop_reason"] == "hp_drop"
    assert record["result"]["skill_turns"] == [1, 2]
    assert record["result"]["movement"]["frames_run"] == 30


@pytest.mark.parametrize(
    ("wet", "clean", "actor", "ms", "prepared"),
    [
        (False, True, "model", 3000, False),
        (True, False, "model", 3000, False),
        (True, True, "human", 3000, False),
        (True, True, "model", 250, False),
        (True, True, "skill", 3000, True),
    ],
)
def test_other_movements_keep_single_physical_turn(tmp_path, wet, clean, actor, ms, prepared):
    session, saved = fake_session(tmp_path, wet=wet, clean=clean)
    action = move(ms)
    turnfile = P.compile_action(action, 0) if prepared else None
    record = PlaySession.execute(session, action, actor=actor, phase="play", turnfile=turnfile)

    assert session.seq == 1
    assert saved == [record]
    assert record["seq"] == 0 and "movement" not in record["result"]
    assert record["result"]["frames_run"] == P.ms_to_frames(ms)


def test_what_her_very_first_step_opens_is_what_was_before_her(tmp_path):
    # Right after a load she used the locked door. It was not known to be one, and its lock "not worth it".
    door = {"ref": "0x0001D04F", "form_type": 24}
    session, _ = fake_session(tmp_path, replies=[{"mode": 2, "target": None}])
    session.cur["target"] = door
    PlaySession.execute(session, {"type": "activate"}, actor="model", phase="play")
    assert session._faced == door
