"""Run a single-life sequence of duels through the external lab driver.

Exit codes: 0 survived, 1 lost, 2 invalid or incomplete.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import time
from collections import deque
from pathlib import Path

from vibqa.config import load_config
from vibqa.play import protocol
from vibqa.play.cli import request_stop
from vibqa.play.drivers import create_new, open_external_request, write_external_reply
from vibqa.play.store import SESSION_ID_RE, load_turns
from vibqa.play.v3 import LAB_COMMAND

REPO = Path(__file__).resolve().parents[1]
TESTING_HALL_CELL = "000231AD"
COMBAT_MODULES = ("duel", "care", "duel_notice", "combat_magic")
COMBAT_LOSSES = {
    "dead",
    "hp_low",
    "timeout",
    "menu_opened",
    "lost",
    "stuck",
    "cell_changed",
    "pack_not_cleared",
}
FOES = {
    "clannfear_runt": ("0003E9CC", "Clannfear Runt"),
    "dremora_caitiff": ("00000FCE", "Dremora Caitiff"),
    "scamp": ("0002D802", "Scamp"),
    "clannfear": ("00034EA3", "Clannfear"),
    "dremora_churl": ("00000FCB", "Dremora Churl"),
    "scout": ("00014C59", "Dremora Scout"),
    # AI-361: the gate's summoning Caitiff (Dremora1CaitiffMage). "dremora_caitiff" (00000FCE) never
    # summoned in 315 lab sessions; this one casts from LL0DremoraMageSummonLvl100 (Scamp .. Clannfear).
    "caitiff_mage": ("00092D9A", "Dremora Caitiff"),
    # AI-869/AI-870: what characters meet around level 30.
    "daedroth": ("000C8BCE", "Daedroth"),
    "xivilai": ("00000FE3", "Xivilai"),
    "clannfear_30": ("000C8BCD", "Clannfear"),
    "brown_bear": ("000CA003", "Brown Bear"),
    "ogre": ("0009F98C", "Ogre"),
    "markynaz": ("000146C0", "Dremora Markynaz"),
    "valkynaz": ("000146C9", "Dremora Valkynaz"),
}
# What caitiff_mage may summon: these hostiles are part of its fight, not a stray foe.
SUMMON_NAMES = {
    "Scamp", "Clannfear", "Flame Atronach", "Daedroth", "Spider Daedra", "Storm Atronach", "Xivilai",
}


def fingerprint(path: Path) -> dict:
    return {
        "path": str(path),
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "mtime_ns": path.stat().st_mtime_ns,
    }


def package_fingerprint(root: Path) -> dict:
    """Bind a run to all package files, including prompts and data but excluding interpreter caches."""
    digest = hashlib.sha256()
    count = 0
    for path in sorted(root.rglob("*")):
        if "__pycache__" in path.parts or not path.is_file() or path.suffix in (".pyc", ".pyo"):
            continue
        digest.update(path.relative_to(root).as_posix().encode("utf-8") + b"\0")
        digest.update(hashlib.sha256(path.read_bytes()).digest())
        count += 1
    return {"path": str(root), "sha256": digest.hexdigest(), "files": count}


class SourceChanged(Exception):
    pass


def verify_sources(sources: dict, *, full: bool = True) -> None:
    for name, source in sources.items():
        if name == "package" and not full:
            continue
        path = Path(source["path"])
        try:
            current = package_fingerprint(path) if name == "package" else fingerprint(path)
        except OSError as exc:
            raise SourceChanged(f"Combat source unavailable: {path}") from exc
        if current != source:
            raise SourceChanged(f"Combat source changed: {path}")


def child_main(sources_path: Path, cli_args: list[str]) -> int:
    """Fingerprint before import and run the CLI in the same interpreter."""
    report: dict = {"sources": {}, "hooks": {}}
    try:
        report["sources"]["package"] = package_fingerprint(Path(protocol.__file__).resolve().parents[1])
        for name in COMBAT_MODULES:
            spec = importlib.util.find_spec(f"vibqa.play.{name}")
            if spec is None or spec.origin is None:
                raise ImportError(f"Missing combat source: {name}")
            report["sources"][name] = fingerprint(Path(spec.origin).resolve(strict=True))
        if shim := os.environ.get("VIBQA_SHIM_DLL"):
            report["sources"]["shim"] = fingerprint(Path(shim).resolve(strict=True))
        else:
            raise ValueError("Missing VIBQA_SHIM_DLL")
        modules = {name: importlib.import_module(f"vibqa.play.{name}") for name in COMBAT_MODULES}
        for name, module in modules.items():
            if Path(module.__file__).resolve() != Path(report["sources"][name]["path"]):
                raise ValueError(f"Imported a different combat source: {name}")
        verify_sources(report["sources"])
        expected = {
            "duel.RESUME_PROMOTION": os.environ.get("VIBQA_DUEL_RESUME_PROMOTION", "1") == "1",
            "care.SURVIVAL_LAB": True,
        }
        for hook, required in expected.items():
            name, attr = hook.split(".")
            actual = getattr(modules[name], attr, None)
            report["hooks"][hook] = actual if isinstance(actual, bool) else None
            if actual is not required:
                raise ValueError(f"Required {hook}={required} but found {actual!r}")
    except Exception as exc:
        report["error"] = f"{type(exc).__name__}: {exc}"
    create_new(sources_path, json.dumps(report, indent=2))
    if "error" in report:
        print(report["error"], file=sys.stderr)
        return 2
    from vibqa.cli import main as vibqa_main

    return vibqa_main(cli_args)


def console(command: str) -> dict:
    return {"type": "console", "command": command}


class Survival:
    def __init__(self, foes: list[str], setup: list[str], rep: int, *, pack: bool = False) -> None:
        self.foes = foes
        self.pack = pack
        self.index = 0
        self.setup = deque([console("coc TestingHall"), {"type": "wait", "ms": 500}])
        self.setup.extend(console(command) for command in setup)
        self.rep = rep
        self.phase = "setup"
        self.previous: dict | None = None
        self.seen: set[str] = set()
        self.fights: list[dict] = []
        self.visible_foes: dict[str, dict] = {}
        self.raw_alive: frozenset[str] = frozenset()
        self.active_fight: dict | None = None
        self.outcome: str | None = None
        self.hp_start: float | None = None
        self.hp_sampled_min: float | None = None
        self.hp_end: float | None = None

    def finish(self, outcome: str) -> dict:
        self.outcome = outcome
        if outcome == "survived":
            return {"type": "done", "claim": "All scheduled duels confirmed killed"}
        return {"type": "give_up", "reason": outcome}

    def next_action(
        self,
        obs: dict,
        raw_dead: frozenset[str] = frozenset(),
        raw_alive: frozenset[str] = frozenset(),
        *,
        raw_hp: float | None = None,
    ) -> dict:
        # Raw evidence can disprove a kill, never give the driver a hidden attack target.
        self.raw_alive = raw_alive
        action = self._decide(obs, raw_dead, raw_hp)
        self.previous = action
        return action

    def _decide(self, obs: dict, raw_dead: frozenset[str], raw_hp: float | None) -> dict:
        last = obs.get("last") or {}
        result = last.get("result") or {}
        actors = {n["ref"]: n for n in obs.get("nearby") or [] if n.get("type") in {"CREA", "NPC_"}}
        self.visible_foes = actors
        hp = raw_hp if isinstance(raw_hp, (int, float)) else obs.get("hp")
        if self.phase != "setup" and isinstance(hp, (int, float)):
            self.hp_end = hp
            self.hp_sampled_min = hp if self.hp_sampled_min is None else min(self.hp_sampled_min, hp)
        if self.phase == "attacked":
            self.active_fight.update(hp_after=hp, result=result)
        if isinstance(hp, (int, float)) and hp <= 0:
            if raw_hp is None:
                return self.finish("player_health_unconfirmed")
            if not (self.pack and self.phase == "attacked"):
                return self.finish("dead")
        if self.phase == "attacked":
            ref = self.active_fight["ref"]
            if last.get("action") != "attack" or last.get("ref") != ref:
                return self.finish("attack_unconfirmed")
            if self.pack:
                return self.pack_after_attack(ref, hp, actors, raw_dead, result, obs.get("mode"))
            if result.get("outcome") != "killed":
                return self.finish(result.get("outcome") or "attack_unconfirmed")
        if self.previous and self.previous["type"] == "console":
            if last.get("action") != "console" or result.get("outcome") != "ran":
                return self.finish("console_failed")
        if obs.get("mode") != "game" or not isinstance(hp, (int, float)):
            return self.finish("missing_game_state")
        if self.phase == "setup":
            if self.previous and self.previous["type"] == "wait" and obs.get("cell") != TESTING_HALL_CELL:
                return self.finish("arena_unconfirmed")
            if self.setup:
                return self.setup.popleft()
            self.hp_start = self.hp_sampled_min = self.hp_end = hp
            return self.spawn(actors, hp)
        if self.phase == "spawned":
            _, name = FOES[self.fights[-1]["foe"]]
            new = [
                ref
                for ref, row in actors.items()
                if ref not in self.seen
                and re.fullmatch(r"FF[0-9A-F]{6}", ref)
                and row.get("name") == name
                and row.get("dead") is False
            ]
            if len(new) != 1:
                return self.finish("spawn_unconfirmed")
            ref = new[0]
            self.seen.add(ref)
            self.fights[-1]["ref"] = ref
            if self.pack:
                if len(self.fights) < len(self.foes):
                    return self.spawn(actors, hp)
                if self.rep:
                    self.phase = "pack_delay"
                    return {"type": "wait", "ms": 170 * self.rep}
                return self.pack_arm(actors)
            if self.index == 0 and self.rep:
                self.phase = "spawn_delay"
                return {"type": "wait", "ms": 170 * self.rep}
            return self.start_combat(ref, actors)

        if self.phase == "pack_arming":
            if not actors.get(self.arming_ref, {}).get("hostile"):
                return self.finish("combat_unconfirmed")
            return self.pack_arm(actors)
        if self.phase == "pack_delay":
            return self.pack_arm(actors)
        fight = self.fights[-1]
        ref = fight["ref"]
        if self.phase == "spawn_delay":
            if actors.get(ref, {}).get("dead") is not False:
                return self.finish("combat_unconfirmed")
            return self.start_combat(ref, actors)
        if self.phase == "started":
            if not actors.get(ref, {}).get("hostile") or actors[ref].get("dead") is not False:
                return self.finish("combat_unconfirmed")
            return self.attack(ref, actors)
        # The controller only returns killed after a raw dead flag. The body can
        # be outside the model observation radius by the time the turn ends.
        if actors.get(ref, {}).get("dead") is False or result.get("pull"):
            return self.finish("kill_unconfirmed")
        if result.get("care"):
            return self.finish("post_kill_care")
        fight["kill_evidence"] = "duel_killed"
        self.index += 1
        if self.index == len(self.foes):
            return self.finish("survived")
        return self.spawn(actors, hp)

    def spawn(self, actors: dict, hp: float) -> dict:
        if self.unexpected_hostile(actors):
            return self.finish("additional_hostile")
        self.phase = "spawned"
        self.seen.update(actors)
        foe = self.foes[len(self.fights)]
        base, _ = FOES[foe]
        self.fights.append({"foe": foe, "base": base, "hp_before_spawn": hp})
        return console(f"player.placeatme {base} 1")

    def start_combat(self, ref: str, actors: dict) -> dict:
        if not actors[ref].get("hostile"):
            self.phase = "started"
            return console(f"{ref}.startcombat player")
        return self.attack(ref, actors)

    def attack(self, ref: str, actors: dict) -> dict:
        if self.unexpected_hostile(actors, ref):
            return self.finish("additional_hostile")
        self.phase = "attacked"
        self.active_fight = next(fight for fight in self.fights if fight.get("ref") == ref)
        self.active_fight["hp_before_attack"] = self.hp_end
        return {"type": "attack", "ref": ref, "style": "duel"}

    def unexpected_hostile(self, actors: dict, ref: str | None = None) -> bool:
        allowed = {f.get("ref") for f in self.fights if not f.get("kill_evidence")} if self.pack else {ref}
        summons = SUMMON_NAMES if "caitiff_mage" in self.foes else set()
        return any(
            key not in allowed and row.get("hostile") and not row.get("dead")
            and row.get("name") not in summons
            for key, row in actors.items()
        )

    def pack_arm(self, actors: dict) -> dict:
        if self.unexpected_hostile(actors):
            return self.finish("additional_hostile")
        refs = [f["ref"] for f in self.fights if not f.get("kill_evidence")]
        if self.index and any(ref not in actors and ref in self.raw_alive for ref in refs):
            return self.finish("pack_not_cleared")
        if any(ref not in actors for ref in refs):
            return self.finish("remaining_foe_missing" if self.index else "pack_member_unconfirmed")
        if any(actors[ref].get("dead") is not False for ref in refs):
            return self.finish("pack_member_unconfirmed")
        refs.sort(key=lambda ref: actors[ref].get("dist", float("inf")))
        if calm := next((ref for ref in refs if not actors[ref].get("hostile")), None):
            self.phase = "pack_arming"
            self.arming_ref = calm
            return console(f"{calm}.startcombat player")
        return self.attack(refs[0], actors)

    def pack_after_attack(
        self, ref: str, hp: float | None, actors: dict, raw_dead: frozenset[str], result: dict, mode: str
    ) -> dict:
        outcome = result.get("outcome")
        for fight in self.fights:
            foe = fight["ref"]
            if (
                fight.get("kill_evidence")
                or foe in self.raw_alive
                or actors.get(foe, {}).get("dead") is False
            ):
                continue
            if foe in raw_dead:
                evidence = "raw_dead"
            elif actors.get(foe, {}).get("dead") is True:
                evidence = "observed_dead"
            elif foe in (result.get("also_killed") or []):
                evidence = "also_killed"
            elif foe == ref and outcome == "killed" and not result.get("pull"):
                evidence = "duel_killed"
            else:
                continue
            fight["kill_evidence"] = evidence
            self.index += 1
        contradicted = [
            fight
            for fight in self.fights
            if fight.get("kill_evidence")
            and (fight["ref"] in self.raw_alive or actors.get(fight["ref"], {}).get("dead") is False)
        ]
        for fight in contradicted:
            fight["contradicted_kill_evidence"] = fight.pop("kill_evidence")
        self.index -= len(contradicted)
        if isinstance(hp, (int, float)) and hp <= 0:
            return self.finish("dead")
        if outcome != "killed":
            return self.finish(outcome or "attack_unconfirmed")
        if not self.active_fight.get("kill_evidence"):
            return self.finish("pull_target_unconfirmed" if result.get("pull") else "kill_unconfirmed")
        if contradicted:
            return self.finish("kill_unconfirmed")
        if result.get("care"):
            return self.finish("post_kill_care")
        if mode != "game" or not isinstance(hp, (int, float)):
            return self.finish("missing_game_state")
        if self.index == len(self.foes):
            return self.finish("survived")
        return self.pack_arm(actors)

    def remaining_foes(self) -> list[dict]:
        remaining = []
        for i, foe in enumerate(self.foes):
            fight = self.fights[i] if i < len(self.fights) else {}
            if fight.get("kill_evidence"):
                continue
            ref = fight.get("ref")
            if not ref:
                state = "spawn_unconfirmed" if fight else "unspawned"
            elif ref in self.raw_alive:
                state = "alive"
            elif ref not in self.visible_foes:
                state = "missing"
            else:
                state = "alive" if self.visible_foes[ref].get("dead") is False else "unconfirmed"
            remaining.append({"foe": foe, "ref": ref, "state": state})
        return remaining


def raw_turn_after(session_dir: Path, request: dict) -> dict:
    """Read the previous action's final raw observation for the matching driver turn."""
    last = request["observation"].get("last") or {}
    if not last.get("action"):
        return {}
    for row in reversed(load_turns(session_dir)):
        action = row.get("action") or {}
        if row.get("model_turn") != request["turn"] - 1 or action.get("type") != last["action"]:
            continue
        if last["action"] == "attack" and action.get("ref") != last.get("ref"):
            break
        return row.get("after") or {}
    return {}


def raw_attack_state(after: dict) -> tuple[frozenset[str], frozenset[str]]:
    """Read only dead flags for scoring at the matching attack boundary."""
    flags = {
        protocol.fmt_id(protocol.parse_hex_id(actor["ref"])): actor.get("dead")
        for actor in after.get("nearby") or []
        if actor.get("ref")
    }
    dead = frozenset(ref for ref, value in flags.items() if value == 1)
    live = frozenset(ref for ref, value in flags.items() if value == 0)
    return dead, live


def stop_child(proc: subprocess.Popen, session_dir: Path) -> str:
    """Let PlaySession finalize first. Escalate only against this lab's process tree."""
    if proc.poll() is not None:
        return ""
    try:
        request_stop(session_dir)
    except OSError as exc:
        stop_error = f"Stop request failed: {exc}. "
    else:
        stop_error = ""
    try:
        proc.wait(timeout=60)
    except subprocess.TimeoutExpired:
        if os.name == "nt" and proc.poll() is None:
            try:
                subprocess.run(
                    ["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                    capture_output=True,
                    timeout=10,
                    check=False,
                )
            except (OSError, subprocess.TimeoutExpired) as exc:
                stop_error += f"Process tree cleanup failed: {exc}. "
        if proc.poll() is None:
            # The shim also exits when its session owner exits.
            proc.kill()
        proc.wait(timeout=10)
        return f"{stop_error}Normal teardown timed out. Forced cleanup of session PID {proc.pid}."
    return stop_error


def classify(outcome: str, stop: str | None, invalid: str | None = None) -> tuple[str, str]:
    if invalid:
        return "invalid", invalid
    if stop == "dead":
        return "lost", "dead"
    if outcome == "survived":
        return ("survived", outcome) if stop == "done" else ("invalid", "session_error")
    failed_pull = outcome.startswith("pull_") and outcome != "pull_target_unconfirmed"
    if (outcome in COMBAT_LOSSES or failed_pull) and stop == "give_up":
        return "lost", outcome
    return "invalid", outcome


def run(args: argparse.Namespace, session_dir: Path, shim: Path) -> int:
    session_dir.mkdir(parents=True)
    sources_path = session_dir / "combat_sources.json"
    max_turns = 6 + len(args.setup_command) + 3 * len(args.foes)
    argv = [
        sys.executable,
        "-B",
        "-X",
        f"pycache_prefix={session_dir / 'unused_pycache'}",
        str(Path(__file__).resolve()),
        "--child",
        str(sources_path),
        "play",
        "start",
        "--build-id",
        str(args.build_id),
        "--goal",
        "field_training",
        "--from-node",
        args.node,
        "--cross-build",
        "--driver",
        "external",
        "--lab",
        "--senses",
        "3",
        "--limit-mode",
        "combined",
        "--max-turns",
        str(max_turns),
        "--wall-limit-s",
        str(args.wall_limit_s),
        "--max-active-ms",
        "900000",
        "--recoveries",
        "0",
        "--no-checkpoints",
        "--skip-idle-check",
        "--session-id",
        session_dir.name,
        "--label",
        session_dir.name,
    ]
    env = {
        **os.environ,
        "VIBQA_SHIM_DLL": str(shim),
        "VIBQA_HEADLESS": "1",
        "VIBQA_OBS_EXT": "1",
        "VIBQA_DUEL_SURVIVAL": "1",
    }
    survival = Survival(args.foes, args.setup_command, args.rep, pack=args.pack)
    detail: str | None = None
    invalid: str | None = None
    preflight: dict = {}
    deadline = time.monotonic() + args.wall_limit_s + 45
    next_check = 0.0
    with (session_dir / "survival_driver.log").open("w", encoding="utf-8") as log:
        proc = None
        try:
            proc = subprocess.Popen(argv, cwd=REPO, env=env, stdout=log, stderr=subprocess.STDOUT)
            while proc.poll() is None and survival.outcome is None:
                if time.monotonic() >= deadline:
                    raise TimeoutError("Lab exceeded the session wall limit and teardown allowance")
                if time.monotonic() >= next_check:
                    if not preflight and sources_path.is_file():
                        preflight = json.loads(sources_path.read_text(encoding="utf-8"))
                    if preflight and not preflight.get("error"):
                        verify_sources(preflight["sources"], full=False)
                    next_check = time.monotonic() + 1
                if request := open_external_request(session_dir):
                    if request.get("repair_error"):
                        action = survival.finish("driver_rejected_action")
                    else:
                        obs = request["observation"]
                        pack_attack = args.pack and (obs.get("last") or {}).get("action") == "attack"
                        hp = obs.get("hp")
                        needs_raw_hp = isinstance(hp, (int, float)) and hp <= 0
                        after = raw_turn_after(session_dir, request) if pack_attack or needs_raw_hp else {}
                        flags = raw_attack_state(after) if pack_attack else ()
                        action = survival.next_action(
                            obs, *flags, raw_hp=after.get("hp") if needs_raw_hp else None
                        )
                    write_external_reply(
                        session_dir, request["key"], json.dumps({"action": action, "why": "Survival lab"})
                    )
                else:
                    time.sleep(0.15)
            proc.wait(timeout=60)
        except (Exception, KeyboardInterrupt) as exc:
            detail = f"{type(exc).__name__}: {exc}"
            invalid = "source_changed" if isinstance(exc, SourceChanged) else "session_error"
            if proc is not None:
                try:
                    if stop_detail := stop_child(proc, session_dir):
                        detail = f"{detail}. {stop_detail}"
                except (OSError, subprocess.TimeoutExpired) as stop_exc:
                    detail = f"{detail}. Teardown failed for session PID {proc.pid}: {stop_exc}"
    if not preflight and sources_path.is_file():
        preflight = json.loads(sources_path.read_text(encoding="utf-8"))
    if error := preflight.get("error"):
        invalid, detail = "preflight_failed", error
    elif preflight:
        try:
            verify_sources(preflight["sources"])
        except SourceChanged as exc:
            invalid, detail = "source_changed", str(exc)
    elif not invalid:
        invalid = "preflight_missing"
    session_result_path = session_dir / "result.json"
    session_result = (
        json.loads(session_result_path.read_text(encoding="utf-8")) if session_result_path.is_file() else {}
    )
    stop = session_result.get("stop_reason")
    status, outcome = classify(survival.outcome or stop or "missing_session_result", stop, invalid)
    report = {
        "session_id": session_dir.name,
        "build_id": args.build_id,
        "node": args.node,
        "shim": str(shim),
        "foes": args.foes,
        "pack": args.pack,
        "rep": args.rep,
        "setup_commands": args.setup_command,
        "status": status,
        "outcome": outcome,
        "session_stop_reason": stop,
        "detail": detail or session_result.get("detail"),
        "session_exit_code": proc.returncode if proc else None,
        "session_goal_verdict": session_result.get("verdict"),
        "duel_env": {key: val for key, val in env.items() if key.startswith("VIBQA_DUEL_")},
        "killed": survival.index,
        "hp": {"start": survival.hp_start, "sampled_min": survival.hp_sampled_min, "end": survival.hp_end},
        "combat_sources": preflight,
        "fights": survival.fights,
        "remaining_foes": survival.remaining_foes(),
    }
    path = session_dir / "survival.json"
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(
        f"{session_dir.name} {status}/{outcome}: {survival.index}/{len(args.foes)} kills, HP {report['hp']}"
    )
    print(path)
    return {"survived": 0, "lost": 1, "invalid": 2}[status]


def main() -> int:
    from vibqa.play.session import sessions_root

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tag")
    parser.add_argument("foes", nargs="+", choices=FOES)
    parser.add_argument(
        "--pack", action="store_true", help="Spawn and engage all foes before the first attack"
    )
    parser.add_argument("--rep", type=int, choices=range(30), default=0, metavar="0-29")
    parser.add_argument("--setup-command", action="append", default=[])
    parser.add_argument("--build-id", type=int, default=323)
    parser.add_argument("--node", default="kvatch_pregate_steel_clean_t00060")
    parser.add_argument("--shim", type=Path, default=os.environ.get("VIBQA_LAB_SHIM"))
    parser.add_argument("--wall-limit-s", type=int, default=1500)
    args = parser.parse_args()
    session_id = f"duel_survival_{args.tag}"
    if not args.tag or not SESSION_ID_RE.fullmatch(session_id):
        parser.error("tag must form a valid session ID using letters, digits, underscores, dashes or periods")
    if args.wall_limit_s <= 0:
        parser.error("--wall-limit-s must be positive")
    for command in args.setup_command:
        if not command.startswith(
            (
                "player.restoreav ",
                "player.setav ",
                "player.additem ",
                "player.removeitem ",
                "player.equipitem ",
            )
        ) or not LAB_COMMAND.fullmatch(command):
            parser.error(f"unsupported lab setup command: {command}")
    os.chdir(REPO)
    cfg = load_config()
    shim = (args.shim or cfg.artifacts_root / "shims" / "play_duel2" / "vib_sdl2_shim.dll").resolve()
    if not shim.is_file():
        parser.error(f"shim does not exist: {shim}")
    session_dir = sessions_root(cfg) / session_id
    try:
        return run(args, session_dir, shim)
    except FileExistsError as exc:
        if exc.filename != str(session_dir):
            raise
        parser.error(f"session already exists: {session_dir}. Use a new tag for a fresh life.")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--child"]:
        raise SystemExit(child_main(Path(sys.argv[2]), sys.argv[3:]))
    raise SystemExit(main())
