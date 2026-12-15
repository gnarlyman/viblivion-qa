"""One AI play session: sandbox, headless launch, mailbox loop, pre-roll, limits, artifacts (spec 6.3).

A session owns exactly one Oblivion64.exe. It is not a DB run: it reads the `builds` table to find the
EXE and never writes to the database. Every exit path (normal end, exception, Ctrl+C) stops the game,
kills it if it does not quit, writes a terminal result.json and removes the sandbox unless asked to keep it.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import random
import shutil
import subprocess
import time
import urllib.request
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from vibqa.compare.ess_diff import parse_ess
from vibqa.config import AppConfig
from vibqa.play import checkpoints, journal, navgrid, skills, store
from vibqa.play import protocol as P
from vibqa.play import v3 as V3
from vibqa.play.drivers import Decision, DecisionRequest, Driver
from vibqa.play.esm_names import NameIndex, load_index
from vibqa.play.judge import judge_for, load_goal
from vibqa.play.symbols import SymbolCheckError, SymbolManifest, check_symbols
from vibqa.play.viewer import bmp_to_png, render_timeline
from vibqa.procinfo import own_process_identity, probe_process
from vibqa.runners.common import kill_process_tree
from vibqa.runners.viblivion_runner import pdb_rvas_env_value, shim_dll_identity
from vibqa.sandbox import create_junction, safe_remove_sandbox, write_instance_ini

PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"
RULES_FILE = PROMPTS_DIR / "driver_v1.txt"


def rules_file(senses: int = 1) -> Path:
    """Driver system prompt: v1 (session 1), v2 (nearby and go_to, spec 14.4), v3 (Go Fish, spec 16)."""
    return PROMPTS_DIR / {1: "driver_v1.txt", 2: "driver_v2.txt"}.get(int(senses), "driver_v3.txt")


RECENT_TURNS = 8
_STATIC_MANIFEST_KEYS = frozenset(
    (
        "session_id", "created_at", "label", "goal", "goal_text", "goal_sha256", "build", "driver",
        "model", "prompt_file", "senses", "prompt_sha256", "options", "shim", "seed_save_sha256",
        "from_node", "lineage",
    )
)
STATUS_MIN_S = 0.25  # status.jsonl lines without a state or turn change: at most 4 a second (live view)
PID_STARTED = own_process_identity()[1]  # with pid: a reused pid is not this session's owner
OUTSIDE_CONFIRM_TURNS = 10
OUTSIDE_CONFIRM_CAP = 30
TRANSPORT_ERRORS = ("launch_failed", "empty output")
TRANSPORT_RETRIES = 3
TRANSPORT_BACKOFF_S = 10.0
FIRST_POS_TOLERANCE = 64.0
PREROLL_ATTEMPTS = 3


class SessionEnd(Exception):
    """Ends the session with a stop reason (and an optional detail)."""

    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason
        self.detail = detail


@dataclass(slots=True)
class PlayOptions:
    goal: str = "weye_exit"
    start_seed: int | None = None
    max_turns: int = 80
    driver_timeout_s: float = 120.0
    wall_limit_s: float = 4 * 3600.0
    max_active_ms: int = 15 * 60 * 1000
    hold_timeout_s: int = 900
    keep_sandbox: bool = False
    width: int = 640
    height: int = 480
    obs_timeout_s: float = 180.0
    skip_idle_check: bool = False
    hold_delays_s: list[float] = field(default_factory=list)  # T4: real delay before each act file
    label: str = ""
    senses: int = 1  # 1: session 1; 2: nearby, hp, go_to (spec 14); 3: compass, menus, combat (spec 16)
    from_node: str = ""  # start from this save-tree node (vibqa.play.checkpoints) instead of the goal's seed
    cross_build: bool = False  # allow a node saved on another build
    checkpoints: bool = True  # quicksave a save-tree node when a watched quest stage completes


def new_session_id() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S") + "_" + os.urandom(2).hex()


def sessions_root(cfg: AppConfig) -> Path:
    # `<artifacts_root>/play` is already a manual-play install, so sessions live under ai_sessions/.
    return cfg.artifacts_root / "ai_sessions"


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def oblivion_processes() -> list[str]:
    """Names and PIDs of running Oblivion*.exe processes (any instance on the host)."""
    if os.name != "nt":
        return []
    try:
        res = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return []
    out = []
    for line in res.stdout.splitlines():
        parts = [p.strip('"') for p in line.split('","')]
        if parts and parts[0].lower().startswith("oblivion"):
            out.append(f"{parts[0]}:{parts[1] if len(parts) > 1 else '?'}")
    return out


def host_busy(cfg: AppConfig) -> list[str]:
    """Reasons the host is not idle: running batches or runs on the WebUI server, or Oblivion processes."""
    reasons: list[str] = []
    base = f"http://{cfg.web_host}:{cfg.web_port}"
    for path in ("/api/batches", "/api/active"):
        try:
            with urllib.request.urlopen(base + path, timeout=5) as resp:
                doc = json.loads(resp.read().decode("utf-8"))
        except (OSError, ValueError):
            continue  # no server: nothing queued through it
        if path == "/api/batches":
            running = [b.get("id") for b in doc.get("batches", []) if b.get("status") == "running"]
            if running:
                reasons.append(f"batches running: {running}")
        else:
            if doc.get("active_runs"):
                reasons.append(f"active runs: {[r.get('id') for r in doc['active_runs']]}")
            jobs = [j.get("id") for j in doc.get("jobs", []) if j.get("status") == "running"]
            if jobs:
                reasons.append(f"jobs running: {jobs}")
    procs = oblivion_processes()
    if procs:
        reasons.append(f"Oblivion processes: {procs}")
    return reasons


def play_ini_overrides() -> list[tuple[str, str, str]]:
    """Spec 6.3 step 3 (no fHarnessQuitAfter, sHarnessConsole or sHarnessShots)."""
    return [
        ("General", "sHarnessLoadSave", "weye"),
        ("General", "fHarnessLoadDelay", "1.5"),
        ("General", "bHarnessAlwaysActive", "1"),
        ("General", "bHarnessGodMode", "0"),
        ("General", "fHarnessGameHour", "-1"),
        ("Display", "iRHIWorkerThreads", "0"),
        ("Display", "iMaxFPS", "0"),
        ("Audio", "bMusicEnabled", "0"),
    ]


def preroll_plan(seed: int) -> list[dict[str, Any]]:
    """Seeded random walk (spec 6.3 step 6): 3-6 x (look -180..180, move forward 300..1500 ms) + a look."""
    rng = random.Random(int(seed))
    steps: list[dict[str, Any]] = []
    for _ in range(rng.randint(3, 6)):
        steps.append(
            {
                "type": "look",
                "yaw_deg": round(rng.uniform(-180.0, 180.0), 1),
                "pitch_deg": 0.0,
                "stop_on_target": False,
            }
        )
        steps.append(
            {"type": "move", "dir": "forward", "ms": float(rng.randint(300, 1500)), "stop_on_target": False}
        )
    steps.append(
        {
            "type": "look",
            "yaw_deg": round(rng.uniform(-180.0, 180.0), 1),
            "pitch_deg": 0.0,
            "stop_on_target": False,
        }
    )
    return steps


def preroll_accepts(end: dict[str, Any], priv: dict[str, Any]) -> bool:
    """A pre-roll's end is usable: in game mode, in the goal's start cell (when it names one) and, when the
    goal names a door (weye_exit's door_ref), not already looking at it."""
    if int(end.get("mode", 0)) != 1:
        return False
    if priv.get("start_cell") and P.fmt_id(P.parse_hex_id(end.get("cell_id"))) != priv["start_cell"]:
        return False
    door = priv.get("door_ref")
    if door:
        tgt = end.get("target") if isinstance(end.get("target"), dict) else None
        if tgt and P.fmt_id(P.parse_hex_id(tgt.get("ref"))) == door:
            return False
    return True


def _change(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    if before.get("pos") and after.get("pos"):
        out["dpos"] = [
            round(float(a) - float(b), 2) for a, b in zip(after["pos"], before["pos"], strict=False)
        ]
        out["dist_xy"] = round(math.dist(before["pos"][:2], after["pos"][:2]), 2)
    yb, ya = P.yaw_deg_of(before), P.yaw_deg_of(after)
    if yb is not None and ya is not None:
        out["dyaw_deg"] = round(P.wrap180(ya - yb), 3)
    pb, pa = P.pitch_deg_of(before), P.pitch_deg_of(after)
    if pb is not None and pa is not None:
        out["dpitch_deg"] = round(pa - pb, 3)
    if before.get("cell_id") != after.get("cell_id"):
        out["cell"] = [before.get("cell_id"), after.get("cell_id")]
    tb = (before.get("target") or {}).get("ref") if isinstance(before.get("target"), dict) else None
    ta = (after.get("target") or {}).get("ref") if isinstance(after.get("target"), dict) else None
    if tb != ta:
        out["target"] = [tb, ta]
    if before.get("mode") != after.get("mode"):
        out["mode"] = [before.get("mode"), after.get("mode")]
    return out


class PlaySession:
    """Drive one game through the mailbox. `popen` is injectable for tests (a fake game)."""

    def __init__(
        self,
        cfg: AppConfig,
        *,
        exe_path: Path,
        build: dict[str, Any],
        driver: Driver,
        options: PlayOptions,
        session_id: str | None = None,
        popen: Any = None,
        symbol_check: Any = None,
    ) -> None:
        self.cfg = cfg
        self.exe = Path(exe_path)
        self.build = build
        self.driver = driver
        self.opt = options
        self.id = session_id or new_session_id()
        self.dir = sessions_root(cfg) / self.id
        self.mailbox = self.dir / "mailbox"
        self.frames = self.dir / "frames"
        self.sandbox = cfg.sandboxes_dir / f"ai_{self.id}"
        self._popen = popen or subprocess.Popen
        self._symbol_check = symbol_check or check_symbols
        self.goal = load_goal(options.goal)
        self.names: dict[str, str] = {
            str(k).upper(): str(v) for k, v in (self.goal.get("names") or {}).items()
        }
        self.rules_path = rules_file(options.senses)
        self.rules = self.rules_path.read_text(encoding="utf-8")
        self.names_index: NameIndex | None = None
        self.proc: Any = None
        self.seq = 0
        self.turns: list[dict[str, Any]] = []
        self.turn_index = 0
        self.world0: int | None = None
        self.model_world0: int | None = None
        self.cur: dict[str, Any] = {}
        self.manifest: dict[str, Any] = {}
        self.symbols: SymbolManifest | None = None
        self.tokens = {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0}
        self.cost = 0.0
        self.model_calls = 0
        self.state = "starting"
        self.attempt = 0
        self.t_start = time.monotonic()
        self.forced_stop = False
        self.verdict: dict[str, Any] | None = None
        self._hold_i = 0
        self._invalid_streak = 0
        self.frame0: str | None = None
        # Live files are append-only journals held open for the whole session (vibqa.play.journal, H-192).
        self._journals: dict[str, journal.Journal] = {}
        self._status_key: tuple[Any, ...] | None = None
        self._status_at = 0.0
        self._unsaved_turns: list[dict[str, Any]] = []  # turn records an append failed for: retried next
        self.frame_n = 0  # frames/tNNNN.png counter across launch attempts
        self._ctl_pos = 0
        self._ctl_cmd: str | None = None
        # Save tree (vibqa.play.checkpoints): the node this session starts from, the nodes it saves.
        self.node: dict[str, Any] | None = None
        if options.from_node:
            self.node = checkpoints.load(sessions_root(cfg), options.from_node, verify=True)
        if self.node is not None and options.start_seed is not None:
            raise ValueError("--from-node starts from the node's own pose: no --start-seed pre-roll")
        if self.node is not None:
            nb = (self.node.get("build") or {}).get("id")
            if nb is not None and nb != build.get("id") and not options.cross_build:
                # A save carries the game state of the build that wrote it; on another build the test would
                # mix two builds' play. Allowed on request, and recorded in the manifest and verdict.
                raise ValueError(
                    f"node {options.from_node} was saved on build {nb}, this session is build "
                    f"{build.get('id')} (--cross-build to start from it anyway)"
                )
        self.nodes: list[dict[str, Any]] = []
        self._ck_sig: dict[str, tuple[int, ...]] = {}
        self._ck_due: dict[str, list[int]] = {}
        self._ck_wait: str | None = None
        self._ck_parent: str = ""

    # ---- artifacts ----

    def _journal(self, name: str) -> journal.Journal:
        j = self._journals.get(name)
        if j is None:
            j = self._journals[name] = journal.Journal(self.dir / name)
        return j

    def _append(self, name: str, obj: Any) -> None:
        """Append to a viewing-only journal (status, events, driver_io): never end a session over it."""
        try:
            self._journal(name).append(obj)
        except OSError:
            pass

    def _status(self, *, force: bool = False, **extra: Any) -> None:
        """One compact line in status.jsonl (its last line is the current state): on a change of state or
        turn, at most once a second otherwise. The observation itself goes to events.jsonl."""
        turn = sum(1 for t in self.turns if t.get("actor") in ("model", "human"))
        key = (self.state, turn, self.attempt, bool(extra))
        now = time.monotonic()
        if not force and key == self._status_key and now - self._status_at < STATUS_MIN_S:
            return
        self._status_key, self._status_at = key, now
        st = {
            "session_id": self.id,
            "state": self.state,
            "goal": self.opt.goal,
            "driver": self.driver.name,
            "model": self.driver.model,
            "turn": turn,
            "records": len(self.turns),
            "seq": self.seq,
            "attempt": self.attempt,
            "t_ms": self._t_ms(),
            "tokens": self.tokens,
            "cost_usd": round(self.cost, 6),
            "model_calls": self.model_calls,
            "latest_frame": self._latest_frame(),
            "pid": os.getpid(),
            "pid_started": PID_STARTED,
            "game_pid": getattr(self.proc, "pid", None),
            "updated_at": _now(),
        }
        if self._ctl_cmd:
            st["control"] = self._ctl_cmd
        if self.verdict:
            st["verdict"] = self.verdict.get("verdict")
        st.update(extra)
        self._append("status.jsonl", st)

    def _append_turn(self, rec: dict[str, Any]) -> None:
        """turns.jsonl takes complete records only, never rewritten. A failed append keeps the record in
        memory and is retried with the next one (the judge reads self.turns, not the file)."""
        self._unsaved_turns.append(rec)
        try:
            j = self._journal("turns.jsonl")
            while self._unsaved_turns:
                j.append(self._unsaved_turns[0])
                self._unsaved_turns.pop(0)
        except OSError:
            pass

    def _event(self, rec: dict[str, Any]) -> None:
        """One small line per model turn in events.jsonl: the WebUI's turn log reads this tail instead of
        turns.jsonl (megabytes of raw observations)."""
        res = rec.get("result") or {}
        sk = res.get("go_to") if isinstance(res.get("go_to"), dict) else {}
        mo = rec.get("model_obs_after") or rec.get("model_obs") or {}
        dec = rec.get("decision") or {}
        dia = res.get("dialogue") if isinstance(res.get("dialogue"), dict) else {}
        ev = {
            "model_turn": rec.get("model_turn"),
            "at": _now(),
            "t_ms": self._t_ms(),
            "actor": rec.get("actor"),
            "action": rec.get("action"),
            "why": dec.get("why"),
            "note": dec.get("note") or None,
            "outcome": sk.get("outcome") or res.get("stop_reason"),
            "frame": self._latest_frame(),
            "mode": mo.get("mode"),
            "hp": mo.get("hp"),
            "quest": (mo.get("quest") or {}).get("name") if isinstance(mo.get("quest"), dict) else None,
            "inventory": mo.get("inventory"),
            "heard": [str(x)[:300] for x in (dia.get("lines") or [])][:8] or None,
            "cost_usd": round(self.cost, 4),
            "model_obs": mo or None,  # what the model sees next: the WebUI's observation panel
            "checkpoint": rec.get("checkpoint"),
        }
        self._append("events.jsonl", {k: v for k, v in ev.items() if v is not None})

    def _latest_frame(self) -> str | None:
        for t in reversed(self.turns):
            if t.get("frame"):
                return t["frame"]
        return self.frame0

    def _t_ms(self) -> int:
        if self.model_world0 is None or not self.cur:
            return 0
        return int(round((int(self.cur.get("world_frame", 0)) - self.model_world0) * 1000 / P.SHIM_FPS))

    # ---- preflight / sandbox / launch ----

    def name_of(self, ref: str | None, base: str | None) -> str | None:
        """Display name: the goal's reviewed names first, then the master file index (senses v2)."""
        for key in (ref, base):
            if key and key in self.names:
                return self.names[key]
        return self.names_index.name_of(ref, base) if self.names_index is not None else None

    def _model_obs(self, obs: dict[str, Any], turn: int, last: dict[str, Any] | None) -> dict[str, Any]:
        assert self.model_world0 is not None
        if self.opt.senses >= 3:
            return V3.model_observation_v3(
                obs,
                turn=turn,
                world0=self.model_world0,
                names=self.names,
                last=last,
                name_of=self.name_of,
                quests=self.names_index.quests if self.names_index is not None else None,
                items={str(k).upper(): str(v) for k, v in (self.goal.get("inventory_items") or {}).items()},
                width=self.opt.width,
                height=self.opt.height,
                heard=self.heard,
            )
        return P.model_observation(
            obs,
            turn=turn,
            world0=self.model_world0,
            names=self.names,
            last=last,
            senses=self.opt.senses,
            name_of=self.name_of,
        )

    SLOT_POLL_S = 15.0

    def _wait_for_slot(self) -> None:
        """Admission (docs/AI_PLAY_DESIGN.md, "Scheduling and isolation"): start once this game fits under
        the host's ceiling of Viblivion games, counting other agents' sweeps and play sessions; wait (state
        `waiting_slot`, reason in status.jsonl) up to `[play] slot_wait_s`, then refuse `host_busy`. Sweeps
        and runs go on undisturbed: a session never pauses, stops or slows them."""
        cap = int(self.cfg.play.max_total_games)
        deadline = time.monotonic() + float(self.cfg.play.slot_wait_s)
        while True:
            # Check and take the slot under one host-wide lock: the `admitted` status line is what the next
            # session's count sees, so it is written before the lock is released.
            with store.AdmissionLock(sessions_root(self.cfg)):
                use = store.slots_in_use(sessions_root(self.cfg), self.cfg.db_path, exclude=self.id)
                self.manifest["admission"] = {**use, "cap": cap, "at": _now()}
                if use["in_use"] + 1 <= cap:
                    self.state = "admitted"
                    self._status(force=True)
                    return
            why = (
                f"{use['in_use']} of {cap} game slots in use ({use['processes']} Oblivion64 running, "
                f"sweeps reserve {use['sweep_reserved']}, {len(use['play_sessions'])} play sessions)"
            )
            if time.monotonic() >= deadline:
                raise SessionEnd("host_busy", why)
            if self._control() == "stop":
                raise SessionEnd("stopped", "stopped while waiting for a game slot")
            self.state = "waiting_slot"
            self._status(waiting_reason=why)
            time.sleep(self.SLOT_POLL_S)

    def preflight(self) -> None:
        try:
            if self.opt.senses >= 2:
                self.symbols = self._symbol_check(self.exe, senses=self.opt.senses)
            else:
                self.symbols = self._symbol_check(self.exe)
        except SymbolCheckError as exc:
            raise SessionEnd("symbols_refused", f"{exc.reason}: {exc.detail}") from exc
        if not self.opt.skip_idle_check:
            self._wait_for_slot()
        else:  # takes a slot unasked, but still counts for the sessions after it
            self.state = "admitted"
            self._status(force=True)
        if not self.cfg.shim_dll.is_file():
            raise SessionEnd("shim_missing", str(self.cfg.shim_dll))
        if self.opt.senses >= 2:
            esm = self.cfg.game_dir / "Data" / "Oblivion.esm"
            if esm.is_file():  # without it only the goal's reviewed names are shown
                self.names_index = load_index(esm, sessions_root(self.cfg) / "_cache")
                if self.opt.senses >= 3:  # pathgrid routes for go_to {marker}
                    self.nav = navgrid.load(esm, sessions_root(self.cfg) / "_cache")
            self.manifest["names_index"] = self.names_index.source if self.names_index else None

    def _stage_sandbox(self) -> None:
        if self.sandbox.exists():
            safe_remove_sandbox(self.sandbox)
        sb = self.sandbox
        (sb / "Saves").mkdir(parents=True, exist_ok=True)
        shutil.copy2(self.exe, sb / self.exe.name)
        for sub in ("viblivion", "VkShaders", "Glyphs"):
            src = self.exe.parent / sub
            if src.is_dir():
                shutil.copytree(src, sb / sub, dirs_exist_ok=True)
        sdl = sb / "viblivion" / "SDL2.dll"
        if not sdl.is_file():
            raise SessionEnd("runtime_missing", f"{sdl} missing")
        sdl.replace(sb / "viblivion" / "SDL2_real.dll")
        shutil.copy2(self.cfg.shim_dll, sdl)
        for name in ("Plugins.txt", "DLCList.txt"):
            shutil.copy2(self.cfg.sandbox_config_dir / name, sb / name)
        shutil.copy2(self.seed_save(), sb / "Saves" / "weye.ess")
        write_instance_ini(
            self.cfg.sandbox_config_dir,
            sb,
            width=self.opt.width,
            height=self.opt.height,
            engine="viblivion",
            extra_overrides=play_ini_overrides(),
        )
        create_junction(sb / "Data", self.cfg.game_dir / "Data")

    def seed_save(self) -> Path:
        if self.node is not None:
            return Path(self.node["save"])
        return self.cfg.sandbox_config_dir / "Saves" / str(self.goal.get("seed_save", "weye.ess"))

    def _parent_node(self) -> str:
        return self.node["node_id"] if self.node is not None else "seed:" + self.seed_save().name

    def _maybe_checkpoint(self) -> dict[str, Any] | None:
        """After a model turn: a newly completed watched stage makes a node due; it is saved on the first
        quiet turn (checkpoints.why_not_quiet), parented to the last node this session saved or started
        from."""
        if not self.opt.checkpoints or self.opt.senses < 3:
            return None
        sig = checkpoints.quest_signature(self.cur)
        added = checkpoints.new_stages(self._ck_sig, sig)
        if added:
            for q, v in added.items():
                self._ck_due[q] = sorted({*self._ck_due.get(q, []), *v})
            self._ck_sig = sig
        if not self._ck_due:
            return None
        why = checkpoints.why_not_quiet(self.cur)
        if why is not None:
            self._ck_wait = why
            return None
        trigger = {"stages_done": self._ck_due, "deferred_by": self._ck_wait}
        self._ck_due, self._ck_wait = {}, None
        node = checkpoints.commit(self, sessions_root(self.cfg), trigger=trigger, parent=self._ck_parent)
        self.nodes.append(node)
        if "node_id" in node:
            self._ck_parent = node["node_id"]
        return node

    def _env(self) -> dict[str, str]:
        strip = ("VK_RHI_", "VIBQA_", "TES4_GUARD_HEAP", "TES4_ALLOW_MULTI")
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith(strip)}
        assert self.symbols is not None
        headless = os.environ.get("VIBQA_HEADLESS", "1").strip() != "0"
        rvas = {k: v for k, v in self.symbols.shim_rvas().items() if k != "harness_shots"}
        env.update(
            {
                "TES4_USER_DIR": str(self.sandbox),
                "TES4_ALLOW_MULTI": "1",
                "VIBQA_SHIM_ENABLED": "1",
                "VIBQA_HEADLESS": "1" if headless else "0",
                "VIBQA_SHIM_FPS": str(P.SHIM_FPS),
                "VIBQA_ANCHOR_MODE": "world",
                "VIBQA_DRAIN": "1",
                "VIBQA_PDB_RVAS": pdb_rvas_env_value(rvas, include_thread_procs=True),
                "VIBQA_SHIM_LOG": str(
                    self.dir / ("shim.log" if not self.attempt else f"shim_attempt{self.attempt}.log")
                ),
                "VIBQA_TURN_DIR": str(self.mailbox),
                "VIBQA_TURN_OWNER_PID": str(os.getpid()),
                "VIBQA_TURN_HOLD_TIMEOUT_S": str(int(self.opt.hold_timeout_s)),
            }
        )
        watch = str((self.goal.get("private") or {}).get("watch") or "")
        if self.opt.senses >= 3 and watch:
            env["VIBQA_TURN_WATCH"] = watch
        return env

    def _launch(self) -> None:
        # One mailbox per launch attempt, created fresh: nothing a reader may hold is renamed or removed.
        self.mailbox = self.dir / ("mailbox" if not self.attempt else f"mailbox_attempt{self.attempt}")
        self.mailbox.mkdir(parents=True)
        self.frames.mkdir(parents=True, exist_ok=True)
        self._stage_sandbox()
        env = self._env()
        self.manifest.setdefault("launches", []).append(
            {
                "attempt": self.attempt,
                "at": _now(),
                "env": {k: v for k, v in env.items() if k.startswith(("VIBQA_", "TES4_"))},
                "ini_overrides": play_ini_overrides(),
            }
        )
        out = (self.dir / "vib_stdout.log").open("ab")
        try:
            self.proc = self._popen(
                [str(self.sandbox / self.exe.name)],
                cwd=str(self.sandbox),
                env=env,
                stdout=out,
                stderr=subprocess.STDOUT,
            )
        finally:
            out.close()
        self.seq = 0
        self.state = "booting"
        self._status()

    def _stop_game(self, *, timeout_s: float = 30.0) -> dict[str, Any]:
        """Write the stop file, wait for a clean quit, kill the tree if needed."""
        info: dict[str, Any] = {"clean_exit": None, "killed": False, "exit_code": None}
        if self.proc is None:
            return info
        try:
            if self.mailbox.is_dir():
                (self.mailbox / "stop").write_text("stop\n", encoding="ascii")
        except OSError:
            pass
        t0 = time.monotonic()
        while self.proc.poll() is None and time.monotonic() - t0 < timeout_s:
            time.sleep(0.1)
        if self.proc.poll() is None:
            kill_process_tree(self.proc)
            info["killed"] = True
        info["exit_code"] = self.proc.poll()
        info["clean_exit"] = not info["killed"]
        info["quit_s"] = round(time.monotonic() - t0, 2)
        self.proc = None
        return info

    # ---- mailbox ----

    def _check_shim_end(self) -> None:
        ge = self.mailbox / "gate_error.json"
        if ge.is_file():
            raise SessionEnd("gate_error", ge.read_text(encoding="utf-8", errors="replace").strip())
        ex = self.mailbox / "shim_exit.json"
        if ex.is_file():
            text = ex.read_text(encoding="utf-8", errors="replace").strip()
            if (
                self._control() == "stop"
            ):  # `vibqa play stop` mid-turn: the shim quit on the mailbox stop file
                self.forced_stop = True
                raise SessionEnd("stopped", text)
            raise SessionEnd("shim_exit", text)

    def _wait_obs(self, seq: int, timeout_s: float) -> dict[str, Any]:
        path = self.mailbox / f"obs_{seq:06d}.json"
        rej = self.mailbox / f"reject_{seq - 1:06d}.json"
        t0 = time.monotonic()
        while True:
            if path.is_file():
                try:
                    return json.loads(path.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    time.sleep(0.01)
                    continue
            if rej.is_file():
                raise SessionEnd(
                    "shim_rejected_action", rej.read_text(encoding="utf-8", errors="replace").strip()
                )
            self._check_shim_end()
            if self.proc is not None and self.proc.poll() is not None:
                raise SessionEnd("game_exited", f"exit code {self.proc.poll()} before obs {seq}")
            self._check_wall()
            if time.monotonic() - t0 > timeout_s:
                raise SessionEnd("obs_timeout", f"no obs {seq} after {timeout_s:.0f} s")
            time.sleep(0.005)

    def _check_wall(self) -> None:
        if time.monotonic() - self.t_start > self.opt.wall_limit_s:
            raise SessionEnd("wall_limit", f"{self.opt.wall_limit_s:.0f} s")

    def _frame_png(self, seq: int) -> str | None:
        bmp = self.mailbox / f"frame_{seq:06d}.bmp"
        png = self.frames / f"t{self.frame_n:04d}.png"  # one numbering across attempts: written once each
        for _ in range(20):
            if bmp.is_file() and bmp.stat().st_size > 54:
                break
            time.sleep(0.01)
        if bmp_to_png(bmp, png):
            self.frame_n += 1
            return f"frames/{png.name}"
        return None

    # ---- turns ----

    def execute(
        self,
        action: dict[str, Any],
        *,
        actor: str,
        phase: str,
        decision: dict[str, Any] | None = None,
        model_obs: dict[str, Any] | None = None,
        turnfile: P.TurnFile | None = None,
        defer: bool = False,
    ) -> dict[str, Any]:
        """Compile one physical action (or run a prepared turn file), hand it to the shim, wait for the
        next hold, record the turn. `defer`: the caller completes the record and appends it."""
        before = self.cur
        tf = turnfile if turnfile is not None else P.compile_action(action, self.seq)
        text = tf.text()
        delays = self.opt.hold_delays_s
        if delays:  # one value: every hold; a list: one per act file in order
            delay = float(
                delays[0] if len(delays) == 1 else (delays[self._hold_i] if self._hold_i < len(delays) else 0)
            )
            self._hold_i += 1
            if delay > 0:
                time.sleep(delay)
        act = self.mailbox / f"act_{self.seq:06d}.txt"
        tmp = self.mailbox / f"act_{self.seq:06d}.tmp"
        tmp.write_text(text, encoding="ascii")
        store.replace_retry(tmp, act)  # the one rename left: the shim needs the act file to appear whole
        t0 = time.monotonic()
        after = self._wait_obs(self.seq + 1, self.opt.obs_timeout_s)
        run_s = time.monotonic() - t0
        self.seq += 1
        self._derive_body(after)
        self.cur = after
        frame = self._frame_png(self.seq)
        rec = {
            "turn": self.turn_index,
            "attempt": self.attempt,
            "seq": self.seq - 1,
            "actor": actor,
            "phase": phase,
            "action": action,
            "decision": decision,
            "model_obs": model_obs,
            "compiled": text,
            "before": before,
            "after": after,
            "result": {
                "stop_reason": after.get("stop_reason"),
                "frames_run": after.get("frames_run"),
                "settle_frames": after.get("settle_frames"),
                "delivered": after.get("delivered"),
                "change": _change(before, after),
            },
            "frame": frame,
            "wall": {"run_s": round(run_s, 3)},
        }
        self.turn_index += 1
        self.turns.append(rec)
        if not defer:
            self._append_turn(rec)
        return rec

    breath_max = 0.0

    def _derive_body(self, obs: dict[str, Any]) -> None:
        """Out of water the game holds the breath timer at its full value (endurance-based, Actor.cpp:15842
        -15863); it only runs down with the head under water. So `underwater` is breath below the most seen
        this session, and breath_max is that most. Actor::bHasEnteredUnderWater is never kept up."""
        b = obs.get("body")
        if not isinstance(b, dict) or not isinstance(b.get("breath"), (int, float)):
            return
        br = float(b["breath"])
        self.breath_max = max(self.breath_max, br)
        b["underwater_flag"] = b.get("underwater")
        b["underwater"] = 1 if self.breath_max > 0 and br < self.breath_max - 0.05 else 0
        b["breath_max"] = round(self.breath_max, 2)

    def step(self, tf: P.TurnFile, kind: str) -> dict[str, Any]:
        """One harness turn of an authored skill (skills.go_to); recorded with actor `skill`."""
        self._honour_control()
        self._check_wall()
        self.execute(
            {"type": "skill_step", "kind": kind}, actor="skill", phase=self._skill_phase, turnfile=tf
        )
        self._status()
        return self.cur

    def _first_obs_check(self, obs: dict[str, Any]) -> dict[str, Any]:
        ess = parse_ess(self.seed_save())
        cell = P.parse_hex_id(obs.get("cell_id"))
        pos = obs.get("pos")
        dist = math.dist(pos, ess.pc_pos) if pos else None
        res = {
            "save_cell": f"{ess.pc_cell_id:08X}",
            "save_pos": [round(v, 3) for v in ess.pc_pos],
            "obs_cell": P.fmt_id(cell),
            "obs_pos": pos,
            "dist": round(dist, 3) if dist is not None else None,
            "valid": obs.get("valid"),
        }
        # An exterior save stores the worldspace (0x3C Tamriel) as the player's cell; the shim reports the
        # exterior cell. There the position decides, in any exterior cell (cflags bit 0 clear).
        exterior = ess.pc_cell_id in set(ess.worldspaces) and ess.pc_cell_id != 0
        res["save_worldspace"] = exterior
        cell_ok = (
            cell is not None and not (int(obs.get("cflags", 0) or 0) & 1)
            if exterior
            else cell == ess.pc_cell_id
        )
        ok = cell_ok and dist is not None and dist <= FIRST_POS_TOLERANCE
        res["ok"] = ok
        if not ok:
            raise SessionEnd("symbols_invalid", json.dumps(res))
        return res

    def _preroll(self, seed: int) -> dict[str, Any]:
        steps = preroll_plan(seed)
        start = self.cur
        if self.opt.senses >= 2:
            # Spec 14.3: the pre-roll also switches the save's third-person camera to first person.
            steps = [*steps, {"type": "press", "key": "pov"}]
        for st in steps:
            self.execute(st, actor="harness", phase="preroll")
            self._status()
        end = self.cur
        tgt = end.get("target") if isinstance(end.get("target"), dict) else None
        tref = P.fmt_id(P.parse_hex_id(tgt.get("ref"))) if tgt else None
        accept = preroll_accepts(end, self.goal.get("private") or {})
        ess = parse_ess(self.seed_save())
        return {
            "seed": seed,
            "steps": steps,
            "accepted": accept,
            "start_pos": start.get("pos"),
            "end_pos": end.get("pos"),
            "end_yaw_deg": round(P.yaw_deg_of(end) or 0.0, 2),
            "end_cell": end.get("cell_id"),
            "end_target": tref,
            "dist_from_spawn": round(math.dist(end["pos"], ess.pc_pos), 2) if end.get("pos") else None,
        }

    def _control(self) -> str | None:
        """The standing command from control.jsonl (`vibqa play pause|resume|stop` append lines): reads only
        complete lines past the last offset. A read error changes nothing (a paused session stays paused);
        `stop` is final."""
        try:
            with open(self.dir / "control.jsonl", "rb") as fh:
                fh.seek(self._ctl_pos)
                data = fh.read()
        except OSError:
            return self._ctl_cmd
        end = data.rfind(b"\n")
        if end >= 0:
            for ln in data[:end].split(b"\n"):
                try:
                    cmd = json.loads(ln).get("cmd")
                except (ValueError, AttributeError):
                    continue
                if self._ctl_cmd == "stop":
                    break
                if cmd in ("pause", "stop"):
                    self._ctl_cmd = cmd
                elif cmd == "resume":
                    self._ctl_cmd = None
            self._ctl_pos += end + 1
        return self._ctl_cmd

    def _honour_control(self) -> None:
        cmd = self._control()
        if cmd == "stop":
            self.forced_stop = True
            raise SessionEnd("stopped", "control stop")
        if cmd == "pause":
            self.state = "paused"
            self._status()
            while self._control() == "pause":
                time.sleep(0.25)
                self._check_shim_end()
                self._check_wall()
            if self._control() == "stop":
                self.forced_stop = True
                raise SessionEnd("stopped", "control stop")
            self.state = "playing"
            self._status()

    def _cancelled(self) -> bool:
        return (
            self._control() == "stop"
            or (self.mailbox / "shim_exit.json").is_file()
            or (self.proc is not None and self.proc.poll() is not None)
        )

    def _recent(self) -> list[dict[str, Any]]:
        out = []
        for t in [t for t in self.turns if t.get("actor") in ("model", "human")][-RECENT_TURNS:]:
            out.append(
                {
                    "turn": t.get("model_turn"),
                    "action": t.get("action"),
                    "stop_reason": (t.get("result") or {}).get("stop_reason"),
                    "last": (t.get("model_obs_after") or {}).get("last"),
                }
            )
        return out

    def _call_driver(self, req: DecisionRequest, model_turn: int, call: int) -> Decision:
        """One driver call. Transport failures (the CLI could not start or printed nothing) are retried
        and never count as invalid replies; a call past the driver timeout ends the session (6.3 step 8)."""
        for attempt in range(TRANSPORT_RETRIES + 1):
            d: Decision = self.driver.decide(req)
            self._account(d)
            err = d.error or ""
            if err == "driver_timeout":
                raise SessionEnd(
                    "driver_timeout", f"turn {model_turn}: no reply in {self.opt.driver_timeout_s:.0f} s"
                )
            if not err.startswith(TRANSPORT_ERRORS):
                return d
            self._append(
                "driver_io.jsonl",
                {
                    "turn": model_turn,
                    "call": call,
                    "transport_attempt": attempt,
                    "at": _now(),
                    "source": d.source,
                    "error": err,
                    "latency_s": round(d.latency_s, 3),
                    "valid": False,
                    "transport": True,
                },
            )
            if attempt < TRANSPORT_RETRIES:
                self._honour_control()
                time.sleep(TRANSPORT_BACKOFF_S)
        raise SessionEnd("driver_error", f"turn {model_turn}: {err}")

    def _decide(
        self,
        mobs: dict[str, Any],
        model_turn: int,
        note: str,
        nearby_refs: set[str] | None = None,
        n_markers: int | None = None,
        n_options: int | None = None,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """Ask the driver, validate, repair once; returns (reply, decision record). Counts invalid replies."""
        repair: str | None = None
        attempts: list[dict[str, Any]] = []
        for i in range(2):
            req = DecisionRequest(
                goal_text=str(self.goal["goal_text"]),
                rules_text=self.rules,
                recent=self._recent(),
                note=note,
                observation=mobs,
                turn=model_turn,
                repair_error=repair,
                cancel=self._cancelled,
            )
            d: Decision = self._call_driver(req, model_turn, i)
            err = d.error
            reply = None
            if err == "cancelled":
                self._check_shim_end()
                raise SessionEnd("stopped", "driver cancelled")
            if err is None:
                parsed = d.reply
                if isinstance(parsed, str):
                    try:
                        parsed = json.loads(parsed)
                    except json.JSONDecodeError as exc:
                        err = f"malformed JSON: {exc.msg}"
                if err is None:
                    try:
                        reply = P.validate_reply(
                            parsed,
                            senses=self.opt.senses,
                            nearby_refs=nearby_refs,
                            allow_raw=self.driver.name == "external",
                            n_markers=n_markers,
                            n_options=n_options,
                        )
                    except P.ActionError as exc:
                        err = str(exc)
            io = {
                "turn": model_turn,
                "call": i,
                "at": _now(),
                "source": d.source,
                "prompt": d.prompt,
                "raw": d.raw[-20000:] if d.raw else d.raw,
                "usage": d.usage,
                "cost_usd": d.cost_usd,
                "latency_s": round(d.latency_s, 3),
                "error": err,
                "valid": reply is not None,
            }
            self._append("driver_io.jsonl", io)
            attempts.append({"call": i, "error": err, "latency_s": round(d.latency_s, 3), "source": d.source})
            if reply is not None:
                self._invalid_streak = 0
                return reply, {
                    "why": reply["why"],
                    "note": reply["note"],
                    "source": d.source,
                    "calls": attempts,
                }
            self._invalid_streak += 1
            if self._invalid_streak >= 3:
                raise SessionEnd(
                    "driver_invalid", f"{self._invalid_streak} consecutive invalid replies: {err}"
                )
            repair = err
        fallback = {"action": {"type": "wait", "ms": 250.0}, "why": "", "note": note}
        return fallback, {"why": "", "note": note, "source": "fallback", "calls": attempts, "fallback": True}

    def _account(self, d: Decision) -> None:
        if d.source not in ("model",) or not d.usage:
            return
        u = d.usage
        self.model_calls += 1
        self.tokens["input"] += int(u.get("input_tokens") or 0)
        self.tokens["output"] += int(u.get("output_tokens") or 0)
        self.tokens["cache_read"] += int(u.get("cache_read_input_tokens") or 0)
        self.tokens["cache_write"] += int(u.get("cache_creation_input_tokens") or 0)
        self.cost += float(d.cost_usd or 0.0)

    def _judge(self) -> dict[str, Any]:
        fn = judge_for(self.opt.goal, self.goal)
        if fn is None:
            return {"verdict": "unverified", "reasons": [f"no judge for {self.opt.goal}"]}
        return fn(self.turns, self.goal, forced_stop=self.forced_stop)

    def _exited(self) -> bool:
        v = self._judge()
        return v.get("checks", {}).get("exit_turn") is not None

    def _goal_reached(self) -> str | None:
        """The play loop's end on the goal: "complete" once the judge names a completion turn (go_fish and
        every `success`-block goal), "exited" once it names an exit turn (weye_exit), else None."""
        checks = self._judge().get("checks") or {}
        if checks.get("complete_turn") is not None:
            return "complete"
        if checks.get("exit_turn") is not None:
            return "exited"
        return None

    def _play(self) -> str:
        """The model loop. Returns the end reason."""
        self.state = "playing"
        self.model_world0 = int(self.cur.get("world_frame", 0))
        self._ck_sig = checkpoints.quest_signature(self.cur)  # stages already done at the start save no node
        self._ck_parent = self._parent_node()
        note = ""
        last: dict[str, Any] | None = None
        model_turn = 0
        while True:
            self._honour_control()
            self._check_wall()
            if model_turn >= self.opt.max_turns:
                return "max_turns"
            if self._t_ms() > self.opt.max_active_ms:
                return "max_active_ms"
            mobs = self._model_obs(self.cur, model_turn, last)
            reply, dec = self._decide(
                mobs,
                model_turn,
                note,
                nearby_refs=self._nearby_refs(mobs),
                n_markers=len(mobs.get("compass") or []) if self.opt.senses >= 3 else None,
                n_options=len((mobs.get("menu") or {}).get("options") or [])
                if self.opt.senses >= 3
                else None,
            )
            action = reply["action"]
            note = reply.get("note") or ""
            actor = "human" if dec.get("source") == "external" else "model"
            if action["type"] in ("done", "give_up"):
                rec = {
                    "turn": self.turn_index,
                    "attempt": self.attempt,
                    "seq": None,
                    "actor": actor,
                    "phase": "play",
                    "model_turn": model_turn,
                    "action": action,
                    "decision": dec,
                    "model_obs": mobs,
                    "before": self.cur,
                    "after": None,
                    "result": {"stop_reason": action["type"]},
                    "frame": None,
                }
                self.turn_index += 1
                self.turns.append(rec)
                self._append_turn(rec)
                self._status()
                self._event(rec)
                return action["type"]
            before = self.cur
            skill = self._skill_for(action)
            if skill is not None:
                rec = self._run_go_to(action, actor=actor, decision=dec, model_obs=mobs, fn=skill)
                last = P.last_summary(action, before, self.cur)
                last["result"] = rec["result"]["go_to"]
                after_obs = {**self.cur, "stop_reason": rec["result"]["stop_reason"]}
            else:
                rec = self.execute(
                    action, actor=actor, phase="play", decision=dec, model_obs=mobs, defer=True
                )
                last = P.last_summary(action, before, self.cur)
                after_obs = self.cur
            self.heard = []
            if self.opt.senses >= 3 and V3.dialogue_speaking(self.cur):
                self._skill_phase = "dialogue"
                adv = skills.advance_dialogue(self)
                self.heard = adv["lines"]
                rec["result"]["dialogue"] = adv
                after_obs = {**self.cur, "stop_reason": after_obs.get("stop_reason")}
            rec["model_turn"] = model_turn
            rec["model_obs_after"] = self._model_obs(after_obs, model_turn + 1, last)
            # Complete now: appended once. Its dialogue sub-steps are already on disk before it
            # (store.load_turns orders by `turn`).
            self._append_turn(rec)
            model_turn += 1
            node = self._maybe_checkpoint()
            if node is not None:
                rec["checkpoint"] = {k: node.get(k) for k in ("node_id", "trigger", "error")}
            self._status()
            self._event(rec)
            reached = self._goal_reached()
            if reached is not None:
                return reached

    @staticmethod
    def _nearby_refs(mobs: dict[str, Any]) -> set[str] | None:
        if "nearby" not in mobs:
            return None
        return {str(n.get("ref")) for n in mobs.get("nearby") or [] if n.get("ref")}

    _skill_phase = "go_to"
    heard: list[str] = []
    nav: navgrid.NavGrid | None = None

    def _skill_for(self, action: dict[str, Any]) -> Any:
        """The authored skill that runs an action as harness sub-turns, or None for a single physical turn."""
        typ = action["type"]
        if typ == "go_to":
            if "marker" in action:
                return lambda: skills.go_to_marker(self, int(action["marker"]))
            return lambda: skills.go_to(self, action["ref"])
        if typ == "attack":
            return lambda: skills.attack(self, action["ref"])
        if typ == "menu_select":
            return lambda: skills.menu_select(self, int(action["option"]))
        if typ == "surface":
            return lambda: skills.surface(self)
        return None

    def _run_go_to(
        self,
        action: dict[str, Any],
        *,
        actor: str,
        decision: dict[str, Any],
        model_obs: dict[str, Any],
        fn: Any = None,
    ) -> dict[str, Any]:
        """Run a skill as harness sub-turns and record one model turn that spans them."""
        before = self.cur
        first_index = self.turn_index
        self._skill_phase = action["type"]
        res = fn() if fn is not None else skills.go_to(self, action["ref"])
        rec = {
            "turn": self.turn_index,
            "attempt": self.attempt,
            "seq": None,
            "actor": actor,
            "phase": "play",
            "action": action,
            "decision": decision,
            "model_obs": model_obs,
            "compiled": None,
            "before": before,
            "after": self.cur,
            "result": {
                "stop_reason": res["outcome"],
                "go_to": res,
                "skill_turns": [first_index, self.turn_index - 1],
                "change": _change(before, self.cur),
            },
            "frame": self._latest_frame(),
        }
        self.turn_index += 1
        self.turns.append(rec)  # appended to turns.jsonl by _play once model_turn/model_obs_after are set
        return rec

    def _confirm_outside(self) -> None:
        """The session's own waits after a cell change or `done`, so the judge has outside samples."""
        # At least OUTSIDE_CONFIRM_TURNS waits; more (capped) while a loading screen delays the samples.
        need = int(self.goal.get("private", {}).get("outside_samples", OUTSIDE_CONFIRM_TURNS))
        for i in range(OUTSIDE_CONFIRM_CAP):
            self.execute({"type": "wait", "ms": 100.0}, actor="harness", phase="confirm")
            self._status()
            if i + 1 >= OUTSIDE_CONFIRM_TURNS:
                got = (self._judge().get("checks") or {}).get("outside_valid_samples") or 0
                if got >= need or self._judge().get("checks", {}).get("exit_turn") is None:
                    break

    # ---- lifecycle ----

    def run(self) -> dict[str, Any]:
        # Session files are written once or appended: a directory is never reused.
        used = ("manifest.json", "status.jsonl", "status.json", "result.json")
        if any((self.dir / n).exists() for n in used):
            raise ValueError(f"session id {self.id!r} is already used ({self.dir}); pick another")
        self.dir.mkdir(parents=True, exist_ok=True)
        stop_reason = "error"
        detail = ""
        game: dict[str, Any] = {}
        prerolls: list[dict[str, Any]] = []
        first_check: dict[str, Any] | None = None
        end_reason: str | None = None
        self.manifest = {
            "session_id": self.id,
            "created_at": _now(),
            "label": self.opt.label,
            "goal": self.opt.goal,
            "goal_text": self.goal.get("goal_text"),
            "goal_sha256": _sha256_file(Path(__file__).resolve().parent / "goals" / f"{self.opt.goal}.json"),
            "build": {k: self.build.get(k) for k in ("id", "label", "git_sha", "exe_path")},
            "driver": self.driver.name,
            "model": self.driver.model,
            "prompt_file": str(self.rules_path.name),
            "senses": self.opt.senses,
            "prompt_sha256": _sha256_text(self.rules),
            "options": asdict(self.opt),
            "shim": shim_dll_identity(self.cfg),
            "seed_save_sha256": _sha256_file(self.seed_save()),
            "from_node": self.node["node_id"] if self.node is not None else None,
            "lineage": checkpoints.lineage(sessions_root(self.cfg), self.node["node_id"])
            if self.node is not None
            else None,
        }
        # The static part, once, before admission (the WebUI shows the label while a session waits). What is
        # learnt later (symbols, admission, launches, first obs, pre-rolls) lands in result.json "run".
        journal.write_once(self.dir / "manifest.json", self.manifest)
        self.state = "starting"
        self._status(force=True)
        try:
            self.preflight()
            assert self.symbols is not None
            self.manifest["symbols"] = self.symbols.to_json()
            self.manifest["exe_sha256"] = self.symbols.exe_sha256
            attempts = PREROLL_ATTEMPTS if self.opt.start_seed is not None else 1
            accepted = False
            for a in range(attempts):
                self.attempt = a
                if a > 0:
                    game[f"attempt{a - 1}"] = self._stop_game()
                self._launch()
                self.cur = self._wait_obs(0, self.opt.obs_timeout_s)
                self._derive_body(self.cur)
                self.world0 = int(self.cur.get("world_frame", 0))
                self.frame0 = self._frame_png(0)
                self.manifest["frame0"] = self.frame0
                try:
                    first_check = self._first_obs_check(self.cur)
                finally:
                    if self.node is not None:  # the save tree's reload check (append-only, per node)
                        chk = first_check or {"ok": False, "obs_cell": self.cur.get("cell_id")}
                        checkpoints.record_load(sessions_root(self.cfg), self.node["node_id"], chk, self.id)
                self.manifest["first_obs_check"] = first_check
                if self.opt.start_seed is None:
                    resumed_fp = self.node is not None and self.node.get("pov") == "first"
                    # First person, as the pre-roll does (spec 14.3); a node saved in v3 already is.
                    if self.opt.senses >= 3 and not resumed_fp:
                        self.execute({"type": "press", "key": "pov"}, actor="harness", phase="preroll")
                    accepted = True
                    break
                pr = self._preroll(int(self.opt.start_seed) + 1000 * a)
                prerolls.append(pr)
                self.manifest["preroll"] = prerolls
                if pr["accepted"]:
                    accepted = True
                    break
            if not accepted:
                raise SessionEnd("preroll_failed", f"{attempts} attempts")
            end_reason = self._play()
            # Outside samples for a goal judged by an exit (weye_exit: private exit_cell).
            if end_reason in ("exited", "done") and (self.goal.get("private") or {}).get("exit_cell"):
                self._confirm_outside()
            stop_reason = end_reason
        except SessionEnd as exc:
            stop_reason = exc.reason
            detail = exc.detail
        except KeyboardInterrupt:
            stop_reason = "interrupted"
            self.forced_stop = True
        except Exception as exc:  # noqa: BLE001 - every exit path must end with a terminal result.json
            stop_reason = "error"
            detail = f"{type(exc).__name__}: {exc}"
        finally:
            self.state = "stopping"
            try:
                game["final"] = self._stop_game()
            except Exception as exc:  # noqa: BLE001
                game["final"] = {"error": str(exc)}
            self._collect_logs()
            self.verdict = (
                self._judge() if self.turns else {"verdict": "unverified", "reasons": [stop_reason]}
            )
            if self.node is not None and isinstance(self.verdict.get("checks"), dict):
                # A branch from a node is not a continuous playthrough: the judge's gates before the node
                # were met by the session that saved it (see the lineage).
                self.verdict["checks"]["from_node"] = self.node["node_id"]
                nb = (self.node.get("build") or {}).get("id")
                if nb is not None and nb != self.build.get("id"):
                    self.verdict["checks"]["node_build"] = nb  # a cross-build start (--cross-build)
            if stop_reason in ("symbols_refused", "host_busy", "shim_missing"):
                self.verdict = {"verdict": "refused", "reasons": [stop_reason, detail]}
            # Only this session's game: other agents' sweeps and play sessions run alongside.
            gpid = getattr(self.proc, "pid", None)
            leftovers = (
                [f"{self.exe.name}:{gpid}"]
                if isinstance(gpid, int) and probe_process(gpid)[0] == "alive"
                else []
            )
            sandbox_removed = False
            if not self.opt.keep_sandbox:
                try:
                    safe_remove_sandbox(self.sandbox)
                    sandbox_removed = not self.sandbox.exists()
                except (OSError, RuntimeError) as exc:
                    detail = (detail + f"; sandbox removal failed: {exc}").strip("; ")
            result = {
                "session_id": self.id,
                "finished_at": _now(),
                "stop_reason": stop_reason,
                "detail": detail,
                "verdict": self.verdict.get("verdict"),
                "verdict_reasons": self.verdict.get("reasons"),
                "judge_checks": self.verdict.get("checks"),
                "model_turns": sum(1 for t in self.turns if t.get("actor") in ("model", "human")),
                "harness_turns": sum(1 for t in self.turns if t.get("actor") == "harness"),
                "records": len(self.turns),
                "tokens": self.tokens,
                "cost_usd": round(self.cost, 6),
                "model_calls": self.model_calls,
                "virtual_ms": self._t_ms(),
                "wall_s": round(time.monotonic() - self.t_start, 1),
                "first_obs_check": first_check,
                "preroll": prerolls,
                "game": game,
                "oblivion_processes_after": leftovers,
                "sandbox": str(self.sandbox),
                "sandbox_removed": sandbox_removed,
                "driver": self.driver.name,
                "model": self.driver.model,
                "from_node": self.node["node_id"] if self.node is not None else None,
                "nodes": self.nodes,
                "run": {k: v for k, v in self.manifest.items() if k not in _STATIC_MANIFEST_KEYS},
            }
            try:
                journal.write_once(self.dir / "result.json", result)
            except OSError as exc:
                result["result_write_error"] = str(exc)
            self.state = "finished"
            self._status(force=True, stop_reason=stop_reason)
            # The timeline is the after-the-fact record, rendered once (the WebUI is the live view).
            try:
                render_timeline(
                    self.dir,
                    {
                        **result,
                        "state": self.state,
                        "goal_text": self.goal.get("goal_text"),
                        "turn": result["model_turns"],
                        "t_ms": result["virtual_ms"],
                        "latest_frame": self._latest_frame(),
                    },
                    self.turns,
                    refresh=False,
                )
            except OSError:
                pass
            for j in self._journals.values():
                j.close()
        return result

    def _collect_logs(self) -> None:
        sb = self.sandbox
        for name in ("Harness.log", "RendererInfo.txt", "Repro.log"):
            src = sb / name
            if src.is_file():
                try:
                    shutil.copy2(src, self.dir / name)
                except OSError:
                    pass
        saves = sb / "Saves"
        if saves.is_dir():
            dst = self.dir / "saves"
            for p in saves.glob("*.ess"):
                if p.name.lower() == "weye.ess":
                    continue
                dst.mkdir(exist_ok=True)
                try:
                    shutil.copy2(p, dst / p.name)
                except OSError:
                    pass
