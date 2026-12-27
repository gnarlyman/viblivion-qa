"""One character's whole life: the parts of the game one after another, and on after a death (AI-379).

Every part is a goal of its own, played by an ordinary session (`vibqa play start`) from the last save. The
career only decides what comes next:

- the next part when one is done: the first one that the save does not show as done. The same part again when
  a session ran out of time
- an earlier save after a death or a stall, each save once, then the one before it. After two losses in one
  place it is a save from outside of it, and after two without her gear one from when she still had it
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
import time
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from vibqa.crash_dumps import is_crash_exit_code
from vibqa.play import alignment, checkpoints, circles, fight_settings, journal, quest_log
from vibqa.play import protocol as P
from vibqa.play.judge import load_goal
from vibqa.procinfo import own_process_identity, probe_process

PREPARE = "prepare_kvatch"
PARTS = ("new_game", "deliver_amulet", PREPARE, "kvatch_sigil", "find_heir", "weynon_priory")
LIFE = "own_life"  # after the story parts there are guides for. It never runs out
CLASSIC = ("new_game",)  # except in rt-play: the situation model has nothing to say about the tutorial
PLANNER = {"--driver": "--planner-provider", "--model": "--planner-model",
           "--reasoning-effort": "--planner-effort"}
LOST = ("dead", "load_menu", "stalled", "give_up", "loop_guard")
SPENT = ("max_turns", "max_active_ms", "wall_limit")
HALTED = ("stopped", "interrupted", "disk_low", "disk_full")
PLAYING = "playing.json"  # which process plays this character
AGAIN = 2  # losses in one place, or without her gear, before she goes back further than that
SAME_PLACE = 3  # losses in one place before a part of the story is set aside
IN_ALL = 6  # losses in one part, wherever they were
HURT = 0.6  # share of her health
FAILURES = 3  # sessions in a row that broke without a new save
FOE_REACH = 1200.0
COPIED = ("src/vibqa", "knowledge", "sandbox_config")
CHARACTERS = Path(__file__).with_name("characters")


def folder(root: Path, name: str) -> Path:
    return root / "_careers" / name


def fresh(name: str, character: str, build_id: int, moral: str = alignment.BEFORE) -> dict[str, Any]:
    return {"name": name, "character": character, "alignment": moral, "build_id": build_id,
            "part": PARTS[0], "node": "",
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


def outside(nodes: Iterable[str], about: Callable[[str], dict[str, Any]]) -> bool:
    """Whether one of these saves lies where the tutorial ends. There is no way back into it, so a session
    that ended there without the proof of it must not begin it again (AI-761)."""
    goal = load_goal(PARTS[0])["private"]["exit_transition"]["exit_cell"]
    return any(about(nid).get("cell") == goal for nid in nodes)


def _enter(state: dict[str, Any], part: str) -> None:
    state.update(part=part, began=state["node"], tries={})


def crashes(result: dict[str, Any]) -> dict[str, Any]:
    """Whether the game itself crashed, in play or while it quit, and where the dump is. Six sessions of
    2026-12-24 crashed on quitting and their records said no more than "stopped" (G-154)."""
    out = [{"code": f"0x{int(end['exit_code']) & 0xFFFFFFFF:08X}",
            "when": "in play" if result.get("stop_reason") == "game_exited" else "on quit",
            **({"at": end["crash_at"]} if end.get("crash_at") else {}),
            **({"dump": end["crash_dump"]} if end.get("crash_dump") else {})}
           for end in (result.get("game") or {}).values()
           if isinstance(end, dict) and is_crash_exit_code(end.get("exit_code"))]
    return {"crash": out} if out else {}


def settle(state: dict[str, Any], result: dict[str, Any], loss: dict[str, Any] | None = None,
           lineage: Callable[[str], list[str]] = lambda nid: [nid],
           proven: Callable[[str], set[str] | None] = lambda nid: None,
           about: Callable[[str], dict[str, Any]] = lambda nid: {}) -> str:
    """Change the state by how a session ended. Returns what was decided: next, on, retry, aside, again or
    halt."""
    reason, new = result.get("stop_reason"), _saves(result)
    if new:
        state["node"], state["failures"] = new[0]["node_id"], 0
    if result.get("verdict") == "passed" or reason in ("complete", "exited"):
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
        return _after_loss(state, result, new, loss or {}, lineage, about)
    state["failures"] += 1  # the harness, the game or the model broke
    return "halt" if state["failures"] >= FAILURES else "again"


def _after_loss(state: dict[str, Any], result: dict[str, Any], new: list[dict[str, Any]],
                loss: dict[str, Any], lineage: Callable[[str], list[str]],
                about: Callable[[str], dict[str, Any]]) -> str:
    part, cell, start = state["part"], loss.get("cell"), result.get("from_node") or ""
    keeper = about(new[0]["node_id"] if new else start).get("keeper")
    state["losses"].append({**loss, "part": part, "reason": result.get("stop_reason"),
                            "session": result.get("session_id"), **({"keeper": keeper} if keeper else {})})
    mine = [r for r in state["losses"] if r["part"] == part and r.get("since") == state["began"]]
    here = [r for r in mine if cell and r.get("cell") == cell]
    if part not in (PARTS[0], PREPARE, LIFE) and (len(here) >= SAME_PLACE or len(mine) >= IN_ALL):
        state.update(node=state["began"] or state["node"], resume=part, bar=state["bar"] + 1)
        _enter(state, PREPARE)
        return "aside"
    gain = result.get("last_gain") or {}
    if (gain.get("decisions_since") or 0) >= circles.TELL and type(gain.get("turn")) is int:
        # The saves made while she went in circles only lead back into the circle (AI-378).
        new = [n for n in new if n.get("turn", 0) <= gain["turn"]]
    if type(since := (result.get("stranded") or {}).get("since")) is int:
        new = [n for n in new if n.get("turn", 0) <= since]  # the later ones are all in that hole (AI-620)
    places = {n["node_id"]: _cell(n.get("cell_id")) for n in new}
    # Each save is tried once. From the second loss in one place on, not from a save inside it. Shara went
    # back and forth between two halls of the shrine, and died in each of them twice from saves in the other.
    cells = [r.get("cell") for r in mine if not r.get("alive")]
    deadly = {c for c in cells if c and cells.count(c) >= AGAIN}
    takers = [r["keeper"].get("name") for r in mine if r.get("keeper")]
    robbed = {who for who in takers if takers.count(who) >= state.get("again", AGAIN)}
    row = [*places, *([*lineage(start)] if start else [])]
    if loss.get("alive"):
        # Time ran out, or somebody had to live: the newest save has the least time left. So the first save of
        # that session, and after a second loss like it one from before (AI-692).
        before = state["losses"][-2:-1]
        again = bool(before and before[0].get("alive") and before[0].get("part") == part)
        row = [*([] if again else reversed(places)), *([*lineage(start)] if start else [])]
    fit = [n for n in row if not state["tries"].get(n)
           and (places.get(n) or about(n).get("cell")) not in deadly
           and (about(n).get("keeper") or {}).get("name", "") not in robbed]
    # One made on her flight, hurt and with them behind her, begins with a lost fight (AI-782).
    pick = next((n for n in fit if not about(n).get("lost")), fit[0] if fit else "")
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
    """The last observation of a session in which she was alive. With her death the game clears who was after
    her: Shara was told of "no enemy near: a fall, a trap or water" where five of the Mythic Dawn had killed
    her, and turned back at that door with three of them beaten (shara_after_040)."""
    out: dict[str, Any] = {}
    with journal.open_lines(session_dir / "turns.jsonl") as stream:
        for line in stream:
            try:
                after = json.loads(line).get("after")
            except ValueError:
                continue
            if isinstance(after, dict) and after.get("cell_id") is not None and (
                    not out or after.get("hp") != 0):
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
    # The game itself may end it: "Martin has been slain ... All hope is now lost."
    alive = result.get("stop_reason") == "load_menu" and (_number(ended.get("hp")) or 0) > 0
    return {"cell": _cell(last.get("cell_id")), "place": ended.get("place"), "foes": foes,
            "since": state["began"], "level": level, **({"alive": True} if alive else {})}


def _number(value: Any) -> float | None:
    return float(value) if isinstance(value, (int, float)) else None


def about(root: Path, nid: str) -> dict[str, Any]:
    """Where a save stands, and who has her things there (keeper.py)."""
    try:
        node = checkpoints.load(root, nid)
    except (OSError, ValueError):
        return {}
    kept = (node.get("stash") or {}).get("keeper")
    hunted = (node.get("trigger") or {}).get("hunted")  # with how much of her health
    return {"cell": _cell(node.get("cell_id")),
            **({"lost": True} if isinstance(hunted, (int, float)) and hunted < HURT else {}),
            "keeper": {"name": kept.get("name"), "cell": _cell(kept.get("cell"))} if kept else None}


def _robbed(losses: list[dict[str, Any]], here: str | None, turn: int, beaten: set[str]) -> str | None:
    """The way she lost her gear, before it happens again."""
    row = next((r for r in reversed(losses) if r.get("keeper")), None)
    if row is None or not (turn < 3 and row is losses[-1] or here and here == row["keeper"].get("cell")):
        return None
    who = row["keeper"].get("name") or "someone"
    if who in beaten:
        return None
    deaths = [r for r in losses if (r.get("keeper") or {}).get("name") == who]
    return (f"You gave {who} all your things and died {len(deaths)} times without them. This is a save from "
            "before that. Keep your gear on this time: say no when you are asked for it, and fight in it if "
            "it comes to that, where they reach you one at a time. Or leave it for later and come back "
            "stronger.")


def told(losses: list[dict[str, Any]], cell: Any, turn: int, level: Any = None,
         stripped: bool = False, beaten: Iterable[str] = ()) -> str | None:
    """What she remembers of a place that killed her, when she starts again and when she is back there."""
    if not losses:
        return None
    here = _cell(cell)
    if not stripped and (robbed := _robbed(losses, here, turn, set(beaten))):
        return robbed
    last = losses[-1]
    row = last if turn < 3 else next((r for r in reversed(losses) if here and r.get("cell") == here), None)
    if not row or type(level) is int and type(row.get("level")) is int and level > row["level"] + 1:
        return None
    where = row.get("place") or "the wilds"
    if row.get("alive"):
        if turn >= 3:
            return None  # the place is not to blame
        return (f"The game was lost while you lived ({where}): the time ran out, or somebody who must live "
                "was killed. This is an earlier save. Do what is urgent at once and nothing on the way that "
                "can wait.")
    times = sum(1 for r in losses if r.get("cell") == row.get("cell") and not r.get("alive"))
    foes = " and ".join(f"{n} {name}" for name, n in (row.get("foes") or {}).items())
    if (kept := row.get("keeper")) and not stripped:
        return (f"You died {times} times: {where}" + (f", with {foes} near you" if foes else "")
                + f". {kept.get('name') or 'Someone'} had all your gear then. With it on this is another "
                "fight.")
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


def briefing(state: dict[str, Any]) -> dict[str, Any]:
    """What a session is told of the life before it. `again`: the last session ended in the last loss."""
    losses, sessions = state["losses"][-8:], state["sessions"]
    return {"losses": losses, "bar": state["bar"],
            "again": bool(losses and sessions and sessions[-1]["session"] == losses[-1].get("session"))}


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


def _saved(root: Path, node: str) -> str:
    return str(checkpoints.load(root, node).get("alignment") or "") if node else ""


def _usual(character: str) -> str:
    """The moral compass that the character file gives, for one who gets no other."""
    return json.loads((CHARACTERS / f"{character}.json").read_text(encoding="utf-8")).get(
        "alignment") or alignment.BEFORE


def words(character: dict[str, Any], part: str) -> str:
    said = character["parts"].get(part) or character["parts"]["story"]
    return said if part == PARTS[0] else f"{character['who']} {said}"


def command(state: dict[str, Any], character: dict[str, Any], sid: str, context: Path,
            extra: Iterable[str] = ()) -> list[str]:
    part, player = state["part"], dict(state.get("player") or {})
    mode = player.pop("--decision-mode", None) or "situation-v1"
    if mode == "rt-play":  # there the model that was asked for makes the plans
        player = {PLANNER.get(option, option): value for option, value in player.items()}
    argv = ["play", "start", "--build-id", str(state["build_id"]), "--goal", part, "--senses", "3",
            "--decision-mode", "classic" if part in CLASSIC and mode != "rt-play" else mode,
            "--recoveries", "0",
            "--limit-mode", "combined", "--max-turns", "900", "--wall-limit-s", "28800",
            "--max-active-ms", "20000000", "--skip-idle-check", "--driver-images", "--real-time",
            "--archetype", words(character, part), "--career", str(context), "--session-id", sid,
            "--alignment", state.get("alignment") or alignment.BEFORE]
    if state["node"]:
        argv += ["--from-node", state["node"], "--cross-build"]
    return [*argv, *(text for pair in player.items() for text in pair), *extra]


def environment(home: Path, code: Path, shim: Path) -> dict[str, str]:
    return {**os.environ, **fight_settings.load(code), "VIBQA_FIGHT_MEMORY": str(home / "fight_memory.json"),
            "PYTHONPATH": str(code / "src"), "PYTHONUTF8": "1", "VIBQA_SHIM_DLL": str(shim)}


def alone(home: Path, patience_s: float = 90.0, pause: Callable[[float], None] = time.sleep) -> bool:
    """No other process plays this character. One that was told to stop gets the time to write down where she
    is: onward_try_020 was started ten seconds after the stop of 019 and began at the save before it."""
    note, waited = home / PLAYING, 0.0
    while _runs(note):
        if waited >= patience_s:
            return False
        pause(1.0)
        waited += 1.0
    home.mkdir(parents=True, exist_ok=True)
    note.write_text(json.dumps(own_process_identity()), encoding="utf-8")
    return True


def _runs(note: Path) -> bool:
    """The process that wrote this note is still there, and is no other one with the same number."""
    try:
        pid, begun = json.loads(note.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return False
    return pid != os.getpid() and probe_process(pid) == ("alive", begun)


def run(cfg: Any, args: Any) -> int:
    from vibqa.play.esm_names import load_index
    from vibqa.play.session import sessions_root

    root = sessions_root(cfg)
    home = folder(root, args.name)
    if not args.show and not alone(home):
        raise SystemExit(f"{args.name} is being played already. Stop that session first (vibqa play stop).")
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
        state = fresh(args.name, args.character, args.build_id, alignment.given(
            args.alignment, _saved(root, args.from_node), _usual(args.character)).key)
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
        state["alignment"] = alignment.given(args.alignment, state.get("alignment") or _saved(
            root, state["node"]), _usual(state["character"])).key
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
                                     ("--reasoning-effort", args.reasoning_effort),
                                     ("--decision-mode", args.decision_mode)) if v})
    played = 0
    while args.sessions is None or played < args.sessions:
        if state["part"] == PARTS[0] and state["node"] and outside(
                checkpoints.lineage(root, state["node"]), lambda nid: about(root, nid)):
            _enter(state, upcoming(PARTS[0], proven(state["node"])))
        sid = f"{state['name']}_{len(state['sessions']) + 1:03d}"
        context = home / "context" / f"{sid}.json"
        context.parent.mkdir(parents=True, exist_ok=True)
        context.write_text(json.dumps(briefing(state)), encoding="utf-8")
        state["sessions"].append({"session": sid, "part": state["part"], "from": state["node"],
                                  "code": code.name})
        save(home, state)
        print(json.dumps({"career": state["name"], **state["sessions"][-1]}), flush=True)
        with (home / f"{sid}.log").open("w", encoding="utf-8") as log:
            subprocess.call([*program, *command(state, character, sid, context)], cwd=code,
                            env=env, stdout=log, stderr=log)
        try:
            result = json.loads((root / sid / "result.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            result = {"session_id": sid, "stop_reason": "no_result", "from_node": state["node"]}
        loss = None
        if result.get("stop_reason") in LOST:
            loss = describe(state, result, last_state(root / sid), name_of)
        what = settle(state, result, loss, lambda nid: checkpoints.lineage(root, nid), proven,
                      lambda nid: about(root, nid))
        state["sessions"][-1].update(
            ended=result.get("stop_reason"), decisions=result.get("model_turns"), wall_s=result.get("wall_s"),
            what=what, headline=(result.get("outcome") or {}).get("headline"), **crashes(result))
        save(home, state)
        print(json.dumps({"career": state["name"], **state["sessions"][-1], "next": state["part"],
                          "node": state["node"]}), flush=True)
        played += 1
        if what == "halt":
            return 0
    return 0
