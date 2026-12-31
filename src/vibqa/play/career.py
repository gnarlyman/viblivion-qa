"""One character's whole life: the parts of the game one after another, and on after a death (AI-379).

Every part is a goal of its own, played by an ordinary session (`vibqa play start`) from the last save. The
career only decides what comes next:

- the next part when one is done: the first one that the save does not show as done. The same part again when
  a session ran out of time
- an earlier save after a death or a stall, each save once, then the one before it. After two losses in one
  place it is a save from outside of it, and after two without her gear one from when she still had it
- a part of the story that keeps killing her is set aside. She prepares further and comes back to it
- after the last part a life of her own: quests she picks herself, and 18 health more each time

The state is one small file, so a career goes on after this process ends, also with newer code. Between two
sessions it changes to newly released code by itself, and the next session goes on in the same game.
"""

from __future__ import annotations

import contextlib
import hashlib
import itertools
import json
import os
import shutil
import subprocess
import sys
import time
from collections.abc import Callable, Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from vibqa.crash_dumps import crash_place, find_crash_dump, is_crash_exit_code, keep_dump
from vibqa.play import alignment, checkpoints, circles, fight_settings, journal, quest_log, running
from vibqa.play import protocol as P
from vibqa.play.judge import load_goal
from vibqa.play.soak import chapters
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
NO_RESULT = "no_result"  # its process ended before it wrote one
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


def mod_manifest_sha(mods: Iterable[dict[str, Any]]) -> str:
    """Content-addressed digest of an ordered per-career mod manifest (`Build` ⊥ `Mod Loadout`)."""
    canonical = [
        {"name": str(m["name"]).strip(), "version": str(m.get("version") or "").strip()}
        for m in mods
    ]
    return hashlib.sha256(json.dumps(canonical, separators=(",", ":")).encode("utf-8")).hexdigest()[:16]


def append_mods(
    state: dict[str, Any],
    new_mods: Iterable[dict[str, Any]],
    *,
    required_capabilities: Iterable[str] = (),
) -> dict[str, Any]:
    """Append mods to a career's manifest without ever removing or reordering existing mods."""
    current = list(state.get("mod_manifest") or ())
    incoming = [
        {"name": str(m["name"]).strip(), "version": str(m.get("version") or "").strip()}
        for m in new_mods
        if str(m.get("name") or "").strip()
    ]
    existing_names = [m["name"] for m in current]
    added: list[dict[str, Any]] = []
    for item in incoming:
        if item["name"] in existing_names:
            prev = next(m for m in current if m["name"] == item["name"])
            if item["version"] and prev.get("version") and item["version"] != prev["version"]:
                raise ValueError(
                    f"Cannot change version of committed mod {item['name']!r} "
                    f"({prev.get('version')} -> {item['version']}) in place; fork the career instead."
                )
            continue
        current.append(item)
        existing_names.append(item["name"])
        added.append(item)

    sha = mod_manifest_sha(current)
    caps = sorted(
        {
            *(state.get("required_capabilities") or ()),
            *(str(c).strip() for c in required_capabilities if str(c).strip()),
        }
    )
    state["mod_manifest"] = current
    state["mod_manifest_sha"] = sha
    if caps:
        state["required_capabilities"] = caps
    if added:
        epochs = list(state.get("mod_epochs") or ())
        epochs.append({"at_node": state.get("node") or "", "mod_manifest_sha": sha, "added": added})
        state["mod_epochs"] = epochs
    return state


def validate_mod_manifest_transition(
    previous_mods: Iterable[dict[str, Any]],
    candidate_mods: Iterable[dict[str, Any]],
) -> None:
    """Enforce monotonic append-only mod order: existing mods must stay as an exact ordered prefix."""
    prev = [(str(m["name"]).strip(), str(m.get("version") or "").strip()) for m in previous_mods]
    cand = [(str(m["name"]).strip(), str(m.get("version") or "").strip()) for m in candidate_mods]
    if len(cand) < len(prev) or cand[: len(prev)] != prev:
        raise ValueError(
            "Mod manifest transition rejected: removing or reordering committed mods corrupts Oblivion saves."
        )


def fork_career(
    root: Path,
    source_name: str,
    new_name: str,
    *,
    from_node: str = "",
    add_mods: Iterable[dict[str, Any]] = (),
    required_capabilities: Iterable[str] = (),
    build_id: int | None = None,
) -> dict[str, Any]:
    """Branch a new career (e.g. a modded playthrough) from an existing career/save node safely."""
    src_home = folder(root, source_name)
    dst_home = folder(root, new_name)
    if dst_home.exists() and load(dst_home) is not None:
        raise ValueError(f"Career {new_name!r} already exists at {dst_home}")
    src_state = load(src_home)
    if src_state is None:
        raise ValueError(f"Source career {source_name!r} not found at {src_home}")
    forked = json.loads(json.dumps(src_state))
    forked["name"] = new_name
    forked["forked_from"] = {"career": source_name, "node": from_node or src_state.get("node") or ""}
    if from_node:
        forked["node"] = from_node
        forked["tries"] = {}
    if build_id is not None:
        forked["build_id"] = int(build_id)
    forked["failures"] = 0
    if add_mods or required_capabilities:
        append_mods(forked, add_mods, required_capabilities=required_capabilities)
    save(dst_home, forked)
    return forked


def resolve_target_build_id(cert: dict[str, Any], *, game_waiting: bool) -> int | None:
    """Pick the build to roll a career onto from `certified_build.json`.

    When `defer_while_game_running` is true and a parked `Oblivion64.exe` is still alive,
    leave the running build untouched; once the game stops, switch to `on_game_stop_build_id`
    (falling back to `build_id`).
    """
    if cert.get("defer_while_game_running") and game_waiting:
        return None
    raw = cert.get("on_game_stop_build_id")
    if raw is None:
        raw = cert.get("build_id")
    if raw is None or isinstance(raw, bool):
        return None
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


def apply_certified_build_rollover(
    state: dict[str, Any],
    *,
    target_build_id: int | None,
    build_capabilities: Iterable[str] = (),
) -> bool:
    """Swap `state['build_id']` at a clean checkpoint boundary when capabilities match."""
    if target_build_id is None or not state.get("auto_upgrade_build", True):
        return False
    cur_id = int(state["build_id"])
    tgt_id = int(target_build_id)
    if tgt_id == cur_id:
        return False
    # Do not re-attempt a build that already tripped canary rollback on this career.
    rolled_back = {
        int(r["failed_build"]) for r in (state.get("build_rollbacks") or ()) if "failed_build" in r
    }
    if tgt_id in rolled_back:
        return False
    req_caps = set(state.get("required_capabilities") or ())
    if req_caps and not req_caps.issubset(set(build_capabilities)):
        return False
    pre_node = str(state.get("node") or "")
    state["build_id"] = tgt_id
    state["active_build_swap"] = {
        "from_build": cur_id,
        "to_build": tgt_id,
        "pre_swap_node": pre_node,
        "post_swap_failures": 0,
    }
    return True


def check_post_swap_canary(
    state: dict[str, Any],
    result: dict[str, Any],
    *,
    ops_db: Path | None = None,
    max_strikes: int = 2,
) -> bool:
    """Confirm a swapped build once it writes a save, or auto-rollback to `from_build` after 2 strikes."""
    swap = state.get("active_build_swap")
    if not isinstance(swap, dict):
        return False
    if _saves(result):
        state.pop("active_build_swap", None)
        return False
    strikes = int(swap.get("post_swap_failures") or 0) + 1
    swap["post_swap_failures"] = strikes
    if strikes < max_strikes:
        return False

    from_b = int(swap["from_build"])
    failed_b = int(swap["to_build"])
    pre_node = str(swap.get("pre_swap_node") or state.get("node") or "")
    state["build_id"] = from_b
    if pre_node:
        state["node"] = pre_node
    state["failures"] = 0
    state.pop("active_build_swap", None)
    rollbacks = list(state.get("build_rollbacks") or ())
    rollbacks.append({"failed_build": failed_b, "reverted_to": from_b, "node": pre_node, "strikes": strikes})
    state["build_rollbacks"] = rollbacks

    if ops_db is not None:
        try:
            from vibqa.ops.store import OpsStore

            OpsStore(ops_db).enqueue_work_order(
                queue="queue:engineering",
                kind="CRASH_DETECTED",
                routing_tag="engine-fix",
                priority=95,
                dedupe_key=f"canary_rollback:{failed_b}:{pre_node}",
                title=(
                    f"SAVE_LOAD_REGRESSION: Build #{failed_b} failed {strikes}x "
                    f"loading career '{state.get('name')}' ({pre_node})"
                ),
                summary=(
                    f"Auto-rolled back career {state.get('name')!r} from build #{failed_b} "
                    f"to #{from_b} at checkpoint {pre_node!r}."
                ),
                payload={
                    "career": state.get("name"),
                    "from_build": from_b,
                    "failed_build": failed_b,
                    "node": pre_node,
                },
            )
        except Exception:
            pass
    return True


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
    if reason == "stopped" and result.get("handover"):
        return "on"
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
    fit = [n for n in row if not state["tries"].get(n)
           and (places.get(n) or about(n).get("cell")) not in deadly
           and (about(n).get("keeper") or {}).get("name", "") not in robbed]
    # One made on her flight, hurt and with them behind her, begins with a lost fight (AI-782).
    whole = [n for n in fit if not about(n).get("lost")] or fit
    # Time ran out, or somebody had to live. The newest save may leave too little time for it, but how much
    # is needed nobody knows. So each loss like it in a row goes twice as far back: 0, 1, 3, 7 saves. The
    # first save of that session, taken before, was an hour of play and two finished quests ago.
    alike = list(itertools.takewhile(lambda r: r.get("alive") and r.get("part") == part,
                                     reversed(state["losses"])))
    back = 2 ** (len(alike) - 1) - 1 if alike else 0
    pick = whole[min(back, len(whole) - 1)] if whole else ""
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
    from vibqa.play.soak.chapters import reverse_lines

    try:
        with (session_dir / "turns.tail.jsonl").open("rb") as tail:
            for line in reverse_lines(tail):
                try:
                    after = json.loads(line).get("after")
                except (ValueError, AttributeError):
                    continue
                if isinstance(after, dict) and after.get("cell_id") is not None and after.get("hp") != 0:
                    return after
    except OSError:
        pass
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


def deadly(losses: list[dict[str, Any]], level: Any = None) -> list[str]:
    """The places that killed her and that she has not outgrown, the last one first.

    `told` speaks up on the spot. batch1_neutral_057 planned its way to a coffin in Fort Blueblood Halls, and
    read there, with both ogres upon it, that they had killed it before. The plan after that death knew of
    them, and stayed away (AI-836)."""
    rows: dict[Any, tuple[int, dict[str, Any]]] = {}
    for r in reversed(losses):
        if r.get("alive") or r.get("reason") not in ("dead", "load_menu") or not r.get("place"):
            continue
        if type(level) is int and type(r.get("level")) is int and level > r["level"] + 1:
            continue
        times, last = rows.get(r.get("cell") or r["place"], (0, r))
        rows[r.get("cell") or r["place"]] = times + 1, last
    return [f"{r['place']}: died there {'once' if n == 1 else f'{n} times'}, last with "
            + (" and ".join(f"{k} {name}" for name, k in (r.get("foes") or {}).items()) or "no enemy")
            + " near" for n, r in rows.values()]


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


def release(source: Path) -> str | None:
    """The commit that last changed the code to play with. None unless it is on the published `main` and
    nothing in the checkout differs from it: somebody edits there, or an update is half done."""
    def git(*args: str) -> str | None:
        ran = subprocess.run(["git", "-C", str(source), *args], capture_output=True, text=True, timeout=60,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return ran.stdout.strip() if ran.returncode == 0 else None

    try:
        if git("branch", "--show-current") != "main" or git("status", "--porcelain", "--", *COPIED) != "":
            return None
        here, published = (git("log", "-1", "--format=%H", at, "--", *COPIED)
                           for at in ("HEAD", "origin/main"))
    except (OSError, subprocess.SubprocessError):
        return None
    return here if here and here == published else None


def loads(code: Path, env: dict[str, str]) -> bool:
    """Whether this copy of the code can be started at all. A career must not end on a broken release."""
    probe = "import vibqa.play.cli, vibqa.play.session, vibqa.rt_play.pilot"
    try:
        ran = subprocess.run([sys.executable, "-c", probe], cwd=code, env=env, capture_output=True,
                             timeout=300, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return ran.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def newer(home: Path, source: Path, code: Path, played: str | None,
          works: Callable[[Path], bool]) -> tuple[Path, str | None]:
    """The code for the next session and its release: a new copy after a new release, else the same."""
    found = release(source)
    if found is None or found == played:
        return code, played
    copy = snapshot(home, source)
    if release(source) != found:
        return code, played  # it changed under the copy: look again before the next session
    return (copy if copy == code or works(copy) else code), found


def ask_handover(root: Path, name: str) -> str:
    """Let this character's session end at its next save. The career then goes on from that save, in the same
    game and with the code released by then. Returns the session that was asked."""
    state = load(folder(root, name))
    if not state or not state["sessions"] or "ended" in state["sessions"][-1]:
        raise ValueError(f"{name} is not being played")
    sid = str(state["sessions"][-1]["session"])
    line = {"cmd": "handover", "at": datetime.now(UTC).isoformat()}
    with (root / sid / "control.jsonl").open("ab") as stream:
        stream.write((json.dumps(line) + "\n").encode("utf-8"))
    return sid


def _saved(root: Path, node: str) -> str:
    return str(checkpoints.load(root, node).get("alignment") or "") if node else ""


def _usual(character: str) -> str:
    """The moral compass that the character file gives, for one who gets no other."""
    return json.loads((CHARACTERS / f"{character}.json").read_text(encoding="utf-8")).get(
        "alignment") or alignment.BEFORE


def words(character: dict[str, Any], part: str) -> str:
    said = character["parts"].get(part) or character["parts"]["story"]
    return said if part == PARTS[0] else f"{character['who']} {said}"


def _even_dim(value: Any, default: int, lo: int, hi: int) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        num = default
    else:
        num = int(value)
    return max(lo, min(hi, num)) & ~1


def _twitch_launch_args(name: str, sessions_root: Path | None) -> list[str]:
    if not name or sessions_root is None:
        return []
    path = sessions_root.parent / "live_video" / "twitch_settings.json"
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return []
    if not isinstance(raw, dict):
        return []
    if str(raw.get("career") or "") != name:
        return []
    if not (bool(raw.get("enabled")) or bool(raw.get("prepare_career", True))):
        return []
    layout = str(raw.get("overlay_layout") or "sidebar")
    if layout == "hud":
        width = _even_dim(raw.get("canvas_width"), 1920, 320, 3840)
        height = _even_dim(raw.get("canvas_height"), 1080, 240, 2160)
    else:
        width = _even_dim(raw.get("game_width"), 1440, 320, 3840)
        height = _even_dim(raw.get("game_height"), 1080, 240, 2160)
    out = ["--width", str(width), "--height", str(height)]
    if bool(raw.get("music_enabled", True)):
        out.append("--music")
    return out


def command(state: dict[str, Any], character: dict[str, Any], sid: str, context: Path,
            extra: Iterable[str] = (), game: Path | None = None,
            sessions_root: Path | None = None) -> list[str]:
    part, player = state["part"], dict(state.get("player") or {})
    mode = player.pop("--decision-mode", None) or "situation-v1"
    if mode == "rt-play":  # there the model that was asked for makes the plans
        player = {PLANNER.get(option, option): value for option, value in player.items()}
    if (
        sessions_root is None
        and len(context.parents) >= 4
        and context.parent.name == "context"
        and context.parents[2].name == "_careers"
    ):
        sessions_root = context.parents[3]
    argv = ["play", "start", "--build-id", str(state["build_id"]), "--goal", part, "--senses", "3",
            "--decision-mode", "classic" if part in CLASSIC and mode != "rt-play" else mode,
            "--recoveries", "0",
            "--limit-mode", "combined", "--max-turns", "900", "--wall-limit-s", "28800",
            "--max-active-ms", "20000000", "--skip-idle-check", "--driver-images", "--real-time",
            "--archetype", words(character, part), "--career", str(context), "--session-id", sid,
            "--alignment", state.get("alignment") or alignment.BEFORE, "--keep-game"]
    if game is not None:
        argv += ["--take-over", str(game)]
    if state["node"]:
        argv += ["--from-node", state["node"], "--cross-build"]
    argv += _twitch_launch_args(str(state.get("name") or ""), sessions_root)
    return [*argv, *(text for pair in player.items() for text in pair), *extra]


def kept_game(home: Path, result: dict[str, Any] | None = None, cfg: Any = None) -> Path | None:
    """The game the last session left running, written down for the next one (AI-880). One that nobody goes on
    with is told to quit: of an earlier run of this career, or after a session that did not leave its own."""
    note = home / "game.json"
    if (result is None or result.get("stop_reason") == NO_RESULT) and running.waits(note):
        return note  # that session broke before it took the game over
    left = (result or {}).get("running") or {}
    if left.get("parked"):
        note.write_text(json.dumps(left), encoding="utf-8")
        return note
    with contextlib.suppress(OSError, ValueError, KeyError, TypeError):
        game = json.loads(note.read_text(encoding="utf-8"))

        def on_crash(code: int) -> None:
            from vibqa.ops import crash_dispatch

            who = game["sessions"][-1]
            folder = home.parent.parent / who
            dump = find_crash_dump(game["exe"], game["pid"])
            kept = keep_dump(dump, game["exe"], game["pid"], folder / "crash", who) if dump else ""
            crash_dispatch.notify_and_enqueue_crash(
                cfg, who=who, build_id=game["build"], exit_code=code, dump_path=str(kept), phase="on quit",
                crash_at=(crash_place(Path(kept)) or {}).get("at") or "" if kept else "",
                source="claude-watcher", evidence_path=str(folder), auto_message_agy=True)

        running.quit_parked(game, on_crash=on_crash if cfg is not None else lambda code: None)
    note.unlink(missing_ok=True)
    return None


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


def _upgrade_supervisor(old: Path, code: Path, source: Path, released: str | None,
                        env: dict[str, str], program: list[str], args: Any, played: int) -> None:
    """Resume from the saved career state, without replaying initial node or build overrides."""
    module = Path("src/vibqa/play/career.py")
    if (old == code or not (code / module).is_file()
            or (old / module).read_bytes() == (code / module).read_bytes()):
        return
    cmd = [*program, "play", "career", args.name]
    if args.sessions is not None:
        cmd += ["--sessions", str(args.sessions - played)]
    # Keep tracking releases in the checkout, not the immutable copy we are switching to.
    child = {**env, "VIBQA_CAREER_SOURCE": str(source), "VIBQA_CAREER_RELEASE": released or ""}
    try:
        os.execve(sys.executable, cmd, child)
    except OSError as exc:
        print(f"Supervisor upgrade deferred: {exc}", file=sys.stderr)


def run(cfg: Any, args: Any) -> int:
    from vibqa.play.esm_names import load_index
    from vibqa.play.session import sessions_root

    root = sessions_root(cfg)
    home = folder(root, args.name)
    if not args.show and not alone(home):
        raise SystemExit(f"{args.name} is being played already. Stop that session first (vibqa play stop).")
    state = load(home)
    resume_source = os.environ.pop("VIBQA_CAREER_SOURCE", "")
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
        if not resume_source:
            state["failures"] = 0
        state["alignment"] = alignment.given(args.alignment, state.get("alignment") or _saved(
            root, state["node"]), _usual(state["character"])).key
    character = json.loads((CHARACTERS / f"{state['character']}.json").read_text(encoding="utf-8"))
    source = Path(__file__).resolve().parents[3]
    if resume_source:
        released, code = os.environ.pop("VIBQA_CAREER_RELEASE", "") or None, source
        source = Path(resume_source)
    else:
        released, code = release(source), snapshot(home, source)
    shim = keep_shim(home, cfg.shim_dll)
    env = environment(home, code, shim)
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
    played, game = 0, kept_game(home, cfg=cfg)
    has_root = hasattr(cfg, "artifacts_root")
    cert_file = cfg.artifacts_root / "ops" / "certified_build.json" if has_root else None
    ops_db = cfg.artifacts_root / "db" / "ops.sqlite" if has_root else None
    while args.sessions is None or played < args.sessions:
        if cert_file is not None and cert_file.is_file():
            try:
                cert = json.loads(cert_file.read_text(encoding="utf-8"))
                game_waiting = game is not None and running.waits(game)
                apply_certified_build_rollover(
                    state,
                    target_build_id=resolve_target_build_id(cert, game_waiting=game_waiting),
                    build_capabilities=cert.get("capabilities") or (),
                )
            except (OSError, ValueError, TypeError):
                pass
        if played:
            previous = code
            code, released = newer(home, source, code, released,
                                   lambda copy: loads(copy, environment(home, copy, shim)))
            env = environment(home, code, shim)
            if game and previous != code and running.waits(game):
                _upgrade_supervisor(previous, code, source, released, env, program, args, played)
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
            subprocess.call(
                [*program, *command(state, character, sid, context, game=game, sessions_root=root)],
                cwd=code, env=env, stdout=log, stderr=log,
            )
        try:
            result = json.loads((root / sid / "result.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            result = {"session_id": sid, "stop_reason": NO_RESULT, "from_node": state["node"]}
        with contextlib.suppress(OSError, ValueError):
            chapters.mend(root / sid)
        loss = None
        if result.get("stop_reason") in LOST:
            loss = describe(state, result, last_state(root / sid), name_of)
        what = settle(state, result, loss, lambda nid: checkpoints.lineage(root, nid), proven,
                      lambda nid: about(root, nid))
        if check_post_swap_canary(state, result, ops_db=ops_db) and what == "halt":
            what = "again"
        game = kept_game(home, result, cfg)
        lived = result.get("running") or {}
        state["sessions"][-1].update(
            **({"loads_in_game": lived["loads"], "game_since": lived["since"], "usage": lived.get("usage")}
               if lived else {}),
            ended=result.get("stop_reason"), decisions=result.get("model_turns"), wall_s=result.get("wall_s"),
            what=what, headline=(result.get("outcome") or {}).get("headline"), **crashes(result))
        save(home, state)
        print(json.dumps({"career": state["name"], **state["sessions"][-1], "next": state["part"],
                          "node": state["node"]}), flush=True)
        played += 1
        if what == "halt":
            break
    return 0
