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
import sys
import time
import urllib.request
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from itertools import islice
from pathlib import Path
from typing import Any

from vibqa import probe_saves
from vibqa.compare.ess_diff import parse_ess
from vibqa.config import AppConfig
from vibqa.play import (
    advancement,
    agenda,
    apparel,
    belongings,
    breadcrumbs,
    care,
    checkpoints,
    combat_magic,
    commerce,
    curiosity,
    danger,
    falls,
    hazards,
    journal,
    magic,
    navgrid,
    opportunities,
    passage,
    quest_log,
    skills,
    store,
    supply_lists,
    vision,
    work_history,
    world,
    world_map,
)
from vibqa.play import protocol as P
from vibqa.play import v3 as V3
from vibqa.play.drivers import MODEL_DRIVERS, RECENT_TURNS, Decision, DecisionRequest, Driver
from vibqa.play.esm_names import NameIndex, load_index
from vibqa.play.judge import is_new_game_lineage, judge_for, judge_level, load_goal
from vibqa.play.progress import Progress, greeting_gold, opened_book, plant_attempt
from vibqa.play.symbols import SymbolCheckError, SymbolManifest, check_symbols
from vibqa.play.viewer import bmp_to_png, render_timeline
from vibqa.play.walkthrough import Walkthrough, load_plan
from vibqa.procinfo import own_process_identity, probe_process
from vibqa.runners.common import kill_process_tree
from vibqa.runners.viblivion_runner import pdb_rvas_env_value, shim_dll_identity
from vibqa.sandbox import create_junction, get_ini_key, safe_remove_sandbox, write_instance_ini

PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"
RULES_FILE = PROMPTS_DIR / "driver_v1.txt"


def rules_file(senses: int = 1, *, goal: str = "") -> Path:
    """Driver system prompt: v1 (session 1), v2 (nearby and go_to, spec 14.4), v3 (Go Fish, spec 16)."""
    if is_new_game_lineage(goal):
        return PROMPTS_DIR / "driver_clean.txt"
    return PROMPTS_DIR / {1: "driver_v1.txt", 2: "driver_v2.txt"}.get(int(senses), "driver_v3.txt")


_STATIC_MANIFEST_KEYS = frozenset(
    (
        "session_id",
        "created_at",
        "label",
        "goal",
        "goal_text",
        "goal_sha256",
        "build",
        "driver",
        "model",
        "reasoning_effort",
        "prompt_file",
        "senses",
        "prompt_sha256",
        "options",
        "shim",
        "seed_save_sha256",
        "from_node",
        "lineage",
        "walkthrough",
        "opportunity_references",
    )
)
STATUS_MIN_S = 0.25  # status.jsonl lines without a state or turn change: at most 4 a second (live view)
PID_STARTED = own_process_identity()[1]  # with pid: a reused pid is not this session's owner
OUTSIDE_CONFIRM_TURNS = 10
OUTSIDE_CONFIRM_CAP = 30
TRANSPORT_ERRORS = ("launch_failed", "empty output", "chat_transport_")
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
    max_turns: int | None = 80
    driver_timeout_s: float = 120.0
    wall_limit_s: float | None = 4 * 3600.0
    max_active_ms: int | None = 15 * 60 * 1000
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
    driver_images: bool = True
    recovery: dict[str, Any] | None = None
    walkthrough: str | None = None  # reviewed plan path, off, or the goal default
    breadcrumbs: dict[str, Any] | None = None  # immutable batch, copied into the manifest
    sample_interactions: bool = False


def driver_rules(options: PlayOptions) -> str:
    """Render the same view capabilities for the provider and the session journal."""
    text = rules_file(options.senses, goal=options.goal).read_text(encoding="utf-8")
    mode = "requests a screenshot" if options.driver_images else "is text-only. Use survey for map details"
    return text.replace("{inspect_mode}", mode)


def new_session_id() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S") + "_" + os.urandom(2).hex()


def sessions_root(cfg: AppConfig) -> Path:
    # `<artifacts_root>/play` is already a manual-play install, so sessions live under ai_sessions/.
    return cfg.artifacts_root / "ai_sessions"


def _guide_lock(view: dict[str, Any]) -> str | None:
    """Include pickable locks in guide lookup without marking them as impassable doors."""
    if blocked := view.get("locked_door"):
        return blocked
    target = view.get("target") or {}
    if target.get("type") in ("CONT", "DOOR") and target.get("lock_prompt"):
        return target.get("ref")
    return None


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


def host_busy(cfg: AppConfig, *, include_processes: bool = True) -> list[str]:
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
    procs = oblivion_processes() if include_processes else []
    if procs:
        reasons.append(f"Oblivion processes: {procs}")
    return reasons


def play_ini_overrides(
    *, new_game_ini: Path | None = None, long_play: bool = False,
) -> list[tuple[str, str, str]]:
    """Sandbox startup settings. New Game needs a live HarnessTick without a load command."""
    extra: list[tuple[str, str, str]] = []
    if new_game_ini is not None:
        # Undo the sandbox's menu shortcuts. Keep the authored startup sequence and disable the console.
        lines = new_game_ini.read_text(encoding="latin-1").splitlines()
        for key in ("SIntroSequence", "SMainMenuMovieIntro", "SMainMenuMovie"):
            extra.append(("General", key, get_ini_key(lines, "General", key) or ""))
        extra.append(("General", "bAllowConsole", "0"))
        extra.append(("GamePlay", "bGeneralSubtitles", "1"))
        # A dormant harness never reads its clock. Fresh starts need a positive value to gate
        # input. For open-ended play put it beyond the shim's signed 64-bit frame clock.
        extra.append(("General", "fHarnessQuitAfter", "1e20" if long_play else "86400"))
    return [
        *extra,
        ("General", "sHarnessLoadSave", "" if new_game_ini is not None else "weye"),
        ("General", "fHarnessLoadDelay", "0" if new_game_ini is not None else "1.5"),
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
        self.heard: list[str] = []
        self.peak_hp = 0.0
        self.saved_stats: dict[str, Any] = {}
        self.saved_wear: dict[str, float] = {}
        self.quest_catalog: dict[int, quest_log.Quest] = {}
        self.saved_journal: quest_log.SavedJournal | None = None
        self.quest_updates = quest_log.Updates()
        self.training_focus: tuple[str, ...] = ()
        self.pending_trade: dict[str, Any] = {}
        self.inspecting_property = False
        self.may_take_book = False
        self._progress_event: str | None = None
        self._skill_notices: dict[str, int] = {}
        self._sampled_targets: set[str] = set()
        self._bed_arrivals: set[tuple[int, str]] = set()
        self.initial_level: int | None = None
        self.prior_stats: dict[str, Any] = {}
        self._scene_lines: list[str] = []
        self.last_read_quest: dict[str, str] | None = None
        self.completed_quests: list[str] = []
        self._saved_completions = 0
        self.progress = Progress()
        self.note = ""
        self._ck_event: str | None = None
        self._level_menu_pending = False
        self._last_save_turn = 0
        self._dialogue_pos: list[float] | None = None
        self.pursuit = danger.Pursuit()
        self.world: world.World | None = None
        self.magic = None
        self.supply_lists = None
        self.commerce = None
        self.training = None
        self.apparel: apparel.Catalog | None = None
        self.survey: list[dict[str, Any]] = []
        self.survey_query: str | None = None
        self.survey_cell: str | None = None
        self.crossing: dict | None = None
        self.trail = breadcrumbs.Trail(options.breadcrumbs) if options.breadcrumbs else None
        self.breadcrumb: dict[str, Any] | None = None
        self.guidance: dict[str, Any] | None = None
        self._shown_lock: str | None = None
        self._arrival = False
        self.blocked_gates = {}
        self.paused_route: dict | None = None
        self.failed_walk = None
        self.blocked_approaches = []
        self.area_history: list[str] = []
        self.departure_note = ""
        self.guide: Walkthrough | None = None
        self.guide_plan: dict[str, Any] | None = None
        plan = options.walkthrough
        if plan is None and self.goal.get("walkthrough"):
            plan = str(Path(__file__).parent / "walkthroughs" / self.goal["walkthrough"])
        if plan and plan != "off":
            self.guide_plan = load_plan(Path(plan))
            self.guide = Walkthrough(self.guide_plan)
        self.names: dict[str, str] = {
            str(k).upper(): str(v) for k, v in (self.goal.get("names") or {}).items()
        }
        # New Game capabilities and input restrictions follow the save lineage across quests.
        self.new_game = is_new_game_lineage(options.goal)
        if self.goal.get("requires_new_game_node") and not options.from_node:
            raise ValueError(f"{options.goal} requires --from-node from a verified New Game session")
        self.navigation = passage.Navigation() if self.new_game else None
        self.fresh = self.new_game and not options.from_node
        self._entered_world = not self.fresh
        self.clean_origin: dict[str, Any] | None = None
        if self.new_game:
            if options.senses != 3:
                raise ValueError("New Game requires --senses 3 for menus")
            if options.start_seed is not None:
                raise ValueError("New Game does not accept --start-seed")
        self.rules_path = rules_file(options.senses, goal=options.goal)
        self.rules = driver_rules(options)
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
        self.cost: float | None = None if self.driver.name in ("codex-cli", "openai-compatible") else 0.0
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
            try:
                self.node = checkpoints.load(sessions_root(cfg), options.from_node, verify=True)
                if self.new_game:
                    self.clean_origin = checkpoints.clean_progress(
                        sessions_root(cfg), self.node, visits=self.progress
                    )
                    self.completed_quests = list(self.clean_origin.get("completed_quests", []))
                    self._saved_completions = len(self.completed_quests)
                    self.saved_stats = advancement.snapshot(Path(self.node["save"]))
                    self.saved_wear = probe_saves.worn_health(Path(self.node["save"]))
                    self.initial_level = self.saved_stats.get("level")
                    same_goal = self.node.get("goal") == self.opt.goal
                    if self.trail and same_goal:
                        self.trail.restore(self.node.get("breadcrumb_context"))
                    if same_goal:
                        self.note = self.node.get("driver_note", "")
                        if self.initial_level and self.node.get("focus_level") == self.initial_level:
                            self.training_focus = advancement.focus_names(self.node.get("training_focus"))
                        self.departure_note = self.node.get("departure_note", "")
                    self.area_history = list(self.node.get("recent_cells", []))[-5:]
                    if not self.area_history:
                        # Older saves have no travel history. Read preceding verified checkpoint cells.
                        ancestors = []
                        ancestor = self.node
                        while len(ancestors) < 5 and not ancestor["parent"].startswith("new_game:"):
                            ancestor = checkpoints.load(sessions_root(cfg), ancestor["parent"])
                            vision.enter(ancestors, ancestor["cell_id"])
                        self.area_history = list(reversed(ancestors))
                    vision.enter(self.area_history, self.node.get("cell_id"))
                    if same_goal:
                        self._scene_lines = list(self.node.get("scene_lines", []))[-4:]
                        self.last_read_quest = self.node.get("last_read_quest")
                    self.peak_hp = self.node.get("observed_hp_peak", 0.0)
                    if self.guide and same_goal:
                        self.guide.restore(
                            self.clean_origin["matched"],
                            self.clean_origin["plan"],
                            self.clean_origin.get("skipped"),
                        )
            except ValueError as exc:
                raise ValueError(f"--from-node {options.from_node}: {exc}") from exc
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
            "wall_s": round(now - self.t_start, 1),
            "tokens": self.tokens,
            "cost_usd": round(self.cost, 6) if self.cost is not None else None,
            "model_calls": self.model_calls,
            "latest_frame": self._latest_frame(),
            "checkpoint_id": self._ck_parent or None,
            "pid": os.getpid(),
            "pid_started": PID_STARTED,
            "game_pid": getattr(self.proc, "pid", None),
            "updated_at": _now(),
        }
        if self.cur.get("cell_id") and hasattr(self.world, "location_label"):
            st["location"] = self.world.location_label(self.cur["cell_id"], self.cur.get("pos"))
        if self.new_game:
            st["plan"] = self.progress.agenda.status(self)
        if self._ctl_cmd:
            st["control"] = self._ctl_cmd
        if self.verdict:
            st["verdict"] = self.verdict.get("verdict")
        if self.breadcrumb:
            st["breadcrumb"] = self.breadcrumb
        if self.guidance:
            st["guidance"] = self.guidance
        st.update(extra)
        self._append("status.jsonl", st)

    def _append_turn(self, rec: dict[str, Any]) -> None:
        """turns.jsonl takes complete records only, never rewritten. A failed append keeps the record in
        memory and is retried with the next one (the judge reads self.turns, not the file)."""
        if self.trail and "model_turn" in rec:
            if self.breadcrumb:
                rec["breadcrumb"] = self.breadcrumb
            if events := self.trail.observe(rec, self.turns):
                rec["breadcrumb_events"] = events
            self.breadcrumb = None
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
            "cost_usd": round(self.cost, 4) if self.cost is not None else None,
            "model_obs": mo or None,  # what the model sees next: the WebUI's observation panel
            "checkpoint": rec.get("checkpoint"),
        }
        if sk.get("care") or (rec.get("action") or {}).get("type") == "heal":
            ev["care"] = sk.get("care", sk)
        for key in ("breadcrumb", "breadcrumb_events"):
            if key in rec:
                ev[key] = rec[key]
        if self.guidance:
            ev["guidance"] = self.guidance
            if self.guide and self.guide.last_change != self.guidance["trigger"]:
                ev["guide_change"] = self.guide.last_change
                ev["next_hint"] = self.guide.current()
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

    def _model_obs(
        self, obs: dict[str, Any], turn: int, last: dict[str, Any] | None,
        *, decision_turn: dict | None = None,
    ) -> dict[str, Any]:
        visible = self._senses(obs, turn, last, self.heard)
        if self.survey_query and visible["mode"] == "game":
            vision.refresh_survey(self, visible)
        if self.new_game:
            self.last_read_quest = V3.last_read_quest(
                self.last_read_quest, obs, visible.get("menu") or {}, self.heard
            )
            if self.last_read_quest and visible["mode"] == "game":
                visible["last_read_quest"] = self.last_read_quest
            if self.completed_quests and visible["mode"] == "game":
                visible["recently_completed"] = self.completed_quests[-3:]
            if (visible.get("menu") or {}).get("kind") == "sleep_wait":
                if preview := opportunities.wait_preview(visible["menu"], self.note, self.completed_quests):
                    visible["wait_preview"] = preview
            if (visible.get("menu") or {}).get("barter"):
                if shelf := opportunities.empty_shelf(self.progress, visible["menu"]):
                    visible["empty_category"] = shelf
            elif (visible.get("menu") or {}).get("kind") == "dialogue":
                if seen := self.progress.checked_shelf(visible.get("cell"), visible["menu"]):
                    visible["merchant_visit"] = seen
            if (
                visible["mode"] == "game"
                and (recent := self.progress.recent_briefing(resume=bool(self.node) and turn < 12))
                and not any(V3.quest_notice(s) for s in self.heard)
                and (self.last_read_quest or {}).get("name") != recent["quest"]
            ):
                visible["recent_quest_dialogue"] = recent
            if self._progress_event and visible["mode"] == "menu":
                visible["pending_checkpoint"] = {
                    "event": self._progress_event,
                    "check": "Skill queries still use the previous save. Finish here and return to safe "
                             "gameplay to verify any gains.",
                }
                if self.training_focus:
                    visible["pending_checkpoint"]["focus"] = list(self.training_focus)
            if self.saved_stats and visible["mode"] == "game":
                visible["last_checkpoint"] = advancement.summary(self.saved_stats, self.prior_stats)
                if (self.goal.get("success") or {}).get("reach_level"):
                    if shortage := belongings.healing_shortage(obs.get("possessions") or {}, self.magic):
                        visible["healing_shortage"] = shortage
                    visible["last_checkpoint"].update(
                        advancement.training_progress(
                            self.saved_stats, self.prior_stats, self.training_focus, self.training
                        )
                    )
                if self.training and (profile := self.training.profile(self.saved_stats)):
                    visible["last_checkpoint"]["class"] = profile["class"]
            if visible["mode"] == "game" and self.pursuit.pending(obs):
                visible["pursuit"] = "A nearby hostile may follow through the door. Check for pursuit."
            if visible["mode"] == "game" and (lost := self.progress.encounter.missing(obs)):
                visible["recent_encounter"] = lost
            self.progress.annotate_searches(visible)
            if decision_turn is not None:
                previous_menu = (decision_turn.get("model_obs") or {}).get("menu") or {}
                action = decision_turn["action"]
                result = (last or {}).get("result") or {}
                response = (decision_turn["result"].get("dialogue") or {}).get("lines") or []
                self.progress.remember_answer(
                    previous_menu, visible.get("menu") or {}, action, result, response
                )
                self.pending_trade = belongings.pending_trade(previous_menu, action, result, obs)
            self.progress.annotate_answers(visible.get("menu"), obs.get("possessions"))
            advancement.annotate_level_menu(visible.get("menu"), self.saved_stats)
            self.inspecting_property = belongings.inspect_property(
                visible, self.inspecting_property, decision_turn
            )
            self.may_take_book = belongings.book_permission(
                visible, getattr(self, "may_take_book", False), decision_turn
            )
            belongings.annotate_unarmed(visible, obs.get("possessions") or {}, self.name_of)
            belongings.show_trade(visible.get("menu"), self.pending_trade, obs)
            commerce.annotate_sale(visible.get("menu"), obs.get("possessions") or {}, self.name_of)
            care.annotate(visible.get("menu"), self.magic)
            care.annotate_charm(visible, obs.get("possessions") or {}, self.magic, self.saved_stats)
            if self.training:
                self.training.annotate(visible.get("menu"), self.saved_stats)
                if visible["mode"] == "game" and self.saved_stats:
                    self.training.annotate_reading(visible, obs, self.saved_stats, self.progress.opened_books)
            if self.apparel:
                self.apparel.annotate(visible, obs.get("possessions") or {})
        if self.new_game and "hp" in visible:
            if visible["mode"] == "game":
                if shield := combat_magic.protection(self, obs):
                    plan = visible.get("last_checkpoint") or {}
                    shield.update(combat_magic.protection_context(self, shield, plan))
                    visible["protection"] = shield
                picked = hazards.picked(self, obs)
                risks = hazards.nearby(self, obs, limit=1200)
                if picked or risks:
                    others = [h for h in risks if not picked or h["ref"] != picked["ref"]]
                    visible["possible_hazards"] = ([picked] if picked else []) + [
                        hazards.compact(h, obs) for h in others[:2 if picked else 3]
                    ]
                if aids := hazards.nearby(self, obs, limit=1200, restorative=True):
                    visible["nearby_restoratives"] = [hazards.compact(h, obs) for h in aids[:2]]
                if block := skills.locked_target(obs):
                    visible["locked_door"] = block
                    if key := skills.lock_hint(self, obs, block):
                        visible["mapped_lock_key"] = key
                    skills.remember_gate(self, obs)
                elif (target := visible.get("target")) and target["type"] == "DOOR":
                    self.blocked_gates.pop(target["ref"], None)
                if self.navigation and (route := self.navigation.view(obs, self.seq)):
                    visible["navigation"] = route
                previous = [s for s in self._scene_lines if s not in self.heard and not V3.quest_notice(s)]
                if previous:
                    visible["recent_speech_and_notices"] = previous
                if last and (last.get("result") or {}).get("outcome") == "repeated_line":
                    visible["stalled"] = "Repeated speech. Check whether you need to move or interact."
            if isinstance(obs.get("mp"), (int, float)):
                visible["mp"] = round(obs["mp"], 1)
            resources = obs.get("possessions") or {}
            for k in ("max_hp", "max_mp", "carry_weight", "carry_capacity"):
                if k in resources:
                    visible[k] = resources[k]
            if self.peak_hp:
                visible["observed_hp_peak"] = self.peak_hp
                target = care.target_hp(obs, self.peak_hp)
                if visible.get("hp") is not None and visible["hp"] < target - 0.5:
                    visible["injury"] = {
                        "missing_hp": round(target - visible["hp"], 1),
                        **danger.assess(obs, self.turns),
                    }
                    belongings.advise_injury(visible, resources, self.magic, target)
                    if (
                        visible["injury"].get("in_danger") and visible.get("mode") == "game"
                        and care.retreat_spells(obs, self.magic)
                    ):
                        visible["injury"]["moving_heal"] = (
                            "retreat with hostile ref and heal=true can attempt one self-heal while "
                            "backing away. Allow time for the cast before HP becomes critical."
                        )
        self_directed = self.new_game and self.goal.get("self_directed") is True
        if self_directed:
            belongings.annotate_pickup(visible, obs)
        if self.new_game:
            if self_directed and visible.get("menu"):
                if choice := opportunities.repair_choice(self, obs, visible["menu"]):
                    visible["repair_choice"] = choice
            inventory_open = (visible.get("menu") or {}).get("kind") == "inventory"
            if (
                (visible["mode"] == "game" or inventory_open) and self.saved_wear and not self._progress_event
                and not visible.get("injury") and not visible.get("pursuit")
                and not any(h.get("hostile") and not h.get("dead") for h in visible.get("nearby", ()))
                and (wear := belongings.maintenance(
                    self.saved_wear, self.training, obs.get("possessions") or {}
                ))
                and wear["worn_at_save"][0]["condition_pct"] < 50
            ):
                if inventory_open and wear["repair_hammers"]:
                    labels = {o.get("label") for o in visible["menu"].get("options", ())}
                    if "Repair Hammer" in labels:
                        wear["check"] = "Repair Hammer opens the live list of eligible items and conditions."
                    elif "Miscellaneous tab" in labels:
                        wear["check"] = "Miscellaneous tab includes Repair Hammers."
                    elif "Scroll down" in labels:
                        wear["check"] = "Scroll down past Books and Keys to look for Repair Hammer in Misc."
                visible["maintenance"] = wear
            if self.progress.alert:
                visible["stalled"] = self.progress.alert
            if lead := opportunities.local_lead(self, obs, visible):
                visible["local_training"] = lead
            elif turn == 0 and opportunities._planning(visible):
                if offers := opportunities.lesson_budget(self):
                    visible["lesson_budget"] = {**offers, "lessons": offers["lessons"][:1]}
            if not self_directed and (self.goal.get("success") or {}).get("reach_level") and (
                alternative := opportunities.other_work(self, visible)
            ):
                visible["other_journal_work"] = alternative
            if (
                (self.goal.get("success") or {}).get("reach_level") and opportunities._planning(visible)
                and (review := self.progress.development.view(self.saved_stats))
            ):
                visible["development_review"] = review if self_directed else {
                    **review, **opportunities.field_option(self)
                }
            if (
                self_directed and (turn == 0 or "development_review" in visible)
                and opportunities._planning(visible) and not visible.get("pending_checkpoint")
                and (examples := opportunities.prior_practice(self, visible["last_checkpoint"]))
            ):
                visible["prior_practice"] = examples
            if (
                not self_directed and (turn == 0 or "development_review" in visible)
                and (self.goal.get("success") or {}).get("reach_level")
                and opportunities._planning(visible) and not visible.get("other_journal_work")
                and not visible.get("pending_checkpoint")
                and (ongoing := opportunities.ongoing_work(self))
            ):
                visible["ongoing_work"] = ongoing
            if gap := opportunities.funding(self, visible):
                visible["healing_shortage"].update(gap)
            if self.opt.recovery and (turn < 3 or self.progress.alert):
                visible["previous_attempt"] = self.opt.recovery
        place = self.world.place(obs.get("cell_id")) if self.world and self._entered_world else ""
        if self.world and self._entered_world:
            if place:
                visible["place"] = place
            vision.orient(self, visible)
            if self.departure_note and visible.get("revisit"):
                visible["note_before_return"] = self.departure_note
        if self.guide:
            passage = ((last or {}).get("result") or {}).get("passage")
            if passage:
                # Return the passage once in the observation, even when it came from last.result.
                visible["last"] = {
                    **last,
                    "result": {k: v for k, v in last["result"].items() if k != "passage"},
                }
            elif self_directed and self.guide.reference:
                # A place name or overheard line is not a request to pursue a particular quest.
                passage = None
            elif self.guide.reference and (match := self.guide.match_speech(self.heard, place)):
                passage = match
            elif (
                (locked := _guide_lock(visible))
                and locked != self._shown_lock
                and (match := self.guide.match_lock(place, (visible.get("target") or {}).get("name")))
            ):
                passage = match
            elif self.guide.reference and (
                turn == 0
                or self._arrival
                or ((last or {}).get("result") or {}).get("outcome") == "stuck"
                or (self.progress.alert and ((last or {}).get("result") or {}).get("outcome") == "timeout")
            ):
                if turn == 0 and self.fresh:
                    passage = self.guide.read(page=1, reason="start")
                elif turn == 0 and (reply := visible.get("recent_quest_dialogue")):
                    passage = self.guide.from_dialogue(reply, reason="quest_dialogue")
                if not passage and place and visible["mode"] == "game":
                    passage = self.guide.read(
                        place, reason="arrival" if self._arrival or not turn else "stuck"
                    )
            if self.guide.reference and not self_directed:
                result = (last or {}).get("result") or {}
                reminder = self.guide.recent_request(
                    turn, visible.get("cell"), passage,
                    invalidate=bool(
                        (result.get("topic") == "guide" and not passage)
                        or any(V3.quest_notice(s) for s in self.heard)
                        or V3.quest_popup(obs)
                        or any(o.get("hostile") and not o.get("dead") for o in visible.get("nearby", []))
                    ),
                )
                passage = passage or reminder
            if passage or self.guide.current():
                visible["walkthrough"] = passage or self.guide.current()
                if passage and self.saved_journal:
                    title = passage.get("instruction", "").partition(".")[0].strip()
                    if title and sum(
                        q.title.casefold() == title.casefold() for q in self.quest_catalog.values()
                    ) == 1:
                        evidence = quest_log.query(
                            self.quest_catalog, self.saved_journal, title, updates=self.quest_updates,
                        )
                        if evidence["outcome"] == "pending_checkpoint":
                            visible["guide_check"] = {"quest": title, "warning": evidence["warning"]}
                        elif evidence["outcome"] == "not_in_saved_log":
                            visible["guide_check"] = {
                                "quest": title, "source": evidence["source"],
                                "warning": "No entry at the last save. Verify the assignment before "
                                           "pursuing later steps.",
                                **opportunities.assignment_start(title, self.completed_quests),
                            }
                        elif evidence["outcome"] == "read":
                            entry = evidence["quests"][0]
                            visible["guide_check"] = {
                                "source": evidence["source"], **entry,
                                **quest_log.earlier_entries(self.quest_catalog, self.saved_journal, entry),
                            }
        if self.new_game and (self.goal.get("success") or {}).get("reach_level"):
            if check := opportunities.route_check(self, visible, arrival=self._arrival):
                visible["guide_check"] = check
        if self_directed and (priorities := self.progress.agenda.summary(self, visible, turn)):
            visible["your_plan"] = priorities
            guide = visible.get("guide_check") or {}
            if lower := self.progress.agenda.lower_priority(guide.get("title", "")):
                guide["your_plan"] = lower
            self.progress.agenda.request_review(self, visible)
        elif not self_directed and (milestone := opportunities.milestone(visible)):
            visible["next_milestone"] = milestone
        return visible

    def _senses(
        self, obs: dict[str, Any], turn: int, last: dict[str, Any] | None, heard: list[str]
    ) -> dict[str, Any]:
        assert self.model_world0 is not None
        if self.opt.senses >= 3:
            return V3.model_observation_v3(
                obs if self._entered_world else {**obs, "body": None},
                turn=turn,
                world0=self.model_world0,
                names=self.names,
                last=last,
                name_of=self.name_of,
                quests=self.names_index.quests if self.names_index is not None else None,
                items={str(k).upper(): str(v) for k, v in (self.goal.get("inventory_items") or {}).items()},
                width=self.opt.width,
                height=self.opt.height,
                heard=heard,
                clean=self.new_game,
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
            self._check_wall()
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
                    if self.new_game:
                        self.world = world.load(esm, sessions_root(self.cfg) / "_cache")
                        if risk := falls.apply_retry(self, sessions_root(self.cfg)):
                            self.manifest["prior_fall"] = risk
                        self.magic = magic.catalog(esm)
                        if self.goal.get("self_directed"):
                            self.supply_lists = supply_lists.SupplyLists.load(esm, self.magic)
                        if self.node:
                            self.magic = self.magic.with_saved_potions(Path(self.node["save"]))
                        self.training = advancement.training(esm)
                        self.commerce = commerce.catalog(esm)
                        self.quest_catalog = quest_log.catalog(esm)
                        if self.node and self.quest_catalog:
                            self.saved_journal = quest_log.snapshot(
                                Path(self.node["save"]), expected_sha256=self.node.get("save_sha256")
                            )
                        self.apparel = apparel.load(esm)
            self.manifest["names_index"] = self.names_index.source if self.names_index else None

    def _ini_overrides(self) -> list[tuple[str, str, str]]:
        base = self.cfg.sandbox_config_dir / "Oblivion_default.ini"
        overrides = play_ini_overrides(
            new_game_ini=base if self.fresh else None,
            long_play=self.opt.max_active_ms is None or self.opt.max_active_ms >= 86_400_000,
        )
        if self.new_game and not self.fresh:
            overrides.extend([("General", "bAllowConsole", "0"), ("GamePlay", "bGeneralSubtitles", "1")])
        return overrides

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
        if not self.fresh:
            shutil.copy2(self.seed_save(), sb / "Saves" / "weye.ess")
        write_instance_ini(
            self.cfg.sandbox_config_dir,
            sb,
            width=self.opt.width,
            height=self.opt.height,
            engine="viblivion",
            extra_overrides=self._ini_overrides(),
        )
        create_junction(sb / "Data", self.cfg.game_dir / "Data")

    def seed_save(self) -> Path:
        if self.node is not None:
            return Path(self.node["save"])
        return self.cfg.sandbox_config_dir / "Saves" / str(self.goal.get("seed_save", "weye.ess"))

    def _parent_node(self) -> str:
        if self.fresh:
            return "new_game:" + self.id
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
        if self.new_game and self._progress_event and self._ck_event in (None, "dialogue_ended"):
            self._ck_event = self._progress_event
        if self.new_game and self.quest_updates.pending and not self._ck_event:
            self._ck_event = "journal_update"
        if self.new_game and len(self.completed_quests) > self._saved_completions:
            # A confirmed quest hand-in merits the same quiet checkpoint as a goal.
            self._ck_event = "quest_completed"
        if not self._ck_due and not self._ck_event:
            return None
        why = checkpoints.why_not_quiet(self.cur)
        if not why and self.new_game and self.pursuit.pending(self.cur):
            why = "possible pursuit"
        if not why and self._ck_event == "dialogue_ended" and self._dialogue_pos:
            # A valid save in a running scene can still strand the actors after reload.
            # Let the player leave the conversation before taking this optional checkpoint.
            if (
                not self.cur.get("pos")
                or math.dist(self.cur["pos"], self._dialogue_pos) < checkpoints.DIALOGUE_CLEARANCE
            ):
                why = "still at conversation"
        if why is not None:
            self._ck_wait = why
            return None
        trigger = {"stages_done": self._ck_due, "deferred_by": self._ck_wait}
        extra = {}
        if self.new_game:
            extra = {
                "driver_note": self.note,
                "observed_hp_peak": self.peak_hp,
                "recent_cells": self.area_history.copy(),
                "departure_note": self.departure_note,
                "scene_lines": list(self._scene_lines),
                "last_read_quest": self.last_read_quest,
            }
            if self.training_focus and self.saved_stats.get("level"):
                extra.update(training_focus=list(self.training_focus), focus_level=self.saved_stats["level"])
            if self.trail and (context := self.trail.checkpoint(self.cur)):
                extra["breadcrumb_context"] = context
            if self._ck_event:
                trigger["event"] = self._ck_event
        self._ck_due, self._ck_wait, self._ck_event = {}, None, None
        node = checkpoints.commit(
            self,
            sessions_root(self.cfg),
            trigger=trigger,
            parent=self._ck_parent,
            **({"extra": extra} if extra else {}),
        )
        self.nodes.append(node)
        if "node_id" in node:
            self._progress_event = None
            self._ck_parent = node["node_id"]
            if self.new_game:
                earned = checkpoints.nodes_root(sessions_root(self.cfg)) / self._ck_parent / "save.ess"
                self.saved_wear = probe_saves.worn_health(earned)
                self.progress.practice.checkpoint(earned)
                if self.quest_catalog:
                    self.saved_journal = quest_log.snapshot(earned, expected_sha256=node.get("save_sha256"))
                self.quest_updates.saved()
            # A player-created potion gets its effect profile from the save
            # that defines it. Do not rely on a name or require a new session.
            if self.new_game and self.magic and any(
                P.FORM_TYPES.get(item.get("ft")) == "ALCH"
                and (fid := P.fmt_id(P.parse_hex_id(item.get("id"))))
                and fid.startswith("FF") and not self.magic.describe(fid)
                for item in (self.cur.get("possessions") or {}).get("items", [])
            ):
                save = checkpoints.nodes_root(sessions_root(self.cfg)) / self._ck_parent / "save.ess"
                self.magic = self.magic.with_saved_potions(save)
            self._saved_completions = len(self.completed_quests)
            self.prior_stats = self.saved_stats or self.prior_stats
            self.saved_stats = node.get("advancement", {})
            if self.saved_stats.get("level") != self.prior_stats.get("level"):
                self.training_focus = ()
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
        if self.new_game:
            env["VIBQA_TURN_VISION"] = "1"
        if self.fresh:
            env["VIBQA_ANCHOR_MODE"] = "boot"
            env["VIBQA_TURN_NEW_GAME"] = "1"
            # Movie decoding needs a running audio clock independent of frame presentation.
            env["ALSOFT_DRIVERS"] = "null"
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
                "env": {
                    k: v for k, v in env.items() if k.startswith(("VIBQA_", "TES4_")) or k == "ALSOFT_DRIVERS"
                },
                "ini_overrides": self._ini_overrides(),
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
            if self.new_game and (self.mailbox / "stop").exists() and self._control() == "stop":
                self.forced_stop = True
                raise SessionEnd("stopped", "stop requested while waiting for a frame")
            if self.proc is not None and self.proc.poll() is not None:
                raise SessionEnd("game_exited", f"exit code {self.proc.poll()} before obs {seq}")
            self._check_wall()
            if time.monotonic() - t0 > timeout_s:
                raise SessionEnd("obs_timeout", f"no obs {seq} after {timeout_s:.0f} s")
            time.sleep(0.005)

    def _check_wall(self) -> None:
        if self.opt.wall_limit_s is not None and time.monotonic() - self.t_start >= self.opt.wall_limit_s:
            raise SessionEnd("wall_limit", f"{self.opt.wall_limit_s:.0f} s")

    def _play_limit(self, turn: int) -> str | None:
        if self.opt.max_turns is not None and turn >= self.opt.max_turns:
            return "max_turns"
        if self.opt.max_active_ms is not None and self._t_ms() >= self.opt.max_active_ms:
            return "max_active_ms"
        return None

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
        def deliver(
            tf: P.TurnFile,
            action: dict[str, Any],
            *,
            actor: str,
            phase: str,
            decision: dict[str, Any] | None = None,
            model_obs: dict[str, Any] | None = None,
            defer: bool = False,
        ) -> dict[str, Any]:
            before = self.cur
            text = tf.text()
            delays = self.opt.hold_delays_s
            if delays:  # one value: every hold; a list: one per act file in order
                delay = float(
                    delays[0]
                    if len(delays) == 1
                    else (delays[self._hold_i] if self._hold_i < len(delays) else 0)
                )
                self._hold_i += 1
                if delay > 0:
                    time.sleep(delay)
            self._check_wall()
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
            if self.model_world0 is not None:
                if self.new_game:
                    if self._entered_world and isinstance(after.get("hp"), (float, int)):
                        self.peak_hp = max(self.peak_hp, after["hp"])
                    if after.get("cell_id") and before.get("cell_id") and self._entered_world:
                        if skills._entered_other_space(
                            after, before["cell_id"], P.is_interior(before)
                        ) or world_map.changed_area(before, after, self.world):
                            self.pursuit.crossed(before, after, checkpoints.QUIET_HOSTILE_RANGE)
                            self.departure_note = self.note
                            vision.enter(self.area_history, before["cell_id"])
                            vision.enter(self.area_history, after["cell_id"])
                            self.crossing = None
                            self._arrival = True
                            self.navigation = passage.Navigation()
                            self.blocked_gates.clear()
                            self.failed_walk = None
                            self.blocked_approaches.clear()
                            self._ck_event = "area_changed"
                            self._scene_lines.clear()
                        elif (
                            V3.MENU_NAMES.get(before.get("top_menu")) == "dialogue" and after.get("mode") == 1
                        ):
                            self._ck_event = "dialogue_ended"
                            self._dialogue_pos = after.get("pos")
                        self._level_menu_pending, level_menu_closed = advancement.level_menu_edge(
                            before, after, self._level_menu_pending,
                        )
                        if level_menu_closed:
                            self.prior_stats, self.saved_stats = self.saved_stats or self.prior_stats, {}
                            self._ck_event = "level_menu_closed"
                    if phase != "checkpoint":
                        checkpoints.remember_completions(self.completed_quests, after)
                        if (
                            self.quest_catalog and self._entered_world
                            and self.goal.get("requires_new_game_node")
                        ):
                            self.quest_updates.observe(after)
                        if (
                            (self.goal.get("success") or {}).get("reach_level")
                            and advancement.skill_notice(after, self._skill_notices)
                            and not self._progress_event
                        ):
                            self._progress_event = "skill_notice"
                    for line in after.get("hud_since") or []:
                        if isinstance(line, str) and line.strip() and line.strip() not in self.heard:
                            self.heard.append(line.strip())
                            if phase != "checkpoint":
                                self._scene_lines = [
                                    s for s in self._scene_lines if s != line.strip()
                                ][-3:] + [line.strip()[:240]]
                if self.guide and not self.guide.reference:
                    # Only this physical sample may advance the guide. Never re-use earlier
                    # speech, a model summary or a second copy of the skill's last frame.
                    milestone = self.guide.observe(
                        after, self._senses(after, self.seq, None, []), seq=self.seq
                    )
                    if milestone and self.new_game:
                        self._ck_event = f"walkthrough:{milestone}"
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

        before = self.cur
        tf = turnfile if turnfile is not None else P.compile_action(action, self.seq)
        manual_move = self.new_game and turnfile is None and action["type"] == "move"
        # Interruptible movement keeps each key hold short while the character is exposed.
        check_frames = P.SHIM_FPS // 4
        bounded = False
        if manual_move and actor == "model" and phase == "play" and before.get("mode") == 1:
            if tf.frames > check_frames:
                if skills.swimming(before):
                    bounded = True
                else:
                    injury = danger.assess(before, self.turns)
                    bounded = injury["in_danger"] and injury["recent_damage_hp"] > 0
        if not bounded:
            if manual_move:
                tf = skills.level_move(before, tf)
            return deliver(
                tf, action, actor=actor, phase=phase, decision=decision, model_obs=model_obs, defer=defer
            )

        first = self.turn_index
        frames_run = 0
        hold_remaining = tf.frames - 1  # each pulse releases the key on its last frame
        while hold_remaining:
            self._honour_control()
            self._check_wall()
            previous = self.cur
            held = min(check_frames - 1, hold_remaining)
            pulse = P.compile_move(action, self.seq, frames=held + 1)
            if self.turn_index == first:
                pulse = skills.level_move(previous, pulse)
            part = deliver(pulse, {"type": "skill_step", "kind": "move"}, actor="skill", phase="move")
            frames_run += int(part["result"]["frames_run"] or 0)
            reason = part["result"]["stop_reason"] or "invalid_sample"
            if reason != "completed":
                break
            if hazard := danger.travel_hazard(previous, self.cur):
                reason = hazard
                break
            if danger.travel_hazard(before, self.cur) == "hp_drop":
                reason = "hp_drop"
                break
            if self.cur.get("mode") != 1:
                reason = "menu_opened"
                break
            hold_remaining -= held
        after = self.cur
        movement = {"outcome": reason, "requested_frames": tf.frames, "frames_run": frames_run}
        rec = {
            "turn": self.turn_index,
            "attempt": self.attempt,
            "seq": None,
            "actor": actor,
            "phase": phase,
            "action": action,
            "decision": decision,
            "model_obs": model_obs,
            "compiled": None,
            "before": before,
            "after": after,
            "result": {
                "stop_reason": reason,
                "frames_run": frames_run,
                "movement": movement,
                "skill_turns": [first, self.turn_index - 1],
                "change": _change(before, after),
            },
            "frame": part["frame"],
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
        if not getattr(self, "_entered_world", True):
            # The placeholder at the title has a different endurance from the new character.
            if obs.get("mode") != 1 or not P.parse_hex_id(obs.get("cell_id")):
                return
            self._entered_world = True
            self._arrival = True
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
        if self.fresh:
            menu = V3.menu_of(obs, width=self.opt.width, height=self.opt.height)
            if not menu or menu["kind"] != "title" or any((self.sandbox / "Saves").iterdir()):
                raise SessionEnd(
                    "invalid_start", f"expected title and empty Saves, got {obs.get('top_menu')}"
                )
            return {"ok": True, "origin": "new_game", "menu": menu["kind"], "saves": 0}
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
            or (self.opt.wall_limit_s is not None
                and time.monotonic() - self.t_start >= self.opt.wall_limit_s)
            or (self.mailbox / "shim_exit.json").is_file()
            or (self.proc is not None and self.proc.poll() is not None)
        )

    def _recent(self) -> list[dict[str, Any]]:
        out = []
        decisions = (t for t in reversed(self.turns) if t.get("actor") in ("model", "human"))
        for t in reversed(list(islice(decisions, RECENT_TURNS))):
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
        if self.opt.wall_limit_s is not None:
            req.deadline = self.t_start + self.opt.wall_limit_s
        for attempt in range(P.TRANSPORT_RETRIES + 1):
            self._check_wall()
            d: Decision = self.driver.decide(req)
            self._account(d)
            self._check_wall()  # A late reply is still billable, but must never become another action.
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
            if err.startswith("chat_transport_") and not err.startswith(
                (
                    "chat_transport_request_failed",
                    "chat_transport_http_5",
                    "chat_transport_http_408",
                    "chat_transport_http_429",
                )
            ):
                break
            if attempt < P.TRANSPORT_RETRIES:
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
        image = None
        if self.new_game and self.driver.name in MODEL_DRIVERS and self.opt.driver_images:
            last = mobs.get("last") or {}
            outcome = (last.get("result") or {}).get("outcome")
            if (
                last.get("action") == "inspect"
                or outcome in ("stuck", "wrong_floor", "repeated_line")
                or self.progress.alert
            ):
                frame = self._latest_frame()
                if frame and (self.dir / frame).is_file():
                    image = self.dir / frame
        for i in range(2):
            req = DecisionRequest(
                screenshot=image,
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
                        if self.new_game:
                            agenda.check_planning_action(mobs, parsed)
                            belongings.check_transfer_action(mobs, parsed)
                        reply = P.validate_reply(
                            V3.resolve_survey_door(parsed, mobs, getattr(self, "manifest", {})),
                            senses=self.opt.senses,
                            nearby_refs=nearby_refs,
                            allow_raw=self.driver.name == "external" and not self.new_game,
                            clean=self.new_game,
                            resume_play=bool((mobs.get("last") or {}).get("resume_play")),
                            n_results=len(mobs.get("survey", [])),
                            menu_kind=(mobs.get("menu") or {}).get("kind") if self.new_game else None,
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
                "driver": self.driver.name,
                "model_id": d.model_id,
                "prompt": d.prompt,
                "screenshot": image.name if image else None,
                "raw": d.raw if self.driver.name == "openai-compatible" or not d.raw else d.raw[-20000:],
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
        if d.source != "model" or (not d.usage and (d.error or not d.raw)):
            return
        u = d.usage
        self.model_calls += 1
        self.tokens["input"] += int(u.get("input_tokens") or 0)
        self.tokens["output"] += int(u.get("output_tokens") or 0)
        self.tokens["cache_read"] += int(u.get("cache_read_input_tokens") or 0)
        self.tokens["cache_write"] += int(u.get("cache_creation_input_tokens") or 0)
        if self.cost is not None:
            self.cost = self.cost + d.cost_usd if d.cost_usd is not None else None

    def _judge(self) -> dict[str, Any]:
        fn = judge_for(self.opt.goal, self.goal)
        if fn is None:
            return {"verdict": "unverified", "reasons": [f"no judge for {self.opt.goal}"]}
        if fn is judge_level:
            verdict = judge_level(
                self.turns, self.goal, forced_stop=self.forced_stop,
                initial_level=self.initial_level, nodes=self.nodes,
            )
        else:
            verdict = fn(self.turns, self.goal, forced_stop=self.forced_stop)
        if self.new_game:
            assisted = bool((self.clean_origin or {}).get("assisted")) or self.driver.name in (
                "mock",
                "external",
            )
            valid = bool((self.manifest.get("first_obs_check") or {}).get("ok"))
            verdict.setdefault("checks", {}).update(origin_verified=valid, assisted=assisted)
            if verdict["verdict"] == "passed" and (assisted or not valid):
                verdict["verdict"] = "unverified"
                verdict["reasons"].append("assisted run" if assisted else "missing origin check")
        return verdict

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

    @staticmethod
    def _menu_transition(mode: int | None, action: str, after: dict) -> bool:
        # During the fade into a menu the engine may still report gameplay.
        return mode == 2 or bool(
            action == "activate" and after.get("stop_reason") == "menu_opened"
            and after.get("mode") == 1 and after.get("fade_lock")
        )

    def _settle_menu_exit(self) -> None:
        """Wait for a pending menu or return of control. Never choose a follow-up for the driver."""
        for _ in range(10):
            if self.cur.get("mode") != 1 or not self.cur.get("fade_lock") or (self.cur.get("hp") or 0) <= 0:
                return
            self._honour_control()
            self._check_wall()
            self.execute({"type": "wait", "ms": 100.0}, actor="harness", phase="settle")

    def _sample_arrival(self, rec: dict) -> str | None:
        """Keep a pre-interaction save when the final look stops during a transient fade."""
        start = self.cur
        if not start.get("fade_lock"):
            return checkpoints.interaction_target(rec, start, self._sampled_targets)
        if not start.get("pos") or not start.get("rot"):
            return None
        for check in range(checkpoints.ARRIVAL_WAITS):
            fading = bool(self.cur.get("fade_lock"))
            if fading and check >= 4:
                return None
            if not checkpoints.interaction_target(rec, self.cur, self._sampled_targets, pending_fade=fading):
                return None
            self._honour_control()
            self._check_wall()
            before = self.cur["pos"]
            self.execute({"type": "wait", "ms": 100.0 if fading else 500.0}, actor="harness", phase="settle")
            if any(self.cur.get(k) != start.get(k) for k in ("cell_id", "target", "rot", "hp")):
                return None
            if (
                self.progress.alert or self.pursuit.pending(self.cur)
                or self._progress_event or self._ck_event
            ):
                return None
            # Residual motion can outlast the first 100 ms. Bound each wait and
            # total drift independently. Only a stationary pair qualifies below.
            if (
                not self.cur.get("pos")
                or math.dist(self.cur["pos"], before) > (1.0 if fading else 2.0)
                or math.dist(self.cur["pos"], start["pos"]) > 4.0
            ):
                return None
            if not self.cur.get("fade_lock") and self.cur["pos"] == before:
                return checkpoints.interaction_target(rec, self.cur, self._sampled_targets)
        return None

    def _play(self) -> str:
        """The model loop. Returns the end reason."""
        self.state = "playing"
        self.model_world0 = int(self.cur.get("world_frame", 0))
        self._ck_sig = checkpoints.quest_signature(self.cur)  # stages already done at the start save no node
        self._ck_parent = self._parent_node()
        if self.new_game and self._entered_world:
            self.peak_hp = max(self.peak_hp, self.cur.get("hp") or 0)
        last: dict[str, Any] | None = None
        model_turn = 0
        while True:
            self._honour_control()
            self._check_wall()
            if limit := self._play_limit(model_turn):
                return limit
            mobs = self._model_obs(self.cur, model_turn, last)
            if self.trail:
                self.breadcrumb = self.trail.offer(self.cur, mobs)
                if self.breadcrumb:
                    mobs["breadcrumb"] = breadcrumbs.for_driver(self.breadcrumb)
            if self.guide:
                sent = mobs.get("walkthrough") or {}
                locked = _guide_lock(mobs)
                if sent.get("reason") == "locked" or (mobs["mode"] == "game" and not locked):
                    self._shown_lock = locked
                self.guidance = self.guide.guidance(model_turn, sent if "page" in sent else None)
                self.guidance["driver"] = self.driver.name
                if mobs["mode"] == "game":
                    self._arrival = False
            if self.guide or self.trail:
                self._status(force=True)
            reply, dec = self._decide(
                mobs,
                model_turn,
                self.note,
                nearby_refs=self._nearby_refs(mobs),
                n_markers=len(mobs.get("compass") or []) if self.opt.senses >= 3 else None,
                n_options=len((mobs.get("menu") or {}).get("options") or [])
                if self.opt.senses >= 3
                else None,
            )
            action = reply["action"]
            self.note = reply.get("note") or ""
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
            self.heard = []
            skill = self._skill_for(action)
            if skill is not None:
                rec = self._run_go_to(action, actor=actor, decision=dec, model_obs=mobs, fn=skill)
                last = P.last_summary(action, before, self.cur)
                last["result"] = rec["result"]["go_to"]
                if self.new_game and action["type"] in ("menu_select", "drop"):
                    V3.annotate_click(last, mobs.get("menu") or {})
                    if delta := belongings.inventory_change(before, self.cur, self.name_of):
                        last["result"]["inventory_change"] = delta
                    if changes := apparel.changes(before, self.cur, self.name_of):
                        last["result"]["equipment_change"] = changes
                last["frames"] = last["result"].get("frames", last["frames"])
                after_obs = {**self.cur, "stop_reason": rec["result"]["stop_reason"]}
            else:
                rec = self.execute(
                    action, actor=actor, phase="play", decision=dec, model_obs=mobs, defer=True
                )
                last = P.last_summary(action, before, self.cur, movement=rec["result"].get("movement"))
                if self.new_game and plant_attempt(rec):
                    last["result"] = belongings.plant_result(before, self.cur, self.magic, self.name_of)
                elif self.new_game and (income := greeting_gold(rec)):
                    last["result"] = {"inventory_change": {"items": [income]}, "during": "greeting"}
                elif self.new_game and action["type"] == "press" and action["key"] == "cast":
                    if debit := belongings.cast_result(before, self.cur, self.magic, self.name_of):
                        last["result"] = debit
                if action["type"] == "activate" and self.navigation:
                    target = before.get("target") or {}
                    ref = skills._target_ref(before)
                    if ref and (self.cur.get("delivered") or {}).get("key_down"):
                        self.failed_walk = None
                        self.blocked_approaches.clear()
                    if ref and target.get("form_type") == 24 and passage.local(self, ref):
                        event = passage.activate(before, self.cur, "driver")
                        last["gate"] = rec["result"]["gate"] = event
                        if self.cur.get("cell_id") == before.get("cell_id"):
                            self.navigation.record(event, before, self.seq)
                after_obs = self.cur
            if self.opt.senses >= 3 and (
                skills.waiting_for_dialogue(self) if self.new_game else V3.dialogue_speaking(self.cur)
            ):
                self._skill_phase = "dialogue"
                adv = skills.advance_dialogue(self)
                self.heard.extend(adv["lines"])
                rec["result"]["dialogue"] = adv
                after_obs = {**self.cur, "stop_reason": after_obs.get("stop_reason")}
                if self.new_game:
                    reply_result = belongings.after_reply(last, rec, after_obs, self.name_of)
                    if reply_result or "result" in last:
                        last["result"] = reply_result
            rec["model_turn"] = model_turn
            if self.new_game and (self.goal.get("success") or {}).get("reach_level"):
                if event := belongings.progress_event(last.get("result") or {}):
                    self._progress_event = event
                elif belongings.repair_attempt(rec):
                    self._progress_event = self._progress_event or "repair_attempt"
                elif not self._progress_event and belongings.brewed(
                    before, after_obs, (last.get("result") or {}).get("inventory_change") or {}
                ):
                    self._progress_event = "alchemy_product"
            rec["model_obs_after"] = self._model_obs(after_obs, model_turn + 1, last, decision_turn=rec)
            if (
                self.new_game and (self.goal.get("success") or {}).get("reach_level")
                and (bed := checkpoints.ready_bed(rec, self.cur, self.saved_stats))
                and bed not in self._bed_arrivals and not self.pursuit.pending(self.cur)
            ):
                self._bed_arrivals.add(bed)
                self._progress_event = self._progress_event or "ready_bed"
            if (
                self.new_game and not self._progress_event and self.training
                and (self.goal.get("success") or {}).get("reach_level")
                and (base := opened_book(rec)) and base in self.training.books
                and base not in self.progress.opened_books
            ):
                # A quicksave message can occupy the HUD until long after a skill was learned.
                self._progress_event = "skill_book"
            # Complete now: appended once. Its dialogue sub-steps are already on disk before it
            # (store.load_turns orders by `turn`).
            self._append_turn(rec)
            model_turn += 1
            if self.goal.get("requires_new_game_node") and self._menu_transition(
                before.get("mode"), action["type"], self.cur
            ):
                self._settle_menu_exit()
                if self.cur.get("top_menu") == 1011:
                    last = {**(last or {}), "resume_play": P.RESUME_PLAY}
            reached = self._goal_reached()
            if reached == "complete" and self.new_game:
                # At a verified handoff there is no later walk away to trigger the optional dialogue save.
                self._ck_event = "goal_completed"
            if self.new_game:
                self.progress.observe(rec)
                if (self.goal.get("success") or {}).get("reach_level"):
                    self.progress.development.observe(rec, self.saved_stats)
                if (
                    not self._ck_event
                    and action["type"] == "attack"
                    and last["result"].get("outcome") == "killed"
                    and not self.progress.alert
                    and model_turn - self._last_save_turn >= 10
                ):
                    self._ck_event = "encounter_ended"
                if (
                    self._entered_world
                    and isinstance(self.cur.get("hp"), (float, int))
                    and self.cur["hp"] <= 0
                ):
                    reached = "dead"
                elif self._entered_world and P.at_load_menu(self.cur):
                    # Never let the driver reload in place, outside the audited save tree.
                    reached = "load_menu"
                elif self.progress.stalled and not reached:
                    reached = "stalled"
            if (
                self.new_game
                and (limit := self._play_limit(model_turn))
                and not self._ck_event
                and not self.progress.alert
                and self._entered_world
            ):
                self._ck_event = "turn_limit" if limit == "max_turns" else "active_time_limit"
            if (
                self.new_game and self.opt.sample_interactions and self.opt.checkpoints
                and not reached and not self._ck_event and not self._progress_event
                and not self.progress.alert and not self.pursuit.pending(self.cur)
                and (ref := self._sample_arrival(rec))
            ):
                self._sampled_targets.add(ref)
                self._ck_event = f"approach:{ref}"
            node = None if reached in ("exited", "dead", "load_menu", "stalled") else self._maybe_checkpoint()
            if node is not None:
                if node.get("node_id"):
                    self._last_save_turn = model_turn
                    if (self.goal.get("success") or {}).get("reach_level") and not reached:
                        reached = self._goal_reached()
                rec["checkpoint"] = {k: node.get(k) for k in ("node_id", "trigger", "error")}
            self._status()
            self._event(rec)
            if reached == "exited" and self.goal.get("private", {}).get("exit_transition"):
                # A quest notification may appear after the first exterior frame.
                # Give the normal driver its menu turn, then require a fresh streak.
                self._confirm_outside()
                if self._judge()["checks"].get("exterior_notice"):
                    # Keep the prior action intact in the journal. The next request
                    # explains why play resumed without revealing private judge data.
                    last = {**(last or {}), "resume_play": P.RESUME_PLAY}
                    continue
            if reached is not None:
                return reached

    @staticmethod
    def _nearby_refs(mobs: dict[str, Any]) -> set[str] | None:
        if "nearby" not in mobs:
            return None
        return V3.nearby_refs(mobs)

    _skill_phase = "go_to"
    nav: navgrid.NavGrid | None = None

    def _skill_for(self, action: dict[str, Any]) -> Any:
        """The authored skill that runs an action as harness sub-turns, or None for a single physical turn."""
        typ = action["type"]
        if (
            typ == "wait" and self.new_game and self.cur.get("mode") == 1
            and self.pursuit.pending(self.cur)
        ):
            return lambda: skills.watch_pursuit(self, action["ms"])
        if typ == "name_character":
            return lambda: skills.name_character(self, action["name"])
        if typ == "retreat":
            if action.get("heal"):
                return lambda: care.retreat_healing(self, action["ref"])
            return lambda: skills.retreat(self, action["ref"])
        if typ == "follow":
            return lambda: skills.follow(self, action["ref"])
        if typ == "inspect":
            return lambda: skills.inspect_view(self, action)
        if typ == "listen":
            return lambda: skills.listen(self)
        if typ == "heal":
            return lambda: care.heal(self)
        if typ == "protect":
            return lambda: care.protect(self)
        if typ == "charm":
            return lambda: care.charm(self, action["ref"])
        if typ == "recover_magicka":
            return lambda: care.recover_magicka(self)
        if typ == "wait_hour":
            return lambda: care.wait_hour(self)
        if typ == "fast_travel":
            return lambda: world_map.select(self, action["query"])
        if typ == "set_hours":
            return lambda: skills.set_hours(self, action["hours"])
        if typ == "set_quantity":
            return lambda: skills.set_quantity(self, action["count"])
        if typ == "plan":
            return lambda: {"outcome": "planned", "frames": 0, "steps": 0}
        if typ == "consult":

            def consult() -> dict[str, Any]:
                answer = {"topic": action["topic"], "frames": 0, "steps": 0}
                if action["topic"] == "goals":
                    return {**answer, **self.progress.agenda.read(self, action.get("page", 1))}
                if action["topic"] == "trade":
                    return {**answer, **commerce.query(self, action)}
                if action["topic"] == "curiosity":
                    return {**answer, **curiosity.query(self, action.get("query", ""), action.get("page", 1))}
                if action["topic"] == "journal":
                    result = quest_log.query(
                        self.quest_catalog, self.saved_journal, action.get("query", ""),
                        updates=self.quest_updates, page=action.get("page", 1),
                    )
                    if (
                        result["outcome"] == "pending_checkpoint"
                        and getattr(self, "_ck_wait", None) == "still at conversation"
                    ):
                        result["warning"] = (
                            "Newer quest notice. For the live entry press map and read the Active quest tab "
                            "or Current quests tab. This saved journal refreshes after you move at least "
                            f"{checkpoints.DIALOGUE_CLEARANCE} units from where dialogue ended and it is "
                            "safe to save. Waiting here cannot refresh it."
                        )
                    return {**answer, **result}
                if action["topic"] == "briefings":
                    found = self.progress.briefings(action.get("query", ""), action.get("page", 1))
                    return {**answer, **found}
                if action["topic"] == "completed":
                    query = action.get("query", "").casefold()
                    titles = [q for q in reversed(self.completed_quests) if query in q.casefold()]
                    page = action.get("page", 1)
                    return {
                        **answer, "outcome": "read", "source": "observed completion notices",
                        "count": len(titles), "page": page, "quests": titles[8 * (page - 1):8 * page],
                    }
                if action["topic"] == "opportunities":
                    return {**answer, **opportunities.query(self, action.get("query", ""))}
                if action["topic"] == "jobs":
                    matches = opportunities.jobs(self, action.get("query", ""), action.get("page", 1))
                    if matches.get("local_search") and (leads := curiosity.preview(self)):
                        matches["curiosity"] = leads
                    return {**answer, **matches}
                if action["topic"] == "attributes":
                    query = action.get("query", "").casefold()
                    if query.startswith("focus ") and (self.goal.get("success") or {}).get("reach_level"):
                        names = advancement.focus_names([s.strip().title() for s in query[6:].split(",")])
                        if not names or not self.saved_stats.get("level"):
                            return {**answer, "outcome": "Choose three distinct attributes at a saved level."}
                        self.training_focus = names
                        return {
                            **answer, "outcome": "focus_set", "source": "last checkpoint",
                            **advancement.training_progress(self.saved_stats, None, names, self.training),
                        }
                    return {**answer, **advancement.attributes(self.saved_stats, self.training)}
                if action["topic"] == "skills":
                    stats = advancement.query(
                        self.saved_stats, action.get("query", ""), action.get("page", 1), self.training,
                        prior=self.prior_stats,
                    )
                    if self.training and stats.get("ranks"):
                        if examples := belongings.training_examples(self, stats["ranks"]):
                            stats["equipped_or_known_examples"] = examples
                    return {**answer, **stats}
                if action["topic"] == "destinations":
                    matches = world_map.search(
                        self.cur, action.get("query", ""), action.get("page", 1), self.world
                    )
                    return {**answer, **matches}
                if action["topic"] == "guide":
                    if not self.guide:
                        return {**answer, "outcome": "unavailable"}
                    place = ""
                    if self.world and self._entered_world:
                        place = self.world.place(self.cur.get("cell_id"))
                    query = action.get("query", "")
                    page = action.get("page")
                    evidence = self.progress.recent_briefing(resume=True)
                    title = " ".join(query.casefold().split())
                    exact_quest = bool(
                        title and not page and self.guide.reference and sum(
                            " ".join(q.title.casefold().split()) == title
                            for q in getattr(self, "quest_catalog", {}).values()
                        ) == 1
                    )
                    search_journal = (
                        not page and self.guide.reference and getattr(self, "goal", {}).get("self_directed")
                    )
                    if search_journal and not exact_quest and (
                        named := quest_log.qualified_title(self.quest_catalog, self.saved_journal, title)
                    ):
                        query, title, exact_quest = named, " ".join(named.casefold().split()), True
                    passage = None
                    if evidence and not page and query.strip().casefold() == evidence["quest"].casefold():
                        passage = self.guide.from_dialogue(evidence)
                    if not passage:
                        recent = self.progress.recent_briefing() if query and not page else None
                        passage = self.guide.read(
                            query, page, place=place, reply=(recent or {}).get("reply", ""),
                            named_place=exact_quest or bool(
                                query and hasattr(self.world, "known_place") and self.world.known_place(query)
                            ),
                        )
                        if not page and query and self.guide.reference:
                            passage = opportunities.job_passage(query, passage)
                    if passage:
                        return {**answer, "outcome": "read", "passage": passage}
                    mention = None
                    if search_journal and not exact_quest:
                        mention = quest_log.saved_mention(
                            self.quest_catalog, self.saved_journal, title, self.completed_quests,
                            self.quest_updates,
                        )
                    if exact_quest or mention:
                        record = quest_log.query(
                            self.quest_catalog, self.saved_journal, mention or query,
                            updates=self.quest_updates,
                        )
                        if mention:
                            record["saved_mention"] = query
                            title = mention
                        if (
                            self.goal.get("self_directed")
                            and record["outcome"] in ("read", "not_in_saved_log")
                            and title not in {q.casefold() for q in self.completed_quests}
                            and (possible := quest_log.possible_entries(
                                self.quest_catalog, self.saved_journal, title
                            ))
                        ):
                            record["possible_entries"] = possible
                        if evidence and evidence["quest"].casefold() == title:
                            record["witnessed_dialogue"] = evidence
                        return {**answer, "guide_match": False, **record}
                    return {**answer, "outcome": "no_match"}
                return {**answer, **belongings.query(self, action)}

            return consult
        if typ == "survey":

            def search() -> dict[str, Any]:
                self.survey_query = action["query"]
                self.survey_cell = self.cur.get("cell_id")
                self.survey = vision.survey(self, action["query"])
                result = {"outcome": "searched", "count": len(self.survey), "frames": 0, "steps": 0}
                if access := vision.book_access(self.survey):
                    result["book_access"] = access
                if vision.remote_item_matches(self.survey):
                    result["hint"] = (
                        "Only mapped items in other areas matched. If you expected one here, "
                        "check its full name and confirm the assignment in your journal or briefings. "
                        "Some items appear only after a quest update."
                    )
                if not self.survey:
                    memory = getattr(getattr(self, "progress", None), "curiosity", None)
                    if memory and (meeting := memory.meeting(action["query"])):
                        result["previous_meeting"] = meeting
                    if seen := vision.last_seen_by_door(self, action["query"]):
                        result["last_seen"] = seen
                    elif schedule := vision.schedule_hint(self, action["query"]):
                        result["schedule_leads"] = schedule
                    else:
                        result["hint"] = vision.empty_survey_hint(action["query"])
                return result

            return search
        if typ == "travel":
            hit = self.survey[action["option"]]
            return lambda: vision.approach(self, hit)
        if typ == "drop":
            return lambda: skills.menu_select(self, action["option"], drop=True)
        if typ == "go_to":
            if "marker" in action:
                return lambda: skills.go_to_marker(self, int(action["marker"]))
            return lambda: skills.go_to(self, action["ref"])
        if typ == "attack":
            if self.new_game:
                return lambda: care.attack(self, action["ref"], action.get("style", "auto"))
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
                "skill_turns": [first_index, self.turn_index - 1] if self.turn_index > first_index else [],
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
        private = self.goal.get("private", {})
        need = int((private.get("exit_transition") or private).get("outside_samples", OUTSIDE_CONFIRM_TURNS))
        for i in range(OUTSIDE_CONFIRM_CAP):
            if private.get("exit_transition"):
                checks = self._judge()["checks"]
                if checks.get("exterior_notice") or checks.get("outside_valid_samples", 0) >= need:
                    break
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
            "reasoning_effort": getattr(self.driver, "effort", None),
            "senses": self.opt.senses,
            "survey_door_refs": self.new_game,
            "prompt_sha256": _sha256_text(self.rules),
            "options": asdict(self.opt),
            "shim": shim_dll_identity(self.cfg),
            "seed_save_sha256": None if self.fresh else _sha256_file(self.seed_save()),
            "from_node": self.node["node_id"] if self.node is not None else None,
            "lineage": checkpoints.lineage(sessions_root(self.cfg), self.node["node_id"])
            if self.node is not None
            else None,
        }
        # The static part, once, before admission (the WebUI shows the label while a session waits). What is
        # learnt later (symbols, admission, launches, first obs, pre-rolls) lands in result.json "run".
        if self.clean_origin:
            self.manifest["origin_assisted"] = self.clean_origin["assisted"]
        if self.new_game:
            self.manifest["opportunity_references"] = opportunities.reference_sources()
        if self.guide:
            self.manifest["walkthrough"] = self.guide_plan
        journal.write_once(self.dir / "manifest.json", self.manifest)
        self.state = "starting"
        self._status(force=True)
        try:
            self.preflight()
            assert self.symbols is not None
            self.manifest["symbols"] = self.symbols.to_json()
            self.manifest["exe_sha256"] = self.symbols.exe_sha256
            if self.opt.breadcrumbs:
                from vibqa.play.breadcrumb_store import scope

                if self.opt.breadcrumbs["scope"] != scope(self.manifest, self.symbols.exe_sha256):
                    raise ValueError("breadcrumb goal, build, senses or shim mismatch")
            attempts = PREROLL_ATTEMPTS if self.opt.start_seed is not None else 1
            accepted = False
            for a in range(attempts):
                self.attempt = a
                if a > 0:
                    game[f"attempt{a - 1}"] = self._stop_game()
                self._check_wall()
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
                    if self.opt.senses >= 3 and not resumed_fp and not self.new_game:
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
            private = self.goal.get("private") or {}
            if end_reason in ("exited", "done") and private.get("exit_cell"):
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
                "failure_context": self.progress.failure(
                    stop_reason, self.guide.current() if self.guide else None
                )
                if self.new_game and stop_reason in (
                    "dead", "load_menu", "stalled", "give_up", "max_turns", "max_active_ms", "wall_limit"
                )
                else None,
                "walkthrough": self.guide.report() if self.guide else None,
                "model_turns": sum(1 for t in self.turns if t.get("actor") in ("model", "human")),
                "harness_turns": sum(1 for t in self.turns if t.get("actor") == "harness"),
                "records": len(self.turns),
                "tokens": self.tokens,
                "cost_usd": round(self.cost, 6) if self.cost is not None else None,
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
        if (
            self.opt.sample_interactions and self.node and self.quest_catalog and self.nodes
            and self.driver.name in MODEL_DRIVERS and (self.goal.get("success") or {}).get("reach_level")
            and not result.get("result_write_error") and result.get("sandbox_removed") is True
            and not result.get("oblivion_processes_after") and not self.forced_stop
        ):
            # Audit only the finished, closed recording. Leave the live reference frozen.
            try:
                work_history.capture_review(self.dir.parent, self.id, self.quest_catalog)
            except (OSError, ValueError) as exc:
                print(f"Could not archive work review for {self.id}: {exc}", file=sys.stderr)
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
