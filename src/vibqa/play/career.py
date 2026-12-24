"""One character's whole life: the parts of the game one after another, and on after a death (AI-379).

Every part is a goal of its own, played by an ordinary session (`vibqa play start`) from the last save. The
career only decides what comes next:

- the next part when one is done: the first one that the save does not show as done. The same part again when
  a session ran out of time
- an earlier save after a death or a stall, each save once, then the one before it
- a part of the story that keeps killing her is set aside. She prepares further and comes back to it
- after the last part a life of her own: quests she picks herself, and 18 health more each time

The state is one small file, so a career goes on after this process ends, also with newer code.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from vibqa.play import checkpoints, circles, quest_log
from vibqa.play import protocol as P
from vibqa.play.judge import load_goal

PREPARE = "prepare_kvatch"
PARTS = ("new_game", "deliver_amulet", PREPARE, "kvatch_sigil", "find_heir", "weynon_priory")
LIFE = "own_life"  # after the story parts there are guides for. It never runs out
CLASSIC = ("new_game",)  # the situation model has nothing to say about character creation
LOST = ("dead", "load_menu", "stalled", "give_up", "loop_guard")
SPENT = ("max_turns", "max_active_ms", "wall_limit")
HALTED = ("stopped", "interrupted", "disk_low", "disk_full")
SAME_PLACE = 3  # losses in one place before a part of the story is set aside
IN_ALL = 6  # losses in one part, wherever they were
FAILURES = 3  # sessions in a row that broke without a new save
FOE_REACH = 1200.0
COPIED = ("src/vibqa", "knowledge", "sandbox_config")
CHARACTERS = Path(__file__).with_name("characters")


def folder(root: Path, name: str) -> Path:
    return root / "_careers" / name


def fresh(name: str, character: str, build_id: int) -> dict[str, Any]:
    return {"name": name, "character": character, "build_id": build_id, "part": PARTS[0], "node": "",
            "began": "", "resume": "", "bar": 0, "tries": {}, "losses": [], "sessions": [], "failures": 0}


def load(home: Path) -> dict[str, Any] | None:
    """The state is the last whole line. The lines before it are the character's history."""
    path = home / "career.jsonl"
    for line in reversed(path.read_text(encoding="utf-8").splitlines() if path.is_file() else []):
        try:
            return json.loads(line)
        except ValueError:
            continue  # cut off while it was written
    return None


def save(home: Path, state: dict[str, Any]) -> None:
    home.mkdir(parents=True, exist_ok=True)
    with (home / "career.jsonl").open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(state) + "\n")


# --- What comes next ---

def _saves(result: dict[str, Any]) -> list[dict[str, Any]]:
    """This session's own saves, the newest first."""
    return [n for n in reversed(result.get("nodes") or ()) if n.get("node_id") and not n.get("error")]


def done(entries: dict[int, set[int]], texts: dict[int, set[int]]) -> set[str]:
    """The parts of the story that a save proves: its journal has reached the last stage of each quest that a
    part ends with. Only stages with a text (`texts`) leave an entry.

    Shara closed the gate of Kvatch without having delivered the Amulet. She went on to find Martin, who had
    nothing to say to her."""
    out = set()
    for part in PARTS[1:]:
        needed: dict[int, int] = {}
        for gate in load_goal(part)["success"].get("gates") or ():
            for quest, stages in (gate.get("quests") or {}).items():
                form = int(quest, 16)
                told_of = [n for n in stages if n in texts.get(form, ())]
                needed[form] = max([needed.get(form, 0), *told_of])
        if needed and all(max(entries.get(form, ()), default=-1) >= n for form, n in needed.items()):
            out.add(part)
    return out


def upcoming(passed: str, proven: set[str] | None) -> str:
    """The first part of the story not done yet. Without a save to read, the one after `passed`."""
    if proven is None:
        proven = set(PARTS[:PARTS.index(passed)] if passed in PARTS else PARTS)
    have = {PARTS[0], passed, *proven}
    if "kvatch_sigil" in have:
        have.add(PREPARE)
    return next((part for part in PARTS if part not in have), LIFE)


def _enter(state: dict[str, Any], part: str) -> None:
    state.update(part=part, began=state["node"], tries={})


def settle(state: dict[str, Any], result: dict[str, Any], loss: dict[str, Any] | None = None,
           lineage: Callable[[str], list[str]] = lambda nid: [nid],
           proven: Callable[[str], set[str] | None] = lambda nid: None) -> str:
    """Change the state by how a session ended. Returns what was decided: next, on, retry, aside, again or
    halt."""
    reason, new = result.get("stop_reason"), _saves(result)
    if new:
        state["node"], state["failures"] = new[0]["node_id"], 0
    if result.get("verdict") == "passed" or reason == "complete":
        part = state["part"]
        after = state["resume"] if part == PREPARE and state["resume"] else ""
        if not after:
            after = upcoming(part, proven(state["node"]))
        if after == LIFE:
            state["bar"] += 1
        state["resume"] = ""
        _enter(state, after)
        return "next"
    if reason in HALTED:
        return "halt"
    if reason in SPENT:
        return "on"
    if reason in LOST:
        return _after_loss(state, result, new, loss or {}, lineage)
    state["failures"] += 1  # the harness, the game or the model broke
    return "halt" if state["failures"] >= FAILURES else "again"


def _after_loss(state: dict[str, Any], result: dict[str, Any], new: list[dict[str, Any]],
                loss: dict[str, Any], lineage: Callable[[str], list[str]]) -> str:
    part, cell = state["part"], loss.get("cell")
    state["losses"].append({**loss, "part": part, "reason": result.get("stop_reason"),
                            "session": result.get("session_id")})
    mine = [r for r in state["losses"] if r["part"] == part and r.get("since") == state["began"]]
    here = [r for r in mine if cell and r.get("cell") == cell]
    if part not in (PARTS[0], PREPARE, LIFE) and (len(here) >= SAME_PLACE or len(mine) >= IN_ALL):
        state.update(node=state["began"] or state["node"], resume=part, bar=state["bar"] + 1)
        _enter(state, PREPARE)
        return "aside"
    start = result.get("from_node") or ""
    gain = result.get("last_gain") or {}
    if (gain.get("decisions_since") or 0) >= circles.TELL and type(gain.get("turn")) is int:
        # The saves made while she went in circles only lead back into the circle (AI-378).
        new = [n for n in new if n.get("turn", 0) <= gain["turn"]]
    places = {n["node_id"]: _cell(n.get("cell_id")) for n in new}
    # Each save is tried once. From the second loss in one place on, not from a save inside it.
    row = [*places, *([*lineage(start)] if start else [])]
    pick = next((n for n in row if not state["tries"].get(n)
                 and not (len(here) > 1 and places.get(n) == cell)), "")
    if not pick:
        state["tries"] = {}
        pick = row[-1] if row else start
    state["node"] = pick
    if pick:
        state["tries"][pick] = state["tries"].get(pick, 0) + 1
    return "retry"


def _cell(value: Any) -> str | None:
    return P.fmt_id(P.parse_hex_id(value))


# --- What a loss was ---

def last_state(session_dir: Path) -> dict[str, Any]:
    """The last observation of a session."""
    out: dict[str, Any] = {}
    with (session_dir / "turns.jsonl").open(encoding="utf-8") as stream:
        for line in stream:
            try:
                after = json.loads(line).get("after")
            except ValueError:
                continue
            if isinstance(after, dict) and after.get("cell_id") is not None:
                out = after
    return out


def describe(state: dict[str, Any], result: dict[str, Any], last: dict[str, Any],
             name_of: Callable[[Any, Any], str | None]) -> dict[str, Any]:
    """Where a session was lost, and to whom."""
    foes: dict[str, int] = {}
    for r in P.nearby_raw(last) if last else ():
        if r["hostile"] and not r["dead"] and r["dist"] <= FOE_REACH:
            name = name_of(r["ref"], r.get("base")) or "someone"
            foes[name] = foes.get(name, 0) + 1
    ended = (result.get("outcome") or {}).get("ended") or {}
    levels = ((n.get("advancement") or {}).get("level") for n in _saves(result))
    level = next((n for n in levels if n), None)
    return {"cell": _cell(last.get("cell_id")), "place": ended.get("place"), "foes": foes,
            "since": state["began"], "level": level}


def told(losses: list[dict[str, Any]], cell: Any, turn: int, level: Any = None) -> str | None:
    """What she remembers of a place that killed her, when she starts again and when she is back there."""
    if not losses:
        return None
    here = _cell(cell)
    last = losses[-1]
    row = last if turn < 3 else next((r for r in reversed(losses) if here and r.get("cell") == here), None)
    if not row or type(level) is int and type(row.get("level")) is int and level > row["level"] + 1:
        return None
    times = sum(1 for r in losses if r.get("cell") == row.get("cell"))
    where = row.get("place") or "the wilds"
    foes = " and ".join(f"{n} {name}" for name, n in (row.get("foes") or {}).items())
    if row["reason"] in ("dead", "load_menu"):
        what = f"You died here: {where}" if turn >= 3 else f"You died: {where}"
        what += f", with {foes} near you" if foes else ", with no enemy near: a fall, a trap or water"
    else:
        what = f"You got stuck: {where}"
    text = f"{what}. {'This is an earlier save. ' if turn < 3 else ''}"
    if times > 1:
        return text + (f"That makes {times} times. Leave this place for later: do something else, and come "
                       "back stronger or by another way.")
    return text + "Do it differently this time, or do something else first and come back."


# --- Running it ---

def keep_shim(home: Path, dll: Path) -> Path:
    """A copy of the input proxy by its content, for the same reason."""
    kept = home / "shim" / hashlib.sha256(dll.read_bytes()).hexdigest()[:12] / dll.name
    if not kept.exists():
        kept.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(dll, kept)
    return kept


def snapshot(home: Path, source: Path) -> Path:
    """A copy of the code to play with, so that edits do not reach a running game."""
    files = [p for part in COPIED for p in sorted((source / part).rglob("*"))
             if p.is_file() and "__pycache__" not in p.parts]
    digest = hashlib.sha256()
    for p in files:
        digest.update(p.relative_to(source).as_posix().encode())
        digest.update(p.read_bytes())
    target = home / "code" / digest.hexdigest()[:12]
    if not (whole := target / "complete").exists():
        for p in files:
            to = target / p.relative_to(source)
            to.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(p, to)
        whole.touch()
    return target


def words(character: dict[str, Any], part: str) -> str:
    said = character["parts"].get(part) or character["parts"]["story"]
    return said if part == PARTS[0] else f"{character['who']} {said}"


def command(state: dict[str, Any], character: dict[str, Any], sid: str, context: Path,
            extra: list[str]) -> list[str]:
    part = state["part"]
    argv = ["play", "start", "--build-id", str(state["build_id"]), "--goal", part, "--senses", "3",
            "--decision-mode", "classic" if part in CLASSIC else "situation-v1", "--recoveries", "0",
            "--limit-mode", "combined", "--max-turns", "900", "--wall-limit-s", "28800",
            "--max-active-ms", "20000000", "--skip-idle-check", "--driver-images", "--real-time",
            "--archetype", words(character, part), "--career", str(context), "--session-id", sid]
    if state["node"]:
        argv += ["--from-node", state["node"], "--cross-build"]
    return argv + extra


def environment(home: Path, code: Path, shim: Path) -> dict[str, str]:
    here = code / "knowledge" / "duel"
    settings = json.loads((here / "settings.json").read_text(encoding="utf-8"))
    return {**os.environ, **settings, "VIBQA_DUEL_LEDGER_SEED": str(here / "strike_ledger_seed.json"),
            "VIBQA_FIGHT_MEMORY": str(home / "fight_memory.json"), "PYTHONPATH": str(code / "src"),
            "PYTHONUTF8": "1", "VIBQA_SHIM_DLL": str(shim)}


def run(cfg: Any, args: Any) -> int:
    from vibqa.play.esm_names import load_index
    from vibqa.play.session import sessions_root

    root = sessions_root(cfg)
    home = folder(root, args.name)
    state = load(home)
    if args.show:
        print(json.dumps(state, indent=1))
        return 0
    esm = cfg.game_dir / "Data" / "Oblivion.esm"

    def proven(nid: str) -> set[str] | None:
        saved = quest_log.snapshot(root / "_nodes" / nid / "save.ess") if nid and esm.is_file() else None
        if saved is None:
            return None
        reached: dict[int, set[int]] = {}
        for form, stage, _ in saved.entries:
            reached.setdefault(form, set()).add(stage)
        return done(reached, {form: {stage for stage, text in quest.entries if text and stage is not None}
                              for form, quest in quest_log.catalog(esm).items()})

    if state is None:
        if args.build_id is None:
            raise SystemExit("A new career needs --build-id")
        state = fresh(args.name, args.character, args.build_id)
        if args.from_node:
            state.update(node=args.from_node, part=args.part or upcoming(PARTS[0], proven(args.from_node)))
            state["began"] = args.from_node
    else:
        if args.build_id is not None:
            state["build_id"] = args.build_id
        if args.from_node:
            state.update(node=args.from_node, tries={})
        if args.part and args.part != state["part"]:
            _enter(state, args.part)
        state["failures"] = 0
    character = json.loads((CHARACTERS / f"{state['character']}.json").read_text(encoding="utf-8"))
    code = snapshot(home, Path(__file__).resolve().parents[3])
    env = environment(home, code, keep_shim(home, cfg.shim_dll))
    program = [sys.executable, "-m", "vibqa"]
    if cfg.config_file:
        program += ["--config", str(cfg.config_file)]
    names = load_index(esm, root / "_cache") if esm.is_file() else None

    def name_of(ref: Any, base: Any) -> str | None:
        return names.name_of(_cell(ref), _cell(base)) if names else None

    player = state.setdefault("player", {})
    player.update({k: v for k, v in (("--driver", args.driver), ("--model", args.model),
                                     ("--reasoning-effort", args.reasoning_effort)) if v})
    extra = [text for pair in player.items() for text in pair]
    played = 0
    while args.sessions is None or played < args.sessions:
        sid = f"{state['name']}_{len(state['sessions']) + 1:03d}"
        context = home / "context" / f"{sid}.json"
        context.parent.mkdir(parents=True, exist_ok=True)
        context.write_text(json.dumps({"losses": state["losses"][-8:], "bar": state["bar"]}),
                           encoding="utf-8")
        state["sessions"].append({"session": sid, "part": state["part"], "from": state["node"],
                                  "code": code.name})
        save(home, state)
        print(json.dumps({"career": state["name"], **state["sessions"][-1]}), flush=True)
        with (home / f"{sid}.log").open("w", encoding="utf-8") as log:
            subprocess.call([*program, *command(state, character, sid, context, extra)], cwd=code,
                            env=env, stdout=log, stderr=log)
        try:
            result = json.loads((root / sid / "result.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            result = {"session_id": sid, "stop_reason": "no_result", "from_node": state["node"]}
        loss = None
        if result.get("stop_reason") in LOST:
            loss = describe(state, result, last_state(root / sid), name_of)
        what = settle(state, result, loss, lambda nid: checkpoints.lineage(root, nid), proven)
        state["sessions"][-1].update(
            ended=result.get("stop_reason"), decisions=result.get("model_turns"), wall_s=result.get("wall_s"),
            what=what, headline=(result.get("outcome") or {}).get("headline"))
        save(home, state)
        print(json.dumps({"career": state["name"], **state["sessions"][-1], "next": state["part"],
                          "node": state["node"]}), flush=True)
        played += 1
        if what == "halt":
            return 0
    return 0
