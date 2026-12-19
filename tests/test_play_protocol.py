"""AI play: reply validation, compilation, observations, judge, drivers, symbols (no game)."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from vibqa.play import protocol as P
from vibqa.play import symbols as S
from vibqa.play.drivers import (
    DecisionRequest,
    ExternalDriver,
    MockDriver,
    open_external_request,
    user_prompt,
    write_external_reply,
)
from vibqa.play.judge import judge_weye_exit, load_goal

GOAL = load_goal("weye_exit")
PRIV = GOAL["private"]


# ---- validate_reply ----


def test_validate_look_defaults_and_bounds() -> None:
    r = P.validate_reply({"action": {"type": "look", "yaw_deg": -60}, "why": "scan"})
    assert r["action"] == {"type": "look", "yaw_deg": -60.0, "pitch_deg": 0.0, "stop_on_target": True}
    assert r["note"] == ""
    with pytest.raises(P.ActionError):
        P.validate_reply({"action": {"type": "look", "yaw_deg": 181}, "why": ""})
    tilted = P.validate_reply({"action": {"type": "look", "pitch_deg": -70}, "why": ""})
    assert tilted["action"]["pitch_deg"] == -60.0  # clamped to the limit (AI-251 v15b)
    with pytest.raises(P.ActionError):
        P.validate_reply({"action": {"type": "look", "pitch_deg": -91}, "why": ""})


@pytest.mark.parametrize(
    "reply",
    [
        "not an object",
        {"action": {"type": "teleport"}, "why": ""},
        {"action": {"type": "face", "ref": "00031412"}, "why": ""},
        {"action": {"type": "move", "dir": "up", "ms": 500}, "why": ""},
        {"action": {"type": "move", "dir": "forward", "ms": 10}, "why": ""},
        {"action": {"type": "wait", "ms": 6000}, "why": ""},
        {"action": {"type": "press", "key": "console"}, "why": ""},
        {"action": {"type": "activate", "ref": "00031412"}, "why": ""},
        {"action": {"type": "wait", "ms": 100}},
        {"action": {"type": "wait", "ms": 100}, "why": "", "extra": 1},
        {"action": {"type": "wait", "ms": 100}, "why": " ".join(["w"] * 26)},
    ],
)
def test_validate_rejects(reply: object) -> None:
    with pytest.raises(P.ActionError):
        P.validate_reply(reply)


# ---- compile_action ----


def test_compile_look_spreads_counts_and_adds_a_frame() -> None:
    tf = P.compile_action({"type": "look", "yaw_deg": -60.0, "pitch_deg": 0.0, "stop_on_target": True}, 7)
    dx = round(math.radians(-60) * P.COUNTS_PER_RAD)
    assert dx == -524
    moves = [ln.split() for ln in tf.lines]
    assert sum(int(m[2]) for m in moves) == dx
    assert all(abs(int(m[2])) <= P.MAX_COUNTS_PER_FRAME for m in moves)
    assert tf.frames == math.ceil(524 / 100) + 1
    text = tf.text()
    assert text.startswith("turn 7\nframes 7\nstop_on_target 1\n")
    assert text.endswith("end\n")
    assert "face" not in text


def test_compile_move_activate_wait_press() -> None:
    mv = P.compile_action({"type": "move", "dir": "forward", "ms": 500.0, "stop_on_target": False}, 1)
    assert mv.frames == 30
    assert mv.lines == ["0 key_down 0x11", "29 key_up 0x11"]
    act = P.compile_action({"type": "activate"}, 2)
    assert act.frames == P.ACTIVATE_FRAMES and act.lines == ["0 key_down 0x39", "3 key_up 0x39"]
    w = P.compile_action({"type": "wait", "ms": 250.0}, 3)
    assert w.frames == 15 and w.lines == []
    pr = P.compile_action({"type": "press", "key": "pov"}, 4)
    assert pr.lines[0] == "0 key_down 0x13"
    with pytest.raises(ValueError):
        P.compile_action({"type": "done", "claim": ""}, 5)


def test_model_observation_hides_pointers_and_names_only_reviewed_ids() -> None:
    obs = {
        "seq": 3,
        "world_frame": 160,
        "stop_reason": "target_changed",
        "mode": 1,
        "fade_lock": 0,
        "top_menu": 0,
        "cell_id": "0x000313B2",
        "cflags": 1,
        "pos": [1.234, 2.0, 3.0],
        "rot": [-0.1, math.radians(90)],
        "target": {"ref": "0x00031412", "base": "0x000253B0", "form_type": 24},
        "hp": 50.0,
        "valid": {"player": True, "cell": True, "im": True, "target": True},
    }
    m = P.model_observation(obs, turn=2, world0=100, names={}, last=None)
    assert m["t_ms"] == 1000 and m["cell"] == "000313B2" and m["interior"] is True
    assert m["target"] == {"ref": "00031412", "type": "DOOR", "name": None}
    assert m["yaw_deg"] == 90.0 and m["pitch_deg"] == pytest.approx(-5.7, abs=0.05)
    assert "valid" not in m and "world_frame" not in m
    m2 = P.model_observation(obs, turn=2, world0=100, names={"000253B0": "Front door"}, last=None)
    assert m2["target"]["name"] == "Front door"
    menu = dict(obs, mode=2, top_menu=1009)
    assert P.model_observation(menu, turn=0, world0=0, names={}, last=None)["target"] is None


# ---- judge ----


def _obs(cell: str, *, target: str | None = None, mode: int = 1, valid: bool = True) -> dict:
    o = {
        "mode": mode,
        "cell_id": "0x" + cell,
        "valid": {"player": valid, "cell": valid, "im": valid, "target": valid},
    }
    if target:
        o["target"] = {"ref": "0x" + target, "base": "0x0", "form_type": 24}
    return o


def _exit_turns(n_outside: int = 10) -> list[dict]:
    start, exit_, door = PRIV["start_cell"], PRIV["exit_cell"], PRIV["door_ref"]
    turns = [
        {
            "turn": 0,
            "actor": "model",
            "action": {"type": "look"},
            "before": _obs(start),
            "after": _obs(start, target=door),
        },
        {
            "turn": 1,
            "actor": "model",
            "action": {"type": "activate"},
            "before": _obs(start, target=door),
            "after": _obs(exit_),
        },
    ]
    for i in range(n_outside - 1):
        turns.append(
            {
                "turn": 2 + i,
                "actor": "harness",
                "action": {"type": "wait"},
                "before": _obs(exit_),
                "after": _obs(exit_),
            }
        )
    return turns


def test_judge_pass_and_unverified() -> None:
    v = judge_weye_exit(_exit_turns(10), GOAL, forced_stop=False)
    assert v["verdict"] == "passed", v
    assert v["checks"]["exit_turn"] == 1
    v = judge_weye_exit(_exit_turns(5), GOAL, forced_stop=False)
    assert v["verdict"] == "unverified"


def test_judge_skips_loading_screen_before_outside_run() -> None:
    t = _exit_turns(10)
    loading = _obs(PRIV["exit_cell"], mode=2)
    t[1]["after"] = loading
    t.insert(
        2, {"turn": 2, "actor": "harness", "action": {"type": "wait"}, "before": loading, "after": loading}
    )
    for i, row in enumerate(t):
        row["turn"] = i
    t.append(
        {
            "turn": len(t),
            "actor": "harness",
            "action": {"type": "wait"},
            "before": _obs(PRIV["exit_cell"]),
            "after": _obs(PRIV["exit_cell"]),
        }
    )
    t.append(dict(t[-1], turn=len(t)))
    v = judge_weye_exit(t, GOAL, forced_stop=False)
    assert v["verdict"] == "passed", v
    # A menu after the outside run has started breaks it.
    t2 = _exit_turns(10)
    t2[5]["after"] = _obs(PRIV["exit_cell"], mode=2)
    assert judge_weye_exit(t2, GOAL, forced_stop=False)["checks"]["outside_valid_samples"] < 10


def test_judge_failures() -> None:
    t = _exit_turns(10)
    t[0]["actor"] = "human"
    assert judge_weye_exit(t, GOAL, forced_stop=False)["verdict"] == "failed"
    assert judge_weye_exit(_exit_turns(10), GOAL, forced_stop=True)["verdict"] == "failed"
    t = _exit_turns(10)
    t[3]["after"] = _obs(PRIV["exit_cell"], valid=False)
    assert judge_weye_exit(t, GOAL, forced_stop=False)["verdict"] == "failed"
    t = _exit_turns(10)
    t.insert(
        1,
        {
            "turn": 0,
            "actor": "model",
            "action": {"type": "activate"},
            "before": _obs(PRIV["start_cell"], target="00012345"),
            "after": _obs(PRIV["start_cell"]),
        },
    )
    assert "activated other" in " ".join(judge_weye_exit(t, GOAL, forced_stop=False)["reasons"])
    # A harness activation (none exist, but a cell change without a model door activation) never passes.
    t = _exit_turns(10)
    t[1]["actor"] = "harness"
    assert judge_weye_exit(t, GOAL, forced_stop=False)["verdict"] in ("failed", "unverified")


# ---- drivers ----


def _req(obs: dict, turn: int = 0) -> DecisionRequest:
    return DecisionRequest(goal_text="g", rules_text="r", recent=[], note="", observation=obs, turn=turn)


def test_mock_scan_then_activate() -> None:
    d = MockDriver("scan_then_activate")
    look = d.decide(_req({"mode": "game", "cell": "000313B2", "interior": True, "target": None}))
    assert look.reply["action"]["type"] == "look" and look.source == "mock"
    act = d.decide(_req({"mode": "game", "interior": True, "target": {"type": "DOOR"}}))
    assert act.reply["action"]["type"] == "activate"
    ctl = MockDriver("scan_then_activate", no_activate=True)
    assert ctl.decide(_req({"mode": "game", "target": {"type": "DOOR"}})).reply["action"]["type"] == "wait"


def test_mock_bad_replies_are_invalid() -> None:
    d = MockDriver("bad_replies")
    for _ in range(3):
        r = d.decide(_req({})).reply
        if isinstance(r, str):
            with pytest.raises(json.JSONDecodeError):
                json.loads(r)
        else:
            with pytest.raises(P.ActionError):
                P.validate_reply(r)


def test_user_prompt_carries_no_goal_identities() -> None:
    text = user_prompt(
        DecisionRequest(
            goal_text=GOAL["goal_text"],
            rules_text="r",
            recent=[],
            note="n",
            observation={"cell": "000313B2"},
            turn=0,
        )
    )
    for secret in (PRIV["door_ref"], PRIV["exit_cell"], PRIV["door_base"]):
        assert secret not in text


def test_external_reply_briefly_locked(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "reply_0000_001.json"
    path.write_text('{"action":{"type":"wait","ms":100}}', encoding="utf-8")
    read_text = Path.read_text
    attempts = 0

    def busy_once(p: Path, *, encoding: str) -> str:
        nonlocal attempts
        if p == path:
            attempts += 1
            if attempts == 1:
                raise PermissionError("reply still locked")
        return read_text(p, encoding=encoding)

    monkeypatch.setattr(Path, "read_text", busy_once)
    decision = ExternalDriver(tmp_path, poll_s=0).decide(_req({}))
    assert decision.reply["action"]["ms"] == 100 and attempts == 2


def test_external_driver_round_trip(tmp_path: Path) -> None:
    import threading

    drv = ExternalDriver(tmp_path, poll_s=0.01)

    def answer() -> None:
        for _ in range(500):
            req = open_external_request(tmp_path)
            if req is not None:
                write_external_reply(tmp_path, req["key"], '{"action":{"type":"wait","ms":100},"why":"x"}')
                return
            threading.Event().wait(0.01)

    th = threading.Thread(target=answer)
    th.start()
    d = drv.decide(_req({}))
    th.join()
    assert d.source == "external"
    assert d.reply["action"]["type"] == "wait"
    # Answered: nothing waits now, and the request and reply stay as written (never renamed or deleted).
    assert open_external_request(tmp_path) is None
    names = [p.name for p in sorted(tmp_path.glob("*.json"))]
    assert names == ["pending_0000_001.json", "reply_0000_001.json"]


# ---- symbols ----


def test_check_symbols_refuses(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(S.SymbolCheckError) as ei:
        S.check_symbols(tmp_path / "missing.exe")
    assert ei.value.reason == "exe_missing"
    exe = tmp_path / "Oblivion64.exe"
    exe.write_bytes(b"MZ")
    (tmp_path / "Oblivion64.pdb").write_bytes(b"x")
    monkeypatch.setattr(S, "read_exe_codeview", lambda _p: S.DebugIdentity("AAAA", 1, "Oblivion64.pdb"))
    monkeypatch.setattr(S, "read_pdb_identity", lambda _p: S.DebugIdentity("BBBB", 1))
    with pytest.raises(S.SymbolCheckError) as ei:
        S.check_symbols(exe)
    assert ei.value.reason == "pdb_mismatch"
    monkeypatch.setattr(S, "read_pdb_identity", lambda _p: S.DebugIdentity("AAAA", 2))
    with pytest.raises(S.SymbolCheckError) as ei:
        S.check_symbols(exe)
    assert ei.value.reason == "pdb_mismatch"
    monkeypatch.setattr(S, "read_exe_codeview", lambda _p: None)
    with pytest.raises(S.SymbolCheckError) as ei:
        S.check_symbols(exe)
    assert ei.value.reason == "exe_no_codeview"
