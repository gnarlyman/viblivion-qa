"""Zero-Pause 60 Hz Real-Time QA Runner & Multi-Session (`1..12`) Supervisor (`vibqa rt-play`).

Drives 1 to 12 concurrent `Oblivion64.exe` sandboxes at full real-time 60 FPS (`VIBQA_RT_STREAM=1`)
with zero simulation freezes, shared `InferenceBroker` pacing, out-of-band `FlightRecorder`,
and 4-layer `QaWatchdog` incident packaging.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import contextlib
import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from vibqa.config import AppConfig
from vibqa.crash_dumps import is_tool_kill_exit_code, report_crashes
from vibqa.db import Database
from vibqa.play import checkpoints, esm_names, journal, review, store
from vibqa.play.judge import GOALS_DIR, load_goal
from vibqa.play.symbols import check_symbols
from vibqa.procinfo import pin_own_pid_in_child
from vibqa.rt_play import MODE_ID, SCHEMA_VERSION, lives
from vibqa.rt_play.blackboard import StrategicBlackboard
from vibqa.rt_play.broker import InferenceBroker
from vibqa.rt_play.flight_recorder import FlightRecorder
from vibqa.rt_play.intents import CuriosityMemory, IntentCandidate, enumerate_intents
from vibqa.rt_play.motor import MotorController
from vibqa.rt_play.providers import (
    PROVIDER_SPECS,
    PROVIDERS_BY_ID,
    TOKEN_VAULT_ENVS,
    DecisionResult,
    PlanResult,
    provider_readiness,
)
from vibqa.rt_play.repro_packager import IncidentPackager
from vibqa.rt_play.shm_bridge import (
    FastTelemetry,
    LiveVideoTap,
    RtStreamBridge,
    RtStreamUnavailable,
    shim_supports_rt,
)
from vibqa.rt_play.watchdog import QaWatchdog
from vibqa.runners.common import kill_process_tree
from vibqa.runners.viblivion_runner import pdb_rvas_env_value, shim_dll_identity
from vibqa.sandbox import create_junction, get_ini_key, safe_remove_sandbox, write_instance_ini

RT_ATTACH_S = 25.0  # how long the game gets to open its realtime stream

STRIPPED_GAME_CREDENTIAL_ENVS = frozenset(env_name for env_name, _, _ in TOKEN_VAULT_ENVS) | frozenset(
    {"ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN"}
)


def sessions_root(cfg: AppConfig) -> Path:
    d = cfg.artifacts_root / "ai_sessions"
    d.mkdir(parents=True, exist_ok=True)
    return d


def new_rt_session_id(prefix: str = "rt") -> str:
    stamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
    return f"{prefix}_{stamp}_{uuid.uuid4().hex[:6]}"


@dataclass(slots=True)
class RtSessionOptions:
    build_id: int
    goal: str = "soak_explore"
    start_mode: str = ""  # "" | "seed" | "new" | "save"
    from_node: str = ""
    seed_save: Path | None = None
    decision_provider: str = "heuristic-soak"
    decision_model: str = ""
    decision_effort: str = "low"
    planner_provider: str = "off"
    planner_model: str = ""
    planner_effort: str = "medium"
    vision_mode: str = "every"  # "every" | "anomaly_only" | "off"
    cadence_mode: str = "adaptive"  # "adaptive" | "fast" | "soak"
    wall_limit_s: float = 1800.0
    max_decisions: int = 0  # 0 = unlimited within wall_limit_s
    headless: bool = True
    keep_sandbox: bool = False
    width: int = 640
    height: int = 480
    session_id: str = ""
    label: str = ""
    active_sessions_hint: int = 1


def resolve_goal_info(cfg: AppConfig, goal_id: str) -> dict[str, Any]:
    if goal_id == "soak_explore":
        return {
            "id": "soak_explore",
            "goal_text": (
                "Autonomous 60 FPS QA soak: explore unvisited doors, cells, towns, dungeons, NPCs, "
                "containers, combat encounters, and UI menus to uncover crashes, freezes, loading hangs, "
                "and rendering or physics bugs."
            ),
            "seed_save": "weye.ess",
            "fresh_new_game": False,
        }
    if (GOALS_DIR / f"{goal_id}.json").is_file():
        doc = load_goal(goal_id)
        return {
            **doc,
            "id": goal_id,
            "fresh_new_game": goal_id == "new_game",
        }
    return {
        "id": goal_id,
        "goal_text": f"Explore and play goal '{goal_id}' while monitoring engine health.",
        "seed_save": "weye.ess",
        "fresh_new_game": False,
    }


def _read_stop_requested(session_dir: Path) -> bool:
    if (session_dir / "stop").exists():
        return True
    ctl = session_dir / "control.jsonl"
    if not ctl.is_file():
        return False
    try:
        for line in ctl.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.strip():
                continue
            doc = json.loads(line)
            if isinstance(doc, dict):
                cmd = doc.get("cmd") or doc.get("command") or doc.get("action")
                if cmd in ("stop", "quit"):
                    return True
    except (OSError, ValueError):
        pass
    return False


def request_rt_stop(session_dir: Path) -> None:
    j = journal.Journal(session_dir / "control.jsonl")
    j.append({"at": datetime.now(UTC).isoformat(), "cmd": "stop"})


class RtSessionRunner:
    """Lifecycle and 60 Hz non-blocking control loop for a single `Oblivion64.exe` instance."""

    def __init__(
        self,
        cfg: AppConfig,
        opt: RtSessionOptions,
        *,
        broker: InferenceBroker,
        name_index: esm_names.NameIndex | None = None,
    ) -> None:
        self.cfg = cfg
        self.opt = opt
        self.broker = broker
        self.name_index = name_index
        self.session_id = opt.session_id or new_rt_session_id()
        self.dir = sessions_root(cfg) / self.session_id
        self.dir.mkdir(parents=True, exist_ok=True)
        self.sandbox = cfg.sandboxes_dir / f"rt_{self.session_id}"

        d_spec = PROVIDERS_BY_ID.get(opt.decision_provider)
        if d_spec is None:
            raise ValueError(f"Unknown decision provider {opt.decision_provider!r}")
        self.decision_provider = d_spec.id
        self.decision_model = opt.decision_model or d_spec.default_decision_model

        if opt.planner_provider in ("", "off", "none"):
            self.planner_provider = "off"
            self.planner_model = ""
        elif opt.planner_provider == "same":
            self.planner_provider = self.decision_provider if "planner" in d_spec.roles else "off"
            self.planner_model = self.decision_model if self.planner_provider != "off" else ""
        else:
            p_spec = PROVIDERS_BY_ID.get(opt.planner_provider)
            if p_spec is None or "planner" not in p_spec.roles:
                raise ValueError(f"Provider {opt.planner_provider!r} does not support the planner role")
            self.planner_provider = p_spec.id
            self.planner_model = opt.planner_model or p_spec.default_planner_model

        self.decision_errors = 0  # decisions the model did not make, because its call failed
        self.goal = resolve_goal_info(cfg, opt.goal)
        if opt.start_mode == "new":
            self.fresh = True
        elif opt.start_mode in ("seed", "save"):
            self.fresh = False
        else:
            self.fresh = bool(
                self.goal.get("fresh_new_game") and not opt.from_node and opt.seed_save is None
            )

    def _resolve_build(self) -> dict[str, Any]:
        db = Database(self.cfg.db_path)
        db.init_schema()
        with db.connect() as conn:
            row = conn.execute(
                "SELECT id, label, git_sha, exe_path FROM builds WHERE id = ? AND engine_kind = 'viblivion'",
                (self.opt.build_id,),
            ).fetchone()
        if row is None:
            raise ValueError(f"Build #{self.opt.build_id} not found in viblivion-qa database")
        exe = Path(str(row["exe_path"] or ""))
        if not exe.is_file():
            raise FileNotFoundError(f"Build #{self.opt.build_id} executable missing: {exe}")
        return {
            "id": int(row["id"]),
            "label": str(row["label"] or ""),
            "git_sha": str(row["git_sha"] or ""),
            "exe_path": exe,
        }

    def _resolve_seed_save(self) -> Path | None:
        if self.fresh:
            return None
        if self.opt.seed_save is not None:
            return Path(self.opt.seed_save)
        if self.opt.from_node:
            node = checkpoints.load(sessions_root(self.cfg), self.opt.from_node)
            return Path(node["save"])
        save_name = str(self.goal.get("seed_save") or "weye.ess")
        return self.cfg.sandbox_config_dir / "Saves" / save_name

    def _ini_overrides(self) -> list[tuple[str, str, str]]:
        extra: list[tuple[str, str, str]] = []
        if self.fresh:
            base = self.cfg.sandbox_config_dir / "Oblivion_default.ini"
            if base.is_file():
                lines = base.read_text(encoding="latin-1").splitlines()
                for key in ("SIntroSequence", "SMainMenuMovieIntro", "SMainMenuMovie"):
                    extra.append(("General", key, get_ini_key(lines, "General", key) or ""))
        return [
            *extra,
            ("General", "fHarnessQuitAfter", "1e20"),
            ("General", "sHarnessLoadSave", "" if self.fresh else "weye"),
            ("General", "fHarnessLoadDelay", "0" if self.fresh else "1.5"),
            ("General", "bHarnessAlwaysActive", "1"),
            ("General", "bHarnessGodMode", "0"),
            ("General", "bHarnessConsoleLog", "1"),
            ("General", "fHarnessGameHour", "-1"),
            ("GamePlay", "bGeneralSubtitles", "1"),
            ("Display", "iRHIWorkerThreads", "1"),
            ("Display", "iMaxFPS", "60"),
            ("Audio", "bMusicEnabled", "0"),
        ]

    def _stage_sandbox(self, exe: Path, seed_save: Path | None) -> None:
        if self.sandbox.exists():
            safe_remove_sandbox(self.sandbox)
        sb = self.sandbox
        (sb / "Saves").mkdir(parents=True, exist_ok=True)
        shutil.copy2(exe, sb / exe.name)
        for sub in ("viblivion", "VkShaders", "Glyphs"):
            src = exe.parent / sub
            if src.is_dir():
                shutil.copytree(src, sb / sub, dirs_exist_ok=True)
        sdl = sb / "viblivion" / "SDL2.dll"
        if not sdl.is_file():
            raise FileNotFoundError(f"Runtime SDL2.dll missing at {sdl}")
        sdl.replace(sb / "viblivion" / "SDL2_real.dll")
        if not self.cfg.shim_dll.is_file():
            raise FileNotFoundError(f"Shim DLL missing at {self.cfg.shim_dll} — run `vibqa build-shim` first")
        shutil.copy2(self.cfg.shim_dll, sdl)
        for name in ("Plugins.txt", "DLCList.txt"):
            src_f = self.cfg.sandbox_config_dir / name
            if src_f.is_file():
                shutil.copy2(src_f, sb / name)
        if not self.fresh and seed_save is not None:
            if not seed_save.is_file():
                raise FileNotFoundError(f"Seed save missing: {seed_save}")
            shutil.copy2(seed_save, sb / "Saves" / "weye.ess")
        write_instance_ini(
            self.cfg.sandbox_config_dir,
            sb,
            width=self.opt.width,
            height=self.opt.height,
            engine="viblivion",
            threads=True,
            extra_overrides=self._ini_overrides(),
        )
        create_junction(sb / "Data", self.cfg.game_dir / "Data")

    def _game_env(self, rvas: dict[str, int]) -> dict[str, str]:
        env = {k: v for k, v in os.environ.items() if k not in STRIPPED_GAME_CREDENTIAL_ENVS}
        headless_env = os.environ.get("VIBQA_HEADLESS")
        headless = self.opt.headless if headless_env is None else (headless_env != "0")
        env.update(
            {
                "TES4_USER_DIR": str(self.sandbox),
                "TES4_ALLOW_MULTI": "1",
                "ALSOFT_DRIVERS": "null",
                "VIBQA_SHIM_ENABLED": "1",
                "VIBQA_HEADLESS": "1" if headless else "0",
                "VIBQA_SHIM_FPS": "60",
                "VIBQA_ANCHOR_MODE": "boot" if self.fresh else "world",
                "VIBQA_DRAIN": "0",  # Keep worker & render threads overlapping naturally!
                "VIBQA_RT_STREAM": "1",
                "VIBQA_RT_OWNER_PID": str(os.getpid()),
                "VIBQA_PDB_RVAS": pdb_rvas_env_value(rvas, include_thread_procs=False),
                "VIBQA_SHIM_LOG": str(self.dir / "shim.log"),
            }
        )
        if self.fresh:
            env["VIBQA_TURN_NEW_GAME"] = "1"
        return env

    def run(self) -> dict[str, Any]:
        build = self._resolve_build()
        exe: Path = build["exe_path"]
        sym_manifest = check_symbols(exe)
        seed_save = self._resolve_seed_save()
        seed_sha = (
            hashlib.sha256(seed_save.read_bytes()).hexdigest()
            if (seed_save and seed_save.is_file())
            else None
        )

        recorder = FlightRecorder(
            self.dir,
            session_id=self.session_id,
            goal_id=self.opt.goal,
            goal_text=str(self.goal["goal_text"]),
            decision_provider=self.decision_provider,
            decision_model=self.decision_model,
            planner_provider=self.planner_provider,
            planner_model=self.planner_model,
            sandbox_saves_dir=self.sandbox / "Saves",
        )
        packager = IncidentPackager(recorder, build_info=build)
        watchdog = QaWatchdog(packager=packager, sandbox_dir=self.sandbox, exe_name=exe.name)

        manifest = {
            "schema": f"{MODE_ID}/{SCHEMA_VERSION}",
            "session_id": self.session_id,
            "created_at": datetime.now(UTC).isoformat(),
            "label": self.opt.label,
            "mode": "rt-play",
            "decision_mode": "rt-play",
            "goal": self.opt.goal,
            "goal_text": self.goal["goal_text"],
            "driver": self.decision_provider,
            "model": self.decision_model,
            "planner_driver": self.planner_provider,
            "planner_model": self.planner_model,
            "vision_mode": self.opt.vision_mode,
            "cadence_mode": self.opt.cadence_mode,
            "start_mode": "new" if self.fresh else ("save" if self.opt.from_node else "seed"),
            "options": {
                "label": self.opt.label or None,
                "wall_limit_s": self.opt.wall_limit_s if self.opt.wall_limit_s > 0 else None,
                "max_turns": self.opt.max_decisions if self.opt.max_decisions > 0 else None,
                "max_active_ms": None,
                "decision_mode": "rt-play",
            },
            "build": {
                "id": build["id"],
                "label": build["label"],
                "git_sha": build["git_sha"],
                "exe_path": str(exe),
            },
            "shim": shim_dll_identity(self.cfg),
            "seed_save_sha256": seed_sha,
            "from_node": self.opt.from_node or None,
        }
        journal.write_once(self.dir / "manifest.json", manifest)
        recorder.write_status("starting")

        self._stage_sandbox(exe, seed_save)
        shim_rvas = {k: v for k, v in sym_manifest.shim_rvas().items() if k != "harness_shots"}
        env = self._game_env(shim_rvas)

        proc: subprocess.Popen[bytes] | None = None
        bridge: RtStreamBridge | None = None
        video_tap: LiveVideoTap | None = None
        stop_reason = "finished"
        expected_quit = False
        last_fast: FastTelemetry | None = None
        keep_sb = self.opt.keep_sandbox
        stdout_fh = (self.dir / "vib_stdout.log").open("ab")

        try:
            report_crashes()
            watchdog.started_epoch = time.time()
            with pin_own_pid_in_child() as pin_si:
                popen_kw: dict[str, Any] = {}
                if pin_si is not None and subprocess.Popen.__module__ == "subprocess":
                    popen_kw["startupinfo"] = pin_si
                proc = subprocess.Popen(
                    [str(self.sandbox / exe.name)],
                    cwd=str(self.sandbox),
                    env=env,
                    stdin=subprocess.DEVNULL,
                    stdout=stdout_fh,
                    stderr=subprocess.STDOUT,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    **popen_kw,
                )
            recorder.game_pid = proc.pid
            watchdog.attach_process(proc.pid)
            recorder.write_status("booting")

            # Wait for `Local\vibqa_rt_<pid>` shared memory initialization
            boot_deadline = time.monotonic() + RT_ATTACH_S
            while time.monotonic() < boot_deadline:
                if (code := proc.poll()) is not None:
                    stop_reason = "ended_by_tool" if is_tool_kill_exit_code(code) else "game_exited_on_boot"
                    break
                try:
                    bridge = RtStreamBridge.connect(proc.pid)
                    bridge.input_audit_hook = recorder.record_input_line
                    break
                except RtStreamUnavailable:
                    time.sleep(0.05)

            if bridge is None:
                if stop_reason == "finished":
                    stop_reason = "rt_shm_timeout"
                raise RuntimeError(f"Failed to attach RT shared memory ({stop_reason})")

            video_tap = LiveVideoTap(proc.pid)
            recorder.write_status("playing")
            stop_reason, expected_quit, last_fast = self._control_loop(
                proc=proc,
                bridge=bridge,
                video_tap=video_tap,
                recorder=recorder,
                watchdog=watchdog,
            )
        except KeyboardInterrupt:
            stop_reason = "interrupted"
            expected_quit = True
        except Exception as exc:
            if stop_reason == "finished":
                stop_reason = f"error:{type(exc).__name__}"
        finally:
            if bridge is not None:
                with contextlib.suppress(Exception):
                    bridge.release_all()
                    if proc is not None and proc.poll() is None:
                        expected_quit = True
                        bridge.request_quit()
                        time.sleep(0.20)
                bridge.close()
            if video_tap is not None:
                video_tap.close()

            exit_code: int | None = None
            if proc is not None:
                if proc.poll() is None:
                    # Wait briefly if WER is actively writing a crash dump
                    dumping = watchdog.writing_crash_dump()
                    while watchdog.writing_crash_dump():
                        time.sleep(0.5)
                    try:
                        proc.wait(timeout=6.0)
                    except subprocess.TimeoutExpired:
                        kill_process_tree(proc)
                        if not dumping:  # exit code 1 is our own kill, not a crash of the game
                            expected_quit = True
                exit_code = proc.poll()

            stdout_fh.close()
            crash_inc = watchdog.handle_process_exit(exit_code, last_fast, expected_quit=expected_quit)
            if crash_inc is not None:
                stop_reason = "game_crashed"
                keep_sb = True  # preserve sandbox logs when an unhandled crash occurs

            if packager.records:
                verdict = "incident_found"
            elif bridge is None or stop_reason.startswith("error:"):
                verdict = "harness_error"  # nothing was played, so nothing was found clean
            else:
                verdict = "clean_soak"
            wf = int(last_fast.world_frame) if last_fast else 0
            final_st = recorder.write_status(
                "finished",
                world_frame=wf,
                stop_reason=stop_reason,
                verdict=verdict,
            )
            crash_at = next((r.metadata.get("crash_at") for r in packager.records if r.kind == "crash"), "")
            crash_dump = next((r.metadata.get("dump_path") for r in packager.records if r.fatal), "")
            result_doc = {
                "schema": f"{MODE_ID}/{SCHEMA_VERSION}",
                "session_id": self.session_id,
                "finished_at": datetime.now(UTC).isoformat(),
                "mode": "rt-play",
                "goal": self.opt.goal,
                "driver": self.decision_provider,
                "model": self.decision_model,
                "planner_driver": self.planner_provider,
                "planner_model": self.planner_model,
                "verdict": verdict,
                "stop_reason": stop_reason,
                "records": final_st["records"],
                "model_calls": final_st["model_calls"],
                "decision_errors": self.decision_errors,
                "world_frames": wf,
                "wall_s": final_st["wall_s"],
                "incidents_count": len(packager.records),
                "incidents": [
                    {
                        "id": r.incident_id,
                        "kind": r.kind,
                        "severity": r.severity,
                        "fatal": r.fatal,
                        "summary": r.summary,
                        "folder": str(r.folder),
                    }
                    for r in packager.records
                ],
                "run": {
                    "symbols": {"exe_path": str(exe), "exe_sha256": sym_manifest.exe_sha256},
                },
                "game": {
                    "final": {
                        "exit_code": exit_code,
                        "clean_exit": exit_code == 0,
                        "killed": not expected_quit and exit_code != 0,
                        "crash_at": crash_at or None,
                        "crash_dump": crash_dump or None,
                    }
                },
            }
            recorder.finalize(final_st, result_doc)
            if not keep_sb and self.sandbox.exists():
                with contextlib.suppress(Exception):
                    safe_remove_sandbox(self.sandbox)

        return result_doc

    def _control_loop(
        self,
        *,
        proc: subprocess.Popen[bytes],
        bridge: RtStreamBridge,
        video_tap: LiveVideoTap,
        recorder: FlightRecorder,
        watchdog: QaWatchdog,
    ) -> tuple[str, bool, FastTelemetry | None]:
        curiosity = CuriosityMemory()
        motor = MotorController(
            curiosity=curiosity,
            screen_width=self.opt.width,
            screen_height=self.opt.height,
        )
        blackboard = StrategicBlackboard()

        dec_future: concurrent.futures.Future[DecisionResult] | None = None
        dec_candidates: list[IntentCandidate] = []
        plan_future: concurrent.futures.Future[PlanResult] | None = None

        deadline = time.monotonic() + self.opt.wall_limit_s if self.opt.wall_limit_s > 0 else float("inf")
        last_telemetry_ts = 0.0
        last_status_ts = 0.0
        last_video_poll_ts = 0.0
        last_decision_ts = 0.0
        decisions_made = 0

        prev_mode = -1
        prev_menu = -1
        prev_cell = -1
        prev_hostiles_n = 0
        last_fast: FastTelemetry | None = None

        while True:
            now = time.monotonic()
            if now >= deadline:
                return "wall_limit", True, last_fast
            if self.opt.max_decisions > 0 and decisions_made >= self.opt.max_decisions:
                return "max_decisions", True, last_fast
            if _read_stop_requested(self.dir):
                return "operator_stopped", True, last_fast
            if (code := proc.poll()) is not None:
                if is_tool_kill_exit_code(code):
                    return "ended_by_tool", True, last_fast
                return "game_exited", False, last_fast

            fast = bridge.read_fast()
            last_fast = fast
            obs = bridge.read_json_obs() or {}

            # 1. Zero-pause 60 Hz local motor & reflex update (<0.3 ms)
            motor.tick(fast, obs, bridge)

            # 2. Poll GPU-blitted shared-memory video frame (~6-10 Hz)
            if (now - last_video_poll_ts) >= 0.10:
                last_video_poll_ts = now
                vframe = video_tap.poll_jpeg(active_sessions=self.opt.active_sessions_hint)
                if vframe is not None:
                    recorder.push_video_frame(vframe)

            # 3. 10 Hz out-of-band telemetry, rolling save ring & split-clock watchdog
            if (now - last_telemetry_ts) >= 0.10:
                last_telemetry_ts = now
                recorder.record_telemetry(fast, obs)
                fatal_inc = watchdog.check_live(
                    fast,
                    published_presents=video_tap.published_presents(),
                    now_mono=now,
                )
                if fatal_inc is not None:
                    return fatal_inc.kind, False, fast

                raw_nearby = obs.get("nearby") or []
                hostiles_now = sum(
                    1 for r in raw_nearby if isinstance(r, dict) and r.get("hostile") and not r.get("dead")
                )
                pre_door = fast.target_form_type == 24 and fast.target_ref != 0
                recorder.maybe_request_rolling_checkpoint(
                    bridge,
                    fast,
                    pre_door=pre_door,
                    in_combat=hostiles_now > 0,
                )
            else:
                hostiles_now = prev_hostiles_n

            # 4. Harvest completed async System-2 Strategic Blackboard update
            if plan_future is not None and plan_future.done():
                pres = plan_future.result()
                plan_future = None
                if pres.payload:
                    snap = blackboard.apply_plan(pres.payload)
                    recorder.record_decision(
                        role="planner",
                        provider=self.planner_provider,
                        model=self.planner_model,
                        world_frame=fast.world_frame,
                        intent={"type": "blackboard_update", "errand": snap.errand},
                        why=snap.errand,
                        usage=pres.usage,
                        latency_s=pres.latency_s,
                    )

            # 5. Harvest completed async System-1 Decision without pausing a single frame
            if dec_future is not None and dec_future.done():
                dres = dec_future.result()
                dec_future = None
                chosen = next(
                    (c for c in dec_candidates if c.intent_id == dres.chosen_id),
                    dec_candidates[0] if dec_candidates else None,
                )
                if chosen is not None:
                    motor.set_intent(chosen, fast)
                    decisions_made += 1
                    self.decision_errors += bool(dres.error)
                    recorder.record_decision(
                        role="decision",
                        provider=self.decision_provider,
                        model=self.decision_model,
                        world_frame=fast.world_frame,
                        intent=chosen.to_action_dict(),
                        why=dres.why,
                        probabilities=dres.probabilities,
                        visual_qa=dres.visual_qa,
                        usage=dres.usage,
                        cost_usd=dres.cost_usd,
                        latency_s=dres.latency_s,
                        error=dres.error,
                        model_obs_summary={
                            "cell": f"0x{fast.cell_id:08X}",
                            "cell_id": f"0x{fast.cell_id:08X}",
                            "pos": [round(v, 1) for v in fast.pos],
                            "hp": round(fast.hp, 1),
                            "max_hp": round(fast.max_hp, 1),
                            "mp": round(fast.mp, 1),
                            "fatigue": round(fast.fatigue, 1),
                            "mode": "game" if fast.mode == 1 else "menu",
                            "top_menu": fast.top_menu,
                            "visited_cells": len(curiosity.visited_cells),
                            "hud": (obs.get("hud") or [])[:4],
                        },
                    )
                    if dres.visual_qa:
                        watchdog.observe_visual_qa(dres.visual_qa, fast, now_mono=now)

                    top_p = max(dres.probabilities.values(), default=1.0)
                    if (
                        self.planner_provider != "off"
                        and plan_future is None
                        and blackboard.should_wake_planner(
                            cell_hex=f"0x{fast.cell_id:08X}",
                            need_planner_flag=dres.need_planner,
                            top_confidence=top_p,
                        )
                    ):
                        bb_cur = blackboard.snapshot()
                        plan_future = self.broker.submit_plan(
                            provider=self.planner_provider,
                            model=self.planner_model,
                            goal_text=str(self.goal["goal_text"]),
                            state_summary={
                                "cell_id": f"0x{fast.cell_id:08X}",
                                "pos": [round(v, 1) for v in fast.pos],
                                "hud": obs.get("hud") or [],
                                "visited_cells": len(curiosity.visited_cells),
                            },
                            current_errand=bb_cur.errand,
                            effort=self.opt.planner_effort,
                        )

            # 6. Event-driven + adaptive cruise dispatch for next System-1 Decision
            if dec_future is None and fast.valid:
                state_edge = (
                    fast.mode != prev_mode
                    or fast.top_menu != prev_menu
                    or fast.cell_id != prev_cell
                    or (hostiles_now > prev_hostiles_n)
                )
                cruise_s = self.broker.recommended_cruise_interval_s(
                    self.decision_provider,
                    active_sessions=self.opt.active_sessions_hint,
                    cadence_mode=self.opt.cadence_mode,
                )
                if state_edge or motor.needs_decision(fast) or (now - last_decision_ts) >= cruise_s:
                    prev_mode = fast.mode
                    prev_menu = fast.top_menu
                    prev_cell = fast.cell_id
                    prev_hostiles_n = hostiles_now
                    last_decision_ts = now

                    bb_hints = blackboard.snapshot().to_hints()
                    dec_candidates = enumerate_intents(
                        fast,
                        obs,
                        curiosity,
                        blackboard_hints=bb_hints,
                        name_index=self.name_index,
                        screen_width=self.opt.width,
                        screen_height=self.opt.height,
                    )
                    # Bootstrap immediate local motor intent on turn 0 so character never waits cold
                    if motor.active_intent is None and dec_candidates:
                        motor.set_intent(dec_candidates[0], fast)

                    d_spec = PROVIDERS_BY_ID[self.decision_provider]
                    want_img = (
                        d_spec.supports_vision
                        and self.opt.vision_mode != "off"
                        and (self.opt.vision_mode == "every" or motor._stuck_strikes > 0)
                    )
                    jpg = recorder.latest_jpeg() if want_img else None
                    state_summary = {
                        "mode": fast.mode,
                        "menu": fast.top_menu,
                        "cell": f"0x{fast.cell_id:08X}",
                        "pos": [round(v, 1) for v in fast.pos],
                        "hp": f"{fast.hp:.0f}/{fast.max_hp:.0f}",
                        "mp": round(fast.mp),
                        "visited_cells": len(curiosity.visited_cells),
                        "hud": (obs.get("hud") or [])[:3],
                    }
                    dec_future = self.broker.submit_decision(
                        provider=self.decision_provider,
                        model=self.decision_model,
                        goal_text=str(self.goal["goal_text"]),
                        state_summary=state_summary,
                        candidates=dec_candidates,
                        blackboard_hints=bb_hints,
                        jpeg_frame=jpg,
                        effort=self.opt.decision_effort,
                        session=self.session_id,
                    )

            if (now - last_status_ts) >= 1.0:
                last_status_ts = now
                recorder.write_status("playing", world_frame=fast.world_frame)

            time.sleep(0.016)


def run_multi_sessions(
    cfg: AppConfig,
    base_opt: RtSessionOptions,
    *,
    instances: int = 1,
    stagger_s: float = 3.5,
) -> list[dict[str, Any]]:
    """Run `1..12` concurrent real-time QA soak sessions sharing one Broker and one `.esm` cache."""
    n = max(1, min(int(cfg.play.max_total_games), int(instances)))
    esm_path = cfg.game_dir / "Data" / "Oblivion.esm"
    shared_names = (
        esm_names.load_index(esm_path, sessions_root(cfg) / "_cache") if esm_path.is_file() else None
    )
    broker = InferenceBroker(cfg, max_api_workers=max(4, n * 2), max_cli_workers=3)

    results: list[dict[str, Any]] = []
    res_lock = threading.Lock()

    def _run_one(idx: int) -> None:
        if idx > 0 and stagger_s > 0:
            time.sleep(idx * stagger_s)
        sid = (
            base_opt.session_id
            if (n == 1 and base_opt.session_id)
            else new_rt_session_id(prefix=f"rt{idx + 1}" if n > 1 else "rt")
        )
        opt_i = RtSessionOptions(
            build_id=base_opt.build_id,
            goal=base_opt.goal,
            start_mode=base_opt.start_mode,
            from_node=base_opt.from_node,
            seed_save=base_opt.seed_save,
            decision_provider=base_opt.decision_provider,
            decision_model=base_opt.decision_model,
            decision_effort=base_opt.decision_effort,
            planner_provider=base_opt.planner_provider,
            planner_model=base_opt.planner_model,
            planner_effort=base_opt.planner_effort,
            vision_mode=base_opt.vision_mode,
            cadence_mode=base_opt.cadence_mode,
            wall_limit_s=base_opt.wall_limit_s,
            max_decisions=base_opt.max_decisions,
            headless=base_opt.headless,
            keep_sandbox=base_opt.keep_sandbox,
            width=base_opt.width,
            height=base_opt.height,
            session_id=sid,
            label=base_opt.label or (f"batch #{idx + 1}/{n}" if n > 1 else ""),
            active_sessions_hint=n,
        )
        runner = RtSessionRunner(cfg, opt_i, broker=broker, name_index=shared_names)
        out = runner.run()
        with res_lock:
            results.append(out)

    try:
        if n == 1:
            _run_one(0)
        else:
            threads = [threading.Thread(target=_run_one, args=(i,), daemon=False) for i in range(n)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
    finally:
        broker.close()
    return results


def add_rt_play_parser(sub: Any) -> None:
    rt = sub.add_parser(
        "rt-play",
        help="Zero-pause 60 Hz real-time AI QA soak runner (1..12 concurrent sessions)",
    )
    rsub = rt.add_subparsers(dest="rt_cmd", required=True)

    prov = rsub.add_parser("providers", help="List subscription CLI harnesses and API providers + readiness")
    prov.add_argument("--json", action="store_true")

    st = rsub.add_parser("start", help="Launch 1..12 concurrent zero-pause 60 Hz real-time QA sessions")
    st.add_argument("--build-id", type=int, required=True)
    st.add_argument(
        "--goal", default="soak_explore", help="soak_explore (default), new_game, weye_exit, etc."
    )
    st.add_argument(
        "--start-mode",
        choices=("", "seed", "new", "save"),
        default="",
        help="Optional starting-point override (seed, new, or save)",
    )
    st.add_argument("--from-node", default="", help="Start from a saved checkpoint node ID")
    st.add_argument("--alignment", default="", help="Moral compass of a character who has none yet: "
                                                    "lawful_good to chaotic_evil, or random")
    st.add_argument("--seed-save", type=Path, default=None, help="Explicit .ess save file to start from")
    st.add_argument(
        "--decision-provider",
        choices=tuple(PROVIDERS_BY_ID),
        default="heuristic-soak",
        help="System-1 fast decision backend (subscription CLI, Decision API, Chat API, or heuristic-soak)",
    )
    st.add_argument(
        "--decision-model", default="", help="Model ID for System-1 (uses provider default if empty)"
    )
    st.add_argument("--decision-effort", default="low", help="Reasoning effort for CLI/thinking models")
    st.add_argument(
        "--planner-provider",
        choices=("off", "same", *(p.id for p in PROVIDER_SPECS if "planner" in p.roles)),
        default="off",
        help="Async System-2 Strategic Blackboard provider (default: off)",
    )
    st.add_argument("--planner-model", default="", help="Model ID for System-2 planner")
    st.add_argument("--planner-effort", default="medium")
    st.add_argument("--vision", choices=("every", "anomaly_only", "off"), default="every")
    st.add_argument("--cadence", choices=("adaptive", "fast", "soak"), default="adaptive")
    st.add_argument("--instances", type=int, default=1, help="Concurrent game instances to launch (1..12)")
    st.add_argument("--wall-limit-s", type=float, default=1800.0, help="Wall-clock duration in seconds")
    st.add_argument("--recoveries", type=int, choices=range(4), default=3,
                    help="How often she goes on from an earlier save after a death (one game only)")
    st.add_argument("--max-decisions", type=int, default=0, help="Optional cap on System-1 decisions")
    st.add_argument("--visible", action="store_true", help="Show the SDL game window instead of headless")
    st.add_argument("--keep-sandbox", action="store_true")
    st.add_argument("--session-id", default="")
    st.add_argument("--label", default="")

    stat = rsub.add_parser("status", help="Inspect live or finished rt-play session status")
    stat.add_argument("session_id")

    stp = rsub.add_parser("stop", help="Request clean shutdown of a running rt-play session")
    stp.add_argument("session_id")

    rev = rsub.add_parser(
        "review", help="Review a session, sealed chapter or flight log",
        description="Review turns.jsonl(.xz), sealed chapters or flight_log telemetry and decisions.",
    )
    rev.add_argument("session_id", help="Session ID or path to a session or sealed chapter directory")
    rev.add_argument("--limit", type=int, default=25, help="Findings to print (all are in review.json)")


def rt_play_main(cfg: AppConfig, args: argparse.Namespace) -> int:
    if args.rt_cmd == "providers":
        rows = []
        for spec in PROVIDER_SPECS:
            rd = provider_readiness(cfg, spec.id)
            rows.append(
                {
                    "id": spec.id,
                    "label": spec.label,
                    "category": spec.category,
                    "roles": list(spec.roles),
                    "default_decision_model": spec.default_decision_model,
                    "default_planner_model": spec.default_planner_model,
                    **rd,
                }
            )
        if args.json:
            print(json.dumps({"providers": rows}, indent=2))
        else:
            for r in rows:
                mark = "READY" if r["ready"] else "MISSING"
                print(
                    f"{r['id']:<18} [{mark:<7}] ({r['category']:<12}) "
                    f"S1={r['default_decision_model'] or '-':<24} {r['reason']}"
                )
        return 0

    if args.rt_cmd == "status":
        d = sessions_root(cfg) / args.session_id
        st = store.current_status(d)
        if st is None:
            print(f"error: Unknown session {args.session_id!r}", file=sys.stderr)
            return 1
        print(json.dumps(st, indent=2))
        return 0

    if args.rt_cmd == "review":
        d = sessions_root(cfg) / args.session_id
        import lzma

        from vibqa.play.soak.recording import available

        try:
            if not available(d):
                raise ValueError(f"No recorded turns or flight log for {args.session_id!r}")
            print(review.text(review.write(d), args.limit))
        except (OSError, ValueError, lzma.LZMAError, EOFError) as exc:
            print(f"Cannot review session — {exc}", file=sys.stderr)
            return 1
        return 0

    if args.rt_cmd == "stop":
        d = sessions_root(cfg) / args.session_id
        if not d.is_dir():
            print(f"error: Unknown session {args.session_id!r}", file=sys.stderr)
            return 1
        request_rt_stop(d)
        print(json.dumps({"session_id": args.session_id, "command": "stop"}))
        return 0

    if args.rt_cmd == "start":
        rd = provider_readiness(cfg, args.decision_provider)
        if not rd["ready"]:
            print(
                f"error: Decision provider {args.decision_provider!r} not ready: {rd['reason']}",
                file=sys.stderr,
            )
            return 1
        if args.planner_provider not in ("off", "same"):
            prd = provider_readiness(cfg, args.planner_provider)
            if not prd["ready"]:
                print(
                    f"error: Planner provider {args.planner_provider!r} not ready: {prd['reason']}",
                    file=sys.stderr,
                )
                return 1

        if args.goal != lives.SOAK:
            return lives.start(cfg, args, new_rt_session_id)

        if not shim_supports_rt(cfg.shim_dll):
            print(
                f"error: {cfg.shim_dll} has no realtime stream: run `vibqa build-shim`, "
                "or point VIBQA_SHIM_DLL at a newer DLL",
                file=sys.stderr,
            )
            return 1

        opt = RtSessionOptions(
            build_id=args.build_id,
            goal=args.goal,
            start_mode=args.start_mode,
            from_node=args.from_node,
            seed_save=args.seed_save,
            decision_provider=args.decision_provider,
            decision_model=args.decision_model,
            decision_effort=args.decision_effort,
            planner_provider=args.planner_provider,
            planner_model=args.planner_model,
            planner_effort=args.planner_effort,
            vision_mode=args.vision,
            cadence_mode=args.cadence,
            wall_limit_s=args.wall_limit_s,
            max_decisions=args.max_decisions,
            headless=not args.visible,
            keep_sandbox=args.keep_sandbox,
            session_id=args.session_id,
            label=args.label,
        )
        outs = run_multi_sessions(cfg, opt, instances=args.instances)
        print(json.dumps({"sessions": outs}, indent=2))
        if any(o.get("stop_reason") == "game_crashed" for o in outs):
            return 2
        return 1 if any(o.get("verdict") == "harness_error" for o in outs) else 0

    return 1
