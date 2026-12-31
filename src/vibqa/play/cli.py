"""`vibqa play start|status|act|pause|resume|stop` (docs/AI_PLAY_POC_SPEC.md 6.5)."""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import uuid
from dataclasses import replace
from datetime import UTC
from pathlib import Path
from time import monotonic
from typing import Any, Literal, get_args

from vibqa.config import AppConfig
from vibqa.play.drivers import MODEL_DRIVERS
from vibqa.play.judge import is_new_game_lineage
from vibqa.play.recovery import MAX_RECOVERIES, recovery_node

LimitMode = Literal["combined", "turns", "wall", "active", "unlimited"]
ALIGNMENT_HELP = ("The character's moral compass, for life: lawful_good, neutral_good, chaotic_good, "
                  "lawful_neutral, true_neutral, chaotic_neutral, lawful_evil, neutral_evil, chaotic_evil or "
                  "random. Default: what the save or the character file says")


def add_play_parser(sub: Any) -> None:
    play = sub.add_parser("play", help="AI play proof of concept: one model-driven headless session")
    psub = play.add_subparsers(dest="play_cmd", required=True)
    inspect_turn = psub.add_parser("explain", help="Explain one recorded journal or chapter turn")
    inspect_turn.add_argument("session_or_chapter", help="Session ID, chapter directory or seal.json path")
    inspect_turn.add_argument("--at", type=int, required=True, help="Journal turn number")
    bench = psub.add_parser("benchmark", help="Measure inventory and combat rules offline")
    bench.add_argument("--suite", choices=("all", "inventory", "combat"), default="all")
    bench.add_argument("--candidate", choices=("legacy", "fight-model", "inventory-model"), default="legacy",
                       help="Score one candidate, retaining the legacy adapter for the other suite")
    bench.add_argument("--through-session", metavar="ID",
                       help="Start at this session in newest-first order, then apply --recent")
    bench.add_argument("--recent", type=int, metavar="N", help="Newest N completed sessions with turn logs")
    bench.add_argument("--json-out", type=Path, help="Write a baseline report outside the session archive")
    gate = psub.add_parser("replay-gate", help="Check recorded play contracts offline")
    gate.add_argument("--manifest", type=Path, help="Use an explicit play-replay/1 manifest")
    gate.add_argument("--suite", choices=("all", "walk", "combat", "menu", "post"), default="all")
    gate.add_argument("--case", metavar="ID", help="Run a single case plus its family control")
    gate.add_argument("--explain", action="store_true", help="Show every case and its contract")
    gate.add_argument("--deadline-s", type=float, default=55, help="Internal time limit in seconds (max 55)")
    gate.add_argument("--json-out", type=Path, help="Write machine-readable results")
    usage = psub.add_parser("storage", help="Read-only session disk usage and potential frame savings")
    usage.add_argument("--session", help="Inspect one session")
    usage.add_argument("--limit", type=int, default=20, help="Largest sessions to print (default 20)")
    usage.add_argument("--json", action="store_true", help="Full report including every session and day")
    small = psub.add_parser("pack", help="Pack the logs of finished sessions, and their pictures (H-520)")
    small.add_argument("session_ids", nargs="*")
    small.add_argument("--all", action="store_true", help="Every session that ended a day ago or earlier")
    small.add_argument("--pictures", action="store_true", help="PNG to WebP too, except after a crash")
    small.add_argument("--shard", default="0/1", metavar="K/N", help="With --all: the Kth of N parts")
    small.add_argument("--check", action="store_true", help="Read back what is packed, change nothing")
    small.add_argument("--undo", action="store_true", help="The logs of the named sessions as they were")

    inv = psub.add_parser("investigate", help="Find and test a checkpoint interaction on both engines")
    inv.add_argument("sessions", nargs="+", help="Clean New Game or earned continuation sessions to search")
    inv.add_argument("--build-id", type=int, required=True)
    inv.add_argument(
        "--compare-build-id", type=int, help="Repeat on a second build against the same Retail captures"
    )
    inv.add_argument(
        "--kind", choices=("cell_change", "inventory", "dialogue", "combat", "skill_book", "level_up",
                           "greeting_reward", "keyed_door", "journal_update", "training", "barter"),
        help="Restrict discovery to an interaction type",
    )
    mode = inv.add_mutually_exclusive_group()
    mode.add_argument("--discover-only", action="store_true", help="Inspect local evidence without games")
    mode.add_argument("--promote", action="store_true", help="Register a verified case for ordinary sweeps")
    inv.add_argument(
        "--resume-comparison", metavar="ID", help="Run only an investigation's pending comparison"
    )

    st = psub.add_parser("start", help="Start a session and run it to the end (foreground)")
    st.add_argument("--build-id", type=int, required=True)
    st.add_argument("--breadcrumbs", type=Path, help="Frozen advice snapshot from play breadcrumbs learn")
    st.add_argument("--walkthrough", help="Walkthrough text, Markdown or JSON file, or off to disable")
    st.add_argument(
        "--goal",
        default="weye_exit",
        help="Goal ID. new_game starts at the title. deliver_amulet continues via --from-node.",
    )
    st.add_argument(
        "--archetype",
        default="",
        help="Per-session build preference appended to the model's goal text "
        "(for example a class and birthsign).",
    )
    st.add_argument("--alignment", default="", help=ALIGNMENT_HELP)
    st.add_argument(
        "--driver",
        choices=(*MODEL_DRIVERS, "mock", "external"),
        default=None,
        help="Default: [play.roles.driver] provider",
    )
    st.add_argument(
        "--decision-mode",
        choices=("classic", "situation-v1", "rt-play"),
        default="classic",
        help="'classic' (default), 'situation-v1' (the game stops while the driver chooses) or 'rt-play' "
        "(it never stops: a decision model picks the moves and a planner works in the background)",
    )
    st.add_argument("--decision-provider", default="gemini-decision", help="rt-play: who picks each move")
    st.add_argument("--decision-model", default="", help="rt-play: default is the provider's own")
    st.add_argument("--decision-effort", default="low")
    st.add_argument("--planner-provider", default="claude-cli", help="rt-play: who plans, or 'off'")
    st.add_argument("--planner-model", default="", help="rt-play: default is the provider's own")
    st.add_argument("--planner-effort", default="low")
    st.add_argument("--model", help="Model ID for the selected provider, or [play.roles.driver] model")
    st.add_argument("--reasoning-effort", help="Codex CLI or DeepSeek reasoning effort, e.g. low or high")
    st.add_argument(
        "--driver-base-url", help="OpenAI-compatible or DeepSeek API base URL including version path"
    )
    st.add_argument("--driver-api-key-env", help="Name of the environment variable holding the API key")
    st.add_argument(
        "--driver-images",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Allow screenshot requests during New Game and its continuations (disable for text-only models)",
    )
    st.add_argument(
        "--start-seed",
        default="none",
        help="Integer seed for the randomized pre-roll, or 'none' for the save's own spawn",
    )
    st.add_argument(
        "--mock-plan",
        default="scan_then_activate",
        choices=(
            "noop",
            "fixed_list",
            "scan_then_activate",
            "stale",
            "bad_replies",
            "goto_door",
            "go_fish",
            "venerable_vintage",
        ),
    )
    st.add_argument("--mock-file", default=None, help="JSON list of replies for --mock-plan fixed_list")
    st.add_argument(
        "--mock-no-activate", action="store_true", help="scan_then_activate waits instead (control)"
    )
    st.add_argument(
        "--stale-inner", default="scan_then_activate", help="Mock plan wrapped by --mock-plan stale"
    )
    st.add_argument(
        "--limit-mode", choices=get_args(LimitMode), default="combined",
        help="Stop on the first configured limit (combined), one selected limit, or no run budget.",
    )
    st.add_argument("--max-turns", type=int, default=None)
    st.add_argument(
        "--recoveries",
        type=int,
        choices=range(MAX_RECOVERIES + 1),
        default=None,
        help="New Game branch retries after death, a load screen or a stall (model drivers default to 1)",
    )
    st.add_argument("--career", type=Path, help="What this character lost before, written by `play career`")
    st.add_argument("--driver-timeout-s", type=float, default=None)
    st.add_argument("--wall-limit-s", type=float, default=4 * 3600.0)
    st.add_argument("--max-active-ms", type=int, default=15 * 60 * 1000)
    st.add_argument("--hold-timeout-s", type=int, default=900)
    st.add_argument(
        "--hold-delays",
        default="",
        help="Comma list of real seconds to wait before each act file (T4 hold measurement)",
    )
    st.add_argument("--keep-sandbox", action="store_true")
    st.add_argument("--width", type=int, default=640, help="Game window width in pixels (320..3840)")
    st.add_argument("--height", type=int, default=480, help="Game window height in pixels (240..2160)")
    st.add_argument("--music", action="store_true", default=False,
                    help="Enable in-game music (bMusicEnabled=1)")
    st.add_argument("--keep-game", action="store_true",
                    help="Leave the game running at the end, for a session with --take-over")
    st.add_argument("--take-over", type=Path,
                    help="Load the save in this running game (the career's game.json)")
    st.add_argument(
        "--allow-console",
        action="store_true",
        help="Explicitly allow the restricted tcl console action (needed only for off-path recovery).",
    )
    st.add_argument(
        "--real-time", action="store_true",
        help="The game runs at 60 frames a second while a skill is at the controls, and stops only while the "
             "model chooses. Without it the game also stands still between the steps of a skill",
    )
    st.add_argument(
        "--lab",
        action="store_true",
        help="Fight lab (AI-276): also allow console 'player.placeatme <id> <n>' and "
        "'player.restoreav <stat> <n>' for setting up repeatable fights. Implies --allow-console.",
    )
    st.add_argument(
        "--skip-idle-check",
        action="store_true",
        help="Do not refuse to start when batches, runs or Oblivion processes are active",
    )
    st.add_argument(
        "--senses",
        type=int,
        choices=(1, 2, 3),
        default=1,
        help="1: session 1; 2: nearby, hp, go_to (spec 14); 3: compass, menus, combat, swimming (spec 16)",
    )
    st.add_argument("--session-id", default=None)
    st.add_argument("--label", default="")
    st.add_argument(
        "--from-node",
        default="",
        help="Start from a save-tree node (`vibqa play nodes`) instead of the goal's seed save",
    )
    st.add_argument(
        "--cross-build",
        action="store_true",
        help="Allow --from-node with a node saved on another build (recorded in the verdict)",
    )
    st.add_argument(
        "--no-checkpoints",
        action="store_true",
        help="Do not quicksave a save-tree node when a watched quest stage completes",
    )

    st.add_argument(
        "--sample-interactions", action="store_true",
        help="Save up to eight quiet approaches per New Game session for later replay investigation",
    )

    life = psub.add_parser("career", help="Play one character from a new game on, part after part, "
                                          "also after a death (AI-379)")
    life.add_argument("name", help="Session names start with it. An existing career goes on where it was")
    life.add_argument("--build-id", type=int, default=None)
    life.add_argument("--character", default="knight", help="A file in play/characters")
    life.add_argument("--alignment", default="", help=ALIGNMENT_HELP)
    life.add_argument("--driver", choices=MODEL_DRIVERS, default=None)
    life.add_argument("--model", default=None)
    life.add_argument("--reasoning-effort", default=None)
    life.add_argument("--decision-mode", choices=("situation-v1", "rt-play"), default=None,
                      help="After the new game. Default: what this career had before, else situation-v1")
    life.add_argument("--sessions", type=int, default=None, help="Stop after this many sessions")
    life.add_argument("--from-node", default="", help="Go on from this save")
    life.add_argument("--part", default="", help="Go on with this part")
    life.add_argument("--show", action="store_true", help="Print the state and leave")

    ho = psub.add_parser("handover", help="Ask a running career session to hand over at its next save")
    ho.add_argument("name", help="Career name")

    bc = psub.add_parser("breadcrumbs", help="Learn optional advice from audited tutorial runs")
    learn = bc.add_subparsers(dest="operation", required=True).add_parser("learn")
    learn.add_argument("sessions", nargs="+", metavar="SESSION")
    learn.add_argument("--out", type=Path, required=True, help="New immutable snapshot path")
    learn.add_argument("--base", type=Path, help="Review runs that used this frozen snapshot")
    learn.add_argument("--review-dir", type=Path, help="Save new reviews separately when re-auditing")

    nd = psub.add_parser("nodes", help="List save-tree nodes (milestone saves reached by play)")
    nd.add_argument("--goal", default=None)

    oc = psub.add_parser("outcome", help="How finished sessions went and what they did, from game data")
    oc.add_argument("session_ids", nargs="*", help="Sessions (default: the --recent newest)")
    oc.add_argument("--recent", type=int, default=10)
    oc.add_argument("--write", action="store_true", help="Store it in each result.json (AI-340 backfill)")

    qualify = psub.add_parser("qualify", help="Verify all four level-ups from an earned checkpoint chain")
    qualify.add_argument("start_node", help="Locked level 1 checkpoint")
    qualify.add_argument("end_node", help="Last earned checkpoint of the campaign")

    sh = psub.add_parser(
        "situation-shadow",
        help="Run experimental Situation Model v1 passively in shadow mode over a recorded session",
    )
    sh.add_argument("session_id", help="Recorded session ID containing turns.jsonl")
    sh.add_argument("--out", type=Path, default=None, help="Optional output directory for shadow logs")

    sl = psub.add_parser(
        "situation-learn",
        help="Offline learning loop: score Situation Model v1 sessions and update priors/cards",
    )
    sl.add_argument("sessions", nargs="+", help="One or more completed session IDs")
    sl.add_argument("--write", action="store_true", help="Write updated priors.json and cards.json")

    for name, hlp in (
        ("status", "Print the current status (or the result once finished)"),
        ("pause", "Pause before the next model turn"),
        ("resume", "Resume a paused session"),
        ("stop", "Stop the session at a control boundary"),
    ):
        p = psub.add_parser(name, help=hlp)
        p.add_argument("session_id")
        if name == "stop":
            p.add_argument("--kill-game", action="store_true", help="Also ask the shim to quit mid-turn")

    act = psub.add_parser("act", help="Answer the pending turn of an external-driver session")
    act.add_argument("session_id")
    act.add_argument("reply", help='Reply JSON, e.g. \'{"action":{"type":"look","yaw_deg":-60}}\'')


def _outcome_cmd(cfg: AppConfig, args: argparse.Namespace) -> int:
    """AI-340: print (and with --write, store) each finished session's run outcome."""
    from vibqa.play import outcome, world
    from vibqa.play.esm_names import load_index
    from vibqa.play.protocol import fmt_id, parse_hex_id
    from vibqa.play.session import sessions_root

    root = sessions_root(cfg)
    if args.session_ids:
        dirs = [_session_dir(cfg, sid) for sid in args.session_ids]
    else:
        done = [d for d in root.iterdir() if d.is_dir() and (d / "result.json").is_file()]
        dirs = sorted(done, key=lambda d: (d / "result.json").stat().st_mtime)[-args.recent:]
    esm = cfg.game_dir / "Data" / "Oblivion.esm"
    names = load_index(esm, root / "_cache") if esm.is_file() else None
    places = world.load(esm, root / "_cache") if esm.is_file() else None

    def ident(form):
        return fmt_id(parse_hex_id(form)) if form else None

    def name_of(ref, base):
        if names is None:
            return None
        found = names.name_of(ident(ref), ident(base))
        if not found and places is not None and (parse_hex_id(base) or 0) >> 24 not in (0, 0xFF):
            found = places.placed_name(ref)
        return found

    for d in dirs:
        run = outcome.summarize_session(
            d, name_of=name_of,
            place_of=(lambda c: places.place(c) or None) if places else None,
            label_of=(lambda c, p: places.location_label(c, p) or None) if places else None,
        )
        if run is None:
            continue
        print(f"{d.name}  {run['label']:<11}  {run['headline']}")
        if args.write:
            path = d / "result.json"
            res = json.loads(path.read_text(encoding="utf-8"))
            res["outcome"] = run
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(res, indent=2), encoding="utf-8")
            tmp.replace(path)
    return 0


def _session_dir(cfg: AppConfig, sid: str) -> Path:
    from vibqa.play.session import sessions_root

    d = sessions_root(cfg) / sid
    if not d.is_dir():
        raise SystemExit(f"no session {sid} under {sessions_root(cfg)}")
    return d


def _control(d: Path, cmd: str) -> None:
    """Append one command line; the session reads complete lines past its offset (vibqa.play.journal)."""
    from datetime import datetime

    line = {"id": uuid.uuid4().hex[:12], "cmd": cmd, "at": datetime.now(UTC).isoformat()}
    with open(d / "control.jsonl", "ab") as fh:
        fh.write((json.dumps(line) + "\n").encode("utf-8"))


def request_stop(d: Path, *, kill_game: bool = False) -> None:
    """Leave a reusable game alive unless the operator explicitly requests a hard stop."""
    _control(d, "stop")
    if not kill_game:
        return
    for mb in d.glob("mailbox*"):
        if mb.is_dir() and not (mb / "stop").exists():
            (mb / "stop").write_text("stop\n", encoding="ascii")


def own_goals(goal_id: str) -> bool:
    from vibqa.play import judge, preparation

    try:
        return preparation.active(judge.load_goal(goal_id))
    except FileNotFoundError:
        return False


def _make_driver(cfg: AppConfig, args: argparse.Namespace, session_dir: Path, rules: str) -> Any:
    from vibqa.play.drivers import ClaudeCliDriver, ExternalDriver, MockDriver
    from vibqa.play.protocol import reply_schema

    if args.decision_mode == "rt-play":
        from vibqa.rt_play import minds

        return minds.make(
            cfg, decision_provider=args.decision_provider, decision_model=args.decision_model,
            decision_effort=args.decision_effort, planner_provider=args.planner_provider,
            planner_model=args.planner_model, planner_effort=args.planner_effort,
            workdir=session_dir / "driver_cwd")

    senses = int(getattr(args, "senses", 1) or 1)
    if senses >= 3:
        from vibqa.play.v3 import reply_schema_v3

        schema = reply_schema_v3(clean=is_new_game_lineage(getattr(args, "goal", "")))
        if own_goals(getattr(args, "goal", "")):
            # Goals are kept from game data. Each decision names the one it serves.
            from vibqa.play import tracker

            schema["properties"]["goal"] = {"type": "string", "enum": list(tracker.IDS)}
            schema["properties"]["action"]["properties"]["type"]["enum"].remove("plan")
    else:
        schema = reply_schema(senses)

    provider = args.driver or cfg.play.driver_provider
    timeout = args.driver_timeout_s if args.driver_timeout_s is not None else cfg.play.driver_timeout_s
    model = (
        args.model
        if args.model is not None
        else (cfg.play.driver_model if provider == cfg.play.driver_provider else "")
    )
    if provider in MODEL_DRIVERS and (
        not model or model != model.strip() or model.startswith("-") or any(ord(c) < 32 for c in model)
    ):
        raise SystemExit(f"Specify --model for {provider}")
    if provider == "deepseek" and getattr(args, "driver_images", None):
        from vibqa.play.deepseek_driver import deepseek_accepts_images

        if not deepseek_accepts_images(model):
            raise SystemExit(
                f"{model} is text-only: use --no-driver-images or choose deepseek-flash"
            )
    if args.reasoning_effort and provider not in ("codex-cli", "deepseek", "claude-cli"):
        raise SystemExit("--reasoning-effort requires --driver codex-cli, deepseek or claude-cli")
    if provider == "claude-cli" and args.reasoning_effort in ("none", "minimal"):
        raise SystemExit("claude-cli accepts --reasoning-effort low, medium, high, xhigh or max")
    if (args.driver_base_url or args.driver_api_key_env) and provider not in (
        "openai-compatible",
        "deepseek",
    ):
        raise SystemExit("Endpoint options require --driver openai-compatible or deepseek")
    if provider == "codex-cli":
        from vibqa.play.codex_driver import CodexCliDriver

        return CodexCliDriver(
            model,
            rules,
            workdir=session_dir / "driver_cwd",
            schema=schema,
            timeout_s=timeout,
            effort=args.reasoning_effort or cfg.play.driver_reasoning_effort or None,
        )
    if provider == "openai-compatible":
        from vibqa.play.chat_driver import ChatDriver

        # Never carry a configured key over to a different endpoint supplied on the command line.
        key_env = args.driver_api_key_env
        if key_env is None and not args.driver_base_url:
            key_env = cfg.play.driver_api_key_env
        driver = ChatDriver(
            model,
            rules,
            timeout_s=timeout,
            base_url=args.driver_base_url or cfg.play.driver_base_url,
            api_key_env=key_env or None,
            schema=schema,
        )
        if key_env and not os.environ.get(key_env):
            raise ValueError("The configured Chat API key environment variable is empty or missing")
        return driver
    if provider == "deepseek":
        from vibqa.play.deepseek_driver import DeepSeekDriver

        configured = provider == cfg.play.driver_provider
        key_env = args.driver_api_key_env
        if key_env is None and configured and not args.driver_base_url:
            key_env = cfg.play.driver_api_key_env or None
        driver = DeepSeekDriver(
            model,
            rules,
            timeout_s=timeout,
            base_url=args.driver_base_url or (cfg.play.driver_base_url if configured else "") or None,
            api_key_env=key_env or None,
            schema=schema,
            effort=args.reasoning_effort
            or (cfg.play.driver_reasoning_effort if configured else "")
            or None,
        )
        if driver.api_key_env and not os.environ.get(driver.api_key_env):
            raise ValueError(
                f"The configured DeepSeek API key environment variable {driver.api_key_env} "
                "is empty or missing"
            )
        return driver
    if provider == "claude-cli":
        return ClaudeCliDriver(
            model,
            rules,
            timeout_s=timeout,
            workdir=session_dir / "driver_cwd",
            schema=schema,
            effort=args.reasoning_effort or None,
        )
    if provider == "external":
        return ExternalDriver(session_dir)
    if provider == "mock":
        fixed = None
        if args.mock_file:
            fixed = json.loads(Path(args.mock_file).read_text(encoding="utf-8"))
        inner: Any = None
        if args.mock_plan == "stale":
            if args.stale_inner == "claude-cli":  # T13: the real model, always shown the first observation
                inner = ClaudeCliDriver(
                    args.model or cfg.play.driver_model,
                    rules,
                    timeout_s=timeout,
                    workdir=session_dir / "driver_cwd",
                    schema=schema,
                )
            else:
                inner = MockDriver(args.stale_inner, no_activate=args.mock_no_activate)
        return MockDriver(args.mock_plan, fixed_list=fixed, no_activate=args.mock_no_activate, inner=inner)
    raise SystemExit(f"unknown driver {provider!r}")


def resolve_on_stop_career_build_id(args: Any, cfg: AppConfig) -> int:
    """Upgrade a career session to `on_game_stop_build_id` when no older live game is parked.

    Keeps in-flight older `Oblivion64.exe` processes running across handovers from pre-update
    `play career` supervisors, switches to `on_game_stop_build_id` once the game stops, and
    preserves handover of a parked game that runs on any newer build. A game on 411 was replaced by one on
    408, which its supervisor still named, when 413 had become the newest.
    """
    build_id = int(args.build_id)
    career_path = getattr(args, "career", None)
    if not career_path or not hasattr(cfg, "artifacts_root"):
        return build_id
    cert_file = cfg.artifacts_root / "ops" / "certified_build.json"
    if not cert_file.is_file():
        return build_id
    try:
        cert = json.loads(cert_file.read_text(encoding="utf-8"))
        raw_target = cert.get("on_game_stop_build_id")
        if raw_target is None or isinstance(raw_target, bool):
            return build_id
        target = int(raw_target)
    except (OSError, ValueError, TypeError):
        return build_id
    if target <= build_id:
        return build_id
    career_ctx = Path(career_path)
    if career_ctx.parent.name == "context":
        from vibqa.play import career as career_mod

        st = career_mod.load(career_ctx.parent.parent)
        if isinstance(st, dict):
            if not st.get("auto_upgrade_build", True):
                return build_id
            rolled_back = {
                int(r["failed_build"])
                for r in (st.get("build_rollbacks") or ())
                if isinstance(r, dict) and "failed_build" in r
            }
            if target in rolled_back:
                return build_id
    take_over = getattr(args, "take_over", None)
    if take_over is not None:
        from vibqa.play import running

        take_over_path = Path(take_over)
        if running.waits(take_over_path):
            try:
                parked_build = json.loads(take_over_path.read_text(encoding="utf-8")).get("build")
                if int(parked_build) > build_id:
                    return int(parked_build)
            except (OSError, ValueError, TypeError):
                pass
            return build_id
    return target


def _start(cfg: AppConfig, args: argparse.Namespace) -> int:
    from vibqa.play import fight_settings

    fight_settings.apply()
    from vibqa.db import Database
    from vibqa.play.session import PlayOptions, PlaySession, driver_rules, new_session_id, sessions_root
    from vibqa.play.store import SESSION_ID_RE
    from vibqa.runners.viblivion_runner import _pick_viblivion_build

    clean = is_new_game_lineage(args.goal)
    rt = args.decision_mode == "rt-play"
    if rt and not args.real_time:
        raise SystemExit("--decision-mode rt-play requires --real-time")
    if clean or rt:
        args.senses = 3
    if clean:
        if args.goal != "new_game" and not args.from_node:
            raise SystemExit(f"{args.goal} requires --from-node from a verified New Game session")
    db = Database(cfg.db_path)
    try:
        build = dict(_pick_viblivion_build(db, resolve_on_stop_career_build_id(args, cfg)))
    finally:
        close = getattr(db, "close", None)
        if callable(close):
            close()
    exe = Path(str(build.get("exe_path") or ""))
    seed_raw = str(args.start_seed).strip().lower()
    seed = None if seed_raw in ("", "none", "null") else int(seed_raw)
    delays = [float(x) for x in args.hold_delays.split(",") if x.strip()]
    batch = None
    if getattr(args, "breadcrumbs", None):
        from vibqa.play.breadcrumb_store import load

        try:
            batch = load(args.breadcrumbs)
        except (OSError, ValueError) as exc:
            raise SystemExit(str(exc)) from exc
        if batch["scope"]["goal"] != args.goal or batch["scope"]["build"] != build["id"]:
            raise SystemExit("breadcrumb snapshot requires a matching goal and build")
    mode = args.limit_mode
    turns = args.max_turns if args.max_turns is not None else cfg.play.max_turns
    provider = args.driver or cfg.play.driver_provider
    selected_model = (
        args.model
        if args.model is not None
        else (cfg.play.driver_model if provider == cfg.play.driver_provider else "")
    )
    driver_images = cfg.play.driver_images if args.driver_images is None else args.driver_images
    if provider == "deepseek" and not rt:
        from vibqa.play.deepseek_driver import deepseek_accepts_images

        if not deepseek_accepts_images(selected_model):
            if args.driver_images:
                raise SystemExit(
                    f"{selected_model} is text-only: use --no-driver-images or choose deepseek-flash"
                )
            driver_images = False
    if not (320 <= args.width <= 3840):
        raise SystemExit("--width must be between 320 and 3840")
    if not (240 <= args.height <= 2160):
        raise SystemExit("--height must be between 240 and 2160")
    opt = PlayOptions(
        goal=args.goal,
        archetype=args.archetype,
        alignment=args.alignment,
        breadcrumbs=batch,
        walkthrough=args.walkthrough,
        start_seed=seed,
        max_turns=turns if mode in ("combined", "turns") else None,
        driver_timeout_s=args.driver_timeout_s
        if args.driver_timeout_s is not None
        else cfg.play.driver_timeout_s,
        wall_limit_s=args.wall_limit_s if mode in ("combined", "wall") else None,
        max_active_ms=args.max_active_ms if mode in ("combined", "active") else None,
        hold_timeout_s=args.hold_timeout_s,
        keep_sandbox=args.keep_sandbox,
        width=int(args.width),
        height=int(args.height),
        music_enabled=bool(args.music),
        skip_idle_check=args.skip_idle_check,
        hold_delays_s=delays,
        label=args.label,
        senses=args.senses,
        from_node=args.from_node,
        cross_build=bool(args.cross_build),
        checkpoints=not args.no_checkpoints,
        sample_interactions=args.sample_interactions,
        driver_images=driver_images,
        allow_console=args.allow_console or bool(getattr(args, "lab", False)),
        lab=bool(getattr(args, "lab", False)),
        real_time=bool(getattr(args, "real_time", False)),
        decision_mode=getattr(args, "decision_mode", "classic") or "classic",
        keep_game=bool(getattr(args, "keep_game", False)),
        take_over=json.loads(args.take_over.read_text(encoding="utf-8")) if getattr(
            args, "take_over", None) else None,
        career=json.loads(args.career.read_text(encoding="utf-8")) if getattr(args, "career", None) else None,
    )
    if (
        (opt.max_turns is not None and opt.max_turns <= 0)
        or (opt.max_active_ms is not None and opt.max_active_ms <= 0)
        or (opt.wall_limit_s is not None and (not math.isfinite(opt.wall_limit_s) or opt.wall_limit_s <= 0))
    ):
        raise SystemExit("Limits must be finite and positive. Use --limit-mode unlimited to omit all.")
    rules = driver_rules(opt)
    model_new_game = clean and (rt or provider in MODEL_DRIVERS)
    max_recoveries = (1 if args.recoveries is None else args.recoveries) if model_new_game else 0
    sid = args.session_id or new_session_id()
    # Names starting with "_" are reserved store folders (such as _nodes) and never count as sessions.
    if not SESSION_ID_RE.fullmatch(sid) or sid in (".", "..") or sid.startswith("_"):
        raise SystemExit("Specify a valid session ID using letters, numbers, _, - or . (not starting with _)")
    initial = opt
    started = monotonic()
    attempts: list[dict[str, Any]] = []
    retried: set[str] = set()
    model_turns = active_ms = 0
    total_cost: float | None = 0.0
    recovery: dict[str, Any] | None = None
    refused: dict[str, Any] | None = None
    while True:
        sdir = sessions_root(cfg) / sid
        sdir.mkdir(parents=True, exist_ok=True)
        try:
            driver = _make_driver(cfg, args, sdir, rules)
        except ValueError as exc:
            raise SystemExit(str(exc)) from exc
        if recovery is not None and initial.wall_limit_s is not None:
            wall_remaining = initial.wall_limit_s - (monotonic() - started)
            if wall_remaining <= 0:
                break
            opt = replace(opt, wall_limit_s=wall_remaining)
        try:
            sess = PlaySession(cfg, exe_path=exe, build=build, driver=driver, options=opt, session_id=sid)
        except ValueError as exc:
            if recovery is None:
                raise
            refused = {
                "session_id": sid,
                "from_node": opt.from_node,
                "reason": str(exc),
                "recovery": recovery,
            }
            break
        announced = {
            "session_id": sid,
            "dir": str(sdir),
            "timeline": str(sdir / "timeline.html"),
            "build": build.get("id"),
            "driver": driver.name,
            "model": driver.model,
        }
        if recovery is not None:
            announced.update(from_node=opt.from_node, recovery=recovery)
        print(json.dumps(announced), flush=True)

        res = sess.run()
        attempts.append(
            {
                "session_id": sid,
                "from_node": opt.from_node or None,
                "stop_reason": res.get("stop_reason"),
                "verdict": res.get("verdict"),
                "cost_usd": res.get("cost_usd"),
                "recovery": recovery,
            }
        )
        turns, virtual_ms = res.get("model_turns"), res.get("virtual_ms")
        accounted = type(turns) is int and turns >= 0 and type(virtual_ms) is int and virtual_ms >= 0
        if accounted:
            model_turns += turns
            active_ms += virtual_ms
        cost = res.get("cost_usd")
        total_cost = None if cost is None or total_cost is None else total_cost + cost
        turns_remaining = None if initial.max_turns is None else initial.max_turns - model_turns
        active_remaining = None if initial.max_active_ms is None else initial.max_active_ms - active_ms
        if (
            len(attempts) > max_recoveries
            or res.get("stop_reason") not in ("dead", "load_menu", "stalled")
            or res.get("oblivion_processes_after") != []
            or res.get("sandbox_removed") is not True
            or res.get("result_write_error")
            or not accounted
            or (turns_remaining is not None and turns_remaining <= 0)
            or (active_remaining is not None and active_remaining <= 0)
            or (initial.wall_limit_s is not None and monotonic() - started >= initial.wall_limit_s)
        ):
            break
        nid = recovery_node(res, opt.from_node, retried)
        if not nid:
            break
        retried.add(nid)
        recovery = {"session_id": sid, "reason": res["stop_reason"], "failure": res.get("failure_context")}
        opt = replace(
            opt,
            from_node=nid,
            skip_idle_check=False,
            max_turns=turns_remaining,
            max_active_ms=active_remaining,
            recovery=recovery,
        )
        sid = new_session_id()
    keys = (
        "session_id",
        "stop_reason",
        "detail",
        "verdict",
        "verdict_reasons",
        "model_turns",
        "harness_turns",
        "tokens",
        "cost_usd",
        "virtual_ms",
        "wall_s",
        "oblivion_processes_after",
        "sandbox_removed",
    )
    summary = {k: res.get(k) for k in keys}
    if model_new_game:
        summary.update(
            attempts=attempts,
            aggregate={
                "model_turns": model_turns,
                "virtual_ms": active_ms,
                "wall_s": round(monotonic() - started, 3),
                "cost_usd": round(total_cost, 6) if total_cost is not None else None,
            },
        )
        if refused is not None:
            summary["recovery_refused"] = refused
    print(json.dumps(summary, indent=1))
    return 0 if res.get("verdict") == "passed" else 1


def play_main(cfg: AppConfig, args: argparse.Namespace) -> int:
    cmd = args.play_cmd
    if cmd == "explain":
        from vibqa.play.session import sessions_root
        from vibqa.play.soak import explain

        return explain.main(sessions_root(cfg), args)
    if cmd == "benchmark":
        from .soak import benchmarks

        return benchmarks.main(cfg, args)
    if cmd == "replay-gate":
        from . import replay_gate

        return replay_gate.main(args)
    if cmd in ("storage", "pack"):
        from vibqa.play import retention
        from vibqa.play.session import sessions_root

        return (retention.storage_cli if cmd == "storage" else retention.pack_cli)(sessions_root(cfg), args)
    if cmd == "start":
        return _start(cfg, args)
    if cmd == "career":
        from vibqa.play import career

        return career.run(cfg, args)
    if cmd == "handover":
        from vibqa.play import career
        from vibqa.play.session import sessions_root

        try:
            sid = career.ask_handover(sessions_root(cfg), args.name)
        except ValueError as exc:
            raise SystemExit(str(exc)) from exc
        print(json.dumps({"career": args.name, "session_id": sid, "cmd": "handover"}))
        return 0
    if cmd == "investigate":
        from vibqa.play.investigation import investigate

        try:
            return investigate(cfg, args)
        except (KeyError, OSError, ValueError, RuntimeError) as exc:
            raise SystemExit(str(exc)) from exc
    if cmd == "breadcrumbs":
        from vibqa.play import breadcrumb_store, store

        if any(not store.SESSION_ID_RE.fullmatch(s) for s in args.sessions):
            raise SystemExit("invalid session ID")
        try:
            base = breadcrumb_store.load(args.base) if args.base else None
            batch = breadcrumb_store.learn(
                [_session_dir(cfg, s) for s in args.sessions], args.out, base, review_dir=args.review_dir
            )
        except (OSError, ValueError) as exc:
            raise SystemExit(str(exc)) from exc
        summary = {"path": str(args.out), "sha256": batch["sha256"], "entries": len(batch["entries"])}
        print(json.dumps(summary))
        return 0
    if cmd == "qualify":
        from vibqa.play.qualification import assess
        from vibqa.play.session import sessions_root

        report = assess(sessions_root(cfg), args.start_node, args.end_node)
        print(json.dumps(report, indent=2))
        return 0 if report["passed"] else 1
    if cmd == "outcome":
        return _outcome_cmd(cfg, args)
    if cmd == "situation-shadow":
        from vibqa.play.situation_v1.runner import run_shadow

        try:
            summary = run_shadow(_session_dir(cfg, args.session_id), out_dir=args.out)
        except (OSError, ValueError) as exc:
            raise SystemExit(str(exc)) from exc
        print(json.dumps(summary, indent=2))
        return 0
    if cmd == "situation-learn":
        from vibqa.play.situation_v1.learn import learn_from_sessions

        try:
            report = learn_from_sessions(
                [_session_dir(cfg, s) for s in args.sessions], write=bool(args.write)
            )
        except (OSError, ValueError) as exc:
            raise SystemExit(str(exc)) from exc
        print(json.dumps(report, indent=2))
        return 0
    if cmd == "nodes":
        from vibqa.play import advancement
        from vibqa.play.checkpoints import list_nodes
        from vibqa.play.session import sessions_root

        for n in list_nodes(sessions_root(cfg), args.goal):
            loads = n.get("loads") or []
            print(
                json.dumps(
                    {
                        "node_id": n.get("node_id"),
                        "parent": n.get("parent"),
                        "goal": n.get("goal"),
                        "build": (n.get("build") or {}).get("id"),
                        "trigger": n.get("trigger"),
                        "cell_id": n.get("cell_id"),
                        "watch": n.get("watch"),
                        "advancement": advancement.summary(n.get("advancement") or {}),
                        "loads": len(loads),
                        "loads_ok": sum(1 for x in loads if x.get("ok")),
                    }
                )
            )
        return 0
    d = _session_dir(cfg, args.session_id)
    if cmd == "status":
        from vibqa.play import store

        doc = store.read_json_cached(d / "result.json") or store.current_status(d) or {"state": "unknown"}
        doc = {k: v for k, v in doc.items() if k not in ("model_obs", "run")}
        print(json.dumps(doc, indent=1, default=str))
        return 0
    if cmd in ("pause", "resume"):
        _control(d, "pause" if cmd == "pause" else "resume")
        print(json.dumps({"session_id": args.session_id, "cmd": cmd}))
        return 0
    if cmd == "stop":
        request_stop(d, kill_game=args.kill_game)
        print(json.dumps({"session_id": args.session_id, "cmd": "stop"}))
        return 0
    if cmd == "act":
        from vibqa.play.drivers import open_external_request, write_external_reply

        pending = open_external_request(d)
        if pending is None:
            print(
                "no pending turn (is this an external-driver session waiting for a reply?)", file=sys.stderr
            )
            return 2
        p = write_external_reply(d, str(pending["key"]), args.reply)
        print(json.dumps({"session_id": args.session_id, "turn": pending.get("turn"), "reply_file": str(p)}))
        return 0
    raise SystemExit(f"unknown play command {cmd}")
