"""AI play session lifecycle against a fake game that speaks the shim's mailbox protocol (no game launch).

The fake mirrors the shim turn gate: it writes obs_<seq>.json plus frame_<seq>.bmp, waits for act_<seq>.txt,
applies mouse motion per frame (stopping early on a target change when asked), moves on W, crosses the door on
Space while the door is under the crosshair, and quits on the mailbox `stop` file.
"""

from __future__ import annotations

import json
import math
import threading
import time
from pathlib import Path
from typing import Any

import pytest
from PIL import Image

from vibqa.compare.ess_diff import parse_ess
from vibqa.config import AppConfig
from vibqa.play import session as S
from vibqa.play.drivers import MockDriver
from vibqa.play.judge import load_goal
from vibqa.play.viewer import on_disk

REPO = Path(__file__).resolve().parents[1]
GOAL = load_goal("weye_exit")
PRIV = GOAL["private"]
ESS = parse_ess(REPO / "sandbox_config" / "Saves" / "weye.ess")
DOOR_YAW = (200.0, 230.0)  # degrees where the fake shows the door under the crosshair
SENS = 0.0020


class FakeGame:
    _pid = 4_000_000

    def __init__(
        self,
        args: list[str],
        *,
        cwd: str,
        env: dict[str, str],
        stdout: Any,
        stderr: Any,
        world: dict[str, Any] | None = None,
    ) -> None:
        self.args = args
        self.env = env
        self.mb = Path(env["VIBQA_TURN_DIR"])
        FakeGame._pid += 1
        self.pid = FakeGame._pid
        self.returncode: int | None = None
        w = world or {}
        self.yaw = float(w.get("yaw", 0.0))
        self.pos = list(ESS.pc_pos)
        self.cell = int(PRIV["start_cell"], 16)
        self.cflags = 1
        self.frame = 0
        self.seq = 0
        self.gate_error = w.get("gate_error")
        self.acts: list[str] = []
        self._th = threading.Thread(target=self._loop, daemon=True)
        self._th.start()

    # Popen surface
    def poll(self) -> int | None:
        return self.returncode

    def wait(self, timeout: float | None = None) -> int:
        self._th.join(timeout)
        return self.returncode if self.returncode is not None else 0

    def kill(self) -> None:
        self.returncode = -9

    # world
    def _target(self) -> dict[str, Any] | None:
        y = math.degrees(self.yaw) % 360.0
        if self.cell == int(PRIV["start_cell"], 16) and DOOR_YAW[0] <= y <= DOOR_YAW[1]:
            return {"ref": "0x" + PRIV["door_ref"], "base": "0x" + PRIV["door_base"], "form_type": 24}
        return None

    def _extra_obs(self) -> dict[str, Any]:
        return {}

    def _write_obs(self, stop_reason: str, frames_run: int) -> None:
        obs = {
            "v": 1,
            "seq": self.seq,
            "frame": self.frame,
            "world_frame": self.frame,
            "stop_reason": stop_reason,
            "frames_run": frames_run,
            "settle_frames": 0,
            "mode": 1,
            "fade_lock": 0,
            "top_menu": 0,
            "cell_id": f"0x{self.cell:08X}",
            "cflags": self.cflags,
            "pos": list(self.pos),
            "rot": [0.0, self.yaw],
            "target": self._target(),
            "hp": 50.0,
            "mp": 20.0,
            "fatigue": 100.0,
            "delivered": {"key_down": 0, "key_up": 0, "mouse_dx": 0, "mouse_dy": 0},
            "capture": {"file": f"frame_{self.seq:06d}.bmp", "ok": True},
            "valid": {"player": True, "cell": True, "im": True, "target": True},
        }
        # Subclasses add fields here, before the one atomic write: rewriting the published file afterwards
        # races the session reading it (test_goto_door_bot_exits_with_skill_turns saw no door that way).
        obs.update(self._extra_obs())
        Image.new("RGB", (8, 6), (40, 60, 80)).save(self.mb / f"frame_{self.seq:06d}.bmp")
        tmp = self.mb / f"obs_{self.seq:06d}.tmp"
        tmp.write_text(json.dumps(obs), encoding="utf-8")
        tmp.replace(self.mb / f"obs_{self.seq:06d}.json")

    def _quit(self, reason: str) -> None:
        (self.mb / "shim_exit.json").write_text(
            json.dumps({"reason": reason, "seq": self.seq}), encoding="utf-8"
        )
        self.returncode = 0

    def _run_turn(self, text: str) -> tuple[str, int]:
        lines = [ln.split() for ln in text.splitlines() if ln.strip()]
        hdr = {ln[0]: ln[1] for ln in lines if ln[0] in ("turn", "frames", "stop_on_target")}
        assert int(hdr["turn"]) == self.seq
        frames = int(hdr["frames"])
        stop_on_target = hdr["stop_on_target"] == "1"
        events: dict[int, list[list[str]]] = {}
        for ln in lines:
            if ln[0].isdigit():
                assert ln[1] in ("key_down", "key_up", "mouse_move", "mouse_button"), ln
                events.setdefault(int(ln[0]), []).append(ln[1:])
        held: set[int] = set()
        t0 = self._target()
        for f in range(frames):
            for ev in events.get(f, []):
                if ev[0] == "mouse_move":
                    self.yaw = (self.yaw + int(ev[1]) * SENS) % (2 * math.pi)
                elif ev[0] == "key_down":
                    dik = int(ev[1], 16)
                    held.add(dik)
                    if dik == 0x39 and self._target() is not None:
                        self.cell = int(PRIV["exit_cell"], 16)
                        self.cflags = 0
                        self.pos = [1000.0, 2000.0, 300.0]
                        self.frame += 1
                        return "cell_changed", f + 1
                elif ev[0] == "key_up":
                    held.discard(int(ev[1], 16))
            if 0x11 in held:
                self.pos[0] += 5.0 * math.sin(self.yaw)
                self.pos[1] += 5.0 * math.cos(self.yaw)
            self.frame += 1
            if stop_on_target and self._target() != t0:
                return "target_changed", f + 1
        return "completed", frames

    def _loop(self) -> None:
        if self.gate_error:
            # Whole, as the shim writes it (TurnWriteFile: tmp, then rename). An in-place write let the
            # session read the file empty now and then (`detail` ''), failing this test under load.
            tmp = self.mb / "gate_error.json.tmp"
            tmp.write_text(json.dumps({"error": self.gate_error}), encoding="utf-8")
            tmp.replace(self.mb / "gate_error.json")
            self._quit("gate_error")
            return
        self.frame = 90
        self._write_obs("first", 0)
        while self.returncode is None:
            if (self.mb / "stop").is_file():
                self._quit("stop")
                return
            act = self.mb / f"act_{self.seq:06d}.txt"
            if not act.is_file():
                time.sleep(0.002)
                continue
            try:  # like the shim: an open that loses the race with the rename is retried
                text = act.read_text(encoding="ascii")
            except OSError:
                time.sleep(0.002)
                continue
            if not text.rstrip().endswith("end"):
                continue
            self.acts.append(text)
            reason, ran = self._run_turn(text)
            self.seq += 1
            self._write_obs(reason, ran)


class FakeSymbols:
    exe_sha256 = "0" * 64

    def shim_rvas(self) -> dict[str, int]:
        return {
            "pPlayer": 0x106E3F8,
            "im": 0x1070B78,
            "harness_tick": 0x3E49F0,
            "thread_proc_bstask": 0x117790,
            "harness_shots": 0xC9F348,
        }

    def to_json(self) -> dict[str, Any]:
        return {"fake": True}


@pytest.fixture
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    shim = tmp_path / "shim.dll"
    shim.write_bytes(b"shim")
    monkeypatch.setenv("VIBQA_SHIM_DLL", str(shim))
    cfg = AppConfig(
        repo_root=REPO,
        viblivion_repo=REPO,
        game_dir=tmp_path / "game",
        retail_exe=tmp_path / "r.exe",
        standins_dir=tmp_path / "st",
        artifacts_root=tmp_path / "art",
    )

    def stage(self: S.PlaySession) -> None:
        self.sandbox.mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr(S.PlaySession, "_stage_sandbox", stage)
    games: list[FakeGame] = []
    return {"cfg": cfg, "games": games}


def _session(
    env: dict[str, Any],
    driver: Any,
    *,
    world: dict[str, Any] | None = None,
    symbol_check: Any = None,
    **opts: Any,
) -> S.PlaySession:
    def popen(args: list[str], **kw: Any) -> FakeGame:
        g = FakeGame(args, world=world, **kw)
        env["games"].append(g)
        return g

    o = S.PlayOptions(skip_idle_check=True, obs_timeout_s=10.0, **opts)
    return S.PlaySession(
        env["cfg"],
        exe_path=Path("C:/fake/Oblivion64.exe"),
        build={"id": 0},
        driver=driver,
        options=o,
        popen=popen,
        symbol_check=symbol_check or (lambda _e: FakeSymbols()),
    )


def _lines(p: Path) -> list[dict[str, Any]]:
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


def test_scan_then_activate_passes_and_writes_artifacts(env: dict[str, Any]) -> None:
    sess = _session(env, MockDriver("scan_then_activate"))
    res = sess.run()
    assert res["stop_reason"] == "exited", res
    assert res["verdict"] == "passed", res
    d = sess.dir
    for name in (
        "manifest.json",
        "status.jsonl",
        "events.jsonl",
        "turns.jsonl",
        "driver_io.jsonl",
        "timeline.html",
        "result.json",
    ):
        assert (d / name).is_file(), name
    turns = _lines(d / "turns.jsonl")
    model = [t for t in turns if t["actor"] == "model"]
    assert model[-1]["action"]["type"] == "activate"
    assert sum(1 for t in turns if t["phase"] == "confirm") == S.OUTSIDE_CONFIRM_TURNS
    for name in ("t0000", f"t{len(turns):04d}"):  # the journals call them .png (H-520)
        assert (d / on_disk(d, f"frames/{name}.png")).is_file()
    env_used = env["games"][0].env
    assert env_used["VIBQA_TURN_DIR"] == str(sess.mailbox)
    assert (
        "harness_shots" not in env_used["VIBQA_PDB_RVAS"]
        and "thread_proc_bstask" in env_used["VIBQA_PDB_RVAS"]
    )
    assert all("face" not in a and "console" not in a for a in env["games"][0].acts)
    assert res["game"]["final"]["clean_exit"] is True
    assert res["sandbox_removed"] is True
    from vibqa.play import store

    assert store.current_status(d)["state"] == "finished"
    # Nothing a reader can see was renamed or replaced: no temp files left, one session-wide frame numbering.
    assert not list(d.glob("*.tmp")) and not (d / "status.json").exists()
    assert store.load_turns(d) == turns


def test_the_menus_are_read_by_the_size_the_game_draws(env, monkeypatch) -> None:
    monkeypatch.setattr(S.running, "drawn_size", lambda pid: (1388, 1041))
    sess = _session(env, MockDriver("scan_then_activate"), width=1440, height=1080)
    assert sess.run()["running"]["size"] == [1440, 1080]  # the next session asks for the same
    assert (sess.opt.width, sess.opt.height) == (1388, 1041)


def test_no_activate_control_fails_at_max_turns(env: dict[str, Any]) -> None:
    res = _session(env, MockDriver("scan_then_activate", no_activate=True), max_turns=12).run()
    assert res["stop_reason"] == "max_turns"
    assert res["verdict"] == "failed"
    assert res["judge_checks"]["exit_turn"] is None


def test_unlimited_still_completes_and_preserves_null_limits(env):
    sess = _session(env, MockDriver("scan_then_activate"), max_turns=None,
                    max_active_ms=None, wall_limit_s=None)
    res = sess.run()
    assert res["stop_reason"] == "exited" and res["verdict"] == "passed"
    opts = json.loads((sess.dir / "manifest.json").read_bytes())["options"]
    assert all(opts[key] is None for key in ("max_turns", "max_active_ms", "wall_limit_s"))


def test_active_time_only_stops_at_exact_boundary(env):
    sess = _session(env, MockDriver("noop"), max_turns=None, max_active_ms=500, wall_limit_s=None)
    res = sess.run()
    assert res["stop_reason"] == "max_active_ms"
    assert res["model_turns"] == 1 and res["virtual_ms"] == 500


def test_wall_limit_expiring_during_model_call_discards_reply(env):
    class Late(MockDriver):
        def decide(self, request):
            reply = super().decide(request)
            sess.t_start -= 61
            return reply

    sess = _session(env, Late("noop"), max_turns=None, max_active_ms=None, wall_limit_s=60)
    res = sess.run()
    assert res["stop_reason"] == "wall_limit"
    assert res["model_turns"] == 0 and res["sandbox_removed"] and not env["games"][0].acts


def test_bad_replies_end_with_driver_invalid(env: dict[str, Any]) -> None:
    sess = _session(env, MockDriver("bad_replies"))
    res = sess.run()
    assert res["stop_reason"] == "driver_invalid", res
    io = _lines(sess.dir / "driver_io.jsonl")
    assert len(io) == 3 and not any(r["valid"] for r in io)
    # The first invalid reply got one repair; the fallback wait ran before the third invalid reply.
    assert io[1]["call"] == 1


@pytest.mark.parametrize("turns", [500, None])
def test_stop_control_ends_forced(env: dict[str, Any], turns) -> None:
    sess = _session(env, MockDriver("noop"), max_turns=turns, max_active_ms=None, wall_limit_s=None)

    def stopper() -> None:
        for _ in range(1000):
            if (sess.dir / "turns.jsonl").is_file():
                from vibqa.play.cli import _control

                _control(sess.dir, "stop")
                return
            time.sleep(0.01)

    th = threading.Thread(target=stopper)
    th.start()
    res = sess.run()
    th.join()
    assert res["stop_reason"] == "stopped"
    assert res["verdict"] == "failed" and "forced stop" in res["verdict_reasons"]
    assert env["games"][0].returncode is not None


def test_seeded_preroll_is_deterministic_and_counts_as_harness(env: dict[str, Any]) -> None:
    assert S.preroll_plan(3) == S.preroll_plan(3)
    assert S.preroll_plan(3) != S.preroll_plan(4)
    plan = S.preroll_plan(3)
    assert 7 <= len(plan) <= 13 and plan[-1]["type"] == "look"
    sess = _session(env, MockDriver("scan_then_activate"), start_seed=3)
    res = sess.run()
    assert res["preroll"] and res["preroll"][-1]["accepted"] is True
    turns = _lines(sess.dir / "turns.jsonl")
    pre = [t for t in turns if t["phase"] == "preroll"]
    assert pre and all(t["actor"] == "harness" for t in pre)
    assert res["verdict"] == "passed", res


def test_gate_error_and_symbol_refusal(env: dict[str, Any]) -> None:
    res = _session(env, MockDriver("noop"), world={"gate_error": "offset_missing"}).run()
    assert res["stop_reason"] == "gate_error" and "offset_missing" in res["detail"]

    def refuse(_e: Path) -> Any:
        from vibqa.play.symbols import SymbolCheckError

        raise SymbolCheckError("pdb_mismatch", "x")

    before = len(env["games"])
    res = _session(env, MockDriver("noop"), symbol_check=refuse).run()
    assert res["stop_reason"] == "symbols_refused" and res["verdict"] == "refused"
    assert len(env["games"]) == before  # nothing launched


def test_first_obs_mismatch_is_symbols_invalid(env: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    orig = FakeGame._write_obs

    def shifted(self: FakeGame, stop_reason: str, frames_run: int) -> None:
        if self.seq == 0:
            self.pos = [self.pos[0] + 500.0, self.pos[1], self.pos[2]]
        orig(self, stop_reason, frames_run)

    monkeypatch.setattr(FakeGame, "_write_obs", shifted)
    res = _session(env, MockDriver("noop")).run()
    assert res["stop_reason"] == "symbols_invalid"


class FlakyDriver:
    """Fails to launch `fails` times in a row, then behaves like scan_then_activate."""

    name = "flaky"
    model = "flaky"

    def __init__(self, fails: int) -> None:
        self.fails = fails
        self.inner = MockDriver("scan_then_activate")

    def decide(self, request: Any) -> Any:
        from vibqa.play.drivers import Decision

        if self.fails > 0:
            self.fails -= 1
            return Decision(reply=None, error="launch_failed: [WinError 216] test", source="model")
        return self.inner.decide(request)


def test_transport_failures_are_retried_not_invalid(
    env: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(S, "TRANSPORT_BACKOFF_S", 0.0)
    sess = _session(env, FlakyDriver(2))
    res = sess.run()
    assert res["stop_reason"] == "exited" and res["verdict"] == "passed", res
    io = _lines(sess.dir / "driver_io.jsonl")
    assert sum(1 for r in io if r.get("transport")) == 2
    res = _session(env, FlakyDriver(100)).run()
    assert res["stop_reason"] == "driver_error", res


@pytest.mark.parametrize("code", [200, 401, 503])
def test_chat_http_provider_session(env, monkeypatch, code):
    """Exercise a real loopback request and the runner, with a fake shim and no provider account."""
    from http.server import BaseHTTPRequestHandler, HTTPServer

    from vibqa.play.chat_driver import ChatDriver

    requests = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            data = self.rfile.read(int(self.headers["Content-Length"]))
            requests.append((self.path, json.loads(data)))
            self.send_response(code)
            self.end_headers()
            response = {
                "id": f"chat-{len(requests)}",
                "model": "resolved-model",
                "choices": [{
                    "message": {"role": "assistant", "content": json.dumps({
                        "action": {"type": "activate"}, "why": "Open the door."
                    })},
                    "finish_reason": "stop",
                }],
            }
            self.wfile.write(json.dumps(response).encode())

    monkeypatch.setattr(S, "TRANSPORT_BACKOFF_S", 0.0)
    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            driver = ChatDriver(
                "model:alias", "Rules", base_url=f"http://127.0.0.1:{server.server_port}/v1", api_key_env=None
            )
            sess = _session(env, driver, world={"yaw": math.radians(210)}, max_turns=2)
            result = sess.run()
        finally:
            server.shutdown()
            thread.join(5)
    path, data = requests[0]
    assert path == "/v1/chat/completions" and data["model"] == driver.model
    assert result["sandbox_removed"] and result["cost_usd"] is None
    calls = _lines(sess.dir / "driver_io.jsonl")
    if code == 200:
        assert result["verdict"] == "passed", result["detail"]
        assert result["model_calls"] == len(requests) == 1
        assert calls[0]["model_id"] == "resolved-model" and calls[0]["cost_usd"] is None
        assert calls[0]["usage"] == {}
    else:
        assert len(requests) == (1 if code == 401 else 1 + S.P.TRANSPORT_RETRIES)
        assert result["stop_reason"] == "driver_error" and result["model_calls"] == 0
        assert all(c["transport"] for c in calls)
