"""Start `rt-play` for a goal with a character: a play session that never stops the game (AI-526).

`soak_explore` stays with `RtSessionRunner`: no journal, no goals, twelve games of wandering in search of
crashes. Every other goal needs what `situation-v1` knows, so it is a `PlaySession` with
`--decision-mode rt-play`, started the way `play career` starts one: the same senses, the same fight settings,
and what this character remembers of her fights and losses.

Each character has a life of her own (`_lives/<name>`): "rt_life_09" is the ninth session of "rt_life". It
keeps what she knows of her enemies and where she died. A death ends the session and not her life: she goes on
from an earlier save, by the rules of `career` (AI-595).
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from vibqa.config import AppConfig
from vibqa.play import career, checkpoints
from vibqa.play.session import sessions_root

SOAK = "soak_explore"
STAGGER_S = 3.5  # between two games
ACTIVE_MS = 100_000_000  # no limit
GO_ON_S = 300.0  # time left that is worth another start. A game needs two minutes to get going
TOO_LATE_S = 60.0  # before a death: a save from then leaves her no time to do anything else


def name_of(session: str, node: str) -> str:
    """Whose life it is, from the session's number or else from the save."""
    numbered = re.sub(r"_\d+$", "", session)
    return numbered if numbered != session else re.sub(r"_\d+_t\d+$", "", node) or session


def past(root: Path, node: str) -> tuple[list[dict[str, Any]], Path | None]:
    """(what the character lost before, what she knows of her enemies) of the life this save belongs to."""
    name = re.sub(r"_\d+_t\d+$", "", node)
    for home in (root / "_lives" / name, career.folder(root, name)) if name else ():
        if state := career.load(home):
            memory = home / "fight_memory.json"
            return state["losses"], memory if memory.is_file() else None
    return [], None


def life(root: Path, name: str, args: argparse.Namespace, who: str) -> tuple[Path, dict[str, Any]]:
    """Her folder and state. A new life begins with what she remembers from the one her save is from."""
    home = root / "_lives" / name
    state = career.load(home)
    if state is None or state.get("who") != who:
        losses, memory = past(root, args.from_node)
        state = {**career.fresh(name, "", args.build_id), "who": who, "losses": losses, "again": 1}
        home.mkdir(parents=True, exist_ok=True)
        kept = home / "fight_memory.json"
        if memory and memory != kept:
            shutil.copyfile(memory, kept)
        elif not memory:
            kept.unlink(missing_ok=True)
    state.update(node=args.from_node, began=args.from_node, part=career.LIFE, tries={})
    return home, state


def following(root: Path, sid: str) -> str:
    """The next number: rt_life_10 after rt_life_09."""
    if not (found := re.fullmatch(r"(.*_)(\d{1,4})", sid)):
        found = re.fullmatch(r"(.*_)(\d+)", f"{sid}_1")
    head, number = found[1], int(found[2]) + 1
    while (root / f"{head}{number:0{len(found[2])}d}").exists():
        number += 1
    return f"{head}{number:0{len(found[2])}d}"


def _in_time(result: dict[str, Any]) -> dict[str, Any]:
    """The result without the saves made in the last minute before the end."""
    try:
        end = datetime.fromisoformat(result["finished_at"])
        early = [n for n in result.get("nodes") or () if n.get("created_at") and (
            end - datetime.fromisoformat(n["created_at"])).total_seconds() >= TOO_LATE_S]
    except (KeyError, TypeError, ValueError):
        return result
    return {**result, "nodes": early}


def go_on(root: Path, home: Path, state: dict[str, Any], sid: str,
          known: Callable[[Any, Any], str | None]) -> bool:
    """After a session: whether she lost it, and goes on from `state["node"]`."""
    try:
        result = json.loads((root / sid / "result.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    if result.get("stop_reason") not in career.LOST:
        return False
    loss = career.describe(state, result, career.last_state(root / sid), known)
    career.settle(state, _in_time(result), loss, lambda nid: checkpoints.lineage(root, nid),
                  about=lambda nid: career.about(root, nid))
    career.save(home, state)
    return bool(state["node"])


def command(args: argparse.Namespace, sid: str, archetype: str, context: Path | None) -> list[str]:
    argv = ["play", "start", "--build-id", str(args.build_id), "--goal", args.goal, "--session-id", sid,
            "--decision-mode", "rt-play", "--real-time", "--senses", "3", "--recoveries", "0",
            "--wall-limit-s", str(args.wall_limit_s), "--skip-idle-check",
            "--no-driver-images" if args.vision == "off" else "--driver-images"]
    argv += ["--limit-mode", "combined", "--max-turns", str(args.max_decisions), "--max-active-ms",
             str(ACTIVE_MS)] if args.max_decisions else ["--limit-mode", "wall"]
    for option in ("decision_provider", "decision_model", "decision_effort", "planner_provider",
                   "planner_model", "planner_effort", "label", "alignment"):
        if value := getattr(args, option, ""):
            argv.append(f"--{option.replace('_', '-')}={value}")
    if args.from_node:
        argv += ["--from-node", args.from_node, "--cross-build"]
    if args.keep_sandbox:
        argv.append("--keep-sandbox")
    if archetype:
        argv.append(f"--archetype={archetype}")
    if context:
        argv += ["--career", str(context)]
    return argv


def start(cfg: AppConfig, args: argparse.Namespace, new_id: Any) -> int:
    """One process per game, because the fight settings are read when the program starts."""
    if args.goal == "new_game":
        print("error: rt-play cannot create a character. Start from a save with --from-node, or play the "
              "new game with `vibqa play career`", file=sys.stderr)
        return 1
    if args.seed_save:
        print(f"error: --seed-save is for {SOAK} only. Use --from-node", file=sys.stderr)
        return 1
    root = sessions_root(cfg)
    code = career.snapshot(root / "_cache" / "rt_play", Path(__file__).resolve().parents[3])
    node = root / "_nodes" / args.from_node / "node.json"
    archetype = ""
    if args.from_node:
        if not node.is_file():
            print(f"error: Unknown save {args.from_node!r}", file=sys.stderr)
            return 1
        archetype = str(json.loads(node.read_text(encoding="utf-8")).get("archetype") or "")
    program = [sys.executable, "-m", "vibqa.cli"]
    if cfg.config_file:
        program += ["--config", str(cfg.config_file)]
    n = max(1, min(int(cfg.play.max_total_games), int(args.instances)))
    if n == 1:
        return _live(cfg, args, root, code, program, archetype, args.session_id or new_id(prefix="rt"))
    losses, memory = past(root, args.from_node)
    games = []
    for i in range(n):
        sid = new_id(prefix=f"rt{i + 1}")
        home = root / sid
        home.mkdir(parents=True, exist_ok=True)
        if memory:
            shutil.copyfile(memory, home / "fight_memory.json")
        if i:
            time.sleep(STAGGER_S)
        games.append(_begin(cfg, args, root, code, program, archetype, sid, home, {"losses": losses}))
    return max(game.wait() for game in games)


def _begin(cfg: AppConfig, args: argparse.Namespace, root: Path, code: Path, program: list[str],
           archetype: str, sid: str, home: Path, state: dict[str, Any]) -> subprocess.Popen:
    context = None
    if state["losses"]:
        context = root / sid / "career.json"
        context.parent.mkdir(parents=True, exist_ok=True)
        context.write_text(json.dumps({"losses": state["losses"][-8:], "bar": 0,
                                       "again": bool(state.get("tries"))}), encoding="utf-8")
    env = career.environment(home, code, cfg.shim_dll)
    env["VIBQA_HEADLESS"] = "0" if args.visible else "1"
    return subprocess.Popen([*program, *command(args, sid, archetype, context)], env=env, cwd=code)


def _live(cfg: AppConfig, args: argparse.Namespace, root: Path, code: Path, program: list[str],
          archetype: str, sid: str) -> int:
    """One character, on after a death."""
    from vibqa.play.esm_names import load_index

    if (root / sid / "result.json").exists() or (root / sid / "turns.jsonl").exists():
        print(f"error: session id {sid!r} is already used. Free: {following(root, sid)}", file=sys.stderr)
        return 1  # or its old result would count as the end of this one (AI-692)
    home, state = life(root, name_of(sid, args.from_node), args, archetype)
    if not career.alone(home):
        print(f"error: {state['name']} is being played already. Stop that session first", file=sys.stderr)
        return 1
    ends, more = time.monotonic() + args.wall_limit_s, dict(vars(args))

    def known(ref: Any, base: Any) -> str | None:
        esm = cfg.game_dir / "Data" / "Oblivion.esm"
        names = load_index(esm, root / "_cache") if esm.is_file() else None
        return names.name_of(career._cell(ref), career._cell(base)) if names else None

    for left in range(args.recoveries, -1, -1):
        career.save(home, state)
        ended = _begin(
            cfg, argparse.Namespace(**more), root, code, program, archetype, sid, home, state).wait()
        remaining = ends - time.monotonic()
        if not go_on(root, home, state, sid, known) or not left or remaining < GO_ON_S:
            return ended
        sid = following(root, sid)
        more.update(from_node=state["node"], wall_limit_s=round(remaining),
                    label=f"{args.label or state['name']}, on after a death")
        print(json.dumps({"life": state["name"], "goes_on_as": sid, "from": state["node"],
                          "lost_to": state["losses"][-1].get("foes")}), flush=True)
    return ended
