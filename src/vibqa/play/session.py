"""One AI play session: sandbox, headless launch, mailbox loop, pre-roll, limits, artifacts (spec 6.3).

A session owns exactly one Oblivion64.exe. It is not a DB run: it reads the `builds` table to find the
EXE and never writes to the database. Every exit path (normal end, exception, Ctrl+C) stops the game,
kills it if it does not quit, writes a terminal result.json and removes the sandbox unless asked to keep it.
"""

from __future__ import annotations

import contextlib
import copy
import ctypes
import gc
import hashlib
import json
import math
import os
import pickle
import queue
import random
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import urllib.request
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from ctypes import wintypes
from dataclasses import asdict, dataclass, field, replace
from datetime import UTC, datetime
from functools import cached_property, partial
from itertools import islice
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from vibqa import probe_saves
from vibqa.compare.ess_diff import parse_ess
from vibqa.config import AppConfig
from vibqa.crash_dumps import (
    DumpWatch,
    crash_dump_path,
    crash_place,
    dump_written_since,
    find_crash_dump,
    is_crash_exit_code,
    is_tool_kill_exit_code,
    keep_dump,
    report_crashes,
)
from vibqa.play import (
    advancement,
    affiliations,
    afoot,
    agenda,
    alignment,
    apparel,
    archery,
    arrest,
    attackers,
    belongings,
    bestiary,
    bodies,
    bonuses,
    books,
    breadcrumbs,
    breath,
    care,
    career,
    checkpoints,
    chores,
    circles,
    combat_magic,
    commerce,
    companions,
    contents,
    creation,
    crossings,
    curiosity,
    danger,
    deadly,
    dialogue_gates,
    disarmed,
    edges,
    engagement,
    errands,
    falls,
    field_repair,
    floorroute,
    foes,
    footing,
    free_gear,
    gather,
    getaway,
    goal_board,
    ground,
    guides,
    hazards,
    hearsay,
    heels,
    hotkeys,
    housing,
    hurting,
    immunity,
    journal,
    keeper,
    lands,
    lava,
    ledges,
    levers,
    liking,
    locks,
    loot,
    made_gear,
    magic,
    market,
    navgrid,
    navguide,
    onlookers,
    onward,
    opportunities,
    outcome,
    packing,
    partner,
    passage,
    pits,
    poisons,
    potions,
    powers,
    preparation,
    prospects,
    quest_guide,
    quest_log,
    quest_spots,
    quest_targets,
    quest_things,
    quest_uses,
    reach,
    readiness,
    recharge,
    retention,
    review,
    revived,
    running,
    seats,
    shed,
    shelves,
    sigil,
    skills,
    smalltalk,
    smashers,
    sought,
    staffs,
    stash,
    store,
    strand,
    supply_lists,
    switches,
    talk,
    told,
    tracker,
    trip,
    truce,
    turning,
    vision,
    welcome,
    whereabouts,
    work_history,
    world,
    world_map,
)
from vibqa.play import protocol as P
from vibqa.play import solid as solid_map
from vibqa.play import v3 as V3
from vibqa.play.brain import OnwardState, onward_state
from vibqa.play.combat import CombatMemory, combat_memory
from vibqa.play.drivers import (
    CHAT_DRIVERS,
    PLAYED_BY_MODEL,
    RECENT_TURNS,
    Decision,
    DecisionRequest,
    Driver,
)
from vibqa.play.esm_names import NameIndex, load_index, sandbox_plugins
from vibqa.play.judge import is_new_game_lineage, judge_for, judge_level, judge_ready, load_goal
from vibqa.play.nav import ask, carry, drawn, jumps, leaves, outside, rooms, traps, walks
from vibqa.play.nav.memory import door_memory
from vibqa.play.progress import Progress, greeting_gold, opened_book, plant_attempt
from vibqa.play.quests import DialogueOwner, QuestIndex
from vibqa.play.quests.memory import QuestMemory
from vibqa.play.soak.chapters import (
    ChapterWriter,
    SessionCounters,
    TurnHistory,
    TurnRing,
    publish_snapshot,
)
from vibqa.play.state.memory import WorldMemory
from vibqa.play.symbols import SymbolCheckError, SymbolManifest, check_symbols
from vibqa.play.ui import holdings
from vibqa.play.viewer import bmp_to_png, bmp_to_webp, on_disk, render_timeline
from vibqa.play.walkthrough import Walkthrough, load_plan
from vibqa.procinfo import own_process_identity, pin_own_pid_in_child, probe_process
from vibqa.rt_play.fluidity import FluidDecisionStatsCollector, extract_turn_metrics
from vibqa.runners import freeze_dump
from vibqa.runners.common import kill_process_tree
from vibqa.runners.viblivion_runner import pdb_rvas_env_value, shim_dll_identity
from vibqa.sandbox import create_junction, get_ini_key, safe_remove_sandbox, write_instance_ini

PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"

if os.name == "nt":
    _WIN32_K32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _WIN32_K32.CreateEventW.argtypes = (ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR)
    _WIN32_K32.CreateEventW.restype = wintypes.HANDLE
    _WIN32_K32.SetEvent.argtypes = (wintypes.HANDLE,)
    _WIN32_K32.SetEvent.restype = wintypes.BOOL
    _WIN32_K32.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    _WIN32_K32.WaitForSingleObject.restype = wintypes.DWORD
    _WIN32_K32.CloseHandle.argtypes = (wintypes.HANDLE,)
    _WIN32_K32.CloseHandle.restype = wintypes.BOOL
    _WIN32_INVALID_HANDLE = wintypes.HANDLE(-1).value
else:
    _WIN32_K32 = None
    _WIN32_INVALID_HANDLE = -1


def _valid_win32_handle(h: Any) -> bool:
    return h not in (None, 0, _WIN32_INVALID_HANDLE)
RULES_FILE = PROMPTS_DIR / "driver_v1.txt"


def player_dead(obs: dict[str, Any]) -> bool:
    """The player's own nearby row (ref 00000014) says dead: life state dying or dead, dead flag set."""
    for row in obs.get("nearby") or ():
        if isinstance(row, dict) and str(row.get("ref") or "").upper().replace("0X", "").endswith("00000014"):
            return row.get("dead") == 1
    return False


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
SPOKEN_LATELY_MS, SPOKEN_LATELY = 60_000, 6  # what people said around her: how far back, how many lines
STATUS_MIN_S = 0.25  # status.jsonl lines without a state or turn change: at most 4 a second (live view)
STATUS_SKILL_MIN_S = 1.0  # status throttle while a multi-step skill runs in real time
PID_STARTED = own_process_identity()[1]  # with pid: a reused pid is not this session's owner
FLOW_SHOT_S = 0.5  # real time: seconds between the pictures kept for the record
FLOW_SHOT_SKILL_S = 2.0  # real time: seconds between pictures during continuous skill sub-steps
_REAL_TRACKER_VIEW = tracker.view
_REAL_TRACKER_STATUS = tracker.status
RAW_FRAMES = 100  # of the last ones the shim's own files stay until the session ends: 92 MB
HEAD_UNDER = 120.0  # units below the surface: a swimmer's feet are about 100 below it
# Her pack, magic and map all say 1. Then message, pack, chest or shop, how many, magic, item, brewing.
PAGES = frozenset({1, 1001, 1002, 1008, 1016, 1022, 1035, 1040})
ROUTINE_SAVE = 8  # decisions in a career without another reason to save
ROUTINE_SAVE_MIN_S = 60.0  # minimum real-time wall seconds between routine checkpoints
OUTSIDE_CONFIRM_TURNS = 10
OUTSIDE_CONFIRM_CAP = 30
TRANSPORT_ERRORS = ("launch_failed", "empty output", "chat_transport_")
TRANSPORT_BACKOFF_S = 10.0
FIRST_POS_TOLERANCE = 64.0
FIRST_FALL = 1500.0  # and this far down, when she was in the air
PREROLL_ATTEMPTS = 3
DUMP_WAIT_S = 300.0  # the largest dumps (7-8 GB) take two minutes to write
CTRL_C = 0xC000013A  # somebody closed the console: no crash


def _close_brackets(text: str) -> str | None:
    """Append the closers a truncated-at-the-end JSON text still needs, or None if it is not that."""
    stack, in_string, escaped = [], False, False
    for ch in text:
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
        elif ch == '"':
            in_string = True
        elif ch in "{[":
            stack.append("}" if ch == "{" else "]")
        elif ch in "}]":
            if not stack or stack.pop() != ch:
                return None
    if in_string or not stack or len(stack) > 3:
        return None
    return text.rstrip() + "".join(reversed(stack))


def _loads_reply(text: str) -> Any:
    """Parse a model reply. AI-251 v15k: DeepSeek wrapped a valid reply in a ```json fence and the
    session counted it invalid. Only a single fenced or outermost object is recovered."""
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        if exc.pos >= len(text.rstrip()) and (closed := _close_brackets(text)):
            # AI-251 v15l: DeepSeek plans twice ended one bracket short.
            try:
                reply = json.loads(closed)
            except json.JSONDecodeError:
                reply = None
            if isinstance(reply, dict) and isinstance(reply.get("action"), dict):
                # The missing closer was usually the action's, which pulled why and note inside it.
                action = reply["action"]
                for key in ("why", "note"):
                    if key in action and key not in reply:
                        reply[key] = action.pop(key)
                return reply
        body = text.strip()
        if body.startswith("```"):
            body = body.split("\n", 1)[1] if "\n" in body else ""
            body = body.rsplit("```", 1)[0]
        start, end = body.find("{"), body.rfind("}")
        if start < 0 or end <= start:
            raise
        return json.loads(body[start:end + 1])


class SessionEnd(Exception):
    """Ends the session with a stop reason (and an optional detail)."""

    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason
        self.detail = detail


class Hung(SessionEnd):
    """It computed for minutes without a step of the game (running.HangWatch)."""

    def __init__(self) -> None:
        super().__init__("hung", f"no step in {running.HUNG_S:.0f} s of computing")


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
    music_enabled: bool = False
    obs_timeout_s: float = 180.0
    skip_idle_check: bool = False
    hold_delays_s: list[float] = field(default_factory=list)  # T4: real delay before each act file
    label: str = ""
    senses: int = 1  # 1: session 1; 2: nearby, hp, go_to (spec 14); 3: compass, menus, combat (spec 16)
    from_node: str = ""  # start from this save-tree node (vibqa.play.checkpoints) instead of the goal's seed
    archetype: str = ""  # per-session character-build preference appended to the goal, never global
    alignment: str = ""  # one of the nine, for a character that has none yet: it is for life (AI-553)
    cross_build: bool = False  # allow a node saved on another build
    checkpoints: bool = True  # quicksave a save-tree node when a watched quest stage completes
    driver_images: bool = True
    recovery: dict[str, Any] | None = None
    career: dict[str, Any] | None = None  # what earlier sessions of this character lost, and how high to aim
    walkthrough: str | None = None  # reviewed plan path, off, or the goal default
    breadcrumbs: dict[str, Any] | None = None  # immutable batch, copied into the manifest
    sample_interactions: bool = False
    allow_console: bool = False  # explicit opt-in for restricted game-console recovery (tcl)
    lab: bool = False  # fight lab (AI-276): the driver may also spawn a foe and restore stats by console
    real_time: bool = False  # the game runs on while code is at the controls, and stops only for the model
    decision_mode: str = "classic"  # "classic" (default), "situation-v1" (experimental) or "rt-play"
    keep_game: bool = False  # leave the game running for the next session of this character (AI-880)
    take_over: dict[str, Any] | None = None  # such a game, to load the save in instead of starting a new one


def driver_rules(options: PlayOptions) -> str:
    """Render the same view capabilities for the provider and the session journal."""
    if options.decision_mode == "rt-play":
        from vibqa.rt_play.minds import PLANNER

        return PLANNER
    if options.decision_mode == "situation-v1":
        from vibqa.play.situation_v1.context import SITUATION_SYSTEM_PROMPT

        text = SITUATION_SYSTEM_PROMPT
        if options.allow_console:
            text += (
                '\nPathgrid recovery is available as {"type":"snap_pathgrid"} when '
                "pathgrid.on_pathgrid is false."
            )
        return text
    text = rules_file(options.senses, goal=options.goal).read_text(encoding="utf-8")
    mode = "requests a screenshot" if options.driver_images else "is text-only. Use survey for map details"
    text = text.replace("{inspect_mode}", mode)
    if options.allow_console:
        text += (
            "\n\nPathgrid recovery is available in this session as "
            '{"type":"snap_pathgrid"}. When pathgrid.on_pathgrid is false, it places the '
            "character exactly on pathgrid.nearest_node from the live observation in one "
            "action. It is not usable while already on the grid, takes no arguments, and "
            "never targets a door, NPC or arbitrary downloaded coordinate. Do not try to "
            "fly, jump, align or tap toward the node yourself. If rejoin_path fails or "
            "costs HP, or you are knocked off-grid at low HP, use snap_pathgrid directly. "
            "Check its on_pathgrid field and the next observation before walking, healing "
            "or routing. If its outcome is no_effect, the console closed but the position "
            "did not change: do not repeat it blindly; re-observe and use rejoin_path, a "
            "mapped go_to/travel, or another approach."
        )
    if options.goal in {"new_game", "deliver_amulet", "find_heir", "weynon_priory"}:
        text += (
            "\n\nReadiness gate for the main quest: do not treat the first dangerous quest "
            "as the next step, and do not enter an Oblivion Gate under-leveled. When the "
            "tutorial opens into the outdoor world, make a practical readiness plan for "
            "your class. Check live level, attributes, equipment, gold and healing "
            "supplies. Through safe legal class-relevant work, gain experience, gold, "
            "gear and useful potions and develop the skills that feed your important "
            "attributes. At every level-up aim for at least +4 in each of three useful "
            "attributes; choose major-skill gains deliberately before the tenth major "
            "gain and verify the level and attribute increases after lawful sleep. Reach "
            "saved level 5 with the gear, gold, healing supplies and potions a prepared "
            "adventurer needs before continuing the main quest. If below level 5, "
            "postpone the main quest and use practical preparation goals instead. An "
            "Oblivion Gate is for a prepared character, not an entry test."
        )
    if options.goal in ("field_training", "kvatch_prep"):
        target = "6" if options.goal == "kvatch_prep" else "5"
        text += (
            "\n\nField-training priority: the objective is safe, useful preparation for "
            "the class, not completion of every quest left in the journal. A journal "
            "entry or rumor from an earlier campaign is an optional lead, not your "
            "assignment. Kvatch comes after this goal: do not travel to Kvatch, its "
            "refugee camp or an Oblivion gate, or start the Kvatch quest, until a saved "
            f"level {target} meets the target. Train in the field, not with paid lessons: skills "
            "rise by use, so walk the roads between towns on foot, fight the creatures "
            "that attack you, and take held jobs that lead outside town. Lessons wait "
            "until you can keep 3000 gold after paying. Enter a cave, mine, ruin or fort "
            "when a held job sends you there and you carry a healing potion, and leave "
            "if the first fight goes badly. With no way to heal or no dependable gear, "
            "get those first, from the world where you can. A known heal spell is a "
            "way to heal, until magicka runs out. When the town you are in has no listed work left and its "
            "people repeat themselves, travel to listed work in another town instead of "
            "asking around again. Obtain supplies from the "
            "world before buying them, and do not raise gold by selling useful "
            "supplies or tools. If your own plan lists an "
            "unmet healing or gold need, do not put a dangerous quest detour ahead of "
            "it. A lone ordinary foe is not outmatched for a fighter: fight it while "
            "healthy. In an outmatched fight with no instant heal, disengage decisively "
            "toward a safe public or mapped exit before HP becomes critical; do not "
            "trade blows or shuttle through doors while pursuers follow."
            "\n\nUse class skills as preparation engines, not only combat. If the "
            "class has Alchemy, inspect your inventory for a mortar and pestle "
            "first: keep owned apparatus instead of selling it, gather useful "
            "legal plants and ingredients in the wilderness or on safe roads, stock at "
            "least 10 of each ingredient, then brew restorative potions in batches. "
            "Alchemy practice can produce "
            "healing, magicka or fatigue supplies, useful potions to keep or sell, "
            "gold and skill gains without dungeon risk. If you lack apparatus, "
            "the mages_guild goal can guide joining the guild legally and "
            "obtaining a free Novice Mortar & Pestle. Consult alchemy by effect "
            "for nearby ingredients and check your inventory and results. If a "
            "merchant visit is not producing a useful purchase or sale, prefer "
            "gathering and brewing over endless tab switching."
        )
    return text


def goal_with_archetype(goal_text: str, archetype: str) -> str:
    """Append a per-session class/build preference without rewriting shared goal files."""
    preference = " ".join(str(archetype).split())
    return f"{goal_text} Character build preference: {preference}" if preference else goal_text


def new_session_id() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S") + "_" + os.urandom(2).hex()


def _catalogs(esm: Path, plugins: list[Path], cache: Path) -> SimpleNamespace:
    """Build a clean world. No observations, player saves or session callbacks belong in this graph."""
    data = SimpleNamespace()
    data.names_index = load_index(esm, cache, plugins)
    data.quest_records = dict(QuestIndex.load_data_dir(esm.parent, plugins).records)
    data.quests = quest_log.catalog(esm, plugins)
    data.nav = navgrid.load(esm, cache, plugins)
    data.world = world.load(esm, cache, plugins)
    data.world.evil = affiliations.evil(esm, plugins)
    data.lands = lands.load(esm, plugins)
    data.trap_areas = traps.load(esm, plugins)
    data.magic = magic.catalog(esm, plugins)
    data.supplies = supply_lists.SupplyLists.load(esm, data.magic, plugins)
    data.training = advancement.training(esm, plugins)
    data.commerce = commerce.catalog(esm, plugins)
    quests = quest_things.index(esm, plugins, cache)
    data.quest_items = set(quests.items)
    data.quest_names = set(quests.names)
    data.goods_names = commerce.goods_names(esm, plugins)
    data.weights = commerce.weights(esm, plugins)
    data.shelves = shelves.load(esm, plugins)
    data.quest_spots = quests.locations.spots
    data.guides = guides.load(esm, plugins)
    data.quest_aims = quests.locations.aims
    data.quest_targets = quest_targets.load(esm, plugins)
    data.quest_things = quests.needs
    data.quest_uses = quest_uses.load(esm, plugins)
    data.hearsay = hearsay.load(esm, plugins)
    data.quest_sides = alignment.load(esm, plugins)
    data.small_talk = smalltalk.load(esm, plugins)
    data.revived = revived.load(esm, plugins)
    data.told_topics = smalltalk.load_told(esm, plugins)
    data.door_asks = told.load(esm, plugins)
    data.door_seals = told.load_seals(esm, plugins)
    data.door_holds = told.load_holds(esm, plugins)
    data.door_latches = told.load_latches(esm, plugins)
    data.keys_lying = locks.load(esm, plugins)
    data.staffs = staffs.load(esm, plugins)
    data.partners = partner.load(esm, plugins)
    data.books = books.load(esm, plugins)
    data.outlaws = keeper.outlaws(esm, plugins)
    data.homes = welcome.load(esm, plugins)
    data.switches = switches.load(esm, plugins)
    data.ground = ground.load(esm, cache, plugins)
    # Cache static height tests. Bind the live footing callback after deserialization.
    data.world.hanging(data.nav, data.ground, None)
    data.dialogue_gates = dialogue_gates.catalog(esm, plugins)
    data.door_leaves = leaves.load(esm, plugins)
    data.gate_ends = quests.locations.gates
    data.statues = turning.load(esm, plugins)
    data.apparel = apparel.load(esm, plugins)
    data.holders = contents.load(esm, plugins)
    data.bodies = bodies.load(esm, plugins)
    data.lairs = foes.load(esm, plugins)
    data.enemies = foes.enemies(esm, plugins)
    data.tempers = foes.tempers(esm, plugins)
    data.unfeeling = immunity.load(esm, plugins)
    data.poisons = poisons.load(esm, plugins)
    data.creatures = bestiary.load(esm, plugins)
    data.levers = levers.load(esm, plugins)
    data.carried = carry.load(esm, plugins)
    floorroute.gated(data.nav, data.levers.walls)
    crossings.add(data.nav, data.world,
                  crossings.load(data.nav, data.world, esm, cache, plugins))
    data.levers = rooms.add(data.nav, data.levers, rooms.load(
        data.nav, data.world, esm, cache, plugins))
    ledges.add(data.nav, ledges.load(data.nav, esm, cache, plugins))
    jumps.add(data.nav, jumps.load(data.nav, esm, cache, plugins))
    drawn.add(data.nav)
    outside.add(data.nav, data.world, outside.load(
        data.nav, data.world, esm, cache, plugins))
    data.free_gear = free_gear.load(esm, plugins)
    data.bonus_gear = bonuses.load(esm, plugins)
    data.sigil_stones = sigil.load(esm, plugins)
    data.soul_gems = recharge.load(esm, plugins)
    data.gem_values = recharge.values(esm, plugins)
    data._stash_places = stash.load(esm, plugins)
    data.housing = housing.load(esm, plugins)

    # World uses an anonymous factory for the nested index. Use its picklable equivalent.
    from collections import defaultdict

    data.world._by_type.default_factory = partial(defaultdict, list)
    return data


BUNDLES = 8  # stored catalogs that are kept, the last used ones: sessions and labs run on several versions


def _preflight_bundle(esm: Path, plugins: list[Path], cache: Path) -> SimpleNamespace:
    """Only the local, private sessions cache is trusted to hold Python objects."""
    from vibqa.play import esm_names

    files = esm_names.load_order(esm, plugins)
    digest = hashlib.sha256(esm_names.signature(files).encode())
    digest.update(sys.implementation.cache_tag.encode())
    package = Path(__file__).parent
    for path in sorted(package.rglob("*.py")):
        digest.update(path.relative_to(package).as_posix().encode())
        digest.update(path.read_bytes())
    target = cache / f"preflight_bundle_v1_{digest.hexdigest()[:24]}.pkl"
    # A collection during reconstruction scans the entire graph several times.
    enabled = gc.isenabled()
    try:
        gc.disable()
        with target.open("rb") as stream:
            data = pickle.load(stream)
        with contextlib.suppress(OSError):
            os.utime(target)  # the last use, for `_drop_old_bundles`
        return data
    except (OSError, pickle.PickleError, EOFError, ImportError, AttributeError, ValueError, TypeError):
        pass
    finally:
        if enabled:
            gc.enable()
    data = _catalogs(esm, plugins, cache)
    try:
        cache.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=cache) as scratch:
            tmp = Path(scratch) / target.name
            with tmp.open("wb") as stream:
                pickle.dump(data, stream, protocol=pickle.HIGHEST_PROTOCOL)
            tmp.replace(target)
        _drop_old_bundles(cache)
    except (OSError, pickle.PickleError, AttributeError, TypeError) as exc:
        print(f"Preflight cache unavailable: {exc}", file=sys.stderr)
    return data


def _drop_old_bundles(cache: Path) -> None:
    """Each change of the code leaves a bundle of 200 MB that nobody reads again: 93 of them within a day."""
    def used(path: Path) -> float:
        try:
            return path.stat().st_mtime
        except OSError:  # another session was quicker
            return 0.0

    for old_bundle in sorted(cache.glob("preflight_bundle_v1_*.pkl"), key=used, reverse=True)[BUNDLES:]:
        with contextlib.suppress(OSError):
            old_bundle.unlink()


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


GAME_GB = 10.0  # free space each game already running is allowed for


def free_gb(path: Path) -> float | None:
    """Free space on the drive holding `path`, or None when it cannot be read (never a reason to stop)."""
    try:
        return shutil.disk_usage(path).free / 1e9
    except OSError:
        return None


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
    *, new_game_ini: Path | None = None, long_play: bool = False, music_enabled: bool = False,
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
        ("Display", "iRHIWorkerThreads", "1"),  # the game's default
        ("Display", "iMaxFPS", "0"),
        ("Audio", "bMusicEnabled", "1" if music_enabled else "0"),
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


RETREAT_LOSING = 3       # retreats in one chase before the hint
RETREAT_CLOSE = 400.0    # the pursuer is still this close after a retreat
RETREAT_FINISH_FOE = 0.45  # a pursuer at or below this health share is better finished than fled


def _exe_of(proc: Any) -> str:
    args = getattr(proc, "args", None)
    args = args if isinstance(args, (list, tuple)) else [args]
    return Path(str(args[0])).name if args and args[0] else "Oblivion64.exe"


class PlaySession:
    """Drive one game through the mailbox. `popen` is injectable for tests (a fake game)."""

    @cached_property
    def onward_state(self) -> OnwardState:
        return OnwardState()

    # Compatibility for lava.observe/first and talk.spoken until those owners migrate.
    @property
    def _lava_tries(self):
        return self.onward_state.lava_tries

    @_lava_tries.setter
    def _lava_tries(self, value):
        self.onward_state.lava_tries = value

    @property
    def _charm_next(self):
        return self.onward_state.charm_next

    @_charm_next.setter
    def _charm_next(self, value):
        self.onward_state.charm_next = value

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
        self.ordered = options.width, options.height  # what the game is asked for; `opt` has what it draws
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
        self.saved_whole: set[str] = set()  # worn and at full health
        self.saved_spare: dict[str, float | None] = {}  # the best copy in the pack of what is worn
        self.broken_items: set[str] = set()
        self.quest_catalog: dict[int, quest_log.Quest] = {}
        self.dialogue_gates: dialogue_gates.Gates | None = None
        self.dispositions_seen: dict[str, int] = {}
        self.saved_journal: quest_log.SavedJournal | None = None
        self.world_memory = WorldMemory()
        # Shared with the UI, planning and quest owners that still read session attributes.
        self.gathered_plants = self.world_memory.gathered_plants
        self._wayside_tried = self.world_memory.wayside_tried
        self._goal_focus = self.world_memory.goal_focus
        self.quest_memory = QuestMemory()
        self.combat_memory = CombatMemory()
        # These unmigrated skill owners mutate the same collections in place.
        self._companions = self.combat_memory.companions.known
        self._trail = self.combat_memory.trail
        self._doorways = self.combat_memory.doorways
        self._duel_pulled = self.combat_memory.pulled
        self._air_tries = self.combat_memory.air_tries
        self._opened_bodies = self.combat_memory.opened_bodies
        self._escapes = self.combat_memory.escapes
        self._door_followers = self.combat_memory.door_followers
        self.keyed_doors = self.combat_memory.keyed_doors
        self.dialogue_owner = DialogueOwner()
        self.quest_index: QuestIndex | None = None
        self.quest_updates = quest_log.Updates()
        self.training_focus: tuple[str, ...] = ()
        self.pending_trade: dict[str, Any] = {}
        self.inspecting_property = False
        self.may_take_book = False
        self._progress_event: str | None = None
        self._skill_notices: dict[str, int] = {}
        self._gain_notices: dict[str, int] = {}
        self._unsaved_gains: list[str] = []  # skill gains since the last save (play/leveling.py)
        self._sampled_targets: set[str] = set()
        self._bed_arrivals: set[tuple[int, str]] = set()
        self.initial_level: int | None = None
        self.initial_stats: dict | None = None
        self.prior_stats: dict[str, Any] = {}
        self._scene_lines: list[str] = []
        self.overheard = smalltalk.Overheard()
        self.last_read_quest: dict[str, str] | None = None
        self.completed_quests: list[str] = []
        self._saved_completions = 0
        self.progress = Progress()
        self.gains = circles.Gains()
        self.strand = strand.Stranded()
        self.note = ""
        self._ck_event: str | None = None
        self._level_menu_pending = False
        self._last_save_turn = 0
        self._dialogue_pos: list[float] | None = None
        self.pursuit = danger.Pursuit()
        self.world: world.World | None = None
        self.gate_ends: dict[int, int] = {}
        self.magic = None
        self.supply_lists = None
        self.commerce = None
        self.quest_items: set[str] = set()
        self.quest_names: set[str] = set()
        self.goods_names: set[str] = set()
        self.weights: dict[str, float] = {}
        self.plugins: list[Path] | None = None
        self.eyes: float | None = None  # above her feet, by race and sex
        self.shelves = None
        self.training = None
        self.apparel: apparel.Catalog | None = None
        self.survey: list[dict[str, Any]] = []
        self.survey_query: str | None = None
        self.survey_cell: str | None = None
        self.trail = breadcrumbs.Trail(options.breadcrumbs) if options.breadcrumbs else None
        self.breadcrumb: dict[str, Any] | None = None
        self.guidance: dict[str, Any] | None = None
        self._shown_lock: str | None = None
        self._arrival = False
        self.blocked_gates = {}
        self.paused_route: dict | None = None
        self.failed_walk = None
        # Shared with Progress, which replays the parents' failed walks into it.
        self.stuck_targets: dict[str, int] = self.progress.failed_targets
        self.too_strong: dict[str, dict] = self.progress.too_strong
        self.beaten: dict[str, dict] = self.progress.beaten
        # Swing doors: activations this session, and the state last proven by walking into one
        # (skills.gate_state). A door's starting state is unknown: saves keep doors as left, and
        # people open and shut them (AI-259 v17f).
        self.gate_toggles: dict[str, int] = {}
        self.gate_known: dict[str, str] = {}
        # Ref -> where the target stood at each failed approach this session (skills.given_up).
        self.stuck_where: dict[str, list[list[float]]] = {}
        self.blocked_approaches = []
        self.area_history: list[str] = []
        self.came_by: str | None = None  # the door she came into this place through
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
        # Each walk of 8 s was a decision of its own: seven to one chapel (nat_01_zn). Danger still ends it.
        self.walk_frames = 30 * P.SHIM_FPS if preparation.career(self) else None
        if self.goal.get("requires_new_game_node") and not options.from_node:
            raise ValueError(f"{options.goal} requires --from-node from a verified New Game session")
        self.navigation = passage.Navigation() if self.new_game else None
        self.fresh = self.new_game and not options.from_node
        self._entered_world = not self.fresh
        self.tcl_enabled = False  # collision clipping is on by default; console tcl toggles it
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
        self.running: dict[str, Any] = {}  # the game played in, and the saves loaded in it (AI-880)
        self.seq = 0
        self._chapters: ChapterWriter | None = None
        self._chapter_error: str | None = None
        self.cell_counter = running.CellLoads() if options.decision_mode == "rt-play" else None
        self.turns: list[dict[str, Any]] | TurnRing = TurnRing() if self.cell_counter else []
        self.tally = outcome.Tally(skills.DIALOGUE_MAX_LINES) if self.cell_counter else None
        self.turn_index = 0
        self.world0: int | None = None
        self.model_world0: int | None = None
        self.cur: dict[str, Any] = {}
        self.manifest: dict[str, Any] = {}
        self.symbols: SymbolManifest | None = None
        self.tokens = {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0}
        self.cost: float | None = None if self.driver.name in ("codex-cli", *CHAT_DRIVERS) else 0.0
        self.model_calls = 0
        self.state = "starting"
        self.attempt = 0
        self.t_start = time.monotonic()
        self.forced_stop = False
        self.verdict: dict[str, Any] | None = None
        self._hold_i = 0
        self._invalid_streak = 0
        self.frame0: str | None = None
        # Classic journals stay open until shutdown. Real-time journals rotate by chapter.
        self._journals: dict[str, journal.Journal] = {}
        self._status_key: tuple[Any, ...] | None = None
        self._status_at = 0.0
        self._status_force = False
        self._unsaved_turns: list[dict[str, Any]] = []  # turn records an append failed for: retried next
        self._video = None
        self.decision_stats = FluidDecisionStatsCollector(
            session_id=self.id,
            decision_mode=str(getattr(options, "decision_mode", "") or "classic"),
            driver_model=f"{driver.name}/{getattr(driver, 'model', '')}".strip("/"),
        )
        self._pending_obs_build_ms = 0.0
        self._pending_glide_frames = 0
        self._cut_walk_clear_ahead = 0.0
        self._last_step_carried_run = True
        self._turn_ev_pid: int | None = None
        self._turn_obs_ev: int = 0
        self._turn_act_ev: int = 0
        self._turn_io_q: queue.Queue[Any] | None = None
        self._turn_io_thread: threading.Thread | None = None
        self._turn_io_err: BaseException | None = None
        self._edge_last_intervened_seq: int = -1
        self._can_hold_cache: dict[str, Any] = {}
        self._wayside_spot_cache: dict[str, Any] = {}
        self._goal_board = goal_board.Board()
        self.frame_n = 0  # frames/tNNNN.png counter across launch attempts
        self._raw_frames: deque[tuple[Path, str]] = deque()
        self._ctl_pos = 0
        self._ctl_cmd: str | None = None
        # Save tree (vibqa.play.checkpoints): the node this session starts from, the nodes it saves.
        self.node: dict[str, Any] | None = None
        self._waiting = running.Waiting(options.take_over) if options.take_over else None
        if self._waiting:
            self._waiting.start()
        if options.from_node:
            try:
                self.node = checkpoints.load(sessions_root(cfg), options.from_node, verify=True)
                if self.new_game:
                    self.clean_origin = checkpoints.clean_progress(
                        sessions_root(cfg), self.node, visits=self.progress
                    )
                    self.completed_quests = list(self.clean_origin.get("completed_quests", []))
                    self._saved_completions = len(self.completed_quests)
                    from vibqa.compare.ess_diff import shared_seed

                    seed = Path(self.node["save"])
                    with shared_seed(seed):
                        self.saved_stats = advancement.snapshot(seed)
                        self.saved_wear = probe_saves.worn_health(seed)
                        self.saved_whole = probe_saves.worn_whole(seed)
                        self.saved_spare = probe_saves.spare_health(seed)
                        self.broken_items = probe_saves.broken_gear(seed)
                        self.saved_charge = recharge.saved(seed)
                        self.saved_souls = recharge.souls(seed)
                    self.initial_level = self.saved_stats.get("level")
                    self.initial_stats = self.saved_stats
                    self._load_fight_memory()
                    if stash.keeps(self):
                        stash.restore(self, self.node)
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
                        self.quest_updates.newest = self.node.get("newest_quest") or (
                            self.last_read_quest or {}).get("name")
                    self.peak_hp = self.node.get("observed_hp_peak", 0.0)
                    if self.guide and same_goal:
                        self.guide.restore(
                            self.clean_origin["matched"],
                            self.clean_origin["plan"],
                            self.clean_origin.get("skipped"),
                        )
            except ValueError as exc:
                raise ValueError(f"--from-node {options.from_node}: {exc}") from exc
        if self.new_game and not options.archetype and self.node is not None:
            options.archetype = str(self.node.get("archetype") or "")
        self.alignment = None
        if self.new_game:
            self.alignment = alignment.given(options.alignment, str((self.node or {}).get("alignment") or ""))
            options.alignment = self.alignment.key
            options.archetype = alignment.without_old_rule(options.archetype)
            self.goal["goal_text"] = (
                f"{alignment.without_old_rule(self.goal.get('goal_text', ''))} {self.alignment.creed()}")
        if self.new_game and options.archetype.strip():
            options.archetype = " ".join(options.archetype.split())
            self.goal["goal_text"] = goal_with_archetype(
                self.goal.get("goal_text", ""), options.archetype
            )
            creation.settle(self)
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
        self._ck_at = -math.inf  # when she saved last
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
            chapters = getattr(self, "_chapters", None)
            if chapters and name in ("status.jsonl", "driver_io.jsonl"):
                if not self._chapter_error:
                    try:
                        chapters.append(name.removesuffix(".jsonl"), obj)
                    except OSError as exc:
                        self._chapter_error = str(exc)
                if name == "status.jsonl":
                    # Keep the existing cheap discovery/current_status path across rotations.
                    publish_snapshot(
                        self.dir / "status.json",
                        journal.dumps_line(obj),
                        retry=bool(getattr(self, "_status_force", False)),
                    )
            else:
                self._journal(name).append(obj)
        except OSError:
            pass

    def _counts(self) -> SessionCounters:
        if isinstance(self.turns, TurnRing):
            return self.turns.counters
        counts = SessionCounters()
        for row in self.turns:
            counts.observe(row)
        return counts

    def _told(self) -> outcome.Tally | None:
        """What she has counted along, when that is every turn of the session."""
        tally = getattr(self, "tally", None)
        return tally if tally and tally.rows == PlaySession._counts(self).records else None

    def _history(self):
        if isinstance(self.turns, TurnRing) and self.turns.counters.records > len(self.turns):
            self._flush_turn_writer()
            return TurnHistory(self._chapters, self.turns, skills.DIALOGUE_MAX_LINES)
        return self.turns

    @staticmethod
    def _status_from_tracker_rows(
        session: Any, rows: list[dict[str, Any]], model_turn: int | None
    ) -> dict[str, Any]:
        focus = tracker.world_memory(session).goal_focus.get("id")
        return {
            "tracked": True,
            "source_session": session.id,
            "model_turn": model_turn,
            "goals": [
                {
                    **{k: r[k] for k in ("id", "goal", "have", "target", "how", "state")},
                    **({"why": r["why"]} if "why" in r else {}),
                    "horizon": "now" if r["id"] == focus else r["state"],
                }
                for r in rows
            ],
        }

    def _dedup_your_goals(self, obs: dict[str, Any], stored: dict[str, Any] | None, *,
                          fresh: bool = False) -> dict[str, Any]:
        if tracker.view is not _REAL_TRACKER_VIEW or tracker.status is not _REAL_TRACKER_STATUS:
            return tracker.view(self, obs, stored)
        board, rests_on = self._goal_board, goal_board.basis(self, obs)
        if board.rows_hold(rests_on, self.seq, not fresh and self.flows()):
            rows = [dict(r) for r in board.rows]
        else:
            rows = tracker.build(self, obs, stored)
            board.put_rows(rests_on, self.seq, rows)
        resting = len(tracker.memory(self)["rest"])
        tracker.note_progress(self, rows)
        if len(tracker.memory(self)["rest"]) < resting:
            rows = tracker.build(self, obs, stored)
            board.put_rows(rests_on, self.seq, rows)
        focus = tracker.world_memory(self).goal_focus or {}
        rows = tracker.ordered(self, rows)
        board.rows = [dict(r) for r in rows]  # one of them may have been set aside just now
        if obs is getattr(self, "cur", None):
            self._goals_shown = PlaySession._status_from_tracker_rows(
                self, rows, getattr(self, "_goal_turn", None)
            )

        def brief(r: dict[str, Any]) -> dict[str, Any]:
            return {
                "id": r["id"],
                "goal": r["goal"],
                **({"progress": f"{tracker._n(r['have'])}/{r['target']}"} if r["target"] is not None else {}),
                "how": r["how"],
            }

        out: dict[str, Any] = {}
        if focus.get("id") and rows and rows[0]["id"] == focus["id"]:
            out["working_on"] = brief(rows[0])
        out["open"] = [brief(r) for r in rows if r["state"] == "open" and r["id"] != focus.get("id")]
        if any(r["state"] == "open" and "fast_travel" in r["how"] for r in rows):
            if hint := tracker._way_out(self, obs):
                out["way_out"] = hint
        out["later"] = {r["id"]: r["why"] for r in rows if r["state"] == "later"}
        out["done"] = [r["id"] for r in rows if r["state"] == "done"]
        return out

    def _status(self, *, force: bool = False, **extra: Any) -> None:
        """Publish a compact status on a change of state or
        turn, at most once a second otherwise. The observation itself goes to events.jsonl."""
        counts = PlaySession._counts(self)
        turn = counts.model_turns
        key = (self.state, turn, self.attempt, bool(extra))
        now = time.monotonic()
        min_s = STATUS_SKILL_MIN_S if self._in_skill else STATUS_MIN_S
        if not force and key == self._status_key and now - self._status_at < min_s:
            return
        self._status_key, self._status_at = key, now
        st = {
            "session_id": self.id,
            "state": self.state,
            "goal": self.opt.goal,
            "driver": self.driver.name,
            "model": self.driver.model,
            "turn": turn,
            "records": counts.records,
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
        if (gold := PlaySession._live_gold(self.cur)) is not None:
            st["gold"] = gold  # shown on the AI Sessions cards and session header
        if self.new_game:
            if preparation.active(self.goal) and self._entered_world:
                # The page shows the goals she last saw. Working them out takes 0.3 s and more, in which
                # nobody steers, and for the page alone it was done with every decision, in a fight too.
                if self._goals_shown is None:
                    self._goals_shown = tracker.status(self, getattr(self, "_goal_turn", None))
                st["plan"] = self._goals_shown
            else:
                st["plan"] = self.progress.agenda.status(self)
        if (stats := getattr(self, "decision_stats", None)) is not None:
            st["decision_health"] = stats.card_summary()
        if self._ctl_cmd:
            st["control"] = self._ctl_cmd
        if self.verdict:
            st["verdict"] = self.verdict.get("verdict")
        if run := getattr(self, "run_outcome", None):
            st["outcome"] = {"label": run["label"], "headline": run["headline"]}
        if self.breadcrumb:
            st["breadcrumb"] = self.breadcrumb
        if self.guidance:
            st["guidance"] = self.guidance
        st.update(extra)
        self._status_force = force
        try:
            self._append("status.jsonl", st)
        finally:
            self._status_force = False
        if (
            (stats := getattr(self, "decision_stats", None)) is not None
            and (sdir := getattr(self, "dir", None)) is not None
            and (sdir / "manifest.json").is_file()
        ):
            stats.flush_json(
                sdir / "decision_stats.json",
                force=bool(force and self.state == "finished"),
            )

    def _remember_turn(self, rec: dict[str, Any]) -> None:
        self.turns.append(rec)
        if counter := getattr(self, "cell_counter", None):
            counter.observe(self.running, (rec,), self.attempt)

    def _ensure_turn_events(self) -> None:
        proc = getattr(self, "proc", None)
        if _WIN32_K32 is None or proc is None or not self.flows():
            return
        pid = int(proc.pid)
        if (
            getattr(self, "_turn_ev_pid", None) == pid
            and _valid_win32_handle(getattr(self, "_turn_obs_ev", 0))
            and _valid_win32_handle(getattr(self, "_turn_act_ev", 0))
        ):
            return
        PlaySession._close_turn_events(self)
        obs_h = _WIN32_K32.CreateEventW(None, False, False, f"Local\\vibqa_turn_{pid}_obs")
        act_h = _WIN32_K32.CreateEventW(None, False, False, f"Local\\vibqa_turn_{pid}_act")
        if _valid_win32_handle(obs_h) and _valid_win32_handle(act_h):
            self._turn_ev_pid = pid
            self._turn_obs_ev = int(obs_h)
            self._turn_act_ev = int(act_h)
        else:
            if _valid_win32_handle(obs_h):
                _WIN32_K32.CloseHandle(obs_h)
            if _valid_win32_handle(act_h):
                _WIN32_K32.CloseHandle(act_h)

    def _close_turn_events(self) -> None:
        if _WIN32_K32 is None:
            self._turn_obs_ev = self._turn_act_ev = 0
            self._turn_ev_pid = None
            return
        for attr in ("_turn_obs_ev", "_turn_act_ev"):
            h = getattr(self, attr, 0)
            if _valid_win32_handle(h):
                try:
                    _WIN32_K32.CloseHandle(h)
                except (OSError, ctypes.ArgumentError):
                    pass
                setattr(self, attr, 0)
        self._turn_ev_pid = None

    def _start_turn_writer(self) -> None:
        if self._turn_io_thread is not None and self._turn_io_thread.is_alive():
            return
        q: queue.Queue[Any] = queue.Queue(maxsize=64)
        self._turn_io_q = q
        self._turn_io_err = None

        def worker() -> None:
            while True:
                item = q.get()
                try:
                    if item is None:
                        return
                    self._commit_turn_disk(item)
                except BaseException as exc:  # noqa: BLE001 - surfaced on flush/append
                    if self._turn_io_err is None:
                        self._turn_io_err = exc
                finally:
                    q.task_done()

        t = threading.Thread(target=worker, name="play-turns-io", daemon=True)
        t.start()
        self._turn_io_thread = t

    def _flush_turn_writer(self) -> None:
        q = getattr(self, "_turn_io_q", None)
        if q is not None:
            q.join()
        err = getattr(self, "_turn_io_err", None)
        if err is not None:
            self._turn_io_err = None
            if isinstance(err, SessionEnd):
                raise err
            if isinstance(err, OSError):
                self._chapter_error = str(err)
                raise SessionEnd("error", str(err)) from err
            raise err

    def _stop_turn_writer(self) -> None:
        with contextlib.suppress(OSError, SessionEnd):
            self._flush_turn_writer()
        q = getattr(self, "_turn_io_q", None)
        t = getattr(self, "_turn_io_thread", None)
        if q is not None and t is not None and t.is_alive():
            try:
                q.put(None, timeout=5.0)
            except queue.Full:
                pass
            t.join(timeout=10.0)
        self._turn_io_q = None
        self._turn_io_thread = None

    def _commit_turn_disk(self, rec: dict[str, Any]) -> None:
        if chapters := getattr(self, "_chapters", None):
            if self._chapter_error:
                raise SessionEnd("error", self._chapter_error)
            try:
                chapters.append("turns", rec)
            except OSError as exc:
                self._chapter_error = str(exc)
                raise SessionEnd("error", str(exc)) from exc
            return
        self._unsaved_turns.append(rec)
        try:
            j = self._journal("turns.jsonl")
            while self._unsaved_turns:
                j.append(self._unsaved_turns[0])
                self._unsaved_turns.pop(0)
        except OSError:
            pass

    def _append_turn(self, rec: dict[str, Any]) -> None:
        """Commit complete records. In flow mode, disk serialization runs on a bounded writer thread."""
        if self.trail and "model_turn" in rec:
            if self.breadcrumb:
                rec["breadcrumb"] = self.breadcrumb
            if events := self.trail.observe(rec, self.turns):
                rec["breadcrumb_events"] = events
            self.breadcrumb = None
        if self.new_game:
            self.gains.see(rec)
            self.strand.see(self, rec)
        if tally := getattr(self, "tally", None):
            tally.add(rec)
        if self.flows() and getattr(self, "_chapters", None) is not None:
            if getattr(self, "_turn_io_err", None) is not None:
                self._flush_turn_writer()
            self._start_turn_writer()
            q = self._turn_io_q
            assert q is not None
            q.put(rec, block=True)
            return
        self._commit_turn_disk(rec)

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
        if self.names_index is not None and (name := self.names_index.name_of(ref, base)):
            return name
        if name := made_gear.name(self, base):
            return name
        magic = self.__dict__.get("magic")
        if base and base.startswith("FF") and magic is not None:  # her own brew: the save names it
            return (magic.describe(base) or {}).get("name")
        # AI-338: a plugin can swap a placed object's base (Knights of the Nine's chapel altars).
        world = self.__dict__.get("world")
        plugin_base = (P.parse_hex_id(base) or 0) >> 24 not in (0, 0xFF)
        if ref and plugin_base and world is not None and hasattr(world, "placed_name"):
            return world.placed_name(ref)
        # The index names bases only. "Ask 00035743" said nothing while Azzan was not in the room (AI-733).
        if ref and base is None and hasattr(world, "person") and (who := world.person(P.parse_hex_id(ref))):
            return who[0]
        return None

    def _read_moved_quests(self) -> None:
        """Look up in the journal what a quest that has just moved asks for now, while nothing is going on.
        After such a notice she nearly always did, at one decision, and often got the entry before it."""
        if self.cur.get("active_quests") is not None:
            self.quest_updates.observe(self.cur)
            return
        if (not self.quest_updates.unread or not self.new_game or not self._entered_world
                or self.driver.name not in PLAYED_BY_MODEL or self.cur.get("mode") != 1
                or self.cur.get("fade_lock") or skills._hostiles(self.cur, skills.HOSTILE_NEAR)):
            return
        self._skill_phase = "journal"
        self.quest_updates.shown(world_map.read_quests(self)["entries"])

    def _add_goals(self, obs: dict, visible: dict, *, preview: bool = False, fresh: bool = False) -> None:
        if visible.get("mode") == "game":
            self._goal_stash = stored = stash.summary(self, obs, visible)
            if stored:
                visible["stash"] = stored
            if not preview:
                visible["readiness"] = PlaySession._readiness(self, obs, stored, fresh=fresh)
        if not preview:
            visible["your_goals"] = PlaySession._dedup_your_goals(
                self, obs, getattr(self, "_goal_stash", None), fresh=fresh
            )

    def _readiness(self, obs: dict, stored: dict | None, *, fresh: bool = False) -> dict[str, Any]:
        board, rests_on = self._goal_board, goal_board.basis(self, obs)
        if not board.card_holds(rests_on, self.seq, not fresh and self.flows()):
            board.put_card(rests_on, self.seq, preparation.view(self, obs, stored))
        return copy.deepcopy(board.card)

    def planner_view(self, visible: dict) -> dict:
        """Work out the goals and the readiness card when the planner asks, unless that was just done."""
        if (("your_goals" not in visible or self._goal_board.aged()) and preparation.active(self.goal)
                and self._entered_world and visible.get("mode") == "game"):
            visible = dict(visible)
            self._add_goals(self.cur, visible, fresh=True)
        return visible

    def _model_obs(
        self, obs: dict[str, Any], turn: int, last: dict[str, Any] | None,
        *, decision_turn: dict | None = None,
    ) -> dict[str, Any]:
        t_obs0 = time.monotonic()
        try:
            return self._model_obs_inner(obs, turn, last, decision_turn=decision_turn)
        finally:
            self._pending_obs_build_ms = (
                getattr(self, "_pending_obs_build_ms", 0.0) + (time.monotonic() - t_obs0) * 1000.0
            )

    def _model_obs_inner(
        self, obs: dict[str, Any], turn: int, last: dict[str, Any] | None,
        *, decision_turn: dict | None = None,
    ) -> dict[str, Any]:
        if isinstance(obs, dict) and obs.get("mode", 1) == 1:
            levers.observe_live(self, obs)
        visible = self._senses(obs, turn, last, self.heard)
        if visible["mode"] == "game":
            revived.show(self, visible)
        if self.survey_query and visible["mode"] == "game":
            vision.refresh_survey(self, visible)
        if self.new_game:
            self.last_read_quest = V3.last_read_quest(
                self.last_read_quest, obs, visible.get("menu") or {}, self.heard
            )
            if visible["mode"] == "game" and (entry := quest_log.standing(
                    self.quest_catalog, self.saved_journal, self.quest_updates.newest, self.quest_updates)
                    or self.last_read_quest):
                name = entry.get("name") or ""
                ahead = quest_uses.how(self, name) or quest_things.how(self, name) or hearsay.how(self, name)
                visible["last_read_quest"] = {**entry, "next": ahead} if ahead else entry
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
                if preparation.develops(self.goal):
                    shortage = belongings.healing_shortage(obs.get("possessions") or {}, self.magic)
                    # A known heal spell covers healing between fights. Showing the gap every turn made
                    # DeepSeek re-check unreachable potion recipes 24 times (AI-251).
                    if shortage and "heal_spell" not in (shortage.get("free_sources") or {}):
                        visible["healing_shortage"] = shortage
                    visible["last_checkpoint"].update(
                        advancement.training_progress(
                            self.saved_stats, self.prior_stats, self.training_focus, self.training
                        )
                    )
                if self.training and (profile := self.training.profile(self.saved_stats)):
                    visible["last_checkpoint"]["class"] = profile["class"]
            if visible["mode"] == "game" and (who := foes.view(self, obs)):
                visible["enemies_near"] = who  # AI-409: what the game refuses, and because of whom
            if visible["mode"] == "game" and self.pursuit.pending(obs):
                visible["pursuit"] = "A nearby hostile may follow through the door. Check for pursuit."
                if behind := self.pursuit.to_come(obs):
                    visible["behind_the_door"] = [
                        {"ref": a["ref"], "name": self.name_of(a["ref"], a["base"]) or "someone",
                         "dist": round(a["dist"]), "hp": a.get("hp")} for a in behind]
            if visible["mode"] == "game" and (lost := self.progress.encounter.missing(obs)):
                visible["recent_encounter"] = lost
            if visible["mode"] == "game" and (doors := ask.pending(self, obs)):
                visible["floor_route"] = {
                    "doors": doors,
                    "note": "Doors still to take, in order, to reach the last wrong_floor target's floor.",
                }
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
            talk.follow(self, ((decision_turn or {}).get("model_obs") or {}).get("menu") or {},
                        visible.get("menu") or {}, visible.get("last") or last or {})
            dialogue_gates.annotate(
                visible.get("menu"), getattr(self, "dialogue_gates", None),
                getattr(self, "dispositions_seen", None), quest_log.stages_now(self),
                dialogue_gates.carried(obs.get("possessions")), self.name_of, sought.past(self),
            )
            arrest.annotate(self, visible)
            sought.note(self, visible.get("menu"))
            sought.annotate(self, visible)
            immunity.annotate(self, visible)
            bestiary.annotate(self, visible)
            prospects.annotate(self, visible)
            heels.annotate(self, visible)
            poisons.annotate(self, visible)
            if self.new_game and self.goal.get("self_directed") is True:
                opportunities.annotate_work_topics(self, visible.get("menu"))
            advancement.annotate_level_menu(visible.get("menu"), self.saved_stats)
            self.inspecting_property = belongings.inspect_property(
                visible, self.inspecting_property, decision_turn
            )
            self.may_take_book = belongings.book_permission(
                visible, getattr(self, "may_take_book", False), decision_turn
            )
            belongings.quest_book(self, visible, decision_turn)
            belongings.annotate_unarmed(visible, obs.get("possessions") or {}, self.name_of)
            belongings.show_trade(visible.get("menu"), self.pending_trade, obs)
            commerce.annotate_sale(
                visible.get("menu"), obs.get("possessions") or {}, self.name_of,
                belongings.free_remedies(obs.get("possessions") or {}, self.magic).get("heal_spell", ""),
            )
            care.annotate(visible.get("menu"), self.magic)
            belongings.point_to_remedies(visible.get("menu"), obs, obs.get("possessions") or {}, self.magic)
            self._note_locked_home(visible.get("menu"))
            care.annotate_altar(visible.get("menu"))
            care.note_blessing(self, visible.get("menu"), obs.get("game_hour"))
            care.annotate_charm(visible, obs.get("possessions") or {}, self.magic, self.saved_stats)
            if self.training:
                self.training.annotate(visible.get("menu"), self.saved_stats)
                if visible["mode"] == "game" and self.saved_stats:
                    self.training.annotate_reading(visible, obs, self.saved_stats, self.progress.opened_books)
            if self.apparel:
                self.apparel.annotate(
                    visible, obs.get("possessions") or {},
                    (self.saved_stats or {}).get("skills") or {},
                )
                holdings.annotate(self, visible)
                staffs.annotate(self, visible)
                recharge.annotate(self, visible, obs)
                disarmed.annotate(self, visible)
        if self.new_game and "hp" in visible:
            if visible["mode"] == "game":
                if with_her := companions.view(self, obs):
                    visible["goes_with_you"] = with_her
                if welcome.told(self):
                    visible["told_to_leave"] = welcome.NOTE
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
                target = visible.get("target") or {}
                if target.get("type") == "DOOR" and told.opens_by_use(self, target["ref"]):
                    target = visible["target"] = told.as_it_opens(target)
                if block := skills.locked_target(obs):
                    self.__dict__.pop("_no_prompt", None)
                    visible["locked_door"] = block
                    if target.get("lock_prompt"):
                        door_memory(self).lock_words[block] = target["lock_prompt"]
                    # AI-311: blocked_gates skips load doors, so the escape refusal keeps its own record.
                    combat_memory(self).keyed_doors.add(block)
                    door_memory(self).seen_open.discard(block)
                    if key := skills.lock_hint(self, obs, block):
                        if not key.get("carried") and (has := locks.whereabouts(self, obs, key["id"])):
                            key["where"] = has
                        visible["mapped_lock_key"] = key
                    skills.remember_gate(self, obs)
                    levers.no_passage(self, block)
                elif target.get("type") == "DOOR" and not skills.no_lock_on(self, obs, target):
                    # The word is not back yet. Without it the door looked closed only, and its lock was
                    # opened and left again three times.
                    block = visible["locked_door"] = target["ref"]
                    if word := door_memory(self).lock_words.get(block):
                        visible["target"] = {**target, "lock_prompt": word}
                elif target.get("type") == "DOOR":
                    self.blocked_gates.pop(target["ref"], None)
                    levers.unlocked(self, target["ref"])
                    door_memory(self).seen_open.add(target["ref"])
                    combat_memory(self).keyed_doors.discard(target["ref"])  # it is open by now
                if note := locks.note(self, visible.get("target")):
                    visible["target"] = {**visible["target"], "lock_note": note}
                if block and (note := vision.shop_shut(self, block)):
                    visible["target"] = {**visible["target"], "lock_note": note}
                elif block and visible.get("target") and (who := vision.who_is_in(self, block)):
                    said = visible["target"].get("lock_note") or ""
                    visible["target"] = {**visible["target"], "lock_note": f"{said} {who}".strip()}
                if block and visible.get("target") and (held := skills.key_held(self, obs, block)):
                    visible["target"] = {**visible["target"], "lock_note": skills.KEY_NOTE.format(held) + (
                        skills.KEY_NO_CRIME if obs.get("crime_warning") else "")}
                if self.navigation and (route := self.navigation.view(obs, self.seq)):
                    visible["navigation"] = route
                previous = [s for s in self._scene_lines if s not in self.heard and not V3.quest_notice(s)]
                previous[:0] = self.overheard.since(
                    self._t_ms() - SPOKEN_LATELY_MS, (*self.heard, *previous), SPOKEN_LATELY)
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
            if overload := care.encumbrance(obs):
                visible["over_encumbered"] = overload
            elif arrival := engagement.ring_entry(self, obs):
                visible["ring_entry"] = arrival
            elif reserve := care.arrow_reserve(self, obs, preview=decision_turn is not None):
                visible["arrow_reserve"] = reserve
            if self.new_game and not overload and (useless := [r[1] for r in shed.ballast(self, obs)]):
                visible["ballast"] = {"items": useless, "hint": "Heavy, and nothing you do asks for it any "
                                      "more. Use drop without an option to leave it here, in one action."}
            if vampire := care.vampirism(obs):
                visible["vampirism"] = vampire
                if ("now" in vampire or "dawn" in vampire) and (near := self._nearest_shelter(obs)):
                    vampire["nearest_shelter"] = near
            other = care.other_cure(self) if care.turned_away(self) else ""
            if state := care.conditions(obs, getattr(self, "magic", None), other):
                visible["conditions"] = state
            if self.peak_hp:
                visible["observed_hp_peak"] = self.peak_hp
                target = care.target_hp(obs, self.peak_hp)
                if visible.get("hp") is not None and visible["hp"] < target - 0.5:
                    visible["injury"] = {
                        "missing_hp": round(target - visible["hp"], 1),
                        **danger.assess(obs, self.turns),
                    }
                    belongings.advise_injury(
                        visible, resources, self.magic, target, getattr(self, "heal_cost", None),
                    )
                    if visible["hp"] >= care.WELL * target and care.heals_on_the_go(self, obs):
                        visible["injury"]["heals_as_you_go"] = True
                    care.advise_heal_spell(visible, obs, self.magic)
        if visible.get("mode") != "game":
            self.__dict__.pop("_no_prompt", None)  # nothing is shown at a door behind a menu
        self._label_road_signs(visible)
        self._mark_locked_doors(visible)
        self._mark_followers(visible)
        self._mark_other_levels(visible)
        self_directed = self.new_game and self.goal.get("self_directed") is True
        if self_directed and visible.get("mode") == "game" and (fight := danger.engagement(visible)):
            visible["engagement"] = fight
        if self.stuck_targets and visible.get("mode") == "game":
            # Kept across area changes: v12 left and returned to a book in a locked case each time.
            raw = {r["ref"]: r for r in P.nearby_raw(obs)}
            for row in [visible.get("target"), *visible.get("nearby", ()), *visible.get("survey", ())]:
                if not isinstance(row, dict) or row.get("ref") not in self.stuck_targets:
                    continue
                live = raw.get(row["ref"]) or {}
                n = skills.given_up(
                    self, row["ref"], row.get("type") or live.get("type"), row.get("pos") or live.get("pos")
                )
                if n >= 2:
                    row["failed_approaches"] = n
        if self_directed:
            belongings.annotate_pickup(visible, obs)
            quest_things.mark(self, visible)
            carry.mark(self, visible)
        if self.new_game:
            if self_directed and visible.get("menu"):
                opportunities.mark_magic_repairs(self, obs, visible["menu"])
                if choice := opportunities.repair_choice(self, obs, visible["menu"]):
                    visible["repair_choice"] = choice
                if free := opportunities.lesson_alternative(self, visible["menu"]):
                    visible["free_practice"] = free
            inventory_open = (visible.get("menu") or {}).get("kind") == "inventory"
            if broken := self._broken_gear_reminder(obs):
                visible["broken_gear"] = broken
            self._compare_to_beaten(visible, obs)
            PlaySession._flag_dangerous_places(self, visible)
            if nudge := PlaySession._road_walk_nudge(getattr(self, "turns", None) or [], visible):
                visible["walking"] = nudge
            if (
                (visible["mode"] == "game" or inventory_open) and self.saved_wear and not self._progress_event
                and not visible.get("injury") and not visible.get("pursuit")
                and not any(h.get("hostile") and not h.get("dead") for h in visible.get("nearby", ()))
                and (wear := belongings.maintenance(
                    self.saved_wear, self.training, obs.get("possessions") or {}, self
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
            visible.update(onward_state(self).told)
            if visible["mode"] == "game" and (spot := quest_spots.told(self, obs)):
                visible["quest_spot"] = spot
            if self.progress.alert:
                visible["stalled"] = self.progress.alert
            elif circling := self.gains.told():
                visible["stalled"] = circling
            if lead := opportunities.local_lead(self, obs, visible):
                visible["local_training"] = lead
            elif turn == 0 and opportunities._planning(visible):
                if offers := opportunities.lesson_budget(self):
                    visible["lesson_budget"] = {**offers, "lessons": offers["lessons"][:1]}
            if not self_directed and preparation.develops(self.goal) and (
                alternative := opportunities.other_work(self, visible)
            ):
                visible["other_journal_work"] = alternative
            if (
                preparation.develops(self.goal) and opportunities._planning(visible)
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
                and preparation.develops(self.goal)
                and opportunities._planning(visible) and not visible.get("other_journal_work")
                and not visible.get("pending_checkpoint")
                and (ongoing := opportunities.ongoing_work(self))
            ):
                visible["ongoing_work"] = ongoing
            if gap := opportunities.funding(self, visible):
                visible["healing_shortage"].update(gap)
            if self.opt.recovery and (turn < 3 or self.progress.alert):
                visible["previous_attempt"] = self.opt.recovery
            if losses := (self.opt.career or {}).get("losses"):
                level = (self.saved_stats or {}).get("level")
                fallen = {self.name_of(r["ref"], r["base"]) for r in P.nearby_raw(obs) if r["dead"]}
                if memory := career.told(losses, obs.get("cell_id"),
                                         turn if self.opt.career.get("again", True) else max(turn, 3), level,
                                         stripped=keeper.of(self) is not None,
                                         beaten=fallen | {b["name"] for b in self.beaten.values()}):
                    visible["lost_before"] = memory
                if places := career.deadly(losses, level):
                    visible["places_that_killed_you"] = places
        place = self.world.place(obs.get("cell_id")) if self.world and self._entered_world else ""
        if self.world and self._entered_world:
            if place:
                visible["place"] = place
            vision.orient(self, visible)
            if self.new_game and visible.get("mode") == "game":
                navguide.annotate(self, visible, obs)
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
        if self.new_game and preparation.develops(self.goal):
            if check := opportunities.route_check(self, visible, arrival=self._arrival):
                visible["guide_check"] = check
        if (self_directed and not preparation.active(self.goal)
                and (priorities := self.progress.agenda.summary(self, visible, turn))):
            visible["your_plan"] = priorities
            guide = visible.get("guide_check") or {}
            if lower := self.progress.agenda.lower_priority(guide.get("title", "")):
                guide["your_plan"] = lower
            self.progress.agenda.request_review(self, visible)
        elif not self_directed and (milestone := opportunities.milestone(visible)):
            visible["next_milestone"] = milestone
        if self.opt.allow_console:
            visible["tcl_enabled"] = bool(getattr(self, "tcl_enabled", False))
        if preparation.active(self.goal) and self._entered_world:
            afoot.note(self, obs)
            if not skills._hostiles(obs, skills.HOSTILE_NEAR) or visible.get("mode") != "game":
                PlaySession._add_goals(self, obs, visible, preview=decision_turn is not None)
            if errand := errands.view(self):
                visible["your_errand"] = errand
        if self.new_game and self._entered_world:
            if not preparation.potions_allowed(self):
                (visible.get("menu") or {}).pop("drink_now", None)
                (visible.get("injury") or {}).pop("emergency_potion", None)  # nat_01_x opened its pack for it
            elif potion := (visible.get("injury") or {}).get("emergency_potion"):
                visible["injury"]["emergency_potion"] = {
                    **potion, "action": {"type": "heal"}, "note": "heal drinks as many as you need at once, "
                    "with an enemy beside you too: the pack stops the game."}
            if visible.get("mode") != "game" and (close := preparation.threats(obs, 900.0)):
                # A menu hides the list of actors, and nat_01_x read that as "no hostiles" ten times.
                visible["paused_fight"] = (
                    f"{len(close)} living {'enemy stands' if len(close) == 1 else 'enemies stand'} "
                    f"{round(min(r['dist'] for r in close))} away or more. "
                    "Closing this menu goes on with the fight: attack, or leave at once.")
            for row in (visible.get("menu") or {}).get("options") or ():
                if row.get("label") == "Repair Hammer":
                    row.pop("buy_warning", None)  # she may buy them: the goal says how many
            if (visible.get("menu") or {}).get("kind") == "lockpick":
                faced = P.fmt_id(P.parse_hex_id((getattr(self, "_faced", None) or {}).get("ref")))
                if shut := faced and vision.shop_shut(self, faced):
                    visible["menu"]["shop"] = shut
                if it := locks.spell_for(self, visible["menu"]):
                    visible["menu"]["lock"]["opens_with"] = it.name
            if (visible.get("menu") or {}).get("kind") == "sleep_wait" and not onward.at_bed(
                    visible["menu"]) and not (P.is_interior(obs) and not loot._indoors_in_town(self)):
                visible["menu"]["if_it_is_a_shop"] = (
                    "Shut for the night. Close this and use wait_hour {\"until\": 9}, one action.")
            if (visible.get("menu") or {}).get("barter") and (goods := market.unused(self)):
                visible["menu"]["sell"] = {"never_used": list(goods), "action": {"type": "sell"}}
            if (visible.get("menu") or {}).get("barter"):
                visible["menu"]["buy"] = {
                    "note": "A page shows only part of the stock. buy looks through all of their armor and "
                            "says what beats yours. buy with an item finds and buys it.",
                    "action": {"type": "buy"}}
            if (visible.get("menu") or {}).get("kind") == "spell_shop":
                visible["menu"]["buy"] = {
                    "note": "buy with the name of a spell as item learns it, wherever it is on the list."}
            if (visible.get("menu") or {}).get("repair_service") and (
                    cheap := preparation.mending(self, sound=100)[0]):
                visible["menu"]["repair"] = {"worth_paying_for": [n for _, n in cheap],
                                             "action": {"type": "repair"}}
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
                preferred_refs=attackers.preferred_refs(self, obs),
                quest_things=self.quest_items if self.new_game else None,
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
                    need = float(self.cfg.play.min_free_gb) + GAME_GB * use["in_use"]
                    free = free_gb(sessions_root(self.cfg))
                    if free is not None and free < need:
                        raise SessionEnd("disk_full", (
                            f"{free:.0f} GB free on the artifacts drive, {need:.0f} needed with "
                            f"{use['in_use']} other games running ([play] min_free_gb)"))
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
                plugins = self.plugins = sandbox_plugins(
                    esm.parent, self.cfg.sandbox_config_dir / "Plugins.txt")
                cache = sessions_root(self.cfg) / "_cache"
                if self.opt.senses >= 3 and self.new_game:
                    data = _preflight_bundle(esm, plugins, cache)
                    self.master, self.cache = esm, cache
                    self.quest_index = QuestIndex(data.quest_records)
                    self.quest_updates.index = self.quest_index
                    self.quest_catalog = quest_log.SessionCatalog(data.quests, self.quest_updates)
                    self.overheard = smalltalk.Overheard(data.told_topics, data.small_talk)
                    bestiary.use(data.creatures)
                    for name, value in vars(data).items():
                        if name not in ("quest_records", "quests", "told_topics", "creatures", "supplies"):
                            setattr(self, name, value)
                    self.world.ranks = lambda: (self.saved_stats or {}).get("faction_ranks") or {}
                    self.world.lost = partial(whereabouts.lost, self)
                    self.world.hers = partial(housing.owns_cell, self)
                    if risk := falls.apply_retry(self, sessions_root(self.cfg)):
                        self.manifest["prior_fall"] = risk
                    if self.goal.get("self_directed"):
                        self.supply_lists = data.supplies
                    if self.node:
                        self.magic = self.magic.with_saved_potions(Path(self.node["save"]))
                    if self.node and self.quest_catalog:
                        self.saved_journal = quest_log.snapshot(
                            Path(self.node["save"]), expected_sha256=self.node.get("save_sha256"),
                            ends=self.gate_ends, states=self.levers.states,
                            turned=turning.refs(self))
                    self.eyes = self._eyes(Path(self.node["save"])) if self.node else None
                    levers.learn(self)
                    turning.learn(self)
                    self.world.atlas.walk_on(self.nav)
                    self.world.atlas.walk_on(self.nav, walks.load(
                        self.world.atlas.open_lands, self.world.files, self.cache,
                        world._VERSION, navgrid.NAV_VERSION, crossings.VERSION, outside.VERSION,
                        solid_map.VERSION))
                    self.world._stands = partial(footing.in_reach, self)
                    from vibqa.play.ui.holdings import Records

                    Records(self)
                    if self.node:
                        made_gear.adopt(self, made_gear.from_save(
                            Path(self.node["save"]), self.magic._bases))
                    # What the first look around needs. She stood 12 s in the running game for it.
                    self._walk_the_map()
                else:
                    self.names_index = load_index(esm, sessions_root(self.cfg) / "_cache", plugins)
                    if self.opt.senses >= 3 or self.opt.decision_mode == "rt-play":
                        self.quest_index = QuestIndex.load_data_dir(esm.parent, plugins)
                        self.quest_updates.index = self.quest_index
                        self.quest_catalog = quest_log.SessionCatalog(
                            quest_log.catalog(esm, plugins), self.quest_updates)
                    if self.opt.senses >= 3:  # pathgrid routes for go_to {marker}
                        self.nav = navgrid.load(esm, sessions_root(self.cfg) / "_cache", plugins)
            # The world stays for the whole session. Each time Python looked through it for garbage the
            # game ran on for half a second with nobody at the controls, and the keys went up.
            gc.collect()
            gc.freeze()
            self.manifest["names_index"] = self.names_index.source if self.names_index else None

    def _walk_the_map(self) -> None:
        """The ways from where she stands to everywhere. Every later question for a way goes by them."""
        cell, pos = P.parse_hex_id((self.node or {}).get("cell_id")), (self.node or {}).get("pos")
        if pos and cell in self.world._cells:
            for _ in self.world.atlas.reach(cell, pos).everywhere():
                pass

    def _eyes(self, save: Path) -> float | None:
        race, sex, *_ = affiliations._identity(save)
        return bodies.eyes(self.cfg.game_dir / "Data" / "Oblivion.esm", race, sex, self.plugins)

    def _ini_overrides(self) -> list[tuple[str, str, str]]:
        base = self.cfg.sandbox_config_dir / "Oblivion_default.ini"
        overrides = play_ini_overrides(
            new_game_ini=base if self.fresh else None,
            long_play=self.opt.max_active_ms is None or self.opt.max_active_ms >= 86_400_000,
            music_enabled=bool(self.opt.music_enabled),
        )
        if self.new_game and not self.fresh:
            overrides.extend([("General", "bAllowConsole", "0"), ("GamePlay", "bGeneralSubtitles", "1")])
        if getattr(self.opt, "real_time", False):  # the game's own limiter keeps the pace
            overrides.append(("Display", "iMaxFPS", str(P.SHIM_FPS)))
        if self.opt.allow_console:
            overrides.append(("General", "bAllowConsole", "1"))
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
            width=self.ordered[0],
            height=self.ordered[1],
            engine="viblivion",
            # AI play is there to find the game's bugs, so it runs the threads a player's game runs. Scenario
            # runs keep background loading and pathing off, to be repeatable.
            threads=True,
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
        if (
            not why and self.new_game and self.pursuit.pending(self.cur)
            and self._ck_event != "area_changed"
        ):
            # An arrival sample with no hostile currently listed is stable enough to
            # keep hard-won new-area progress. Follower memory alone used to defer
            # every such save until the next hostile came into range, so deep runs
            # could lose all progress on death.
            why = "possible pursuit"
        if not why and self._ck_event == "dialogue_ended" and self._dialogue_pos:
            # A valid save in a running scene can still strand the actors after reload.
            # Let the player leave the conversation before taking this optional checkpoint.
            if (
                not self.cur.get("pos")
                or math.dist(self.cur["pos"], self._dialogue_pos) < checkpoints.DIALOGUE_CLEARANCE
            ):
                why = "still at conversation"
        only_a_door = self._ck_event == "area_changed" and not (
            self._ck_due or self._progress_event or self.quest_updates.pending)
        if not why and only_a_door and getattr(self.opt, "real_time", False) and (
                time.monotonic() - self._ck_at < checkpoints.DOORS_APART_S):
            why = "saved a moment ago"
        if why is not None:
            self._ck_wait = why
            return None
        self._ck_at = time.monotonic()
        trigger = {"stages_done": self._ck_due, "deferred_by": self._ck_wait}
        if self.new_game and (self.pursuit.pending(self.cur) or checkpoints.hunted(self.cur)):
            trigger["hunted"] = checkpoints.health_share(self.cur)
        extra = {}
        if self.new_game:
            extra = {
                "driver_note": self.note,
                "observed_hp_peak": self.peak_hp,
                "recent_cells": self.area_history.copy(),
                "departure_note": self.departure_note,
                "scene_lines": list(self._scene_lines),
                "last_read_quest": self.last_read_quest,
                "newest_quest": self.quest_updates.newest,
            }
            if self.training_focus and self.saved_stats.get("level"):
                extra.update(training_focus=list(self.training_focus), focus_level=self.saved_stats["level"])
            if self.trail and (context := self.trail.checkpoint(self.cur)):
                extra["breadcrumb_context"] = context
            if self._ck_event:
                trigger["event"] = self._ck_event
            if stash.keeps(self):
                extra["stash"] = stash.checkpoint(self)
        self._ck_due, self._ck_wait, self._ck_event = {}, None, None
        self._flush_turn_writer()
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
                from vibqa.compare.ess_diff import shared_seed

                earned = checkpoints.nodes_root(sessions_root(self.cfg)) / self._ck_parent / "save.ess"
                seed = self.sandbox / "Saves" / "weye.ess"
                if not seed.exists() and earned.is_file():
                    # The running game must see the slot in its Load menu before the first adoption.
                    try:
                        tmp = seed.with_suffix(".ess.tmp")
                        shutil.copyfile(earned, tmp)
                        tmp.replace(seed)
                    except OSError as exc:
                        print(f"Could not seed the handover slot: {exc}", file=sys.stderr)
                with shared_seed(earned):
                    whereabouts.saved(self, earned)
                    self.saved_wear = probe_saves.worn_health(earned)
                    self.saved_whole = probe_saves.worn_whole(earned)
                    self.saved_spare = probe_saves.spare_health(earned)
                    self._blows = self._mend_goes = 0  # wear is read now
                    self.broken_items = probe_saves.broken_gear(earned)
                    self.saved_charge = recharge.saved(earned)
                    self.saved_souls = recharge.souls(earned)
                    self.progress.practice.checkpoint(earned)
                    journal = self.saved_journal
                    if self.quest_catalog:
                        self.saved_journal = quest_log.snapshot(
                            earned, expected_sha256=node.get("save_sha256"), ends=self.gate_ends,
                            states=getattr(getattr(self, "levers", None), "states", None),
                            turned=turning.refs(self))
                        levers.learn(self)
                        turning.learn(self)
                    self.quest_updates.saved(journal, self.saved_journal, self.quest_catalog)
                    # A player-created potion gets its effect profile from the save
                    # that defines it. Do not rely on a name or require a new session.
                    if self.magic and any(
                        P.FORM_TYPES.get(item.get("ft")) == "ALCH"
                        and (fid := P.fmt_id(P.parse_hex_id(item.get("id"))))
                        and fid.startswith("FF") and not self.magic.describe(fid)
                        for item in (self.cur.get("possessions") or {}).get("items", [])
                    ):
                        self.magic = self.magic.with_saved_potions(earned)
                    if self.magic and made_gear.unknown(self):
                        made_gear.adopt(self, made_gear.from_save(earned, self.magic._bases))
                    if not self.eyes:  # a character made in this session
                        self.eyes = self._eyes(earned)
            self._saved_completions = len(self.completed_quests)
            self.prior_stats = self.saved_stats or self.prior_stats
            self.saved_stats = node.get("advancement", {})
            self._unsaved_gains = []
            if self.saved_stats.get("level") != self.prior_stats.get("level"):
                self.training_focus = ()
            if preparation.active(self.goal):
                # AI-364: scored on the save just made, so the judge and the next Kvatch run agree on it.
                node["readiness"] = readiness.report(self, self.cur)
                self._append("readiness.jsonl", {
                    "node": node["node_id"], "turn": node.get("turn"), "level": self.saved_stats.get("level"),
                    "attributes": self.saved_stats.get("attributes"), **node["readiness"],
                })
        return node

    def _env(self) -> dict[str, str]:
        strip = (
            "VK_RHI_",
            "VIBQA_",
            "TES4_GUARD_HEAP",
            "TES4_ALLOW_MULTI",
            "OPENAI_API_KEY",
            "DEEPSEEK_API_KEY",
            "ANTHROPIC_API_KEY",
        )
        # The game is an untrusted 2006 binary/child process: never hand it model credentials.
        driver_key_env = getattr(self.driver, "api_key_env", None)
        env = {
            k: v
            for k, v in os.environ.items()
            if not k.upper().startswith(strip) and not k.upper().endswith("_API_KEY")
            and not (driver_key_env and k.upper() == driver_key_env.upper())
        }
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
                "VIBQA_TURN_VITALS": str(self.dir / "vitals.jsonl"),
                "VIBQA_TURN_OWNER_PID": str(os.getpid()),
                "VIBQA_TURN_HOLD_TIMEOUT_S": str(int(self.opt.hold_timeout_s)),
            }
        )
        if getattr(self.opt, "real_time", False):
            env["VIBQA_TURN_FLOW"] = "1"
        if getattr(self.opt, "decision_mode", "") == "rt-play":
            if os.environ.get("VIBQA_LIVE_VIDEO") == "0":
                env["VIBQA_LIVE_VIDEO"] = "0"
            elif os.environ.get("VIBQA_TURN_NO_BMP") != "0":
                env["VIBQA_TURN_NO_BMP"] = "1"
        if self.new_game:
            env["VIBQA_TURN_VISION"] = "1"
        if self.fresh:
            env["VIBQA_ANCHOR_MODE"] = "boot"
            env["VIBQA_TURN_NEW_GAME"] = "1"
            # Movie decoding needs a running audio clock independent of frame presentation.
            env["ALSOFT_DRIVERS"] = "null"
        watch = str((self.goal.get("private") or {}).get("watch") or "")
        if self.opt.senses >= 3:
            # Gold (item 0000000F) is always watched: the shim reads it live through the game's
            # GetItemCount, and the AI Sessions page shows it.
            keys = [k for k in watch.split(",") if k]
            if "i0000000F" not in keys:
                keys.append("i0000000F")
            env["VIBQA_TURN_WATCH"] = ",".join(keys)
        # AI-352: fight-lab sessions read the same combat sensors (foe action, heading) as situation-v1.
        mode = getattr(self.opt, "decision_mode", None)
        lab_or_v1 = mode in P.SITUATIONAL or getattr(self.opt, "lab", False)
        if lab_or_v1 and os.environ.get("VIBQA_OBS_EXT") == "1":
            env["VIBQA_OBS_EXT"] = "1"
        return env

    def _launch(self) -> None:
        # One mailbox per launch attempt, created fresh: nothing a reader may hold is renamed or removed.
        self.mailbox = self.dir / ("mailbox" if not self.attempt else f"mailbox_attempt{self.attempt}")
        self.mailbox.mkdir(parents=True)
        self.frames.mkdir(parents=True, exist_ok=True)
        if self._env().get("VIBQA_TURN_NO_BMP") and self._video is None:
            from vibqa.play.ipc.video import TurnVideo

            self._video = TurnVideo(RAW_FRAMES)
        if self.opt.take_over and not self.attempt and self._take_over(self.opt.take_over):
            return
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
        report_crashes()
        self.launched = time.time()
        try:
            with pin_own_pid_in_child() as pin_si:
                popen_kw: dict[str, Any] = {}
                if pin_si is not None and self._popen is subprocess.Popen:
                    popen_kw["startupinfo"] = pin_si
                self.proc = self._popen(
                    [str(self.sandbox / self.exe.name)],
                    cwd=str(self.sandbox),
                    env=env,
                    stdout=out,
                    stderr=subprocess.STDOUT,
                    **popen_kw,
                )
        finally:
            out.close()
        if self._video:
            self._video.attach(self.proc.pid)
        launch = self.manifest["launches"][-1]
        self.running = {
            "pid": self.proc.pid, "born": probe_process(self.proc.pid)[1], "place": str(self.sandbox),
            "build": self.build.get("id"), "shim": _sha256_file(self.cfg.shim_dll),
            "size": [*self.ordered], "exe": self.exe.name, "since": _now(),
            "launch": {"env": launch["env"], "ini_overrides": launch["ini_overrides"]},
            "sessions": [self.id], "loads": 0, "handover_version": running.HANDOVER_VERSION,
        }
        self.seq = 0
        self.state = "booting"
        self._status()

    def _take_over(self, game: dict[str, Any]) -> bool:
        """Load this session's save in the game the last session left running. False: a new one is needed."""
        if self._waiting:
            self._waiting.finish()
        # A seeded lab has a real save even without a career node. Only New Game starts at boot.
        why = "no save to load" if self.fresh or not self.seed_save().is_file() else running.differs(
            game, build=self.build.get("id"), shim=_sha256_file(self.cfg.shim_dll), env=self._env(),
            ini=self._ini_overrides())
        if why is None and not running.alive(game):
            why = "it is gone"
        if why is not None:
            running.quit_parked(game)
            self.manifest["take_over"] = {"ok": False, "why": why}
            return False
        self.state = "booting"
        self._status()
        self.launched = datetime.fromisoformat(game["since"]).timestamp()
        mailbox, sandbox = self.mailbox, self.sandbox

        def on_box(box: Path) -> None:
            self.mailbox = box
            if self._video:
                self._video.keep_alive()

        try:
            self.proc = running.Attached(int(game["pid"]), game["exe"])
            if self._video:
                self._video.attach(self.proc.pid)
            self.sandbox = Path(game["place"])
            self.running = {**game, "sessions": [*game["sessions"], self.id], "loads": game["loads"] + 1}
            told = running.take_over(
                game, self.seed_save(), self.dir, mailbox, self.proc, vitals=self.dir / "vitals.jsonl",
                log=self.dir / "shim.log", watch=self._env().get("VIBQA_TURN_WATCH", ""),
                timeout_s=self.opt.obs_timeout_s, on_box=on_box, no_bmp=bool(self._video))
        except running.GameDied as exc:
            code = exc.exit_code if exc.exit_code is not None else (self.proc.poll() if self.proc else None)
            reason = "ended_by_tool" if is_tool_kill_exit_code(code) else "game_exited"
            raise SessionEnd(reason, f"{exc} (load {self.running['loads']} in this game)") from exc
        except (running.CannotTakeOver, OSError) as exc:
            running.quit_parked(game)
            self.manifest["take_over"] = {"ok": False, "why": str(exc), "game": self._stop_game()}
            running.quit_parked(game)  # it is gone now: its folder goes too
            self.mailbox, self.sandbox, self.running = self.dir / "mailbox_attempt1", sandbox, {}
            self.mailbox.mkdir()  # the first one may hold the order to stop
            return False
        self.manifest["take_over"] = {"ok": True, **told, "loads": self.running["loads"]}
        # What this session asked for. The game had it from its start: `differs` compared the two.
        self.manifest.setdefault("launches", []).append({
            "attempt": self.attempt, "at": _now(), "taken_over_from": game["sessions"][-1],
            "env": {k: v for k, v in {**self._env(), "TES4_USER_DIR": str(self.sandbox)}.items()
                    if k.startswith(("VIBQA_", "TES4_")) or k == "ALSOFT_DRIVERS"},
            "ini_overrides": self._ini_overrides(),
        })
        self.seq = 0
        self.state = "booting"
        self._status()
        return True

    def _leave_running(self, stop_reason: str) -> bool:
        """Park the game for the next session, if it is still good to play on with."""
        if not (self.opt.keep_game and self.running and stop_reason in running.KEPT
                and self.proc is not None and self.proc.poll() is None):
            return False
        if (self.mailbox / "stop").exists():  # the game was told to quit
            return False
        return running.park(self.mailbox, self.sandbox, self.proc)

    def _game_now(self) -> dict[str, Any] | None:
        """Which game this is and how far it has come, for the meter (running.Meter)."""
        game, proc = self.running, self.proc
        if not game or proc is None or proc.poll() is not None:
            return None
        return {"pid": game["pid"], "born": game["born"], "loads": game["loads"],
                "world_frame": self.cur.get("world_frame"), "turn": self.turn_index}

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
        # Windows keeps a crashed game alive while it writes its dump. A kill in the middle of that leaves
        # neither a whole dump nor the crash's exit code.
        watch = DumpWatch(crash_dump_path(_exe_of(self.proc), getattr(self.proc, "pid", 0)))
        while self.proc.poll() is None:
            writing, waited = watch.writing(), time.monotonic() - t0
            if waited >= timeout_s and (not writing or waited >= DUMP_WAIT_S):
                break
            time.sleep(0.1)
        if self.proc.poll() is None:
            kill_process_tree(self.proc)
            info["killed"] = True
        info["exit_code"] = self.proc.poll()
        info["clean_exit"] = not info["killed"]
        info["quit_s"] = round(time.monotonic() - t0, 2)
        if is_crash_exit_code(info["exit_code"]) or (
                info["killed"] and dump_written_since(watch.path, getattr(self, "launched", time.time()))):
            info["clean_exit"] = False
            if dump := self._keep_crash_dump(self.proc):
                info["crash_dump"] = dump
                if place := crash_place(Path(dump)):
                    info["crash_at"] = place["at"]
                    if not is_crash_exit_code(info["exit_code"]):  # killed after its dump: that has the code
                        info["exit_code"] = int(place["code"], 16)
        self.proc = None
        return info

    def _keep_crash_dump(self, proc: Any) -> str | None:
        """Keep this process's WER dump for the session (G-154). WER keeps only DumpCount dumps in its
        folder and replaces the oldest, so the 2026-12-16 crashes lost theirs."""
        exe = _exe_of(proc)
        try:
            found = find_crash_dump(exe, proc.pid)
            if found is None:
                return None
            return str(keep_dump(found, exe, proc.pid, self.dir / "crash", self.dir.name))
        except OSError:
            return None

    def _report_crashes(self, stop_reason: str, game: dict[str, Any]) -> None:
        """A crash of the game goes to the engineering queue at once, once for each place in a build."""
        for end in game.values():
            code = end.get("exit_code") if isinstance(end, dict) else None
            if not is_crash_exit_code(code) or int(code) & 0xFFFFFFFF == CTRL_C:
                continue
            from vibqa.ops import crash_dispatch

            try:
                crash_dispatch.notify_and_enqueue_crash(
                    self.cfg, who=self.id, build_id=self.build.get("id"), exit_code=code,
                    crash_at=end.get("crash_at") or "", dump_path=end.get("crash_dump") or "",
                    phase="in play" if stop_reason == "game_exited" else "on quit",
                    source="claude-watcher", evidence_path=str(self.dir), auto_message_agy=True)
            except Exception as exc:  # noqa: BLE001 - a report must never cost the session its end
                print(f"Could not report the crash of {self.id}: {exc!r}", file=sys.stderr)

    # ---- mailbox ----

    def _check_shim_end(self) -> None:
        def read_notice(path: Path) -> str:
            # Windows can expose the filename just before the writer releases its handle.
            for _ in range(5):
                try:
                    text = path.read_text(encoding="utf-8", errors="replace").strip()
                    if text:
                        return text
                except PermissionError:
                    pass
                time.sleep(0.005)
            return path.read_text(encoding="utf-8", errors="replace").strip()

        ge = self.mailbox / "gate_error.json"
        if ge.is_file():
            raise SessionEnd("gate_error", read_notice(ge))
        ex = self.mailbox / "shim_exit.json"
        if ex.is_file():
            text = read_notice(ex)
            if (
                self._control() == "stop"
            ):  # `vibqa play stop` mid-turn: the shim quit on the mailbox stop file
                self.forced_stop = True
                raise SessionEnd("stopped", text)
            if self.proc is not None and is_tool_kill_exit_code(self.proc.poll()):
                raise SessionEnd("ended_by_tool", text)
            raise SessionEnd("shim_exit", text)

    def _wait_obs(self, seq: int, timeout_s: float) -> dict[str, Any]:
        path = self.mailbox / f"obs_{seq:06d}.json"
        rej = self.mailbox / f"reject_{seq - 1:06d}.json"
        PlaySession._ensure_turn_events(self)
        obs_ev = getattr(self, "_turn_obs_ev", 0)
        t0 = time.monotonic()
        renew = 0.0
        while True:
            if (video := getattr(self, "_video", None)) and time.monotonic() >= renew:
                video.keep_alive()
                renew = time.monotonic() + (0.5 if seq else 0.05)
            if path.is_file():
                try:
                    return json.loads(path.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    time.sleep(0.005)
                    continue
            if rej.is_file():
                raise SessionEnd(
                    "shim_rejected_action", rej.read_text(encoding="utf-8", errors="replace").strip()
                )
            self._check_shim_end()
            if self.new_game and (self.mailbox / "stop").exists() and self._control() == "stop":
                self.forced_stop = True
                raise SessionEnd("stopped", "stop requested while waiting for a frame")
            if self.proc is not None and (code := self.proc.poll()) is not None:
                reason = "ended_by_tool" if is_tool_kill_exit_code(code) else "game_exited"
                raise SessionEnd(reason, f"exit code {code} before obs {seq}")
            self._check_wall()
            if time.monotonic() - t0 > timeout_s:
                saved = self.proc is not None and freeze_dump.write(self.proc.pid, self.dir / "freeze.dmp")
                raise SessionEnd("obs_timeout", f"no obs {seq} after {timeout_s:.0f} s"
                                 + (". The game's stacks are in freeze.dmp" if saved else ""))
            if _WIN32_K32 is not None and _valid_win32_handle(obs_ev):
                _WIN32_K32.WaitForSingleObject(obs_ev, 2)
            else:
                time.sleep(0.005)

    def _check_wall(self) -> None:
        if self.opt.wall_limit_s is not None and time.monotonic() - self.t_start >= self.opt.wall_limit_s:
            raise SessionEnd("wall_limit", f"{self.opt.wall_limit_s:.0f} s")

    def _game_over(self) -> str | None:
        """Never let the driver reload in place, outside the audited save tree.

        In `rt-play` the game goes on while a model thinks. Martin was slain meanwhile, the load menu came up,
        and rt_life_29 chose a save there. Nothing after that could start another session (AI-681)."""
        if not (self.new_game and self._entered_world):
            return None
        hp = self.cur.get("hp")
        reason = "dead" if isinstance(hp, (float, int)) and hp <= 0 else (
            "load_menu" if P.at_load_menu(self.cur) else None)
        ctrl = getattr(self, "_situation_ctrl", None)
        if reason and (invalidate := getattr(ctrl, "invalidate_planning", None)):
            invalidate(reason)
        return reason

    def _play_limit(self, turn: int) -> str | None:
        if self.opt.max_turns is not None and turn >= self.opt.max_turns:
            return "max_turns"
        if self.opt.max_active_ms is not None and self._t_ms() >= self.opt.max_active_ms:
            return "max_active_ms"
        # Save and stop before the drive is full, for this game and every other one writing to it.
        free = free_gb(self.dir)
        if free is not None and free < self.cfg.play.min_free_gb / 2:
            return "disk_low"
        return None

    def _restore_bmp(self) -> dict[str, Any]:
        """Only adoption can change a running shim's capture mode. Preserve its process and save."""
        self._video.detach()
        self.manifest["bmp_fallback_at"] = self.turn_index
        if not running.park(self.mailbox, self.sandbox, self.proc):
            raise SessionEnd("gate_error", "cannot re-enable BMP capture")
        self.mailbox = self.dir / f"mailbox_bmp{self.attempt}"
        self.mailbox.mkdir()
        running.adopt(self.sandbox, self.mailbox, self.proc, log=self.dir / "shim.log",
                      vitals=self.dir / "vitals.jsonl", watch=self._env().get("VIBQA_TURN_WATCH", ""),
                      no_bmp=False, timeout_s=self.opt.obs_timeout_s)
        self.seq = 0
        return self._wait_obs(0, self.opt.obs_timeout_s)

    def _opening_frame(self) -> None:
        video = self._video
        if video and not (self.cur.get("capture") or {}).get("shm"):
            video.detach()  # older shim still writes BMP
        if video and video.tap and self.manifest.get("take_over", {}).get("ok"):
            # The shim is holding the loaded game. Its latest presentation can
            # still belong to the loading mailbox (even the previous cell).
            # Consume it once, then let the first real step publish a new frame.
            if video.tap.poll_jpeg() is not None:
                self.frame0 = None
                return
        self.frame0 = self._frame_png(0)
        if video and video.tap and not self.frame0:
            self.cur = self._restore_bmp()
            self.frame0 = self._frame_png(0)

    def _frame_later(self, seq: int) -> str | None:
        """Real time: the picture is for the record, so it is converted while the game goes on."""
        bmp, name = self.mailbox / f"frame_{seq:06d}.bmp", f"t{self.frame_n:04d}"
        if (video := getattr(self, "_video", None)) and video.tap:
            if link := video.capture(name, self.frames, bmp_to_webp, self._frame_pool):
                self.frame_n += 1
                return link
            return None
        self.frame_n += 1

        def convert() -> None:
            for _ in range(200):
                if bmp.is_file() and bmp.stat().st_size > 54 and self._keep_frame(bmp, name):
                    return
                time.sleep(0.01)

        self._frame_pool.submit(convert)
        return f"frames/{name}.png"

    def _keep_frame(self, bmp: Path, name: str) -> bool:
        """The picture for the record. A model that is shown pictures gets a PNG. The raw ones of the last
        steps stay in the mailbox: they are the game's last moments if it crashes (H-520)."""
        shown = self.opt.driver_images and self.opt.decision_mode != "rt-play"
        if not (bmp_to_png(bmp, self.frames / f"{name}.png") if shown
                else bmp_to_webp(bmp, self.frames / f"{name}.webp")):
            return False
        self._raw_frames.append((bmp, name))
        while len(self._raw_frames) > RAW_FRAMES:
            old, _ = self._raw_frames.popleft()
            with contextlib.suppress(OSError):
                old.unlink()
        return True

    def _settle_frames(self, crashed: bool) -> None:
        """After the game: nobody needs the raw pictures, unless they show what came before a crash."""
        if "_frame_pool" in self.__dict__:
            self._frame_pool.shutdown(wait=True)
        if video := getattr(self, "_video", None):
            video.finish(self.frames, crashed, bmp_to_png)
            self.manifest["shm_frames"] = video.saved
        for bmp, name in self._raw_frames:
            with contextlib.suppress(OSError):
                if crashed and bmp_to_png(bmp, self.frames / f"{name}.png"):
                    webp = self.frames / f"{name}.webp"
                    webp.unlink(missing_ok=True)
                bmp.unlink()
        self._raw_frames.clear()

    @cached_property
    def _frame_pool(self) -> ThreadPoolExecutor:
        return ThreadPoolExecutor(1, thread_name_prefix="frames")

    def _frame_png(self, seq: int) -> str | None:
        bmp = self.mailbox / f"frame_{seq:06d}.bmp"
        name = f"t{self.frame_n:04d}"  # one numbering across attempts: written once each
        if (video := getattr(self, "_video", None)) and video.tap:
            if link := video.capture(name, self.frames, bmp_to_webp):
                self.frame_n += 1
                return link
            return None
        for _ in range(20):
            if bmp.is_file() and bmp.stat().st_size > 54:
                break
            time.sleep(0.01)
        if self._keep_frame(bmp, name):
            self.frame_n += 1
            return f"frames/{name}.png"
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
        hold: bool | None = None,
    ) -> dict[str, Any]:
        """Compile one physical action (or run a prepared turn file), hand it to the shim, wait for the
        next observation, record the turn. `defer`: the caller completes the record and appends it.
        `hold`: the game stands still until the next one. Without it (real time) the game runs on. Left out,
        it holds, except in `rt-play`, where it never does."""
        if (video := getattr(self, "_video", None)) and video.tap and video.misses >= 3:
            self.cur = self._restore_bmp()
            self._derive_body(self.cur)
            if turnfile is not None:
                turnfile = replace(turnfile, seq=self.seq)
        if hold is None:
            hold = not self.flows()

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
            t_step0 = time.monotonic()
            before = self.cur
            tf = edges.mind(self, before, lava.mind(self, before, tf, action.get("kind")),
                            action.get("kind"))
            tf = deadly.mind(self, before, tf, action.get("kind"))
            text = pits.mind(self, before, tf).text()
            had_carry = "carry " in text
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
            PlaySession._ensure_turn_events(self)
            act = self.mailbox / f"act_{self.seq:06d}.txt"
            tmp = self.mailbox / f"act_{self.seq:06d}.tmp"
            tmp.write_text(text, encoding="ascii")
            store.replace_retry(tmp, act)  # the one rename left: the shim needs the act file to appear whole
            act_ev = getattr(self, "_turn_act_ev", 0)
            if _WIN32_K32 is not None and _valid_win32_handle(act_ev):
                _WIN32_K32.SetEvent(act_ev)
            if had_carry:
                self._last_step_carried_run = " 0x2A" in text
            t0 = time.monotonic()
            after = self._wait_obs(self.seq + 1, self.opt.obs_timeout_s)
            run_s = time.monotonic() - t0
            self.seq += 1
            self._derive_body(after)
            if getattr(self, "eyes", None):
                after["eye"] = self.eyes
            powers.steady(self, after)
            self.cur = after
            if (after.get("active_quests") is not None
                    or getattr(getattr(self, "quest_updates", None), "quests", None) is not None):
                self.quest_updates.observe(after)
            if after.get("mode") == 1 or (before or {}).get("mode") == 1:  # her first step can open a menu
                self._faced = (after if after.get("mode") == 1 else before).get("target")
            navguide.note_trail(self, after)  # AI-352: the way back to the grid for rejoin_path
            disarmed.observe(self, before, after)  # AI-807: her weapon was struck out of her hand
            traps.observe(self, before, after)  # first: what a known trap does is no barrier
            hurting.observe(self, before, after)  # AI-501: ground that hurts, and where it did not
            lava.observe(self, after)
            navguide.note_door_hop(self, before, after)  # AI-360: same-cell doors are a way back out too
            navguide.note_summons(self, after)  # AI-361: a summon's age tells when it vanishes
            reach.observe(self, after)  # AI-364: who is after us, and has a way to us
            foes.mark(self, after)  # AI-382: and who would be, had they noticed us
            whereabouts.observe(self, before, after)  # AI-383: who has left through a door
            recharge.observe(self, after, before)  # AI-898: a weapon whose magic has run out
            levers.observe(self, before, text)  # AI-382: which gate a lever opened
            turning.observe(self, before, text)
            attackers.observe(self, after)  # AI-352: who is attacking us
            if stash.keeps(self):  # AI-364
                stash.observe(self, before, after, action)
                keeper.note(self, before, after)  # AI-401
                preparation.note_opened(self, before, after)
            skills.note_gate_toggle(self, before, after, text)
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
                            vision.went_in(self, before, after)
                            self.came_by = self.world.entered_by(
                                before["cell_id"], after["cell_id"], after["pos"]) if (
                                    hasattr(self.world, "entered_by") and after.get("pos")) else None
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
                            after.get("active_quests") is None and self.quest_catalog and self._entered_world
                            and self.goal.get("requires_new_game_node")
                        ):
                            self.quest_updates.observe(after)
                        self._unsaved_gains += advancement.fresh_gains(after, self._gain_notices)
                        if (
                            preparation.develops(self.goal)
                            and advancement.skill_notice(after, self._skill_notices)
                            and not self._progress_event
                        ):
                            self._progress_event = "skill_notice"
                    self.overheard.hear(self._t_ms(), after.get("hud_since") or ())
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
            t_shot0 = time.monotonic()
            frame = self._frame_png(self.seq) if tf.hold else self._frame_later(self.seq) if tf.shot else None
            shot_ms = (time.monotonic() - t_shot0) * 1000.0 if (tf.hold or tf.shot) else 0.0
            rec_before = (
                {k: v for k, v in before.items() if k not in ("possessions", "active_quests")}
                if isinstance(before, dict) and actor == "skill"
                else before
            )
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
                "before": rec_before,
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
                **({"because": why} if actor == "skill" and (why := getattr(self, "why", None)) else {}),
            }
            self.turn_index += 1
            t_log0 = time.monotonic()
            PlaySession._remember_turn(self, rec)
            if not defer:
                self._append_turn(rec)
            log_io_ms = (time.monotonic() - t_log0) * 1000.0
            if (stats := getattr(self, "decision_stats", None)) is not None:
                obs_ms = getattr(self, "_pending_obs_build_ms", 0.0)
                self._pending_obs_build_ms = 0.0
                if isinstance(stats, FluidDecisionStatsCollector):
                    t_act, t_peak, t_net_yaw = extract_turn_metrics(tf.lines)
                    g_frames = int(getattr(self, "_pending_glide_frames", 0) or 0)
                    self._pending_glide_frames = 0
                    eff_grace = int(getattr(tf, "grace", 0) or 0) or 6
                    stats.on_step(
                        phase=phase,
                        actor=actor,
                        kind=str(action.get("kind") or action.get("type") or ""),
                        total_frames=int(after.get("frames_run") or 0),
                        gap_frames=int(after.get("gap_frames") or 0),
                        settle_frames=int(after.get("settle_frames") or 0),
                        had_carry=had_carry,
                        step_wall_ms=(time.monotonic() - t_step0) * 1000.0,
                        obs_build_ms=obs_ms,
                        shot_ms=shot_ms,
                        log_io_ms=log_io_ms,
                        turn_frames_active=t_act,
                        peak_turn_counts=t_peak,
                        net_yaw_counts=t_net_yaw,
                        glide_frames=g_frames,
                        grace_frames=eff_grace,
                    )
                else:
                    stats.on_step(
                        phase=phase,
                        actor=actor,
                        kind=str(action.get("kind") or action.get("type") or ""),
                        total_frames=int(after.get("frames_run") or 0),
                        gap_frames=int(after.get("gap_frames") or 0),
                        settle_frames=int(after.get("settle_frames") or 0),
                        had_carry=had_carry,
                        step_wall_ms=(time.monotonic() - t_step0) * 1000.0,
                        obs_build_ms=obs_ms,
                        shot_ms=shot_ms,
                        log_io_ms=log_io_ms,
                    )
            return rec

        before = self.cur
        tf = P.open_book(turnfile if turnfile is not None else P.compile_action(action, self.seq), before)
        if not hold:
            now = time.monotonic()
            shot_interval = FLOW_SHOT_SKILL_S if self._in_skill else FLOW_SHOT_S
            if shot := tf.shot and now - self._last_shot >= shot_interval:
                self._last_shot = now
            tf = replace(tf, hold=False, shot=shot)
        self._running = not hold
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
        losing = bool(hurting.burning(self))  # it hurt before this step: she wants out (AI-501)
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
            if (hazard := danger.travel_hazard(previous, self.cur)) and not (losing and hazard == "hp_drop"):
                reason = hazard
                break
            if not losing and danger.travel_hazard(before, self.cur) == "hp_drop":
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
        PlaySession._remember_turn(self, rec)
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
        if player_dead(obs) and obs.get("hp") != 0:
            # AI-285: a dead player can still read full health (DeepSeek v15cg/v15ch read 138 while
            # lying dead), so every `hp <= 0` death check missed it. Keep the raw value for audits.
            obs["hp_raw"] = obs.get("hp")
            obs["hp"] = 0.0
        b = obs.get("body")
        if not isinstance(b, dict) or not isinstance(b.get("breath"), (int, float)):
            return
        br = float(b["breath"])
        if b.get("in_water") == 0:
            # Out of water the timer sits at full, so this *is* the full value. AI-290: Haiku v17bo's full
            # breath fell from 22.9 to 19.9 (an Endurance change) and it was "underwater" for 4,800 turns.
            self.breath_max = br
        self.breath_max = max(self.breath_max, br)
        b["underwater_flag"] = b.get("underwater")
        b["underwater"] = 1 if self.breath_max > 0 and br < self.breath_max - 0.05 else 0
        b["breath_max"] = round(self.breath_max, 2)
        # With Water Breathing the air stays full. life_01_040 swam at the floor of a flooded tunnel as if she
        # were on the surface (AI-494). A swimmer with her head in the air is 100 below the water's level.
        look = getattr(getattr(self, "world", None), "water", None)
        level = look(obs.get("cell_id")) if look and b.get("swimming") == 1 else None
        if level is not None and obs.get("pos"):
            b["submerged"] = int(obs["pos"][2] < level - HEAD_UNDER)

    def step(self, tf: P.TurnFile, kind: str) -> dict[str, Any]:
        """One harness turn of an authored skill (skills.go_to); recorded with actor `skill`."""
        self._honour_control()
        self._check_wall()
        tf.pace = max(self.pace, P.HURRY) if self._in_pages() else self.pace
        if kind == "walk" and preparation.career(self):
            care.on_the_go(self, tf)
        self.execute(
            {"type": "skill_step", "kind": kind}, actor="skill", phase=self._skill_phase, turnfile=tf,
            hold=not (self._in_skill or self.flows()),
        )
        self._status()
        return self.cur

    def _in_pages(self) -> bool:
        """She clicks through her pack or a shop. The world stands still for it, and at the real clock it was
        three quarters of a session: 70 seconds for one visit to a merchant (AI-531). Not with an enemy near,
        because the clock still runs so fast for a moment after the menu closes."""
        return (self._in_skill and self.cur.get("mode") == 2 and self.cur.get("top_menu") in PAGES
                and not skills._hostiles(self.cur, skills.HOSTILE_NEAR))

    pace = 1  # real time: how fast the game's clock runs during a skill's steps (protocol.hurried)
    _in_skill = False  # real time: a skill is at the controls, so the game need not wait for the next step
    _running = False  # the game went on after the last observation
    _last_shot = 0.0
    _goals_shown: dict[str, Any] | None = None  # in the status line

    def flows(self) -> bool:
        """rt-play: the game runs on after every turn, also while a model chooses. A new game stands still
        until she has entered the world (the shim's own rule)."""
        return (getattr(self.opt, "decision_mode", "") == "rt-play" and bool(self.opt.real_time)
                and getattr(self, "_entered_world", True))

    def stand_still(self, *, paused: bool = False) -> None:
        """Real time: stop the game for the model to look and choose. Nothing to do when it stands, and in
        rt-play only when a person has paused the session."""
        if paused:
            self._flush_turn_writer()
        if self._running and (paused or not self.flows()):
            self.execute({"type": "wait", "ms": 1000.0 / P.SHIM_FPS}, actor="harness", phase="hold",
                         hold=True)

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
        # rt_life_35 was saved in the middle of a jump, and had landed 106 units below.
        falls = bool(pos) and math.dist(pos[:2], ess.pc_pos[:2]) <= FIRST_POS_TOLERANCE and (
            0.0 < ess.pc_pos[2] - pos[2] <= FIRST_FALL)
        ok = cell_ok and dist is not None and (dist <= FIRST_POS_TOLERANCE or falls)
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

    _handover_from: int | None = None  # asked to hand the game over: at the first save after so many
    handed_over = False

    def _control(self) -> str | None:
        """The standing command from control.jsonl (`vibqa play pause|resume|stop` append lines): reads only
        complete lines past the last offset. A read error changes nothing (a paused session stays paused);
        `stop` is final. `handover` ends the session at its next save, and the career goes on from there."""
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
                if cmd == "handover" and self._handover_from is None:
                    self._handover_from = len(self.nodes)
                elif cmd in ("pause", "stop"):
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
        if self._handover_from is not None and any(
                n.get("node_id") and not n.get("error") for n in self.nodes[self._handover_from:]):
            self.handed_over = True
            if invalidate := getattr(getattr(self, "_situation_ctrl", None), "invalidate_planning", None):
                invalidate("handover")
            raise SessionEnd("stopped", "saved, and handed over to newer code")
        if cmd == "pause":
            self.stand_still(paused=True)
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
        if P.situational(self):
            out = [P.told(row) for row in out]
        return out

    def _kvatch_too_early(self, query: str) -> dict | None:
        """Refuse fast travel to Kvatch before a self-directed level goal is met (AI-251 v15d went at
        level 3 because the goal begins "Prepare to advance the main story at Kvatch")."""
        need = (self.goal.get("success") or {}).get("reach_level")
        level = (getattr(self, "saved_stats", None) or {}).get("level")
        if (
            not self.goal.get("self_directed") or type(need) is not int or "kvatch" not in query.casefold()
            or (type(level) is int and level >= need)
        ):
            return None
        return {
            "outcome": "refused", "frames": 0, "steps": 0,
            "hint": f"Kvatch comes after this goal: reach a saved level {need} first. "
                    "Choose training, work or gathering elsewhere.",
        }

    # The Bloodworks "Door to Arena" that starts an accepted match (AI-251 v15g died after it), and
    # the pit's Iron Gate. A match locks the pit until one side dies.
    # v15h then kept walking back through the Bloodworks door and the spectator door, so the
    # Arena District entrances are closed to an unprepared fighter too.
    # v15m tried a third Arena door 00037872 and the Arena Entrance gate 0003787C.
    ARENA_PIT_GATES = frozenset({"00127671", "00091B7E", "00037873", "00037874", "00037872", "0003787C"})
    ARENA_FIGHT_GATES = frozenset({"00127671", "00091B7E"})  # Bloodworks "Door to Arena" and pit gate

    def _arena_pit_unready(self) -> dict | None:
        """Refuse the pit gate without an instant healing potion or at reduced health. AI-251 v15c
        died to a Pit Dog with heals refused, and v15f walked back toward a match with no potions."""
        obs = self.cur
        target = skills._target_ref(obs)
        if target not in self.ARENA_PIT_GATES:
            return None
        # AI-292: a vampire burning in the Arena District sun tried these doors for shelter five
        # times and died outside. The pit's own gates stay closed; the district doors lead indoors.
        if target not in PlaySession.ARENA_FIGHT_GATES and ((care.vampirism(obs) or {}).get("now")):
            return None
        potion =belongings.emergency_potion(obs.get("possessions") or {}, getattr(self, "magic", None))
        # Not the most she ever had: a scroll had lifted batch1_knight_216 to 645, and with 445 of 445 the
        # Bloodworks stayed shut for good.
        full, hp = care.target_hp(obs, getattr(self, "peak_hp", None) or 0), obs.get("hp")
        healthy = isinstance(hp, (int, float)) and hp >= 0.95 * full > 0
        if potion and healthy:
            return None
        need = [] if potion else ["an instant Restore Health potion"]
        need += [] if healthy else ["full health"]
        return {
            "outcome": "refused", "frames": 0, "steps": 0,
            "hint": "The Arena is closed to you for now: the pit stays locked until one side dies and "
                    "healing spells are refused with the opponent in reach. Come back only with "
                    f"{' and '.join(need)}. Until then, leave the Arena District: brew or loot "
                    "potions, or train and work elsewhere.",
        }

    FEED_SETTLE_FRAMES = 8 * P.SHIM_FPS

    def _menu_select_then_settle(self, option: int) -> dict:
        """Choose a menu option; after Feed, let the feeding animation end before the next turn.

        AI-295: DeepSeek v15ct (`20261219_071747_bd7e` t347-t356) fed on Huurwen, then pressed sneak six
        times. Each press ran 30 frames inside the feeding animation, which locks the controls, so sneaking
        stayed off and the run stalled.
        """
        view = V3.menu_of(self.cur or {}, width=self.opt.width, height=self.opt.height, clean=True) or {}
        label = next((o.get("label") for o in view.get("options") or [] if o.get("i") == option), None)
        result = skills.select_row(self, option)
        if label == "Feed" and result.get("outcome") == "clicked":
            obs = self.step(
                P.TurnFile(seq=self.seq, frames=self.FEED_SETTLE_FRAMES, stop_on_target=False, lines=[]),
                "feed_settle",
            )
            result = {**result, "frames": result.get("frames", 0) + int(obs.get("frames_run", 0)),
                      "steps": result.get("steps", 0) + 1,
                      "fed": "You fed. Your vampirism stage drops; the feeding animation has finished."}
        return result

    def _unaffordable_trainer(self, action: dict[str, Any]) -> dict | None:
        """Refuse walking to a trainer whose lesson price was already read and is above the gold carried.
        AI-251 v16n walked back to Lum gro-Baroth five times and read 190 gold against 12 each time.
        Repeating the same go_to goes ahead, for a trainer needed for something else."""
        ref = action.get("ref")
        prices = getattr(getattr(self, "progress", None), "lesson_prices", None) or {}
        quote = prices.get(ref) if action["type"] == "go_to" and ref else None
        gold = belongings.gold_count((self.cur or {}).get("possessions") or {})
        # AI-295: DeepSeek v15ct walked to sleeping Huurwen to feed, and this lesson gate refused it.
        asleep = P.rest_state(skills._find(self.cur or {}, ref) or {}).get("asleep") if quote else False
        if (
            not quote or asleep or not isinstance(gold, int)
            or opportunities.lesson_ok(self, gold, quote["cost"])
        ):
            self._trainer_refused = None
            return None
        if getattr(self, "_trainer_refused", None) == ref:
            self._trainer_refused = None
            return None
        self._trainer_refused = ref
        reserve = opportunities.lesson_reserve(self)
        result = {
            "outcome": "refused", "frames": 0, "steps": 0,
            "hint": f"You already read this trainer's {quote['skill']} lesson price: {quote['cost']} gold, "
                    f"and you carry {gold}. Lessons wait until you keep {reserve} gold after paying. "
                    "Don't walk back to check again; practice the skill by use instead. "
                    "If you need this person for something else, repeat the same go_to.",
        }
        if free := opportunities.free_practice(self, quote["skill"]):
            result["free_practice"] = free
        return result

    def _watch_retreat(self, ref: str, run: Any) -> dict:
        """Run a retreat and notice when running is not working against a pursuer that keeps pace.

        Haiku v17o (`20261218_150216_772b`) retreated with self-heal from a boar 20 times in a row.
        The boar stayed 110-250 units behind, each heal returned about 6 HP, its hits took more,
        and the player died at full magicka cost with the boar still at 82% health.
        """
        result = run(self, ref)
        now = self.cur or {}
        hp = now.get("hp")
        actor = skills._find(now, ref)
        here, there = now.get("pos"), (actor or {}).get("pos")
        close = bool(
            actor and actor.get("dead") == 0 and here and there and isinstance(hp, (int, float))
            and math.dist(here[:2], there[:2]) <= RETREAT_CLOSE
        )
        # A chase: consecutive retreats from one pursuer that stays close. Heals can win a few
        # points back between hits, so compare against the best health of the chase.
        ref0, count, best = getattr(self, "_retreat_chase", (None, 0, 0.0))
        if not close:
            self._retreat_chase = (None, 0, 0.0)
            return result
        count, best = (count + 1, max(best, hp)) if ref0 == ref else (1, hp)
        self._retreat_chase = (ref, count, best)
        if count >= RETREAT_LOSING and hp < best - 15:
            # Haiku v17s (`20261218_154446_bd7e`) followed "turn and fight" against a boar its
            # own ledger had already marked unwinnable, and died. Only suggest fighting back
            # when the fight so far does not say otherwise.
            lost = bool((getattr(self, "too_strong", None) or {}).get((actor or {}).get("base") or ref))
            _, foe = PlaySession._actor_health(now, ref)
            # Haiku v17as (`20261218_222110_f87b` t79-t86) ran from a Clannfear Runt at 41-29%
            # health six times on this advice; each heal returned less than one hit, and it died.
            # A pursuer that is badly hurt and cannot be outrun is cheaper to finish.
            finish = lost and foe is not None and foe <= RETREAT_FINISH_FOE
            fight = (
                f"It is badly hurt ({round(foe * 100)}% health) and running costs you more than "
                "finishing it. Turn and fight now with your damage spells and "
                'attack style "guarded", unless a door or guard is a few steps away.'
                if finish else
                "Do not turn and fight: this fight already went badly. Drink a healing potion if you "
                "have one and run straight for a town gate, a door, guards or deep water."
                if lost else
                "While you still have health, turn and fight it with "
                'attack style "guarded" (block raised, strike in openings), '
                "or drink a potion first. "
                "Retreat again only toward a door, guard or water that breaks the chase."
            )
            result["retreat_failing"] = {
                "retreats_in_this_chase": count, "best_hp_in_chase": round(best), "hp_now": round(hp),
                "hint": "It keeps pace, so running will not lose it, and each retreat costs more health "
                        "than the heal returns. " + fight,
            }
        return result

    @staticmethod
    def _actor_health(obs: dict, ref: str) -> tuple[dict | None, float | None]:
        actor = skills._find(obs or {}, ref)
        hp, base = (actor or {}).get("hp"), (actor or {}).get("hp_base")
        if isinstance(hp, (int, float)) and isinstance(base, (int, float)) and base > 0:
            return actor, max(0.0, min(1.0, hp / base))
        return actor, None

    def _watch_fight(self, ref: str, run: Any) -> dict:
        """Keep a ledger of each fight and say when it cannot be won at the current exchange rate.

        Haiku v17p (`20261218_150939_638e`) walked to a peaceful boar and attacked it. The first
        exchange cost 76 of 140 HP and took 10% of the boar's health. It attacked three more times
        and died with the boar at 79%. The same boar killed v17o.
        """
        hp0 = (self.cur or {}).get("hp")
        before, it0 = PlaySession._actor_health(self.cur, ref)
        self.__dict__.pop("_fight_worn", None)
        self._fight_arm = immunity.in_hand(self.cur)
        worn0 = PlaySession._worn_gear(self.cur)
        result = run()
        field_repair.struck(self, result)
        worn0 = self.__dict__.pop("_fight_worn", worn0)
        PlaySession._note_broken_gear(self, worn0, result, self.__dict__.pop("_fight_ended", None))
        # No exchange took place. Damage on the approach (e.g. Harrada in sig_p24) is not
        # evidence that this creature beat us or that its entire kind is too strong.
        PlaySession._also_beaten(self, result)
        if result.get("disconnected_above") or result.get("outcome") in (
            "unreachable", "closed_door", "door_shut", "blocked_view", "no_way", "refused",
        ):
            return result
        hp1 = (self.cur or {}).get("hp")
        actor, it1 = PlaySession._actor_health(self.cur, ref)
        if actor and actor.get("dead"):  # the game tells no health of the dead. Without it no win counted
            actor, it1 = {**actor, "hp_base": actor.get("hp_base") or (before or {}).get("hp_base")}, 0.0
        if not all(isinstance(v, (int, float)) for v in (hp0, hp1, it0, it1)) or not actor:
            return result
        if not actor.get("dead") and (
                better := PlaySession._spells_hit_harder(self, result, it0 - it1, actor.get("hp_base"))):
            result["spells_hit_harder"] = better
        ledgers = self.__dict__.setdefault("_fight_ledger", {})
        row = ledgers.setdefault(ref, {"you_lost": 0.0, "it_lost": 0.0})
        # Judge each way of fighting on its own record. Haiku v17y (`20261218_171711_2ea2` t432)
        # switched from the sword to Cold Touch as advised; the sword's losses still said "losing"
        # after its first good cast, and it went back to retreating.
        landed = [result[k] for k in ("swings", "shots", "casts") if isinstance(result.get(k), (int, float))]
        row["blows"] = row.get("blows", 0) + (sum(landed) if landed else 1)  # not told: there was one
        method = "magic" if result.get("casts") else "melee" if result.get("swings") else row.get("method")
        if method and row.get("method") and method != row["method"]:
            row.update(you_lost=0.0, it_lost=0.0)
        row["method"] = method
        row["you_lost"] += max(0.0, hp0 - hp1)
        row["it_lost"] += max(0.0, it0 - it1)
        if (actor.get("dead") or it1 <= 0) and isinstance(actor.get("hp_base"), (int, float)):
            beaten = self.__dict__.setdefault("beaten", {})
            key = actor.get("base") or ref
            name = self.name_of(ref, actor.get("base")) or "creature"
            if actor["hp_base"] >= (beaten.get(key) or {}).get("hp_base", 0):
                beaten[key] = {"name": name, "hp_base": actor["hp_base"], "you_lost": round(row["you_lost"])}
            if self.__dict__.get("too_strong", {}).pop(key, None) is not None:
                PlaySession._save_fight_memory(self, key, None)  # beaten now: forget the old loss
        if hopeless := PlaySession._regenerates(self, ref, actor, result, it0 - it1, hp1):
            result["fight_odds"] = hopeless
            return result
        if actor.get("dead") or it1 <= 0 or row["you_lost"] < 10:
            return result
        if result.get("drowned"):
            # The water killed her, and says nothing about the foe (AI-817).
            result["fight_odds"] = {"verdict": "drowned", "your_hp": round(hp1), "hint": breath.DROWNED}
            return result
        # Several were on us: each took its share. Harrow (62 health) and three guards killed Shara, and for
        # that he was "too strong" when she met him alone.
        many = max(1.0, float(result.get("foes") or 1.0))
        # Health you would still lose to finish it, if the exchanges so far are typical.
        needed = row["you_lost"] * it1 / row["it_lost"] if row["it_lost"] > 0 else math.inf
        if needed < hp1 * 0.8:
            return result
        name = self.name_of(ref, actor.get("base")) or "this creature"
        # AI-505: she had killed Flame Atronachs when one more was put down as too strong. One bad exchange
        # does not undo a kill of the same kind, a death does. The advice for this fight stands all the same.
        # And where she did not strike once, nothing was learned about it. The staff in the hand of
        # batch1_knight_039 never went off (AI-811), so it ran from every Clannfear, to its death (AI-825).
        won = (actor.get("base") or ref) in (self.__dict__.get("beaten") or {})
        if row["blows"] and (hp1 <= 0 or not won):
            too_strong = self.__dict__.setdefault("too_strong", {})
            cell = PlaySession._cell_key((self.cur or {}).get("cell_id"))
            prior = too_strong.get(actor.get("base") or ref) or {}
            too_strong[actor.get("base") or ref] = {
                "name": name, "you_lost": round(row["you_lost"] / many),
                "it_lost_pct": round(100 * row["it_lost"]), "blows": row["blows"],
                "armor": PlaySession._armor_on(self.cur),
                "cells": sorted({*prior.get("cells", ()), *([cell] if cell else [])}),
                **{k: prior[k] for k in ("regenerates", "weapon", "helped") if prior.get(k)},
                **PlaySession._now_at(self),
            }
            PlaySession._save_fight_memory(
                self, actor.get("base") or ref, too_strong[actor.get("base") or ref])
        progress = getattr(self, "progress", None)
        trapped = progress.trapped() if progress is not None and hasattr(progress, "trapped") else None
        losing = (f"You are losing this fight: you lost {round(row['you_lost'])} HP while the {name} lost "
                  f"{round(100 * row['it_lost'])}% of its health. ")
        if trapped:
            # AI-319: "break off" contradicted the trapped refusal (AI-317) and Haiku 0b3f spent its
            # last turns between the two until a Timber Wolf killed it.
            advice = ("Running has already failed, so do not run again: attack guarded, heal or drink a "
                      "potion the moment it backs off, or take a door to another area if one is close.")
        else:
            # AI-334: the list named wolves while Haiku 6c7a was losing to a Timber Wolf.
            weaker = [
                many for many, one in (("rats", "rat"), ("mudcrabs", "mudcrab"), ("wolves", "wolf"))
                if one not in str(name).lower()
            ]
            advice = ("Break off now toward a door, town gate, guards or deep water, and heal out of its "
                      f"reach. Practice on weaker creatures: {', '.join(weaker)}.")
        result["fight_odds"] = {
            "you_lost_hp": round(row["you_lost"]), "it_lost_pct": round(100 * row["it_lost"]),
            "its_health_pct": round(100 * it1), "your_hp": round(hp1),
            "verdict": "losing", **({} if row["blows"] else {"no_blow": True}),
            "hint": losing + advice,
        }
        return result

    def _also_beaten(self, result: dict) -> None:
        """Those killed in a fight with somebody else are beaten too (AI-505): the Flame Atronach that Shara
        was told to fear died so one fight later, and the warning stayed."""
        for ref in result.get("also_killed") or ():
            actor = skills._find(self.cur or {}, ref) or {}
            base, health = actor.get("base"), actor.get("hp_base")
            if not base:
                continue
            if isinstance(health, (int, float)):
                lost = round((self.__dict__.get("_fight_ledger", {}).get(ref) or {}).get("you_lost", 0.0))
                beaten = self.__dict__.setdefault("beaten", {})
                beaten.setdefault(base, {"name": self.name_of(ref, base) or "creature", "hp_base": health,
                                         "you_lost": lost})
            if self.__dict__.get("too_strong", {}).pop(base, None) is not None:
                PlaySession._save_fight_memory(self, base, None)

    REGEN_SWINGS, REGEN_NET = 3, 0.05

    def _regenerates(self, ref: str, actor: dict, result: dict, net: float, hp1: float) -> dict | None:
        """AI-349: a foe that heals back between swings as fast as it is hurt cannot be beaten with this
        weapon. Haiku e819 (`20261219_230557_e819` t71) swung 4 times at a Troll in Grayrock Cave: the
        Troll went 80 -> 76.9 after recovering 2.8, while Haiku went 54 -> 9 and then died. The trapped
        rule (AI-317) had refused every escape before that fight."""
        recovered = (result.get("exchange") or {}).get("opponent_recovered_hp")
        reach_info = result.get("reach")
        no_hits_landed = (
            isinstance(reach_info, dict)
            and "our_hits" in reach_info
            and len(reach_info.get("our_hits") or ()) < PlaySession.REGEN_SWINGS
        )
        if (
            # People drink a potion or cast, and that runs out. A bowman with 16 health drank one, and no
            # Bandit Bowman was to be fought after that (AI-772).
            actor.get("type") == "NPC_"
            or actor.get("dead") or not isinstance(recovered, (int, float)) or recovered <= 0
            or (result.get("swings") or 0) < PlaySession.REGEN_SWINGS or result.get("casts")
            or no_hits_landed
            # Three Faded Wraiths fell while Veyra was after a fourth and never got to it. The 17 swings were
            # laid to that one, and "cannot be killed" was held against every wraith in the guild hall.
            or any((skills._find(self.cur or {}, other) or {}).get("base") == actor.get("base")
                   for other in result.get("also_killed") or ())
            or result.get("outcome") in (
                "closed_door", "door_shut", "blocked_view", "no_way", "unreachable", "refused",
            )
            or net > PlaySession.REGEN_NET and result.get("outcome") != "hopeless"
        ):
            return None
        name = self.name_of(ref, actor.get("base")) if hasattr(self, "name_of") else None
        name = name or "this creature"
        key = str(ref).upper().replace("0X", "").zfill(8)
        self.__dict__.setdefault("regenerating_foes", {})[key] = name
        if base := actor.get("base"):
            # AI-350: remember it by kind for later sessions, so the trapped rule never forces it again.
            strong = self.__dict__.setdefault("too_strong", {})
            # What she fought it with, not what she holds now: the weapon falls out of the hand of the dead,
            # and batch1_knight went back to Gable the Traitor with the sword that had lost to him (AI-803).
            strong[base] = {**(strong.get(base) or {"name": name}), "regenerates": True,
                            "weapon": self.__dict__.get("_fight_arm") or immunity.in_hand(self.cur),
                            **({"helped": True} if prospects.helped(self, self.cur or {}, ref) else {}),
                            **PlaySession._now_at(self)}
            PlaySession._save_fight_memory(self, base, strong[base])
        return {
            "its_health_pct": round(100 * (actor.get("hp") or 0) / actor["hp_base"])
            if isinstance(actor.get("hp_base"), (int, float)) and actor["hp_base"] else None,
            "your_hp": round(hp1), "it_recovered_hp": round(recovered, 1),
            "verdict": "hopeless",
            "hint": (f"Hopeless with this weapon: the {name} heals back between your swings about as "
                     f"fast as you hurt it ({result.get('swings')} swings, it lost only "
                     f"{max(0.0, 100 * net):.0f}% net). Stop swinging. Leave now: retreat toward the "
                     "way you came in or a door, and heal out of reach. Come back with fire, a spell "
                     "with the magicka to cast it, or a much stronger weapon. Running from it is allowed."),
        }

    DAMAGE_CODES = {"FIDG": "fire", "FRDG": "frost", "SHDG": "shock", "DGHE": "damage health"}

    def _spells_hit_harder(self, result: dict, lost_frac: float, hp_base: Any) -> dict | None:
        """Compare measured sword damage per swing with the damage spells the player knows.

        Haiku v17w (`20261218_165156_0854`) fought a 60-health Timber Wolf with style guarded for
        about 3 HP per swing, losing 66 HP for 10% of the wolf. It knew Cold Touch (15 frost) and
        Shocking Touch (10 shock) and never cast them: guarded was sword only then. Guarded now
        casts too, so this fires only when a fight was all sword (no magicka, or style melee).
        """
        swings = result.get("swings")
        if not (
            isinstance(swings, int) and swings > 0 and not result.get("casts")
            and isinstance(hp_base, (int, float)) and hp_base > 0 and lost_frac > 0
        ):
            return None
        per_swing = lost_frac * hp_base / swings
        book = ((self.cur or {}).get("possessions") or {}).get("spells") or ()
        magic_book = getattr(self, "magic", None)
        best = None
        for row in book:
            fid = P.fmt_id(P.parse_hex_id(row.get("id")))
            spell = (magic_book.describe(fid) or {}) if magic_book and fid else {}
            if spell.get("kind") != "spell" or not spell.get("name"):
                continue
            dmg = sum(
                e.get("magnitude") or 0 for e in spell.get("effects") or ()
                if e.get("code") in PlaySession.DAMAGE_CODES and e.get("range") in ("touch", "target")
            )
            if dmg >= 2 * per_swing and (best is None or dmg > best[1]):
                best = (spell["name"], dmg)
        if not best:
            return None
        return {
            "sword_per_swing": round(per_swing, 1), "spell": best[0], "spell_damage": best[1],
            "hint": f"Your sword did about {per_swing:.0f} damage per swing; "
                    f"{best[0]} does {best[1]} per cast. "
                    'Attack with style "guarded" (shield up between casts) or "auto" to cast your '
                    "damage spells while magicka lasts, and keep the sword for when it runs out.",
        }

    FIGHT_MEMORY = os.environ.get("VIBQA_FIGHT_MEMORY", "fight_memory.json")  # one file for each character
    FIGHT_MEMORY_LEVELS = 3  # a verdict stops applying this many levels after it was made

    def _fight_memory_file(self) -> tuple[Path, str] | None:
        # Lab trials share an external driver identity. A loss in one arm must not make
        # the other arm refuse its target, or change the memory of ordinary play.
        if getattr(getattr(self, "opt", None), "lab", False):
            return None
        cfg, driver = getattr(self, "cfg", None), getattr(self, "driver", None)
        if cfg is None or driver is None:
            return None
        return sessions_root(cfg) / PlaySession.FIGHT_MEMORY, f"{driver.name}/{getattr(driver, 'model', '')}"

    def _now_at(self) -> dict[str, int]:
        """A verdict holds from the level at which it was made. Gable the Traitor beat batch1_knight at level
        5. At 13 he did so again, the entry still said 5, and the next session forgot him at once. It fought
        him with 124 health and died (AI-802)."""
        level = bestiary.level_of(self) or getattr(self, "initial_level", None)
        return {"level": level} if isinstance(level, int) else {}

    def _save_fight_memory(self, base: str, entry: dict | None) -> None:
        """Remember a lost fight for later sessions of the same driver and model, as a player
        remembers what killed them after reloading. Each agent learns only from its own fights.

        Weatherleah's ogres killed Haiku and DeepSeek about four times in sibling branches. Each
        restart from a node before the first loss walked back in with no memory of them.
        """
        where = PlaySession._fight_memory_file(self)
        if not where:
            return
        path, key = where
        try:
            data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        except (OSError, ValueError):
            data = {}
        level = getattr(self, "initial_level", None)
        if entry is None:
            if base not in data.get(key, {}):
                return
            data[key].pop(base)
        else:
            old = data.setdefault(key, {}).get(base) or {}
            data[key][base] = {**entry, "level": entry.get("level", old.get("level", level)),
                               "session": old.get("session") or getattr(self, "id", None)}
        tmp = path.with_suffix(".tmp")
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
            tmp.replace(path)
        except OSError:
            pass

    def _load_fight_memory(self) -> None:
        where = PlaySession._fight_memory_file(self)
        if not where or not where[0].exists():
            return
        path, key = where
        try:
            remembered = (json.loads(path.read_text(encoding="utf-8")) or {}).get(key) or {}
        except (OSError, ValueError):
            return
        level = getattr(self, "initial_level", None)
        strong = self.__dict__.setdefault("too_strong", {})
        for raw_base, entry in remembered.items():
            base = P.fmt_id(P.parse_hex_id(raw_base)) or raw_base  # AI-321: older files hold both forms
            then = entry.get("level")
            known = isinstance(level, int) and isinstance(then, int)
            if known and level >= then + PlaySession.FIGHT_MEMORY_LEVELS:
                continue
            if not (entry.get("it_lost_pct", 1) or entry.get("blows") or entry.get("regenerates")):
                continue  # from before AI-825: perhaps she never struck it
            keep = ("name", "you_lost", "it_lost_pct", "blows", "cells", "level", "regenerates", "weapon",
                    "armor", "helped")
            row = {k: entry[k] for k in keep if k in entry}
            if row.get("regenerates"):
                kind_info = bestiary.kind(base, level if isinstance(level, int) else None)
                if kind_info.person or (kind_info.name and kind_info.takes_back <= 0):
                    row.pop("regenerates", None)
                    row.pop("weapon", None)
                    if "it_lost_pct" not in row and "you_lost" not in row:
                        continue
            strong.setdefault(base, row)

    @staticmethod
    def _cell_key(cell: Any) -> str | None:
        if isinstance(cell, int):
            return f"{cell:08X}"
        text = str(cell or "").upper().replace("0X", "")
        return text.zfill(8) if text else None

    DANGER_CELLS_MAX = 8
    DANGER_NEAR = 2000.0  # units from such a cell outdoors: an enemy knows no border between two of them

    def _note_danger_cell(self, base: str, cell: str | None) -> None:
        """Remember each cell where a kind that beat you was seen, so places can be flagged later."""
        entry = (getattr(self, "too_strong", None) or {}).get(base)
        if not entry or not cell or cell in entry.get("cells", ()):
            return
        entry["cells"] = [*entry.get("cells", ()), cell][-PlaySession.DANGER_CELLS_MAX:]
        PlaySession._save_fight_memory(self, base, entry)

    def _flag_dangerous_places(self, visible: dict) -> None:
        """Mark survey rows that lead into a place where a kind that beat you lives.

        Haiku v17ae (`20261218_184113_6555`) carried "Legacy Lost job at Weatherleah" in its own
        note from before its ogre deaths. It surveyed and travelled there, and only saw the
        `beat_you_before` warning with ogres 380 away. It died at t72, trapped between them and
        the farmhouse door.

        Outdoors the places close by count too. batch1_good_093 died to two Goblin Warlords. The next session
        went for the same herbs again: the nearest stood a few steps over the border of the next cell, first
        in the list and without a word (AI-879).
        """
        strong = PlaySession._still_too_strong(self)
        by_cell: dict[str, list[dict]] = {}
        for entry in strong.values():
            for cell in entry.get("cells", ()):
                by_cell.setdefault(cell, []).append(entry)
        if not by_cell:
            return
        # AI-320: a door into such a place carries the warning too. DeepSeek b8e0 took Fort Strand's
        # door to shelter from the sun (t12) and died to its Marauders, which had killed it twice.
        world = getattr(self, "world", None)
        doors = [*(visible.get("nearby") or ()), visible.get("target")]
        rows = [(r, r.get("cell")) for r in visible.get("survey") or () if isinstance(r, dict)]
        if world is not None and hasattr(world, "door_destination"):
            # A surveyed door row has its ref but no cell (DeepSeek f3d7 t296: Fort Strand's door).
            doors += [r for r, cell in rows if not cell and r.get("ref")]
            for item in doors:
                if isinstance(item, dict) and item.get("type") in ("DOOR", None) and item.get("ref"):
                    ref = str(item["ref"]).upper().replace("0X", "").zfill(8)
                    if dest := world.door_destination(ref):
                        rows.append((item, dest))
        beside = getattr(world, "beside", None)
        for row, cell in rows:
            found = by_cell.get(PlaySession._cell_key(cell) or "") or [
                entry for there, entries in by_cell.items() for entry in entries
                if beside and row.get("cell") == cell and row.get("pos")
                and beside(cell, row["pos"], there, PlaySession.DANGER_NEAR)]
            if not found:
                continue
            worst = max(found, key=lambda e: e.get("you_lost", 0))
            row["danger"] = (
                f"{worst['name']}s beat you here before (one {PlaySession._how_it_went(worst)}). Pick "
                "another job or place until you are much stronger."
            )

    ROAD_WALK_RUN = 6

    @staticmethod
    def _road_walk_nudge(turns: list, visible: dict) -> dict | None:
        """Many short forward walks in a row with no foe around: say travel covers the road better.

        Haiku v17z (`20261218_172709_3d6f` t139-t150) spent one model turn per 3 seconds of road,
        over 100 turns with no fight, looking for foes to practice on.
        """
        if visible.get("mode") != "game" or any(
            h.get("hostile") and not h.get("dead") for h in visible.get("nearby") or ()
        ):
            return None
        run = 0
        for row in reversed(turns):
            if row.get("actor") != "model":
                continue
            action = row.get("action") or {}
            if action.get("type") == "move" and action.get("dir") == "forward":
                run += 1
            else:
                break
        if run < PlaySession.ROAD_WALK_RUN:
            return None
        return {
            "forward_moves_in_a_row": run,
            "hint": "Each move covers only a few seconds of road. To find foes on the road, use travel "
                    "toward a town or site instead: it follows the road on foot and stops when a hostile "
                    "comes near.",
        }

    def _compare_to_beaten(self, visible: dict, obs: dict) -> None:
        """Mark hostiles much tougher than anything beaten this session, before the model engages.

        DeepSeek v15aq (`20261218_160217_8aed`) had beaten wolves (20 health) and took on an Ogre
        Groundling (60). It lost 34 HP for 19% of the ogre, two more joined, and it died. The model
        only saw `health_pct`, so a 60-health ogre at 100% looked the same as a wolf at 100%.
        """
        PlaySession._mark_summons(self, visible, obs)
        beaten = getattr(self, "beaten", None) or {}
        strong = PlaySession._still_too_strong(self)
        if not beaten and not strong:
            return
        best = max(beaten.values(), key=lambda b: b["hp_base"]) if beaten else None
        raw = {str(e.get("ref", "")).upper().replace("0X", ""): e for e in obs.get("nearby") or ()}
        for item in visible.get("nearby") or ():
            if not item.get("hostile") or item.get("dead"):
                continue
            e = raw.get(str(item.get("ref", "")).upper().replace("0X", ""))
            base = P.fmt_id(P.parse_hex_id((e or {}).get("base")))  # AI-321: one key form
            if base and (seen := strong.get(base)):
                PlaySession._note_danger_cell(self, base, PlaySession._cell_key(obs.get("cell_id")))
                item["beat_you_before"] = (
                    f"A {seen['name']} like this one {PlaySession._how_it_went(seen)}. Keep your distance "
                    "and leave the area; "
                    "fight only if cornered, at full health, with a way to heal."
                )
            if best is None:
                continue
            hb = (e or {}).get("hp_base")
            if not isinstance(hb, (int, float)) or hb < 1.5 * best["hp_base"]:
                continue
            item["tougher_than_beaten"] = (
                f"About {hb / best['hp_base']:.1f}x the health of the toughest foe you beat this session "
                f"({best['name']}, which cost you {best['you_lost']} HP). Expect a long fight; avoid it "
                "unless you are at full health with a way to heal, "
                "and break off if the first exchange goes badly."
            )

    def _mark_summons(self, visible: dict, obs: dict) -> None:
        """AI-361 sig_c49/c31: a Caitiff's Clannfear killed both runs that met one, 32-36 s after it was cast;
        it vanishes at 45 s, and with its caster. Say so, so the model can wait it out or go for the caster.
        On with the duel's wait (VIBQA_DUEL_SUMMON_WAIT=1)."""
        if os.environ.get("VIBQA_DUEL_SUMMON_WAIT", "0") != "1":
            return
        raw ={str(e.get("ref", "")).upper().replace("0X", ""): e for e in obs.get("nearby") or ()}
        for item in visible.get("nearby") or ():
            if not item.get("hostile") or item.get("dead"):
                continue
            e = raw.get(str(item.get("ref", "")).upper().replace("0X", ""))
            left = navguide.summon_left(self, obs, e) if e else None
            if left is None:
                continue
            item["summoned"] = (
                f"A summoned creature: it vanishes in about {round(left)} s, or at once if its caster dies. "
                "If it is stronger than you, keep away from it (out of its sight, or back through a door) "
                "until then rather than fighting it."
            )

    @staticmethod
    def _worn_gear(obs: dict | None) -> set[str]:
        items = ((obs or {}).get("possessions") or {}).get("items") or ()
        return {
            str(i.get("id")) for i in items
            if i.get("equipped") is True and P.FORM_TYPES.get(i.get("ft")) in ("ARMO", "WEAP")
        }

    def _note_broken_gear(self, worn_before: set[str], result: dict, after: dict | None = None) -> None:
        """Gear at 0% condition falls off on its own. Say so, or the model keeps relying on it.

        Haiku v17r (`20261218_153832_0ffc` t288) blocked a boar five times. Its Fur Shield (75
        condition) broke and unequipped during a block. The next session blocked with a bare
        sword and died to the same boar. Nothing ever told the model the shield was gone.
        """
        items = ((after or getattr(self, "cur", None) or {}).get("possessions") or {}).get("items") or ()
        carried = {str(i.get("id")): i for i in items}
        arm = immunity.in_hand({"possessions": {"items": items}})
        staff = arm in (getattr(self, "staffs", None) or {})  # that took the place of the blade (AI-900)
        dropped = [
            key for key in worn_before
            if key in carried and carried[key].get("equipped") is False
            and (carried[key].get("health") == 0 or (
                carried[key].get("health") is None
                and (not hasattr(self, "broken_items") or key in self.broken_items)))
            and not (staff and P.FORM_TYPES.get(carried[key].get("ft")) == "WEAP")
        ]
        if not dropped:
            return
        gear = getattr(getattr(self, "training", None), "durability", {}) or {}
        broken = self.__dict__.setdefault("broken_gear", {})
        for key in dropped:
            broken[key] = (gear.get(key) or (None, f"item {key}"))[1]
        result["gear_broke"] = PlaySession._broken_note(broken)

    @staticmethod
    def _broken_note(broken: dict[str, str]) -> dict:
        names = sorted(broken.values())
        return {
            "items": names,
            "hint": f"{', '.join(names)} came off in the fight: gear at 0% condition breaks and stops "
                    "protecting you. A broken shield no longer blocks. Pay a smith to repair it "
                    "(Repair in their dialogue), then equip it again. Until then, avoid fights that "
                    "need it.",
        }

    def _broken_gear_reminder(self, obs: dict) -> dict | None:
        """Keep the note until the item is worn again or gone."""
        broken = getattr(self, "broken_gear", None)
        if not broken:
            return None
        items = ((obs or {}).get("possessions") or {}).get("items") or ()
        if not items:
            return None
        carried = {str(i.get("id")): i for i in items}
        for key in list(broken):
            if key not in carried or carried[key].get("equipped") is True:
                del broken[key]
        return PlaySession._broken_note(broken) if broken else None

    ARMOR_BACK = 3  # so many more pieces on than in a lost fight make it another fight

    @staticmethod
    def _armor_on(obs: dict | None) -> int:
        return sum(1 for i in ((obs or {}).get("possessions") or {}).get("items") or ()
                   if i.get("equipped") is True and P.FORM_TYPES.get(i.get("ft")) == "ARMO")

    BEATING = 0.25  # a lost exchange says something from this share of her full health on

    def _still_too_strong(self) -> dict[str, dict]:
        """The lost fights that still say something. Shara fought the Mythic Dawn in a robe, bare-handed: that
        is no reason to fear one of them with her steel on (AI-401). Nor is a scratch: 52 of 219 health lost
        to a Flame Atronach sent her back out of the Bruma Gate when she had 277 (AI-505)."""
        on = PlaySession._armor_on(getattr(self, "cur", None))
        full = ((getattr(self, "cur", None) or {}).get("possessions") or {}).get("max_hp")
        scratch = PlaySession.BEATING * full if isinstance(full, (int, float)) else 0.0
        return {base: seen for base, seen in (getattr(self, "too_strong", None) or {}).items()
                if not (seen.get("regenerates") and prospects.cured(self, base))
                and ("armor" not in seen or on < seen["armor"] + PlaySession.ARMOR_BACK)
                and (seen.get("regenerates") or seen.get("you_lost", scratch) >= scratch)}

    @staticmethod
    def _how_it_went(seen: dict[str, Any]) -> str:
        """One that healed too fast has no numbers with it. batch1_neutral saw the door to such a place, and
        four sessions ended with an error (AI-772)."""
        if "you_lost" not in seen or "it_lost_pct" not in seen:
            return "healed back as fast as you could hurt it"
        return f"took {seen['you_lost']} HP from you while losing only {seen['it_lost_pct']}% of its health"

    def _too_many(self, actor: dict[str, Any], strong: dict[str, dict]) -> dict | None:
        """Refuse a first blow that brings more of them than she can stand, by what one of them cost before.

        `shara_after_038` read that the others would help Harrow, attacked him, and had five on her."""
        others, hp = keeper.friends(self, self.cur, actor), (self.cur or {}).get("hp")
        if not others or not isinstance(hp, (int, float)):
            return None
        won = getattr(self, "beaten", None) or {}
        cost = [(strong.get(r["base"]) or won.get(r["base"]) or {}).get("you_lost") for r in (actor, *others)]
        known = [c for c in cost if isinstance(c, (int, float))]
        if not known or (total := sum(known) / len(known) * len(cost)) <= 0.8 * hp:
            return None
        name = self.name_of(actor["ref"], actor["base"]) or "They"
        return {
            "outcome": "refused", "frames": 0, "steps": 0,
            "hint": f"Not attacking: {name} is not alone. {len(others)} of their friends are near, and the "
                    f"first blow brings them all. One of them cost you about {total / len(cost):.0f} health "
                    f"before, so this is {total:.0f} against your {hp:.0f}. Get them apart, get better gear "
                    "first, or leave them be.",
        }

    def _known_too_strong(self, ref: str) -> dict | None:
        """Refuse starting a fight with a creature of a kind that already proved too strong this session."""
        actor = skills._find(self.cur or {}, ref)
        if not actor or actor.get("hostile") == 1:
            return None  # defending yourself is always allowed
        strong = PlaySession._still_too_strong(self)
        if refusal := PlaySession._too_many(self, actor, strong):
            return refusal
        seen = strong.get(actor.get("base") or ref)
        if not seen:
            return None
        # Judge the health it has left: a nearly dead one of a strong kind is worth finishing.
        # Haiku v17t (`20261218_155507_5a55`) finished a 19% boar for 83 HP once it turned hostile.
        _, left = PlaySession._actor_health(self.cur, ref)
        hp = (self.cur or {}).get("hp")
        if left is not None and isinstance(hp, (int, float)) and seen.get("it_lost_pct"):
            if seen["you_lost"] * (100 * left) / seen["it_lost_pct"] < 0.8 * hp:
                return None
        return {
            "outcome": "refused", "frames": 0, "steps": 0,
            "hint": f"Not attacking: a {seen['name']} {PlaySession._how_it_went(seen)}. It is too strong for "
                    "you now. "
                    "Leave it be and look for weaker creatures to practice on.",
        }

    def _unrepairable_pick(self, action: dict[str, Any]) -> dict | None:
        """Refuse picking gear marked unrepairable (enchanted, below Journeyman Armorer)."""
        menu = getattr(self, "_shown_menu", None) or {}
        pick = next((o for o in menu.get("options") or () if o.get("i") == action.get("option")), {})
        if pick.get("repairable") is False:
            return {"outcome": "refused", "frames": 0, "steps": 0, "hint": pick["why"]}
        return None

    def _label_road_signs(self, visible: dict[str, Any]) -> None:
        """Name a road sign's arm as a sign in `target` and `nearby`, not as the town it points to.

        AI-275 relabelled survey hits only. Haiku v17aq (`20261218_214615_eac6`) still saw the arms
        `Cheydinhal`, `Bruma` and `Chorrol` 72 units away in `nearby` and kept walking back to them.
        """
        signs = self.__dict__.setdefault("_signpost_refs", set())
        cur = getattr(self, "cur", None) or {}
        raw_items = [cur.get("target"), *(cur.get("nearby") or ())]
        bases = {
            P.fmt_id(P.parse_hex_id(r.get("ref"))): P.parse_hex_id(r.get("base"))
            for r in raw_items if isinstance(r, dict) and r.get("ref") and r.get("base")
        }
        for row in [visible.get("target"), *(visible.get("nearby") or ())]:
            if not isinstance(row, dict) or row.get("type") != "ACTI" or row.get("signpost"):
                continue
            norm_ref = P.fmt_id(P.parse_hex_id(row.get("ref"))) or ""
            row.update(levers.row_note(self, norm_ref, base=bases.get(norm_ref)))
            row.update(turning.note(self, norm_ref))
            name = str(row.get("name") or "")
            if vision.is_road_sign(name):
                row.update(name=f"Road sign: {name}", signpost=True,
                           note=f"A road sign pointing toward {name}, not {name} itself. Nothing to do here.")
                signs.add(str(row.get("ref") or "").upper().replace("0X", ""))

    def _mark_locked_doors(self, visible: dict[str, Any]) -> None:
        """A door she has stood at and found locked, without its key. From afar it looks like any other, and
        rt_shara_08 walked to the same one four times (AI-559)."""
        shut = combat_memory(self).keyed_doors
        for row in visible.get("nearby") or () if shut else ():
            if row.get("ref") in shut:
                key = skills.lock_hint(self, self.cur, row["ref"]) or {}
                row.update({} if key.get("carried") else {"locked": True})

    def _mark_followers(self, visible: dict[str, Any]) -> None:
        """An enemy that has come through a door after her: the next door will hardly end it (AI-873)."""
        for row in visible.get("nearby") or ():
            if row.get("hostile") and not row.get("dead") and self.pursuit.followed(self.cur, row.get("ref")):
                row["followed_her"] = True

    def _mark_other_levels(self, visible: dict[str, Any]) -> None:
        """What is on a level of this place that no known way leads to. It is no thing at hand (AI-573)."""
        if not P.is_interior(self.cur):
            return
        barred = levers.doors_off(self)
        for row in visible.get("nearby") or ():
            if row.get("type") == "DOOR" and row.get("ref") in barred:
                row["no_way"] = True
        at = {r["ref"]: r["pos"] for r in P.nearby_raw(self.cur)}
        for row in visible.get("nearby") or ():
            if row.get("type") != "DOOR" and not row.get("hostile") and levers.locked_off(
                    self, at.get(row.get("ref"))) and not reach.over_the_bars(self, row.get("ref")):
                row["no_way"] = True
        far = [r for r in visible.get("nearby") or () if (r.get("dist") or 0) > floorroute.OTHER_LEVEL]
        if not far:
            return
        for row in far:
            if ask.cut_off(self, self.cur, at.get(row.get("ref"))):
                row["no_way"] = True

    def _road_sign_target(self, action: dict[str, Any]) -> dict | None:
        """Refuse walking to or using a road sign: it only points the way."""
        ref = str(action.get("ref") or "").upper().replace("0X", "")
        if action.get("type") == "activate":
            ref = str(skills._target_ref(self.cur or {}) or "").upper().replace("0X", "")
        if not ref or ref not in (self.__dict__.get("_signpost_refs") or ()):
            return None
        return {
            "outcome": "refused", "frames": 0, "steps": 0,
            "hint": "That is a road sign, not a town: it only points the way. To go to the town, "
                    "survey 'path to <town>' and travel to the town's door or gate.",
        }

    def _finish_instead(self, action: dict[str, Any]) -> dict | None:
        """Refuse running from a close hostile that is nearly dead.

        Haiku v17ba (`20261218_234505_594b` t709) ran from an Imp at 11% health with 7 HP left.
        Imps cast at range, so the retreat could not break contact, and the Imp killed it.
        """
        if not getattr(self, "new_game", False):
            return None
        ent = skills._find(self.cur or {}, action.get("ref") or "")
        here, there = (self.cur or {}).get("pos"), (ent or {}).get("pos")
        if (
            not ent or ent.get("hostile") != 1 or not skills._nearly_dead(ent) or not here or not there
            or not skills.can_finish(self.cur or {})
            or math.dist(here[:2], there[:2]) > RETREAT_CLOSE
        ):
            return None
        share = round(100 * ent["hp"] / ent["hp_base"])
        return {
            "outcome": "refused", "frames": 0, "steps": 0,
            "hint": f"It is nearly dead ({share}% health) and close. Running lets it recover and hit "
                    "you from behind, and casters hit at range anyway. Finish it: attack with a "
                    "damage spell if you have the magicka, else attack style \"auto\".",
        }

    ARCHER_RETREAT_FLOOR = 0.25  # of full health: above it, backing away from a lone archer is refused
    ARCHER_RETREAT_ALONE = 1500.0

    def _archer_instead(self, action: dict[str, Any]) -> dict | None:
        """Refuse backing away from a lone archer that sees us while health is not critical.

        AI-352 sig_p48 t1959-t1988: Scout 00033478 alone, in sight, our 99 of 176 HP. Three retreats
        lost 45 HP to arrows, heals stayed refused within its range, and the fight began at 56 HP.
        """
        if not getattr(self, "new_game", False):
            return None
        cur = self.cur or {}
        want = P.parse_hex_id(action.get("ref") or "")
        # The shim's own row: the engine combat fields (strat, los) are dropped by skills._find.
        ent = next((r for r in cur.get("nearby") or () if want is not None
                    and P.parse_hex_id(r.get("ref")) == want), None)
        here, there = cur.get("pos"), (ent or {}).get("pos")
        hp, top = cur.get("hp"), (cur.get("possessions") or {}).get("max_hp")
        if (
            not ent or ent.get("hostile") != 1 or ent.get("dead") or ent.get("strat") != 2
            or ent.get("los") != 1 or not here or not there
            or not isinstance(hp, (int, float)) or not isinstance(top, (int, float)) or top <= 0
            or hp < PlaySession.ARCHER_RETREAT_FLOOR * top
            or math.dist(here[:3], there[:3]) > 2 * PlaySession.ARCHER_RETREAT_ALONE
        ):
            return None
        me = P.parse_hex_id(ent.get("ref"))
        if any(P.parse_hex_id(r) != me for r in skills._hostiles(cur, PlaySession.ARCHER_RETREAT_ALONE)):
            return None
        return {
            "outcome": "refused", "frames": 0, "steps": 0,
            "hint": "It is an archer, alone, and it sees you: backing away in its sight only trades arrows "
                    "for distance, and heals stay refused within its range. Attack it: the duel runs it "
                    "down and strikes while its bow is up. Or leave its sight behind solid cover.",
        }

    BED_TRIES, BED_SLEEPER_RADIUS = 2, 110.0
    _BED_WORDS = ("bed", "bedroll", "hammock", "cot")

    def _unusable_bed(self, action: dict[str, Any]) -> dict | None:
        """Refuse a bed that already failed to open the rest menu, usually because someone sleeps in it.

        DeepSeek v15bx (`20261218_233931_0d79`) activated two Fighters Guild beds nine times at night.
        A guild member lay asleep in each one (frame t0016), so nothing opened, and the session
        stalled. The observation gave no hint that the beds were taken.
        """
        if action.get("type") != "activate" or not getattr(self, "new_game", False):
            return None
        target = (self.cur or {}).get("target") or {}
        ref = str(target.get("ref") or "").upper().replace("0X", "")
        name = str(self.name_of(target.get("ref"), target.get("base")) or "").casefold()
        if not ref or not any(word in name.split() for word in PlaySession._BED_WORDS):
            return None
        tries = 0
        for row in getattr(self, "turns", None) or []:
            before, after = row.get("before") or {}, row.get("after") or {}
            if (row.get("action") or {}).get("type") != "activate":
                continue
            then = str((before.get("target") or {}).get("ref") or "").upper().replace("0X", "")
            if then == ref and after.get("mode") == 1 and not after.get("top_menu"):
                tries += 1
        if tries < PlaySession.BED_TRIES:
            return None
        sleeper = any(
            o.get("type") == "NPC_" and not o.get("dead")
            and o.get("dist", 1e9) <= PlaySession.BED_SLEEPER_RADIUS
            for o in P.nearby_raw(self.cur or {})
        )
        return {
            "outcome": "refused", "frames": 0, "steps": 0,
            "hint": f"You used this bed {tries} times and no rest menu opened. "
                    + ("Someone is lying in it: an occupied bed cannot be used. " if sleeper else
                       "It is occupied or cannot be used. ")
                    + "Do not try it again. Find a bed nobody is in (survey 'bed' and pick another), "
                      "rent a room at an inn, or wait (or keep busy) until morning when sleepers get up.",
        }

    ENEMIES_NEAR_TEXT = "cannot sleep with enemies nearby"

    def _bed_blocked_by_foes(self, action: dict[str, Any]) -> dict | None:
        """AI-339: refuse a bed again while the foes that stopped the last sleep are alive.

        DeepSeek `20261219_203034_35ac` (Grayrock Cave, t16-t26) activated a bedroll five times; each time
        the game said "You cannot sleep with enemies nearby" (a Rat at 4 HP and an Imp, about 2,000
        units off in the cave). It dismissed the message and tried again until the run stalled.
        """
        if action.get("type") != "activate" or not getattr(self, "new_game", False):
            return None
        rows = getattr(self, "turns", None) or []
        last = next((r for r in reversed(rows) if (r.get("action") or {}).get("type") == "activate"), None)
        menu = ((last or {}).get("model_obs_after") or {}).get("menu") or {}
        if not any(PlaySession.ENEMIES_NEAR_TEXT in str(t).casefold() for t in menu.get("text") or ()):
            return None
        cur = self.cur or {}
        bed = str((((last or {}).get("before") or {}).get("target") or {}).get("ref") or "")
        now = str((cur.get("target") or {}).get("ref") or "")
        if not bed or now.upper().replace("0X", "") != bed.upper().replace("0X", ""):
            return None
        near = foes.blockers(self, cur, waiting=True) or [
            r for r in cur.get("nearby") or ()
            if isinstance(r, dict) and r.get("hostile") == 1 and not r.get("dead") and r.get("hp") != 0
        ]
        if not near:
            # AI-342: DeepSeek 2134 (Grayrock Cave, t8-t14) saw no live hostile nearby but the game kept
            # refusing the same bedroll. The enemy it counts is out of the agent's sight; a third try fails.
            refusals = 0
            for r in rows[-12:]:
                if (r.get("action") or {}).get("type") != "activate":
                    continue
                said = ((r.get("model_obs_after") or {}).get("menu") or {}).get("text") or ()
                aimed = str((((r.get("before") or {}).get("target")) or {}).get("ref") or "")
                if (aimed.upper().replace("0X", "") == bed.upper().replace("0X", "")
                        and any(PlaySession.ENEMIES_NEAR_TEXT in str(t).casefold() for t in said)):
                    refusals += 1
            if refusals < 2:
                return None
            return {
                "outcome": "refused", "frames": 0, "steps": 0,
                "hint": f"The game has refused this bed {refusals} times with \"You cannot sleep with "
                        "enemies nearby\", although no living enemy is in sight: one is somewhere in this "
                        "area, out of view. Using the bed again gives the same message. Survey 'enemy' and "
                        "kill it, or leave this area and sleep in another bed (an inn, or a bed in a cleared "
                        "place).",
            }
        named = ", ".join(
            f"{self.name_of(r.get('ref'), r.get('base')) or 'a hostile'} "
            f"({str(r.get('ref') or '').upper().replace('0X', '')})"
            for r in near[:4]
        )
        return {
            "outcome": "refused", "frames": 0, "steps": 0,
            "hint": f"The game will not let you sleep while enemies are in this area: {named}. Using the "
                    "bed again gives the same message. Kill them first (attack, or survey 'enemy' to find "
                    "them), then come back and sleep; or rest somewhere with no enemies.",
        }

    SHELTER_DOORS = 3

    def _nearest_shelter(self, obs: dict) -> list[dict]:
        """AI-327: the nearest doors into interiors, for a vampire outdoors near dawn. DeepSeek f3d7
        (t322-t339) stood 1,221 units from Fort Strand's door at 3:53 and walked about 11,500 units to
        Anvil to get "inside a building" before sunrise. A place that beat you is still shelter, and it
        may be the place the agent came to clear, so it stays on the list with a caution."""
        world = getattr(self, "world", None)
        if world is None or not hasattr(world, "exits") or not obs.get("pos"):
            return []
        try:
            doors = world.exits(obs.get("cell_id"), obs["pos"], None, 12)
        except (AttributeError, KeyError, TypeError, ValueError):
            return []
        strong = PlaySession._still_too_strong(self)
        danger = {c for e in strong.values() for c in e.get("cells", ())}
        out = []
        for door in doors:
            dest = world.door_destination(door.get("ref") or "")
            if not dest or world.area_kind(dest) != "interior" or not door.get("pos"):
                continue
            row = {"name": door.get("name"), "ref": door.get("ref"),
                   "leads_to": world.place(dest) or dest,
                   "dist": round(math.dist(obs["pos"][:2], door["pos"][:2]))}
            if PlaySession._cell_key(dest) in danger:
                # Still shelter, and maybe the very place it came to clear (the user, on DeepSeek f3d7).
                row["caution"] = (
                    "Foes that beat you before are inside, but it is shelter all the same. If you came to "
                    "clear it, go in and fight by day: at full health, guarded, one foe at a time, potions "
                    "ready, and fall back to the door if it goes badly."
                )
            out.append(row)
        out.sort(key=lambda r: r["dist"])
        return out[:PlaySession.SHELTER_DOORS]

    def _sun_wait(self, action: dict[str, Any]) -> dict | None:
        """Refuse an outdoor wait that a vampire would spend partly in daylight (AI-285)."""
        if action.get("type") != "set_hours" or not getattr(self, "new_game", False):
            return None
        cur = self.cur or {}
        hours, hour = action.get("hours"), cur.get("game_hour")
        if not care.vampirism(cur) or P.is_interior(cur) is not False:
            return None
        if not isinstance(hours, (int, float)) or not isinstance(hour, (int, float)):
            return None
        if not any(care.daylight(hour + h / 4) for h in range(int(hours * 4) + 1)):
            return None
        return {
            "outcome": "refused", "frames": 0, "steps": 0,
            "hint": "You are a vampire and outdoors: waiting here would run into daylight, and the sun "
                    "would burn you, maybe to death. Go inside a building (an inn, shop or guild hall) "
                    "and wait there, or wait only until before 5:30.",
        }

    # AI-292: DeepSeek v15cq fast travelled Anvil to the Imperial City Arena, about 191,000 units,
    # and the clock went from 1:30 to 8:31. Use a lower rate so the estimate errs long.
    FAST_TRAVEL_UNITS_PER_HOUR = 25000.0
    FAST_TRAVEL_UNKNOWN_HOURS = 12.0

    def _sun_travel(self, action: dict[str, Any]) -> dict | None:
        """Refuse a vampire's fast travel that would land outdoors in daylight (AI-292)."""
        if action.get("type") != "fast_travel" or not getattr(self, "new_game", False):
            return None
        cur = self.cur or {}
        hour = cur.get("game_hour")
        if not care.vampirism(cur) or not isinstance(hour, (int, float)):
            return None
        hours = self.FAST_TRAVEL_UNKNOWN_HOURS
        world = getattr(self, "world", None)
        try:
            est = world.walk_estimates(cur.get("cell_id"), cur.get("pos"), action.get("query", ""), []) \
                if world else None
        except (AttributeError, KeyError, TypeError, ValueError):
            est = None
        if est and math.isfinite(est[0]):
            hours = est[0] / self.FAST_TRAVEL_UNITS_PER_HOUR
        arrive = (hour + hours) % 24
        if not care.daylight(arrive):
            return None
        return {
            "outcome": "refused", "frames": 0, "steps": 0,
            "hint": f"You are a vampire: fast travel passes time, and you would arrive outdoors around "
                    f"{int(arrive):02d}:{int(arrive % 1 * 60):02d}, in daylight, where the sun burns you. "
                    "Go nearer on foot at night, or wait indoors until evening and travel then.",
        }

    INERT_TRIES = 3

    LOCKED_HOME_TEXT = "no one seems to be home"
    LOCKED_HOME_RETRY_HOURS = 2.0

    def _note_locked_home(self, menu: dict | None) -> None:
        """Remember a door that said it is locked with no one home, and when (AI-307)."""
        if not menu or menu.get("kind") != "message":
            return
        if not any(PlaySession.LOCKED_HOME_TEXT in str(t).casefold() for t in menu.get("text") or ()):
            return
        last = (getattr(self, "turns", None) or [{}])[-1]
        if (last.get("action") or {}).get("type") != "activate":
            return
        ref = str(((last.get("before") or {}).get("target") or {}).get("ref") or "").upper().replace("0X", "")
        if ref:
            self.__dict__.setdefault("locked_homes", {})[ref] = (self.cur or {}).get("game_hour")

    def _locked_home(self, action: dict[str, Any]) -> dict | None:
        """AI-307: Haiku v17cf (`20261219_101221_7905` t1262-t1282) activated the locked Gweden Farm
        door six times; each time the game said it was locked and no one was home, and the run stalled."""
        target = (self.cur or {}).get("target") or {}
        ref = str(target.get("ref") or "").upper().replace("0X", "")
        homes = getattr(self, "locked_homes", None) or {}
        if action.get("type") != "activate" or ref not in homes:
            return None
        then, now = homes[ref], (self.cur or {}).get("game_hour")
        if isinstance(then, (int, float)) and isinstance(now, (int, float)):
            if (now - then) % 24 >= PlaySession.LOCKED_HOME_RETRY_HOURS:
                return None
        name = target.get("name") or "this door"
        return {
            "outcome": "refused", "steps": 0, "frames": 0,
            "hint": f"{name} already said it is locked and no one is home. Trying again now gives the same "
                    "message. Check the journal for where and when to go: the people you need may be "
                    "elsewhere or come later. Wait a few hours (wait_hour with until), look around outside, "
                    "or do something else. Picking the lock of a home is trespassing.",
        }

    def _locked_exit_in_fight(self, action: dict[str, Any]) -> dict | None:
        """AI-311: Haiku v17cn (`20261219_124451_c08e` t360-t368) learned the Gweden farmhouse door
        "Needs a key" in the Siren's Deception ambush, then walked back to it four more times while three
        gang members hit it, and died. In a fight, a door already known to need a key is no escape."""
        ref = str(action.get("ref") or "").upper().replace("0X", "").zfill(8)
        obs = getattr(self, "cur", None) or {}
        known = set(getattr(self, "blocked_gates", None) or {}) | set(combat_memory(self).keyed_doors)
        if ref not in known or not skills._hostiles(obs, 1500.0):
            return None
        if (skills.lock_key(self, obs, ref) or {}).get("carried"):
            return None
        return {
            "outcome": "refused", "steps": 0, "frames": 0,
            "hint": "That door needs a key you do not carry, and enemies are close: it will not open, and "
                    "walking back to it wastes turns while they hit you. You are trapped here, so fight: "
                    "drink a healing potion if you have one, put your back to a wall or corner so only one "
                    "can reach you, block, and attack the weakest enemy first. Search a defeated enemy for "
                    "the key.",
        }

    def _destroyed_ref(self, action: dict[str, Any]) -> dict | None:
        """AI-308: Haiku v17cg/v17ch (`20261219_102530_8513`, `20261219_104003_3f79`) walked to the Anvil
        chapel altars again and again to cure a disease. Knights of the Nine's NDPilgrim desecrates that
        chapel when the tutorial ends and calls SetDestroyed on all ten altars, so the game never offers
        to activate them until the questline restores them."""
        ref = str(action.get("ref") or "").upper().replace("0X", "")
        known = PlaySession._note_destroyed(self)
        if not ref or ref not in known:
            return None
        if "altar" not in known[ref].casefold():  # the game marks a plant that has been picked, too
            return {"outcome": "refused", "steps": 0, "frames": 0,
                    "hint": f"{known[ref]} is used up: the game offers nothing there any more."}
        return {
            "outcome": "refused", "steps": 0, "frames": 0,
            "hint": f"{known[ref]} is destroyed (desecrated): the game will not let anyone use it. "
                    + PlaySession.DESECRATED_ALTARS,
        }

    DESECRATED_ALTARS = (
        "Destroyed altars belong to a desecrated chapel: the Anvil Chapel of Dibella (and later in the "
        "Knights of the Nine quests the Bravil chapel) has every altar destroyed, the main Altar of the Nine "
        "included, so there is no cure or blessing anywhere in it until those quests restore it. Its "
        "priests were killed in that attack: waiting there for them does not bring them back. "
        "To cure a disease instead: buy a Cure Disease spell (survey \"spell merchant cure disease\"), "
        "or a Cure Disease potion if a potion merchant's Barter list shows one, "
        "or travel to another town's chapel and activate its main altar, "
        "for example the Great Chapel of Julianos in Skingrad or the Great Chapel of Stendarr in Chorrol."
    )

    def _cure_spell_note(self, query: str, hits: list[dict[str, Any]]) -> str | None:
        """AI-310: Haiku v17cl found Cure Disease sellers, but the spell needs Restoration 75 to cast."""
        if "cure disease" not in query.casefold():
            return None
        needs = [
            spell["base_min_skill"] for hit in hits for spell in hit.get("possible_spells") or []
            if "cure disease" in spell.get("name", "").casefold()
            and isinstance(spell.get("base_min_skill"), int)
        ]
        rank = ((getattr(self, "saved_stats", None) or {}).get("skills") or {}).get("Restoration")
        if not needs or not isinstance(rank, int) or rank >= min(needs):
            return None
        return (
            f"Casting Cure Disease needs Restoration {min(needs)}; yours is {rank} (last save), so a bought "
            "copy would not cast. " + (care.other_cure(self) if care.turned_away(self) else
            "Cure at another town's chapel instead: activate its main altar (free), for "
            "example the Great Chapel of Julianos in Skingrad. A Cure Disease potion also works if a Barter "
            "list shows one.")
        )

    def _note_destroyed(self) -> dict[str, str]:
        """Destroyed references seen this session (ref -> name). AI-308: Haiku v17ci came back to the
        Anvil chapel 280 turns after a refusal and tried the same altar, so the knowledge outlives the
        cell and marks `survey` hits from anywhere."""
        known = self.__dict__.setdefault("destroyed_refs", {})
        for row in P.nearby_raw(self.cur or {}):
            if row.get("destroyed"):
                known[row["ref"]] = self.name_of(row["ref"], row["base"]) or "That object"
        return known

    def _mark_destroyed(self, hits: list[dict[str, Any]]) -> bool:
        """Mark what is destroyed among the hits. True when there is an altar with them or around her:
        onward_try_003 read of ruined chapels in every cave in which it had picked a mushroom."""
        known = PlaySession._note_destroyed(self)
        seen = {r["ref"] for r in P.nearby_raw(self.cur or {}) if r.get("destroyed")}
        for hit in hits:
            if (ref := str(hit.get("ref") or "").upper().replace("0X", "")) in known:
                hit["destroyed"] = True
                seen.add(ref)
        return any("altar" in known[ref].casefold() for ref in seen)

    def _inert_activation(self, action: dict[str, Any]) -> dict | None:
        """Refuse activating a target that already opened nothing, changed nothing, and stayed put.

        AI-284: Haiku v17bf (`20261219_014722_fd11` t2578-t2597) activated Brenus Astis' Journal in
        Fallen Rock Cave twelve times. No book menu opened, the journal stayed on the table, and the
        driver only saw `{"action": "activate", "frames": 1}`, so it kept trying until the run stalled.
        """
        if action.get("type") != "activate" or not getattr(self, "new_game", False):
            return None

        def key(ref: Any) -> str:
            return str(ref or "").upper().replace("0X", "")

        cur = self.cur or {}
        ref = key((cur.get("target") or {}).get("ref"))
        if not ref:
            return None

        def quest_map(obs: dict[str, Any]) -> dict[str, tuple[Any, ...]] | None:
            aq = obs.get("active_quests")
            if aq is None:
                return None
            return {
                qid: (q.get("stage"), q.get("completed"), tuple(q.get("done_stages") or ()))
                for q in aq if isinstance(q, dict) and (qid := key(q.get("id")))
            }

        def hud_quest_moved(obs: dict[str, Any]) -> bool:
            return (
                any(isinstance(ln, str) and V3.quest_notice(ln) for ln in obs.get("hud_since") or ())
                or bool(V3.quest_popup(obs))
            )

        cur_quests = quest_map(cur)
        tries = 0
        for row in getattr(self, "turns", None) or []:
            before, after = row.get("before") or {}, row.get("after") or {}
            if tries and cur_quests is None and (hud_quest_moved(before) or hud_quest_moved(after)):
                tries = 0
            if (row.get("action") or {}).get("type") != "activate":
                continue
            if key((before.get("target") or {}).get("ref")) != ref:
                continue
            if (
                after.get("mode") == 1 and not after.get("top_menu")
                and key((after.get("target") or {}).get("ref")) == ref
                and after.get("cell_id") == before.get("cell_id")
            ):
                if cur_quests is not None:
                    obs_q = after if after.get("active_quests") is not None else before
                    row_quests = quest_map(obs_q)
                    if row_quests is not None:
                        if any(cur_quests[q] != row_quests[q] for q in cur_quests.keys() & row_quests.keys()):
                            continue  # a quest moved on since this try: allow trying again
                        if obs_q.get("active_quests_complete") and (cur_quests.keys() - row_quests.keys()):
                            continue  # a new quest started since this try
                tries += 1
            else:
                tries = 0  # it worked at least once since: count only the failures after that
        if tries and cur_quests is None and hud_quest_moved(cur):
            tries = 0
        target = cur.get("target") or {}
        name = (
            self.name_of(target.get("ref"), target.get("base"))
            or self.name_of(key(target.get("ref")) or None, key(target.get("base")) or None)
            or target.get("name") or "the target"
        )
        body = (self.cur or {}).get("body") or {}
        swimming = body.get("swimming") == 1 or body.get("underwater") == 1
        if tries and swimming and target.get("form_type") != 24:
            # Only real swimming: AI-284's cave floor is shallow water (in_water 1, swimming 0), and
            # telling a wading agent to leave the water sent Haiku v17bh into a wall.
            return {
                "outcome": "refused", "frames": 0, "steps": 0,
                "hint": f"You are swimming, and {name} did not respond from the water. Get out first: go to "
                        "dry ground next to it (survey for a shore, ledge or path), or jump at a low edge, "
                        "then stand by it and activate.",
            }
        if tries < PlaySession.INERT_TRIES:
            return None
        if tries >= 2 * PlaySession.INERT_TRIES:
            # AI-284: Haiku v17bn went on edging toward the Fallen Rock Cave journal for 20 more turns.
            return {
                "outcome": "refused", "frames": 0, "steps": 0,
                "hint": f"{name} has failed {tries} times. It cannot be used from here, and walking closer "
                        "will not change that. Stop now: set this task aside in a plan and do other paid "
                        "work, or ask the quest giver about it.",
            }
        return {
            "outcome": "refused", "frames": 0, "steps": 0,
            "hint": f"You activated {name} {tries} times and nothing happened: no menu opened, it is still "
                    "there and you did not move. Trying again will not help. A harvested plant stays empty "
                    "until it regrows. Otherwise something blocks it: a quest step that must come first, a "
                    "script, or a companion who must be with you. Check the "
                    "journal, talk to the quest giver or companion, or leave it and do something else.",
        }

    def _blind_activation(self, action: dict[str, Any]) -> dict | None:
        """AI-332: refuse activate with nothing, or a foe, under the crosshair.

        DeepSeek `20261219_185847_982d` (Fort Istirus, t77/t85) tried to leave through a door with two
        bandits on it. Once a bandit stood in front of the door, once nothing was targeted; each activate
        still ran 180 frames standing still, and HP went 54 to 30, then 26 to 6. It died at t90.
        """
        if action.get("type") != "activate" or not getattr(self, "new_game", False):
            return None
        cur = self.cur or {}
        if cur.get("mode") not in (1, None) or cur.get("top_menu"):
            return None
        target = cur.get("target") or {}
        ref = str(target.get("ref") or "").upper().replace("0X", "")
        if not ref and skills.seated(cur):
            return None  # it gets her up
        if not ref:
            return {
                "outcome": "refused", "frames": 0, "steps": 0,
                "hint": "Nothing is under the crosshair, so activate would only stand still. Use go_to "
                        "with the ref of what you want to use; it walks up and aims at it.",
            }
        row = next(
            (
                r for r in cur.get("nearby") or ()
                if isinstance(r, dict) and str(r.get("ref") or "").upper().replace("0X", "") == ref
            ),
            None,
        )
        if not row or row.get("hostile") != 1 or row.get("dead") or row.get("hp") == 0:
            return None
        return {
            "outcome": "refused", "frames": 0, "steps": 0,
            "hint": "An enemy is under the crosshair, not what you meant to use: activate does nothing to "
                    "a foe. It stands between you and your target. Attack it, or block, heal, or evade "
                    "past it.",
        }

    AIMLESS_WINDOW, AIMLESS_MOVES = 20, 15

    def _aimless_walk(self, action: dict[str, Any]) -> dict | None:
        """Refuse forward moves after most recent turns were forward moves with no foe around.

        Haiku v17an (`20261218_210413_8e54`) spent 120 turns walking a mountain road forward, hitting a
        dead end, turning back with rejoin_path and walking it again. The `walking` hint to use travel
        was shown and ignored.
        """
        # Haiku v17ap (`20261218_212928_d095`) mixed in `back` moves and rejoin_path and kept going,
        # so steps in any direction count.
        if action.get("type", "move") != "move" or not getattr(self, "new_game", False):
            return None
        if any(h.get("hostile") == 1 and not h.get("dead") for h in P.nearby_raw(self.cur or {})):
            return None
        recent = [
            row.get("action") or {} for row in (getattr(self, "turns", None) or [])
            if row.get("actor") == "model"
        ][-PlaySession.AIMLESS_WINDOW:]
        moves = sum(a.get("type") in ("move", "rejoin_path") for a in recent)
        if moves < PlaySession.AIMLESS_MOVES:
            return None
        return {
            "outcome": "refused", "frames": 0, "steps": 0,
            "hint": f"{moves} of your last {len(recent)} actions were short walks, which go back and "
                    "forth over the same ground. Pick a destination instead: survey a town, inn or "
                    "place, then travel to it. Travel follows the road and stops when a foe comes near, "
                    "which trains Speed and Block just as well.",
        }

    CIRCLING_WINDOW, CIRCLING_WALKS, CIRCLING_RADIUS = 12, 10, 600.0
    _WALK_TYPES = ("move", "go_to", "rejoin_path")
    _ON_FOOT = frozenset({  # what nobody does from a chair
        "move", "go_to", "travel", "follow", "rejoin_path", "retreat", "evade", "attack", "spar", "loot",
        "gather", "snap_pathgrid", "fast_travel"})

    def _circling(self, action: dict[str, Any]) -> dict | None:
        """Refuse walking when most recent turns were walks that stayed inside one small area.

        Haiku v17ao (`20261218_211622_f6e6`) took the Bruma map marker for the road: for 12 turns it
        went to the marker, arrived, walked forward and went back, and never got more than 250 units
        from where it started.
        """
        if action.get("type") not in PlaySession._WALK_TYPES or not getattr(self, "new_game", False):
            return None
        if any(h.get("hostile") == 1 and not h.get("dead") for h in P.nearby_raw(self.cur or {})):
            return None
        recent = [
            row for row in (getattr(self, "turns", None) or []) if row.get("actor") == "model"
        ][-PlaySession.CIRCLING_WINDOW:]
        if len(recent) < PlaySession.CIRCLING_WINDOW:
            return None
        walks = sum((r.get("action") or {}).get("type") in PlaySession._WALK_TYPES for r in recent)
        if walks < PlaySession.CIRCLING_WALKS:
            return None
        pos = [p for r in recent if (p := (r.get("after") or {}).get("pos"))]
        if len(pos) < PlaySession.CIRCLING_WALKS:
            return None
        spread = max(math.dist(a[:2], b[:2]) for a in pos for b in pos)
        if spread > PlaySession.CIRCLING_RADIUS:
            return None
        return {
            "outcome": "refused", "frames": 0, "steps": 0,
            "hint": f"{walks} of your last {len(recent)} actions were walks, and they never took you "
                    f"more than {round(spread)} units from where you started. A map marker or the spot "
                    "you are on is not a destination. Survey a town, inn or place farther away and travel "
                    "to it, or do something else here: gather, fight, or enter a door.",
        }

    LAST_STANDS = 2

    def _heal_spam(self, action: dict[str, Any]) -> dict | None:
        """AI-346: Haiku `20261219_215212_64cd` (Charcoal Cave, t111-t118) took the "last stand" heal six
        times with a Bandit at 21% health 90-190 units off. Some casts failed and HP fell from 15 to 0,
        and it never swung at the nearly dead bandit. After two last stands in a row, heal goes to the
        fight."""
        if action.get("type") not in ("heal", "retreat") or not getattr(self, "new_game", False):
            return None
        rows = [r for r in (getattr(self, "turns", None) or []) if r.get("actor") == "model"]
        recent = rows[-PlaySession.LAST_STANDS:]
        if len(recent) < PlaySession.LAST_STANDS or not all(
            ((r.get("result") or {}).get("go_to") or {}).get("emergency") for r in recent
        ):
            return None
        cur = getattr(self, "cur", None) or {}
        foes = [r for r in P.nearby_raw(cur)
                if r.get("hostile") == 1 and not r.get("dead") and r.get("pos") and cur.get("pos")
                and math.dist(r["pos"][:2], cur["pos"][:2]) <= 600.0]
        if not foes:
            return None

        def health(r):
            hp, base = r.get("hp"), r.get("hp_base")
            ok = isinstance(hp, (int, float)) and isinstance(base, (int, float)) and base
            return hp / base if ok else 1.0

        foe = min(foes, key=health)
        name = self.name_of(foe.get("ref"), foe.get("base")) if hasattr(self, "name_of") else None
        return {
            "outcome": "refused", "frames": 0, "steps": 0,
            "hint": f"Healing under attack has failed {len(recent)} times in a row and HP keeps falling. "
                    f"Fight: attack {name or 'the foe'} ({foe['ref']}) at {100 * health(foe):.0f}% health. "
                    "A wounded foe dies in a few hits; it keeps hurting you while you cast. "
                    "Or leave by a door.",
        }

    MENU_CLOSE_KEYS = ("inventory", "tab", "escape", "esc")

    def _closing_before_drinking(self, action: dict[str, Any]) -> dict | None:
        """AI-344: Haiku `20261219_213635_6773` (Charcoal Cave, t84-t92) at 30 HP opened the inventory five
        times to drink a Weak Potion of Sorcery for its heal, and closed it each time ("no healing potions
        listed") although menu.drink_now named the option to pick. Refuse the close once; a second close in
        a row goes through, so the menu can always be left."""
        if action.get("type") != "press" or str(action.get("key")) not in PlaySession.MENU_CLOSE_KEYS:
            return None
        if not preparation.potions_allowed(self):
            return None  # nat_01_k: at 73% health it kept the inventory open for 40 decisions
        rows = [r for r in (getattr(self, "turns", None) or []) if r.get("actor") == "model"]
        if not rows:
            return None
        menu = (rows[-1].get("model_obs_after") or {}).get("menu") or {}
        drink = menu.get("drink_now") or []
        if menu.get("kind") != "inventory" or not drink:
            return None
        prev = rows[-1]
        if (prev.get("action") or {}).get("type") == "press" and (
            ((prev.get("result") or {}).get("go_to") or {}).get("outcome") == "refused"
        ):
            return None
        first = drink[0]
        return {
            "outcome": "refused", "frames": 0, "steps": 0,
            "hint": f"Do not close the inventory: {first.get('potion')} ({first.get('effect')}) is what you "
                    f"opened it for. menu_select option {first.get('choose_option')} now. "
                    f"{first.get('how', '')}".strip(),
        }

    def _sleeping_ill(self, action: dict[str, Any]) -> dict | None:
        """One sleep with Porphyric Hemophilia can make a vampire of her. Who wants that chooses it again
        (AI-743)."""
        if action.get("type") != "menu_select" or not potions.infected(self.cur):
            return None
        menu = V3.menu_of(self.cur, width=self.opt.width, height=self.opt.height, clean=True) or {}
        row = next((r for r in menu.get("options") or () if r.get("i") == action.get("option")), {})
        here = (self.cur.get("cell_id"), self.cur.get("game_hour"))
        if not onward.at_bed(menu) or row.get("label") not in onward.RESTS or (
                getattr(self, "_slept_ill", None) == here):
            return None
        self._slept_ill = here
        carried = potions.find(self.cur, getattr(self, "magic", None), potions.CURE)
        return {"outcome": "refused", "frames": 0, "steps": 0, "hint": potions.SLEEPLESS + (
            f": close this menu and use drink with query \"{potions.CURE}\"." if carried else
            ". " + care.other_cure(self) if care.turned_away(self) else
            ": pray at the main altar of a town chapel, once a day.")}

    OVERLOAD_REFUSED = ("evade", "retreat", "go_to", "move", "travel", "rejoin_path", "attack")

    def _overloaded_move(self, action: dict[str, Any]) -> dict | None:
        """AI-343: an over-encumbered player cannot move, so walking, fleeing and closing in all fail and
        only cost turns while foes hit. Refuse them until the load is under the limit.

        A fight goes on where she stands: she can turn, strike, block and heal. A spell of Burden held
        rt_shara_45 to the spot for half a minute, with eight enemies round her. 55 attacks were refused, and
        she lost 200 health without a blow (AI-673)."""
        if action.get("type") not in PlaySession.OVERLOAD_REFUSED or not getattr(self, "new_game", False):
            return None
        cur = getattr(self, "cur", None) or {}
        if int(cur.get("mode", 1) or 1) != 1 or not (overload := care.encumbrance(cur)):
            return None
        if action.get("type") == "attack":
            ref = str(action.get("ref") or "").upper().replace("0X", "").zfill(8)
            foe = next((r for r in P.nearby_raw(cur) if r["ref"] == ref), None)
            if foe is None or not foe.get("pos") or not cur.get("pos") or (
                math.dist(foe["pos"][:2], cur["pos"][:2]) <= skills.ATTACK_CLOSE
            ) or skills._hostiles(cur, skills.HOSTILE_NEAR):
                return None  # it is in reach, or somebody comes: that needs no walking
        return {"outcome": "refused", "frames": 0, "steps": 0, "hint": overload["alert"]}

    TRAPPED_REFUSED = ("evade", "retreat", "go_to", "move", "travel", "rejoin_path", "look")

    def in_world_refusal(self, action: dict[str, Any]) -> dict[str, Any] | None:
        """Pure in-world refusals shared between move generation and execution."""
        typ = action.get("type")
        if typ == "retreat" and (
            refusal := PlaySession._finish_instead(self, action) or PlaySession._archer_instead(self, action)
        ):
            return refusal
        return (
            PlaySession._heal_spam(self, action)
            or PlaySession._overloaded_move(self, action)
            or PlaySession._trapped_flight(self, action)
        )

    def _trapped_flight(self, action: dict[str, Any]) -> dict | None:
        """AI-317: once escapes keep failing while HP falls (Progress.trapped) and a hostile is still
        near, running is refused and the turn goes to the fight. Haiku v17cs ignored the trapped alert
        eleven times and died running from imps and a troll without one swing. A walk to a door that
        leads to another area stays allowed: leaving the area can end a pursuit."""
        if action.get("type") not in PlaySession.TRAPPED_REFUSED or not getattr(self, "new_game", False):
            return None
        progress = getattr(self, "progress", None)
        trapped = progress.trapped() if progress is not None and hasattr(progress, "trapped") else None
        cur = getattr(self, "cur", None) or {}
        near = skills._hostiles(cur, skills.HOSTILE_NEAR)
        if action["type"] not in ("move", "look") and (rows := prospects.hemmed(self)) and (
                not PlaySession._trapped_standoff(self)):
            return {"outcome": "refused", "steps": 0, "frames": 0,
                    "hint": prospects._hemmed_in(self, rows) + ". Attack it with style tactical."}  # AI-790
        if not trapped or not near:
            return None
        ref = str(action.get("ref") or "").upper().replace("0X", "").zfill(8)
        if action.get("type") == "go_to" and getattr(self, "names_index", None) is not None and (
            skills.is_load_door(self, ref)
        ):
            return None
        foes = sorted(
            (r for r in P.nearby_raw(cur) if r["ref"] in near), key=lambda r: r.get("dist", 1e9)
        )
        foe = foes[0] if foes else {}
        if foe.get("ref") in self.__dict__.get("regenerating_foes", {}):
            return None  # AI-349: fighting it is hopeless, so running is the better bet
        strong = self.__dict__.get("too_strong") or {}
        if any((strong.get(r.get("base")) or {}).get("regenerates") for r in foes):
            return None  # AI-350: remembered from an earlier session's hopeless fight
        if immunity.hopeless(self, foe.get("base")):
            return None  # AI-464: nothing she carries hurts it
        if prospects.too_much(self):
            return None  # AI-784: standing up to them would kill her sooner than running
        if PlaySession._trapped_standoff(self):
            # AI-350: Haiku c88a was refused every move next to a Troll and an Imp it would not
            # attack, and died standing still.
            return None
        health = foe.get("hp"), foe.get("hp_base")
        here, there = cur.get("pos"), foe.get("pos")
        if (
            here and there and math.dist(here[:2], there[:2]) > RETREAT_CLOSE
            and all(isinstance(v, (int, float)) for v in health) and health[0] >= health[1]
        ):
            # AI-337: Haiku b56c lost HP to a Boar and others on the road; the rule then refused travel
            # and sent it at an unhurt Imp 427 units off that was not chasing it.
            return None
        name = self.name_of(foe.get("ref"), foe.get("base")) if foe and hasattr(self, "name_of") else None
        pct = (f" at {100 * health[0] / health[1]:.0f}% health"
               if all(isinstance(v, (int, float)) for v in health) and health[1] else "")
        failed, n, first, last = trapped
        return {
            "outcome": "refused", "steps": 0, "frames": 0,
            "hint": f"Running is not working: {failed} of your last {n} escapes or heals failed and HP fell "
                    f"from {first:.0f} to {last:.0f}. It is faster than you. Fight: attack "
                    f"{(name or 'the nearest foe')} ({foe.get('ref', '')}){pct} with style guarded "
                    "(or backpedal against a fast biter), and drink a healing potion when HP is low. "
                    "Leaving through a door to another area is still allowed.",
        }

    STANDOFF_WINDOW, STANDOFF_REFUSALS = 6, 3

    def _trapped_standoff(self) -> bool:
        """AI-350: the trapped refusal only helps if the model then fights. When it has refused
        running 3 times in the last 6 model turns and the model has not attacked once, the refusal
        has left it standing still while it is hit, which is worse than running."""
        rows = [r for r in (getattr(self, "turns", None) or []) if r.get("actor") == "model"]
        rows = rows[-PlaySession.STANDOFF_WINDOW:]
        if any((r.get("action") or {}).get("type") == "attack" for r in rows):
            return False
        refused = sum(
            1 for r in rows
            if ((r.get("result") or {}).get("go_to") or r.get("result") or {}).get("outcome") == "refused"
            and any(why in str(((r.get("result") or {}).get("go_to") or r.get("result") or {}).get("hint"))
                    for why in ("Running is not working", prospects.NO_CHOICE))
        )
        return refused >= PlaySession.STANDOFF_REFUSALS

    WEDGED_WINDOW, WEDGED_WALKS, WEDGED_RADIUS = 8, 6, 500.0

    DONE_MEANT = 5
    PLACEHOLDER_REASONS = ("placeholder", "none", "n/a", "na", "tbd", "todo", "reason", "-")

    def _hasty_give_up(self, action: dict[str, Any]) -> dict | None:
        """AI-323: give_up ends the whole session. Refuse it once when it has no real reason or a
        foe is close; a second give_up in a row goes through. Haiku 269e (t66) sent give_up with
        reason "placeholder" while its `why` said it would drink a Weak Potion of Healing.
        The same for `done` while the game does not show the goal as reached: life_01_001 said it one frame
        after leaving the sewers, and the career would have played the tutorial's end again. shara_after_006
        said it twice while Martin was being welcomed, so there it takes DONE_MEANT in a row."""
        if action.get("type") not in ("give_up", "done") or not getattr(self, "new_game", False):
            return None
        cur = getattr(self, "cur", None) or {}
        hp = cur.get("hp")
        if not isinstance(hp, (int, float)) or hp <= 0:
            return None
        turns = getattr(self, "turns", None) or []
        said = [(r.get("action") or {}).get("type") for r in turns if r.get("actor") == "model"]
        times = PlaySession.DONE_MEANT if action["type"] == "done" else 1
        if said[-times:] == [action["type"]] * times:
            return None  # asked again and again: it means it
        if action["type"] == "done":
            if self.driver.name not in PLAYED_BY_MODEL or judge_for(self.opt.goal, self.goal) is None:
                return None  # a script ends where it was told to
            return {
                "outcome": "refused", "steps": 0, "frames": 0,
                "hint": "The game does not show this goal as finished yet. When it is, the session ends by "
                        "itself. If people are still arriving or talking, stay beside them and listen until "
                        "they are through, then talk to whoever is waiting for you. Otherwise read the goal "
                        "and the walkthrough again and do what is left.",
            }
        reason = str(action.get("reason") or "").strip()
        placeholder = len(reason) < 12 or reason.casefold() in PlaySession.PLACEHOLDER_REASONS
        near = skills._hostiles(cur, skills.HOSTILE_NEAR)
        if not placeholder and not near:
            return None
        why = "a foe is close" if near else f"the reason ({reason or 'empty'}) explains nothing"
        return {
            "outcome": "refused", "steps": 0, "frames": 0,
            "hint": f"give_up ends this whole session for good, and {why}. You are alive at {hp:.0f} HP. "
                    "To drink a potion, use heal: it drinks one even with a foe near, since the "
                    "inventory pauses the game. Otherwise attack, retreat or leave by a door. Send "
                    "give_up again next turn only if you really mean to stop playing.",
        }

    WEDGED_ROUTES = ("go_to", "travel", "rejoin_path", "snap_pathgrid")

    @staticmethod
    def _outcome_of(row: dict) -> Any:
        r = row.get("result") or {}
        return (r.get("go_to") or {}).get("outcome") or r.get("outcome") or r.get("stop_reason")

    def _wedged_in_water(self, action: dict[str, Any]) -> dict | None:
        """AI-315: DeepSeek v15ds (`20261219_150623_28a4` t156-t197) swam into Anvil harbor at night and
        sent travel and go_to to the Anvil door 40 times. Each ended `timeout` 1748 units away at the
        same spot by the harbor wall, and the session ended stalled. travel is not one of the circling
        walk types, and a timeout reads like slow progress; in the water it means a bank too steep to
        climb."""
        cur = getattr(self, "cur", None) or {}
        # AI-322: never `move`, the way out this hint names. DeepSeek f7c3 (t130-t139) had every move
        # refused as well and stalled in Anvil harbor. Refused turns are not walks either.
        if action.get("type") not in PlaySession.WEDGED_ROUTES:
            return None
        if not getattr(self, "new_game", False) or not skills.swimming(cur):
            return None
        recent = [
            row for row in (getattr(self, "turns", None) or []) if row.get("actor") == "model"
        ][-PlaySession.WEDGED_WINDOW:]
        walks = [
            r for r in recent if (r.get("action") or {}).get("type") in (*PlaySession._WALK_TYPES, "travel")
            and PlaySession._outcome_of(r) != "refused"
        ]
        if len(recent) < PlaySession.WEDGED_WINDOW or len(walks) < PlaySession.WEDGED_WALKS:
            return None
        pos = [p for r in recent if (p := (r.get("after") or {}).get("pos"))]
        if len(pos) < PlaySession.WEDGED_WALKS:
            return None
        spread = max(math.dist(a[:2], b[:2]) for a in pos for b in pos)
        wet_legs = [
            r for r in walks if PlaySession._outcome_of(r) in ("timeout", "stuck")
            and skills.swimming(r.get("after") or {})
        ]
        if spread > PlaySession.WEDGED_RADIUS and len(wet_legs) >= PlaySession.WEDGED_WALKS:
            # AI-326: DeepSeek f3d7 (t296-t312) swam a route to Fort Strand; 15 legs each timed out,
            # about 400 units apiece. Moving, so not wedged, but the route itself runs through water.
            return {
                "outcome": "refused", "frames": 0, "steps": 0,
                "hint": f"Your last {len(wet_legs)} route legs all timed out while you were swimming: this "
                        "route runs through water, which is slow. Swim to the nearest shore with move "
                        "(inspect first to see where the land is), get onto land, then survey again for a "
                        "route by road, or fast travel if the place is on your map.",
            }
        if spread > PlaySession.WEDGED_RADIUS:
            return None
        return {
            "outcome": "refused", "frames": 0, "steps": 0,
            "hint": f"You are swimming, and your last {len(walks)} walks all stopped within {round(spread)} "
                    "units of here: the bank or wall in front of you is too steep to climb out. Walking "
                    "the same route again will stop at the same place. Swim along the shore with move "
                    "(turn first with inspect yaw_deg 90 or -90), away from walls and docks, until you "
                    "reach a low sandy bank or steps, then leave the water and survey a route again.",
        }


    def _brew_unstocked(self, action: dict[str, Any]) -> dict | None:
        """Refuse Create until each ingredient in the mixture is stocked (`preparation.batch_size`).

        The user's rule: gather first, then brew in batches. DeepSeek v15bg (`20261218_200035_3194`)
        brewed one Restore Fatigue potion from single ingredients and called its preparation done.
        Further Creates of the same mixture are allowed while the alchemy menu stays open.
        """
        menu = getattr(self, "_shown_menu", None) or {}
        if menu.get("kind") != "alchemy":
            return None
        choice = next((o for o in menu.get("options") or () if o.get("i") == action.get("option")), {})
        if choice.get("label") != "Create":
            return None
        catalog = getattr(self, "magic", None)
        ingredients = getattr(catalog, "ingredients", None) or {}
        by_name = {name.casefold(): fid for fid, (name, _, _) in ingredients.items()}
        mixture = sorted({
            o["label"] for o in menu.get("options") or ()
            if isinstance(o.get("label"), str) and o["label"].casefold() in by_name
        })
        if not mixture:
            return None
        if getattr(self, "_brew_batch", None) == mixture:
            return None
        counts = belongings._ingredient_counts((self.cur or {}).get("possessions") or {})
        carried = {name: counts.get(by_name[name.casefold()], 0) for name in mixture}
        stock = preparation.batch_size(self)
        short = {name: n for name, n in carried.items() if n < stock}
        if not short:
            self._brew_batch = mixture
            return None
        listed = ", ".join(f"{n} {name}" for name, n in carried.items())
        return {
            "outcome": "refused", "frames": 0, "steps": 0, "carried": carried,
            "hint": f"Not brewed. Stock at least {stock} of each ingredient before "
                    f"crafting, then brew the whole batch at once. You carry {listed}. Exit the menu "
                    "and gather more: consult alchemy for where these plants grow.",
        }

    def _lesson_below_reserve(self, action: dict[str, Any]) -> dict | None:
        """Refuse buying a lesson that would leave less than the gold reserve (AI-261). Lessons are
        for a rich character; below the reserve, skills rise by use in the field for no gold."""
        menu = getattr(self, "_shown_menu", None) or {}
        quote = opportunities.lesson_quote(menu)
        if not quote:
            return None
        choice = next((o for o in menu.get("options") or () if o.get("i") == action.get("option")), {})
        skill, cost, gold = quote
        if choice.get("label") != "Training" or opportunities.lesson_ok(self, gold, cost):
            return None
        reserve = opportunities.lesson_reserve(self)
        result = {
            "outcome": "refused", "frames": 0, "steps": 0,
            "hint": f"Not bought. This {skill} lesson costs {cost} gold and you carry "
                    f"{gold if gold is not None else 'an unknown amount'}; "
                    f"lessons wait until you keep {reserve} gold after paying. "
                    "Exit the menu and raise the skill by use instead.",
        }
        if free := opportunities.free_practice(self, skill):
            result["free_practice"] = free
        return result

    def _lesson_quotes(self, rows: list[dict]) -> list[dict]:
        """Trainers in a survey whose lesson price was already read, against the gold carried now."""
        prices = getattr(getattr(self, "progress", None), "lesson_prices", None) or {}
        gold = belongings.gold_count((self.cur or {}).get("possessions") or {})
        out = []
        for row in rows:
            quote = prices.get(row.get("ref"))
            if not quote:
                continue
            entry = {"ref": row["ref"], "name": row.get("name"), **quote}
            if isinstance(gold, int):
                entry["gold"] = gold
                if not opportunities.lesson_ok(self, gold, quote["cost"]):
                    entry["hint"] = (
                        f"Not a lesson for now ({quote['cost']} gold, you carry {gold}; "
                        "lessons wait until you keep "
                        f"{opportunities.lesson_reserve(self)} gold after paying). "
                        "Don't walk back to check again. Practice the skill by use instead."
                    )
                    if how := opportunities.FREE_USES.get(quote["skill"]):
                        entry["practice_free"] = how
            out.append(entry)
        return out

    @staticmethod
    def _live_gold(obs: dict[str, Any] | None) -> int | None:
        """Gold carried now: the shim's watched count of item 0000000F, else the possessions list."""
        obs = obs or {}
        watched = (obs.get("watch") or {}).get("i0000000F")
        if type(watched) is int:
            return watched
        bag = obs.get("possessions") or {}
        for item in bag.get("items") or ():
            if P.fmt_id(P.parse_hex_id(item.get("id"))) == "0000000F" and type(item.get("count")) is int:
                return item["count"]
        return 0 if bag.get("items_complete") is True else None

    def _menu_kind_for(self, parsed: Any, mobs: dict[str, Any]) -> str | None:
        """The open menu, for checking a reply. fast_travel opens the map itself (world_map.travel)."""
        if not self.new_game:
            return None
        kind = (mobs.get("menu") or {}).get("kind")
        action = parsed.get("action") if isinstance(parsed, dict) else None
        if kind is None and isinstance(action, dict) and action.get("type") == "fast_travel":
            return "map"
        return kind

    def _keep_goals(self, parsed: Any) -> Any:
        """On a retry, a plan without goals keeps the current goals. AI-251 v16c and v16d: Haiku
        answered planning turns with a bare plan until three rejections ended the session."""
        action = parsed.get("action") if isinstance(parsed, dict) else None
        if isinstance(action, dict) and action.get("type") == "plan" and set(action) - {"type", "goals"}:
            # AI-328: Haiku e542 (t257) sent a full plan with an extra "claim" key. The rejection left
            # the planning turn open, the next turn was refused again, and the session ended invalid.
            action = {k: v for k, v in action.items() if k in ("type", "goals")}
            parsed = {**parsed, "action": action}
        if not isinstance(action, dict) or action.get("type") != "plan" or "goals" in action:
            return parsed
        current = self.progress.agenda.goals
        if not current:
            return parsed
        return {**parsed, "action": {**action, "goals": [dict(g) for g in current]}}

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
        """Dispatch to Classic (default), lazy experimental Situation Model v1 or rt-play."""
        if not P.situational(self):
            if going := onward.decide(self, mobs, note):
                return going
        else:
            ctrl = getattr(self, "_situation_ctrl", None)
            if ctrl is None:
                if self.opt.decision_mode == "rt-play":
                    from vibqa.rt_play.pilot import RtPilot as Controller
                else:
                    from vibqa.play.situation_v1.runner import SituationController as Controller

                ctrl = Controller(self)
                self._situation_ctrl = ctrl
            return ctrl.decide(
                mobs,
                model_turn,
                note,
                nearby_refs=nearby_refs,
                n_markers=n_markers,
                n_options=n_options,
            )
        return self._decide_classic(
            mobs,
            model_turn,
            note,
            nearby_refs=nearby_refs,
            n_markers=n_markers,
            n_options=n_options,
        )

    def _decide_classic(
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
        if self.new_game and self.driver.name in PLAYED_BY_MODEL and self.opt.driver_images:
            last = mobs.get("last") or {}
            outcome = (last.get("result") or {}).get("outcome")
            if (
                last.get("action") == "inspect"
                or outcome in ("stuck", "wrong_floor", "repeated_line")
                or self.progress.alert
            ):
                frame = self._latest_frame()
                if frame and (path := self.dir / on_disk(self.dir, frame)).is_file():
                    image = path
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
                        parsed = _loads_reply(parsed)
                    except json.JSONDecodeError as exc:
                        err = f"malformed JSON: {exc.msg}"
                served = errand = None
                if isinstance(parsed, dict) and preparation.active(self.goal):
                    served, errand = parsed.get("goal"), parsed.get("errand")
                    parsed = {k: v for k, v in parsed.items() if k not in ("goal", "errand")}
                if err is None:
                    try:
                        if self.new_game:
                            # Ask for the plan once. A model that insists on acting (AI-251 v16c Haiku:
                            # Chanel was leaving at 12:00) keeps the turn, and the request returns later,
                            # rather than three rejections ending the session.
                            # AI-251 v16k: bare plans on first attempts still ended a session,
                            # so a bare plan always keeps the current goals.
                            parsed = self._keep_goals(parsed)
                            if i == 0:
                                agenda.check_planning_action(mobs, parsed)
                            belongings.check_transfer_action(mobs, parsed)
                            self._deposit_refused = None
                            if preparation.active(self.goal):
                                # Refused when it is carried out, with the reason as the outcome. As an
                                # invalid reply, "Keep Club" three times ended nat_01_y.
                                try:
                                    stash.check_action(self, self.cur, mobs, parsed)
                                except P.ActionError as exc:
                                    self._deposit_refused = str(exc)
                        reply = P.validate_reply(
                            V3.resolve_survey_door(parsed, mobs, getattr(self, "manifest", {})),
                            senses=self.opt.senses,
                            nearby_refs=nearby_refs,
                            allow_raw=self.driver.name == "external" and not self.new_game,
                            clean=self.new_game,
                            resume_play=bool((mobs.get("last") or {}).get("resume_play")),
                            n_results=len(mobs.get("survey", [])),
                            menu_kind=PlaySession._menu_kind_for(self, parsed, mobs),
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
                "raw": d.raw if self.driver.name in CHAT_DRIVERS or not d.raw else d.raw[-20000:],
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
                goal = {}
                if preparation.active(self.goal):
                    self._goal_turn = model_turn
                    self._goal_board.after(reply["action"])
                    goal = {"goal": tracker.serve(self, reply["action"], served)}
                    if set_out := errands.take(self, errand):
                        goal["errand"] = set_out
                return reply, {
                    **goal,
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
        stopping = getattr(self, "state", "") == "stopping"
        tally = PlaySession._told(self) if stopping and fn in (judge_level, judge_ready) else None
        turns = tally.settle().proofs if tally else PlaySession._history(self) if stopping else self.turns
        if fn in (judge_level, judge_ready):
            verdict = fn(
                turns, self.goal, forced_stop=self.forced_stop,
                initial_level=self.initial_level, nodes=self.nodes,
            )
        else:
            verdict = fn(turns, self.goal, forced_stop=self.forced_stop)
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
        if checks.get("exit_turn") is not None or self._outside():
            return "exited"
        return None

    def _outside(self) -> bool:
        """She stands where the goal ends, whether or not the judge could follow how she got there. The game
        goes on in rt-play, and a step taken before the new cell is there breaks that proof (AI-761)."""
        way = (self.goal.get("private") or {}).get("exit_transition") if self.new_game else None
        return bool(way) and (self.cur or {}).get("mode") == 1 and P.fmt_id(
            P.parse_hex_id(self.cur.get("cell_id"))) == way["exit_cell"]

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

    def _decision_obs(self, turn: int, last: dict | None, preview: tuple | None) -> dict:
        """Reuse the last real-time observation until another shim step or a world replacement."""
        if not preview or preview[0] != self.seq or preview[1] is not self.cur:
            return self._model_obs(self.cur, turn, last)
        t_obs0 = time.monotonic()
        try:
            # The journal owns its copy. Skills record their composite stop reason instead of the
            # last shim step's, and the driver annotates the next decision in place.
            mobs = copy.deepcopy(preview[2])
            mobs["stop_reason"] = str(self.cur.get("stop_reason", ""))
            if "arrow_reserve" in mobs:
                care.arrow_reserve(self, self.cur)
            if (preparation.active(self.goal) and self._entered_world
                    and not skills._hostiles(self.cur, skills.HOSTILE_NEAR)):
                stored = getattr(self, "_goal_stash", None)
                mobs["readiness"] = PlaySession._readiness(self, self.cur, stored)
                mobs["your_goals"] = PlaySession._dedup_your_goals(self, self.cur, stored)
            return mobs
        finally:
            self._pending_obs_build_ms = (
                getattr(self, "_pending_obs_build_ms", 0.0) + (time.monotonic() - t_obs0) * 1000.0
            )

    def _play(self) -> str:
        """The model loop. Returns the end reason."""
        self.state = "playing"
        self.model_world0 = int(self.cur.get("world_frame", 0))
        self._ck_sig = checkpoints.quest_signature(self.cur)  # stages already done at the start save no node
        self._ck_parent = self._parent_node()
        if self._ck_parent:
            nodes = checkpoints.nodes_root(sessions_root(self.cfg))
            whereabouts.saved(self, nodes / self._ck_parent / "save.ess")
        if self.new_game and self._entered_world:
            self.peak_hp = max(self.peak_hp, self.cur.get("hp") or 0)
        last: dict[str, Any] | None = None
        preview = None
        model_turn = 0
        while True:
            self._honour_control()
            self._check_wall()
            if limit := self._play_limit(model_turn):
                return limit
            self._read_moved_quests()
            if over := self._game_over():
                return over
            mobs = self._decision_obs(model_turn, last, preview)
            preview = None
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
            if (self.guide and not self.guide.reference) or self.trail:
                self._status(force=True)
            t_dec0 = time.monotonic()
            try:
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
            except P.Overtaken:
                if (stats := getattr(self, "decision_stats", None)) is not None:
                    stats.on_overtaken()
                continue
            dec_ms = (time.monotonic() - t_dec0) * 1000.0
            if over := self._game_over():
                return over
            action = reply["action"]
            self.note = reply.get("note") or ""
            if dec.get("source") != "onward":
                action = onward.asked(self, action, self.cur)
            if not P.situational(self) and (stats := getattr(self, "decision_stats", None)) is not None:
                calls = dec.get("calls") or ()
                call_ms = sum(float(c.get("latency_s") or 0.0) * 1000.0 for c in calls if isinstance(c, dict))
                src = str(dec.get("source") or "classic")
                layer = src if src in ("onward", "fallback") else "classic"
                stats.on_decision(
                    turn=model_turn,
                    layer=layer,
                    model=f"{self.driver.name}/{getattr(self.driver, 'model', '')}".strip("/"),
                    action=action,
                    why=str(dec.get("why") or ""),
                    latency_ms=call_ms or dec_ms,
                    gap_frames=int(self.cur.get("gap_frames") or 0),
                    goal=str(dec.get("goal") or ""),
                    intent=str(self.note or dec.get("why") or ""),
                    errand=str(dec.get("errand") or ""),
                    t_ms=self._t_ms(),
                )
            actor = "human" if dec.get("source") == "external" else "model"
            hasty = PlaySession._hasty_give_up(self, action) if actor == "model" else None
            if action["type"] in ("done", "give_up") and not hasty:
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
                PlaySession._remember_turn(self, rec)
                self._append_turn(rec)
                if not P.situational(self) and (stats := getattr(self, "decision_stats", None)) is not None:
                    stats.on_decision_outcome(turn=model_turn, outcome=action["type"], frames_run=0)
                self._status()
                self._event(rec)
                return action["type"]
            before = self.cur
            self.heard = []
            self._shown_menu = mobs.get("menu") or {}
            if self._shown_menu.get("kind") != "alchemy":
                self._brew_batch = None  # a batch lasts while the alchemy menu stays open
            if (action["type"] in PlaySession._ON_FOOT and not hasty and skills.seated(self.cur)
                    and not self.cur.get("controls_off")):
                skills.get_up(self)
            if action["type"] in smashers.STAYS and self.new_game and not skills._hostiles(
                    self.cur, skills.HOSTILE_NEAR):
                smashers.aside(self)
            if action["type"] == "activate" and self.new_game:
                told.put_on_for_it(self)
            skill = (lambda refusal=hasty: refusal) if hasty else self._skill_for(action)
            if skill is not None:
                self.purpose = f"{dec.get('why') or ''} {dec.get('note') or ''}"  # see talk.meant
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
                self._cut_walk_clear_ahead = 0.0
                rec = self.execute(
                    action, actor=actor, phase="play", decision=dec, model_obs=mobs, defer=True
                )
                last = P.last_summary(action, before, self.cur, movement=rec["result"].get("movement"))
                if self.new_game and plant_attempt(rec):
                    last["result"] = belongings.plant_result(before, self.cur, self.magic, self.name_of)
                    if last["result"]["ingredient"] in ("added", "nothing_found"):
                        self.gathered_plants.add(gather._key(before["target"]["ref"]))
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
            if self.new_game and preparation.develops(self.goal):
                if event := belongings.progress_event(last.get("result") or {}):
                    self._progress_event = event
                elif belongings.repair_attempt(rec):
                    self._progress_event = self._progress_event or "repair_attempt"
                elif not self._progress_event and belongings.brewed(
                    before, after_obs, (last.get("result") or {}).get("inventory_change") or {}
                ):
                    self._progress_event = "alchemy_product"
            rec["model_obs_after"] = self._model_obs(after_obs, model_turn + 1, last, decision_turn=rec)
            if (self.opt.decision_mode == "rt-play"
                    and rec["model_obs_after"].get("mode") == "game"
                    and (not self.guide or self.guide.reference)
                    and not self.trail):
                preview = self.seq, self.cur, rec["model_obs_after"]
            if (
                self.new_game and preparation.develops(self.goal)
                and (bed := checkpoints.ready_bed(rec, self.cur, self.saved_stats))
                and bed not in self._bed_arrivals and not self.pursuit.pending(self.cur)
            ):
                self._bed_arrivals.add(bed)
                self._progress_event = self._progress_event or "ready_bed"
            if base := opened_book(rec):
                books.note(self, base)
            if (
                self.new_game and not self._progress_event and self.training
                and preparation.develops(self.goal)
                and base and base in self.training.books
                and base not in self.progress.opened_books
            ):
                # A quicksave message can occupy the HUD until long after a skill was learned.
                self._progress_event = "skill_book"
            # Complete now: appended once. Its dialogue sub-steps are already on disk before it
            # (store.load_turns orders by `turn`).
            self._append_turn(rec)
            if not P.situational(self) and (stats := getattr(self, "decision_stats", None)) is not None:
                res_dict = (last or {}).get("result")
                out_label = (
                    (res_dict.get("outcome") if isinstance(res_dict, dict) else None)
                    or rec["result"].get("stop_reason")
                    or ""
                )
                frames_done = int(
                    (last or {}).get("frames")
                    or rec["result"].get("frames_run")
                    or 0
                )
                stats.on_decision_outcome(
                    turn=model_turn,
                    outcome=str(out_label),
                    frames_run=frames_done,
                )
            model_turn += 1
            # A dialogue can close on its own after the action (the harness scrolled its last
            # lines). In that case fade_lock is left set while mode is already game, so the
            # narrow menu-opened transition above misses it. Settle any remaining fade here
            # before the next model turn, otherwise follow/go_to reject it with a zero-frame
            # invalid_sample and the model is shown an apparently normal game observation.
            if self.goal.get("requires_new_game_node") and (
                self._menu_transition(before.get("mode"), action["type"], self.cur)
                or (
                    self.new_game
                    and self.cur.get("mode") == 1
                    and bool(self.cur.get("fade_lock"))
                )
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
                if preparation.develops(self.goal):
                    self.progress.development.observe(rec, self.saved_stats)
                self._ck_event = self._ck_event or self._reason_to_save(action["type"], last, model_turn)
                if over := self._game_over():
                    reached = over
                elif (self.progress.stalled or self.gains.stuck or self.strand.lost) and not reached:
                    reached = "stalled"
            if (
                self.new_game
                and (limit := self._play_limit(model_turn))
                and not self._ck_event
                and not self.progress.alert
                and self._entered_world
            ):
                self._ck_event = {"max_turns": "turn_limit", "disk_low": "disk_low"}.get(
                    limit, "active_time_limit")
            if (
                self.new_game and self.opt.sample_interactions and self.opt.checkpoints
                and not reached and not self._ck_event and not self._progress_event
                and not self.progress.alert and not self.pursuit.pending(self.cur)
                and (ref := self._sample_arrival(rec))
            ):
                self._sampled_targets.add(ref)
                self._ck_event = f"approach:{ref}"
            node = None if reached in ("exited", "dead", "load_menu", "stalled") else (
                self._save_on_goal() if reached == "complete" and self.new_game else self._maybe_checkpoint())
            if node is not None:
                if node.get("node_id"):
                    self._last_save_turn = model_turn
                    if preparation.develops(self.goal) and not reached:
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
                if node := self._save_on_goal():  # or the next part begins in the sewers again
                    rec["checkpoint"] = {k: node.get(k) for k in ("node_id", "trigger", "error")}
            if reached == "complete" and self.new_game and self.opt.checkpoints and not (node or {}).get(
                    "node_id") and self._goal_unsaved < self.GOAL_TURNS:
                self._goal_unsaved += 1  # an enemy at her heels, or water: she plays on until it can be saved
                continue
            if reached is not None:
                return reached

    def _reason_to_save(self, act: str, last: dict[str, Any], turn: int) -> str | None:
        """Why this is a turn to save, when nothing in the world gives a reason."""
        if self._handover_from is not None:
            # Going round in circles too: the newer code may be what helps, and the game goes on from here.
            return "handover"
        if self.progress.alert:
            return None
        since = turn - self._last_save_turn
        if act == "attack" and last["result"].get("outcome") in ("killed", "other_killed") and since >= 10:
            return "encounter_ended"
        if preparation.career(self) and since >= ROUTINE_SAVE and self.cur.get("mode") == 1:
            if getattr(self.opt, "real_time", False) and (
                    time.monotonic() - self._ck_at < ROUTINE_SAVE_MIN_S):
                return None
            return "routine"  # The user: save checkpoints often. nat_01_zze went 1,260 steps without one.
        return None

    GOAL_WAITS, GOAL_TURNS = 40, 10
    _goal_unsaved = 0

    def _save_on_goal(self) -> dict[str, Any] | None:
        """The part is done, and it is over only once it is saved: the next one starts from the last save.

        onward_try_027 took the Sigil Stone of Kvatch, and her last look fell into the fade after the gate had
        closed. No save was made there, and find_heir began in the tower again, with the gate open."""
        for _ in range(self.GOAL_WAITS):
            self._ck_event = "goal_completed"
            if node := self._maybe_checkpoint():
                return node
            if not self.opt.checkpoints or (self.cur.get("hp") or 0) <= 0 or P.at_load_menu(self.cur):
                return None
            if self._ck_wait not in ("invalid sample", "menu", "fade"):
                return None  # it does not pass by itself
            self._honour_control()
            self._check_wall()
            if self.cur.get("mode") == 2:
                if not care._close_message(self):
                    return None  # the journal's notice: she reads it, and the save comes after
                continue
            self.execute({"type": "wait", "ms": 500.0}, actor="harness", phase="settle")
        return None

    @staticmethod
    def _nearby_refs(mobs: dict[str, Any]) -> set[str] | None:
        if "nearby" not in mobs:
            return None
        return V3.nearby_refs(mobs)

    def _summarize_run(self, stop_reason: str) -> dict[str, Any]:
        """AI-340: how the run ended and what it got done, from game data (outcome.run_outcome)."""
        start = self.__dict__.get("initial_level")
        if start is None:
            start = ((self.node or {}).get("advancement") or {}).get("level")
        world = self.__dict__.get("world")

        def ident(form: Any) -> str | None:
            return P.fmt_id(P.parse_hex_id(form)) if form else None

        def place(cell: Any) -> str | None:
            return world.place(cell) or None

        def label(cell: Any, pos: Any) -> str | None:
            return world.location_label(cell, pos) or None

        tally = PlaySession._told(self)
        return outcome.run_outcome(
            tally.settle() if tally else PlaySession._history(self),
            stop_reason=stop_reason,
            verdict=(self.verdict or {}).get("verdict"),
            start_level=start,
            start_stats=getattr(self, "initial_stats", None),
            nodes=self.nodes,
            name_of=lambda ref, base: self.name_of(ident(ref), ident(base)),
            place_of=place if world is not None else None,
            label_of=label if world is not None else None,
        )

    _skill_phase = "go_to"
    nav: navgrid.NavGrid | None = None

    def _wait_or_mend(self) -> dict[str, Any]:
        """Wait an hour. Where the game forbids it, she heals by magic at once in her own career."""
        opens = tracker.opening_hour(self.cur.get("game_hour"))
        if opens is not None and skills.locked_target(self.cur):
            return chores.wait_until(self, opens)  # a shop at night: until it opens
        out = care.wait_hour(self)
        if out.get("outcome") == "mp_full" and getattr(self, "new_game", False):
            # shara_after_013 stood at the tomb at 11:06 to see it at noon, and was told that no time passed.
            return chores.wait_until(self, (int(self.cur.get("game_hour") or 0) + 1) % 24)
        if out.get("outcome") != "wait_blocked" or not preparation.career(self):
            return out
        mended = chores.mend(self)
        return {**mended, "steps": out["steps"] + mended["steps"], "frames": out["frames"] + mended["frames"],
                "hint": foes.no_wait(self) + " You healed by magic instead."}

    def _chore(self, result: dict[str, Any]) -> dict[str, Any]:
        """A chore that made something is worth a save: the save shows new potions and skill gains."""
        why = ("alchemy_product" if result.get("brewed") else "repair_attempt" if result.get("repairs")
               else "equipment_changed" if result.get("put_on")
               or result.get("outcome") in ("deposited", "withdrawn") else None)
        if why and self.new_game:
            self._progress_event = self._progress_event or why
        return result

    def _skill_for(self, action: dict[str, Any]) -> Any:
        """The authored skill that runs an action as harness sub-turns, or None for a single physical turn."""
        typ = action["type"]
        if typ != "go_to":
            self._trainer_refused = None  # the override is the very next action only
        if refusal := preparation.refusal(self, action) or preparation.unsafe_deposit(self, action):
            return lambda: refusal
        if typ == "activate" and (refusal := self._arena_pit_unready()):
            return lambda: refusal
        if typ == "go_to" and (
            refusal := self._unaffordable_trainer(action) or self._destroyed_ref(action)
            or PlaySession._locked_exit_in_fight(self, action)
        ):
            return lambda: refusal
        if typ == "menu_select" and preparation.starts_wait(self, action):
            return lambda: chores.count_down(self, action["option"])
        if typ == "menu_select" and preparation.trades(self, action):
            return lambda: market.visit(self, action["option"])
        if typ == "menu_select" and preparation.asks_smith(self, action):
            return lambda: self._chore(chores.visit_smith(self, action["option"]))
        if typ == "menu_select" and locks.auto(self._shown_menu or {}, action.get("option")):
            refusal = locks.refusal(self, self._shown_menu)
            return lambda: refusal or locks.pick(self, action["option"], lambda: V3.menu_of(
                self.cur, width=self.opt.width, height=self.opt.height, clean=True) or {})
        if typ == "menu_select" and (refusal := self._lesson_below_reserve(action)):
            return lambda: refusal
        if typ == "menu_select" and (refusal := self._unrepairable_pick(action)):
            return lambda: refusal
        if typ == "menu_select" and (refusal := self._brew_unstocked(action)):
            return lambda: refusal
        if typ == "move" and (refusal := self._aimless_walk(action)):
            return lambda: refusal
        if typ in ("go_to", "activate") and (refusal := self._road_sign_target(action)):
            return lambda: refusal
        if typ == "activate" and turning.left(self, handle := skills._target_ref(self.cur)) is not None:
            return lambda: turning.work(self, handle)
        if typ == "activate" and (
            refusal := PlaySession._blind_activation(self, action)
            or PlaySession._bed_blocked_by_foes(self, action)
            or self._unusable_bed(action) or self._inert_activation(action) or told.refusal(self)
            or self._locked_home(action)
        ):
            return lambda: refusal
        if typ == "set_hours" and (refusal := self._sun_wait(action)):
            return lambda: refusal
        if typ in ("retreat", "heal", *PlaySession.OVERLOAD_REFUSED, *PlaySession.TRAPPED_REFUSED) and (
            refusal := PlaySession.in_world_refusal(self, action)
        ):
            return lambda: refusal
        if refusal := PlaySession._closing_before_drinking(self, action):
            return lambda: refusal
        if refusal := PlaySession._sleeping_ill(self, action):
            return lambda: refusal
        if typ in PlaySession.WEDGED_ROUTES and (
            refusal := PlaySession._wedged_in_water(self, action)
        ):
            return lambda: refusal
        if typ in PlaySession._WALK_TYPES and (refusal := self._circling(action)):
            return lambda: refusal
        if (
            typ == "wait" and self.new_game and self.cur.get("mode") == 1
            and self.pursuit.pending(self.cur)
        ):
            return lambda: skills.watch_pursuit(self, action["ms"])
        if typ == "wait" and self.new_game and self.cur.get("mode") == 1 and (door := onlookers.door(self)):
            return lambda: onlookers.at_door(self, door)
        if typ == "wait" and self.new_game and skills.lets_a_scene_play(self.cur, action["ms"]):
            # Where the game stands still between two moves, a quest that counts seconds needs them here.
            return lambda: skills.listen(
                self, action["ms"] / 1000 if self.flows() else skills.QUIET_S)
        if typ == "name_character":
            return lambda: skills.name_character(self, action["name"])
        if typ == "retreat":
            if action.get("heal"):
                return lambda: self._watch_retreat(action["ref"], care.retreat_healing)
            return lambda: self._watch_retreat(action["ref"], getaway.away)
        if typ == "evade":
            return lambda: navguide.evade(self, int(action["option"]))
        if typ == "rejoin_path":
            return lambda: navguide.rejoin_path(self)
        if typ == "gather":
            return lambda: gather.gather(self, action.get("query"))
        if typ == "loot":
            return lambda: self._chore(loot.loot(self, action.get("ref")))
        if typ == "brew":
            return lambda: self._chore(chores.brew(self, action.get("query")))
        if typ == "buy":
            return lambda: self._chore(market.buy(self, action.get("item"), action.get("count", 1)))
        if typ == "ask":
            return lambda: self._chore(talk.ask(self, action.get("ref"), action.get("topic")))
        if typ == "sit":
            return lambda: seats.sit(self, action.get("ref"))
        if typ == "carry":
            return lambda: carry.carry(self, action["ref"], skills.go_to)
        if typ == "repair":
            return lambda: self._chore(chores.repair(self))
        if typ == "enchant":
            return lambda: self._chore(sigil.enchant(self))
        if typ == "practice":
            return lambda: chores.practice(self)
        if typ == "stash":
            return lambda: self._chore(stash.transfer(self, action))
        if typ == "sell":
            return lambda: market.sell(self)
        if typ == "spar" and "ref" not in action:
            return lambda: partner.train(self)
        if typ == "spar":
            def train() -> dict[str, Any]:
                if chores.duel_instead(self, action["ref"]):
                    return PlaySession._skill_for(
                        self, {"type": "attack", "ref": action["ref"], "style": "tactical"})()
                worn = PlaySession._worn_gear(getattr(self, "cur", None))
                out = chores.spar(self, action["ref"])
                PlaySession._note_broken_gear(self, worn, out)  # its shield broke in nat_01_zf, unannounced
                return out

            return train
        if typ == "snap_pathgrid":
            return lambda: navguide.snap_pathgrid(self)
        if typ == "console":
            if action.get("command", "tcl") != "tcl":
                if not self.opt.lab:
                    return lambda: {"outcome": "refused", "steps": 0, "frames": 0,
                                    "hint": "Only tcl is allowed outside a fight-lab session."}
                return lambda: skills.console_run(self, action["command"])
            return lambda: skills.console_tcl(self)
        if typ == "bind_hotkey":
            return lambda: hotkeys.bind(self, int(action["option"]), int(action["slot"]))
        if typ == "follow":
            return lambda: skills.follow(self, action["ref"])
        if typ == "stand":  # from the harness only: on one spot of the floor
            return lambda: skills._travel(self, list(action["at"]), within=creation.UNDER / 2)
        if typ == "yield":
            return lambda: truce.offer(self, action["ref"])
        if typ == "inspect":
            return lambda: skills.inspect_view(self, action)
        if typ == "listen":
            return lambda: (skills.endure if action.get("endure") else skills.overhear if action.get("unseen")
                            else skills.listen)(self)
        if typ == "heal":
            return lambda: care.heal(self)
        if typ == "drink":
            return lambda: potions.drink(self, action["query"])
        if typ == "protect":
            return lambda: care.protect(self)
        if typ == "charm":
            return lambda: liking.cast_or_say_why(self, action["ref"])
        if typ == "recover_magicka":
            return lambda: care.recover_magicka(self)
        if typ == "wait_hour" and "until" in action:
            return lambda: chores.wait_until(self, action["until"])
        if typ == "wait_hour":
            return self._wait_or_mend
        if typ == "fast_travel":
            if refusal := self._kvatch_too_early(action["query"]) or self._sun_travel(action):
                return lambda: refusal
            return lambda: world_map.travel(self, action["query"])
        if typ == "set_hours":
            return lambda: skills.set_hours(self, action["hours"])
        if typ == "set_quantity":
            return lambda: skills.set_quantity(self, action["count"])
        if typ == "plan" and preparation.active(getattr(self, "goal", None)):
            return lambda: {"outcome": "goals_are_tracked", "frames": 0, "steps": 0,
                            "hint": "your_goals is kept from game data. Name the goal you work on in `goal`."}
        if typ == "plan":
            return lambda: {"outcome": "planned", "frames": 0, "steps": 0}
        if typ == "consult":

            def consult() -> dict[str, Any]:
                answer = {"topic": action["topic"], "frames": 0, "steps": 0}
                if action["topic"] == "goals" and preparation.active(getattr(self, "goal", None)):
                    return {**answer, "outcome": "read",
                            **tracker.view(self, self.cur, getattr(self, "_goal_stash", None))}
                if action["topic"] == "goals":
                    return {**answer, **self.progress.agenda.read(self, action.get("page", 1))}
                if action["topic"] == "trade":
                    return {**answer, **commerce.query(self, action)}
                if action["topic"] == "curiosity":
                    return {**answer, **curiosity.query(self, action.get("query", ""), action.get("page", 1))}
                if action["topic"] == "journal":
                    def journal() -> dict[str, Any]:
                        return quest_log.query(
                            self.quest_catalog, self.saved_journal, action.get("query", ""),
                            updates=self.quest_updates, page=action.get("page", 1),
                        )

                    result = journal()
                    # The one she asks about is the one she works on.
                    if len(result["quests"]) == 1 and result["quests"][0].get("entry"):
                        self.quest_updates.newest = result["quests"][0]["title"]
                        title = result["quests"][0]["title"]
                        if ahead := quest_spots.how(self, title) or quest_uses.how(
                                self, title) or quest_things.how(self, title) or hearsay.how(
                                    self, title) or quest_spots.aim(
                                        self, title) or quest_spots.mark(
                                            self, title) or quest_targets.how(self, title):
                            result["quests"][0]["next"] = ahead
                    if (
                        result["outcome"] == "pending_checkpoint" and self.cur.get("mode") == 1
                        and self.cur.get("active_quests") is None
                        and not str(action.get("query", "")).casefold().startswith("history ")
                    ):
                        page = world_map.read_quests(self)
                        answer.update(steps=page["steps"], frames=page["frames"])
                        self.quest_updates.shown(page["entries"])
                        result = journal()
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
                    if len(result.get("quests") or ()) <= 3:
                        for row in result.get("quests") or ():
                            row.update(errands.in_the_pack(self, str(row.get("entry") or "")) or {})
                            if price := sought.terms(self, str(row.get("title") or "")):
                                row["price"] = price
                    if result.get("outcome") == "read" and any(
                        row.get("title") == "Tutorial" for row in result.get("quests") or []
                    ):
                        result["tutorial_note"] = (
                            "Tutorial journal entries are optional lesson tips, not a required "
                            "checklist. A completed lesson can leave its line in the journal. If "
                            "the entry stays the same after two honest attempts, stop repeating "
                            "that loop and continue the main goal. Tutorial tips do not block the "
                            "route out."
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
                    if query.startswith("focus ") and preparation.develops(self.goal):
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
                    if query and not page and self.guide.reference:
                        if entry := quest_guide.consult(self, query):  # one per quest (AI-585)
                            return {**answer, **entry}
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
                            if passage and not quest_guide.relates(query, passage):
                                passage = None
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
                if PlaySession._mark_destroyed(self, self.survey):
                    result["destroyed_note"] = PlaySession.DESECRATED_ALTARS
                if note := PlaySession._cure_spell_note(self, action["query"], self.survey):
                    result["cure_note"] = note
                if note := vision.shut_note(self.survey):
                    result["shops"] = note
                if note := shelves.note(self, action["query"]):
                    result["where_to_get_it"] = note
                if access := vision.book_access(self.survey):
                    result["book_access"] = access
                if quotes := PlaySession._lesson_quotes(self, self.survey):
                    result["known_lesson_prices"] = quotes
                words = set(action["query"].casefold().split())
                if {"repair", "service"} <= words or {"repair", "services"} <= words:
                    # AI-251 v17c surveyed "repair service" for Armorer practice, twice.
                    result["paid_repair"] = V3.PAID_REPAIR
                if words & {"bed", "beds"} and self.saved_stats and advancement.summary(
                    self.saved_stats, self.prior_stats
                ).get("ready_to_level_up") is False and not any(
                        V3.NIGHT.search(text) for text in quest_log.current(self).values()):
                    # DeepSeek chased an inn bed it would have to pay for while not ready (AI-251).
                    result["level_check"] = (
                        "Not ready to level up at the last save. Sleeping now only passes time. "
                        "Don't rent a room for this. Return to practice and work."
                    )
                if vision.remote_item_matches(self.survey):
                    result["hint"] = (
                        "Only mapped items in other areas matched. If you expected one here, "
                        "check its full name and confirm the assignment in your journal or briefings. "
                        "Some items appear only after a quest update."
                    )
                if vision.itself(self, action["query"]):
                    result["hint"] = f"{vision.HERE} The survey lists the doors not yet tried here."
                if not self.survey:
                    memory = getattr(getattr(self, "progress", None), "curiosity", None)
                    if memory and (meeting := memory.meeting(action["query"])):
                        result["previous_meeting"] = meeting
                    if seen := vision.last_seen_by_door(self, action["query"]):
                        result["last_seen"] = seen
                    elif schedule := vision.schedule_hint(self, action["query"]):
                        result["schedule_leads"] = schedule
                    elif ways := vision.ways_instead(self, action["query"]):
                        # "Torture Chamber" is a room without a name of its own. Veyra stood in the house
                        # that holds it, was shown the way out first and took it.
                        goals = vision.laid_out(self, quest_spots.in_here(self))
                        self.survey = [{**row, "i": i} for i, row in enumerate([*goals, *ways])]
                        # Looked for again as she walks on: her own plane stands for its untried doors.
                        self.survey_query = "exits" if P.is_interior(self.cur) else (
                            self.world.place(self.cur["cell_id"]))
                        out = "ways out" if P.is_interior(self.cur) else "doors not yet tried"
                        result["hint"] = (f"{vision.is_here(self, action['query'])} " + (
                            f"But {goals[0]['name']} goes on in this same building: that spot comes first, "
                            f"then the {out}." if goals else
                            f"The survey now lists the {out} of this place instead."))
                    else:
                        result["hint"] = vision.empty_survey_hint(action["query"])
                    if not_there := (vision.not_a_place(self, action["query"])
                                     or vision.nobody_there(self, action["query"])):
                        result["hint"] = not_there
                elif routine := vision.routine(self, action["query"]):
                    result["routine"] = routine
                if note := talk.not_given(self, action["query"]):
                    result["hint"] = note
                return result

            return search
        past = {"past_enemies": True} if action.get("past_enemies") else {}
        if typ == "travel" and not action.get("map_seen") and preparation.by_map(
            self, far := self.survey[action["option"]], action.get("on_foot")
        ):
            return lambda: preparation.ride(
                self, far, PlaySession._skill_for(self, {**action, "map_seen": True}))
        if typ == "travel":
            hit = self.survey[action["option"]]
            if hit.get("signpost"):  # AI-275 follow-up: a sign is never a destination
                return lambda: {
                    "outcome": "refused", "frames": 0, "steps": 0,
                    "hint": "That survey hit is a road sign, not a town: it only points the way. "
                            "Pick a door, gate or place instead.",
                }
            # AI-363: the same survey index can mean a long trip or a short escape.
            if os.environ.get("VIBQA_DUEL_ESCAPE_PAUSE") == "1" and not hit.get("_attacker"):
                ctrl = getattr(self, "_situation_ctrl", None)
                if ctrl and ctrl.critical_escape(action):
                    return lambda: vision.approach(self, hit, escape=True)
            return lambda: trip.errand(self, lambda: vision.approach(self, hit), **past)
        if typ == "wear":
            return lambda: self._chore(shed.put_on(self, action["item"]))
        if typ == "cast":
            return lambda: quest_uses.cast(self, action["item"], action.get("ref"))
        if typ == "drop" and action.get("item"):
            return lambda: shed.lay_down(self, action["item"])
        if typ == "drop" and action.get("option") is None:
            return lambda: shed.lighten(self)
        if typ == "drop":
            return lambda: skills.menu_select(self, action["option"], drop=True)
        if typ == "go_to":
            if "marker" in action:
                return lambda: skills.go_to_marker(self, int(action["marker"]))
            if self.new_game and heels.runs_to(self, action["ref"]):
                past = {"past_enemies": True}
            return lambda: trip.errand(self, lambda: skills.go_to(self, action["ref"]), **past)
        if typ == "attack":
            if self.new_game:
                if any(ref == action["ref"] for ref, _ in companions.turned(self, self.cur)) and (
                        alignment.of(self).moral != "evil"):
                    return lambda: truce.offer(self, action["ref"])  # a friend whom her blow hit (AI-614)
                foe = skills._find(self.cur, action["ref"])
                if foe and quest_guide.to_bear(self, self.name_of(foe["ref"], foe["base"])):
                    return lambda: skills.endure(self)
                combat_memory(self).companions.strikes_at = action["ref"]
                if refusal := care.no_fight(self, action["ref"]) or reach.refusal(self.cur, action["ref"]):
                    return lambda: refusal
                if at_once := archery.plan(self, action["ref"], lambda: care.attack(
                        self, action["ref"], action.get("style", "auto"))):
                    return at_once
                if refusal := (immunity.refusal(self, action["ref"])
                               or self._known_too_strong(action["ref"])):
                    return lambda: refusal
                def fight() -> dict[str, Any]:
                    before = chores.outfit(self)
                    ref = action["ref"]
                    self._practice_fight = chores.practice_fight(self, ref)
                    self._practice_over = chores.watch_cost(self, ref)
                    # Armor first: drawing the other weapon bars taking it off (nat_01_za t2061, Codex).
                    dressed = chores.ready_armor(self, action["ref"])
                    drawn = chores.ready_weapon(self, action["ref"])
                    # What was taken off on purpose did not break (nat_01_t: five whole pieces "broken").
                    self._fight_worn = PlaySession._worn_gear(self.cur)
                    self._fight_arm = immunity.in_hand(self.cur)
                    during = chores.worn_names(self)

                    def strike() -> dict[str, Any]:
                        return chores.around(self, lambda: care.attack(
                            self, action["ref"], action.get("style", "auto")), action["ref"])

                    def engage() -> dict[str, Any]:
                        if preparation.career(self) and chores.weak_shooter(self.cur, action["ref"]):
                            return chores.run_down(self, action["ref"], strike)
                        return strike()

                    try:
                        out = engage()
                        if out.get("outcome") == "practice_over":
                            self._practice_fight, self._practice_over = False, None
                            if out.get("why") == "costs too much" and (foe := skills._find(self.cur, ref)):
                                self.__dict__.setdefault("_dear_foes", set()).add(foe["base"])
                            PlaySession._note_broken_gear(self, self._fight_worn, out)
                            back = chores.redress(self, before, during)
                            chores.ready_weapon(self, ref, earnest=True)
                            self._fight_worn = PlaySession._worn_gear(self.cur)
                            self._fight_arm = immunity.in_hand(self.cur)
                            drawn = dressed = None  # nothing left to put back
                            real = engage()
                            total = {k: (out.get(k) or 0) + (real.get(k) or 0)
                                     for k in ("steps", "frames", "swings")}
                            out = {**out, **real, **total, "practice_over": out.get("why"), "back_on": back}
                        while out.get("outcome") == "no_effect" and (
                                foe := immunity.unhurt(self, action["ref"])):
                            immunity.learn(self, foe["base"])
                            if not (other := immunity.draw(self)):
                                out = {**out, "hint": immunity.advice(self, foe)}
                                break
                            self._fight_worn, drawn = PlaySession._worn_gear(self.cur), other
                            self._fight_arm = immunity.in_hand(self.cur)
                            real = engage()
                            total = {k: (out.get(k) or 0) + (real.get(k) or 0)
                                     for k in ("steps", "frames", "swings")}
                            out = {**out, **real, **total}
                    finally:
                        self._practice_fight, self._practice_over = False, None
                    if drawn or dressed:
                        # Judged before the clothes go back on: what fell off in the fight is broken.
                        self._fight_ended = self.cur
                        if back := chores.redress(self, before, during):
                            out = {**out, "back_on": back}
                    if out.get("outcome") in ("killed", "other_killed") and (
                            fetched := shed.take_back(self)):
                        out = {**out, "picked_up_again": fetched}
                    if out.get("outcome") in ("killed", "other_killed") and (full := recharge.tend(self)):
                        out = {**out, "recharged": full["recharged"]}
                    return {**out, **({"fought_with": drawn} if drawn else {}),
                            **({"outfit": dressed} if dressed else {})}

                return lambda: self._watch_fight(action["ref"], fight)
            return lambda: skills.attack(self, action["ref"])
        if typ == "menu_select":
            return lambda: self._menu_select_then_settle(int(action["option"]))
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
        self.why = None
        self._in_skill = bool(getattr(self.opt, "real_time", False))
        self._cut_walk_clear_ahead = 0.0
        try:
            res = fn() if fn is not None else skills.go_to(self, action["ref"])
        except BaseException:
            self._cut_walk_clear_ahead = 0.0
            raise
        finally:
            self._in_skill = False
        if action.get("type") not in ("go_to", "travel") or res.get("outcome") not in (
            "quest_moved_on", "interrupted"
        ):
            self._cut_walk_clear_ahead = 0.0
        self.stand_still()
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
        PlaySession._remember_turn(self, rec)  # _play adds the final observation before committing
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
            "decision_mode": self.opt.decision_mode,
            **({"minds": self.driver.told()} if hasattr(self.driver, "told") else {}),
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
        if code := checkpoints.code_id():
            self.manifest["code"] = code
        if self.clean_origin:
            self.manifest["origin_assisted"] = self.clean_origin["assisted"]
        if self.new_game:
            self.manifest["opportunity_references"] = opportunities.reference_sources()
        if self.guide:
            self.manifest["walkthrough"] = self.guide_plan
        journal.write_once(self.dir / "manifest.json", self.manifest)
        if isinstance(self.turns, TurnRing):
            # Writer counters reflect committed rows at seal time. The live ring also
            # includes the current decision while its postconditions are being gathered.
            self._chapters = ChapterWriter(self.dir, capacity=128, subprocess_pack=True)
        self.state = "starting"
        self._status(force=True)
        meter = running.Meter(self.dir / "proc_metrics.jsonl", self._game_now)
        meter.start()
        player = threading.get_ident()
        watch = running.HangWatch(lambda: self.seq if self.state == "playing" else None,
                                  lambda: running.raise_in(player, Hung))
        watch.start()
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
                # Per attempt: a failed retry must not inherit an earlier attempt's check. A crash
                # or timeout before the first observation is a failed load too (save audit F2/F3:
                # L5_terra_100 exited 0xC0000005 right after loading and left no load record).
                first_check = None
                obs0: dict[str, Any] | None = None
                try:
                    self._launch()
                    obs0 = self.cur = self._wait_obs(0, self.opt.obs_timeout_s)
                    if drawn := running.drawn_size(self.proc.pid):
                        self.opt.width, self.opt.height = drawn
                    self._opening_frame()
                    obs0 = self.cur
                    if obs0.get("active_quests") is not None:
                        self.quest_updates.observe(obs0)
                    self._derive_body(self.cur)
                    reach.observe(self, self.cur)
                    attackers.observe(self, self.cur)  # a foe already swinging on the loaded frame
                    self.world0 = int(self.cur.get("world_frame", 0))
                    self.manifest["frame0"] = self.frame0
                    first_check = self._first_obs_check(self.cur)
                finally:
                    if self.node is not None:  # the save tree's reload check (append-only, per node)
                        chk = first_check or {
                            "ok": False, "obs_cell": (obs0 or {}).get("cell_id"),
                            **({} if obs0 else {"error": "no first observation"}),
                        }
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
            self._append("errors.jsonl", {"at": _now(), "seq": self.seq, "error": detail,
                                          "trace": traceback.format_exc()[-6000:]})
        finally:
            self.state = "stopping"
            watch.finish()
            meter.finish()
            if self.running and self.proc is not None:
                self.running["usage"] = running.usage(self.proc.pid)
            parked = False
            try:
                if parked := self._leave_running(stop_reason):
                    game["final"], self.proc = {"parked": True, "exit_code": None}, None
                else:
                    game["final"] = self._stop_game()
            except Exception as exc:  # noqa: BLE001
                game["final"] = {"error": str(exc)}
            code = game["final"].get("exit_code")
            self._settle_frames(stop_reason in packing.CRASHED or is_crash_exit_code(code))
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
            if stop_reason in ("symbols_refused", "host_busy", "shim_missing", "disk_full"):
                self.verdict = {"verdict": "refused", "reasons": [stop_reason, detail]}
            try:
                self.run_outcome = self._summarize_run(stop_reason)
            except Exception as exc:  # noqa: BLE001 - a summary must never cost the result
                self.run_outcome = {"label": "error", "headline": f"Summary failed: {exc}", "done": {}}
            # Only this session's game: other agents' sweeps and play sessions run alongside.
            gpid = getattr(self.proc, "pid", None)
            leftovers = (
                [f"{self.exe.name}:{gpid}"]
                if isinstance(gpid, int) and probe_process(gpid)[0] == "alive"
                else []
            )
            sandbox_removed = False
            if not self.opt.keep_sandbox and not parked:
                try:
                    safe_remove_sandbox(self.sandbox)
                    sandbox_removed = not self.sandbox.exists()
                except (OSError, RuntimeError) as exc:
                    detail = (detail + f"; sandbox removal failed: {exc}").strip("; ")
            counts = PlaySession._counts(self)
            result = {
                "session_id": self.id,
                "finished_at": _now(),
                "stop_reason": stop_reason,
                "detail": detail,
                "verdict": self.verdict.get("verdict"),
                "verdict_reasons": self.verdict.get("reasons"),
                "judge_checks": self.verdict.get("checks"),
                "outcome": self.run_outcome,
                "failure_context": self.progress.failure(
                    stop_reason, self.guide.current() if self.guide else None
                )
                if self.new_game and stop_reason in (
                    "dead", "load_menu", "stalled", "give_up", "max_turns", "max_active_ms", "wall_limit"
                )
                else None,
                "last_gain": {"turn": self.gains.since, "what": self.gains.last,
                              "decisions_since": self.gains.dry},
                "stranded": self.strand.told(),
                "walkthrough": self.guide.report() if self.guide else None,
                "model_turns": counts.model_turns,
                "harness_turns": counts.harness_turns,
                "records": counts.records,
                "tokens": self.tokens,
                "cost_usd": round(self.cost, 6) if self.cost is not None else None,
                "model_calls": self.model_calls,
                "virtual_ms": self._t_ms(),
                "wall_s": round(time.monotonic() - self.t_start, 1),
                "first_obs_check": first_check,
                "preroll": prerolls,
                "game": game,
                "running": {**self.running, "parked": parked} if self.running else None,
                "handover": self.handed_over,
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
            defer = parked and "result_write_error" not in result
            try:
                self._flush_turn_writer()
            except (OSError, SessionEnd) as exc:
                self._chapter_error = self._chapter_error or str(exc)
            self._stop_turn_writer()
            self._close_turn_events()
            if self._chapters:
                try:
                    self._chapters.close(defer_pack=defer)
                except OSError as exc:
                    self._chapter_error = str(exc)
                if self._chapter_error:
                    result["chapter_error"] = self._chapter_error
                    print(f"Could not seal {self.id}: {self._chapter_error}", file=sys.stderr)
            self._report_crashes(stop_reason, game)
            if defer:
                for j in self._journals.values():
                    j.close()
                try:
                    packing.start_worker("--finalize", self.dir)
                except OSError:
                    try:
                        packing.finalize(self.dir)
                    except packing.FAILED as exc:
                        print(f"Could not finalize {self.id}: {exc!r}", file=sys.stderr)
            else:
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
                try:  # where the time went, next to the record it is read from (AI-578)
                    review.write(self.dir)
                except (OSError, ValueError, KeyError, TypeError) as exc:
                    print(f"Could not review {self.id}: {exc!r}", file=sys.stderr)
        if defer:
            return result
        if (
            self.opt.sample_interactions and self.node and self.quest_catalog and self.nodes
            and self.driver.name in PLAYED_BY_MODEL and preparation.develops(self.goal)
            and not result.get("result_write_error")
            and (result.get("sandbox_removed") is True or (result.get("running") or {}).get("parked"))
            and not result.get("oblivion_processes_after") and not self.forced_stop
        ):
            # Audit only the finished, closed recording. Leave the live reference frozen.
            try:
                work_history.capture_review(self.dir.parent, self.id, self.quest_catalog)
            except (OSError, ValueError) as exc:
                print(f"Could not archive work review for {self.id}: {exc}", file=sys.stderr)
        if os.environ.get("VIBQA_PLAY_UNPACKED") != "1":
            try:
                result["packed"] = {**packing.pack(self.dir), **retention.shrink(self.dir)}
            except packing.FAILED as exc:  # storage must never change a verdict
                print(f"Could not pack {self.id}: {exc!r}", file=sys.stderr)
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
