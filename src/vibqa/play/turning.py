"""Statues that a handle turns until they face the right way.

Each pull turns the statue by the same angle, and the way is free once all of them face as their scripts want
it. Counting pulls does not solve that: a pull does nothing while the statue still turns, others were made in
an earlier session, and a death takes back what came after the save. So the statue itself says how it stands:
its angle is in the save, and the pulls since then come on top."""

from __future__ import annotations

import math
import re
import struct
from collections.abc import Iterable
from functools import lru_cache
from pathlib import Path
from typing import Any, NamedTuple

from vibqa.play import esm_names as E
from vibqa.play import protocol as P
from vibqa.play.state.memory import world_memory

ROUND = 360.0
SPARE = 1.0  # seconds more than a turn takes
SLICE = 1000  # ms between two looks around while it turns
OVER, RIGHT, UNMOVED = "turned", "stands_right", "did_not_turn"
_SPEED = re.compile(r"\brotate\s+z\s*,?\s*(-?\d+(?:\.\d+)?)")
_TIME = re.compile(r"\bset\s+\w*timer\w*\s+to\s+(\d+(?:\.\d+)?)")
_GOAL = re.compile(r"\bif\s*\(\s*(\w+)\s*([<>])\s*(\d+)\s*\)\s*if\s*\(\s*\1\s*([<>])\s*(\d+)\s*\)\s*"
                   r"setangle\s+z\s*,?\s*(\d+)")


class Statue(NamedTuple):
    ref: str
    start: float  # degrees, as the game places it
    step: float  # degrees a pull
    seconds: float  # that one pull takes
    goal: float
    low: float  # it counts as right between these two
    high: float


def _turns(script: str) -> tuple[float, float, float, float, float] | None:
    """Step, seconds, goal, low and high of a script that turns its thing at each use, up to a goal."""
    script = re.sub(r";[^\n]*", "", script).lower()
    speed, seconds, goal = _SPEED.search(script), _TIME.search(script), _GOAL.search(script)
    if not (speed and seconds and goal) or "onactivate" not in script or goal[2] == goal[4]:
        return None
    low, high = sorted((float(goal[3]), float(goal[5])))
    return float(speed[1]) * float(seconds[1]), float(seconds[1]), float(goal[6]), low, high


def load(master: Path, plugins: Iterable[str | Path] | None = None) -> dict[str, Statue]:
    """By the handle that turns it."""
    files = E.load_order(master, plugins)
    return _load(files, E.signature(files))


@lru_cache(maxsize=2)
def _load(files: tuple[Path, ...], signature: str) -> dict[str, Statue]:
    source = E.IndexRecords(files, {b"SCPT", b"ACTI", b"CELL", b"WRLD"})
    scripts = {}
    for _, flags, fid, _, _, rec in source.select({b"SCPT"}):
        if not flags & E.DELETED and (turns := _turns(E._zstr(dict(E._subrecords(rec)).get(b"SCTX", b"")))):
            scripts[fid] = turns
    if not scripts:
        return {}
    bases = {}
    for _, flags, fid, _, _, rec in source.select({b"ACTI"}):
        script = dict(E._subrecords(rec)).get(b"SCRI", b"")
        if not flags & E.DELETED and len(script) == 4 and (it := struct.unpack("<I", script)[0]) in scripts:
            bases[fid] = scripts[it]
    placed, linked = {}, {}
    for tag, flags, fid, _, _, rec in source.select({b"CELL", b"WRLD"}):
        if tag != b"REFR" or flags & E.DELETED:
            continue
        row = dict(E._subrecords(rec))
        if (turns := bases.get(int.from_bytes(row.get(b"NAME", b""), "little"))) and len(
                row.get(b"DATA", b"")) >= 24:
            angle = math.degrees(struct.unpack_from("<6f", row[b"DATA"])[5])
            placed[fid] = Statue(P.fmt_id(fid), angle, *turns)
        elif len(row.get(b"XESP", b"")) >= 4:
            linked[fid] = struct.unpack_from("<I", row[b"XESP"])[0]
    return {P.fmt_id(fid): placed[to] for fid, to in linked.items() if to in placed}


def refs(session: Any) -> frozenset[int]:
    """The statues whose angle to look for in a save."""
    return frozenset(P.parse_hex_id(s.ref) for s in (getattr(session, "statues", None) or {}).values())


def _frame(obs: dict[str, Any]) -> int:
    return int(obs.get("world_frame") or 0)


def _still(session: Any, statue: Statue, frame: int) -> bool:
    last = world_memory(session).turned.get(statue.ref, (0.0, None))[1]
    return last is None or not 0 <= frame - last < statue.seconds * P.SHIM_FPS


def learn(session: Any) -> None:
    """How they stand, by the save that was just made or loaded."""
    angles = getattr(getattr(session, "saved_journal", None), "angles", None)
    if angles is None:
        return
    known, frame = world_memory(session).turned, _frame(getattr(session, "cur", None) or {})
    for statue in (getattr(session, "statues", None) or {}).values():
        if statue.ref not in known or _still(session, statue, frame):  # one saved on its way says nothing
            known[statue.ref] = angles.get(P.parse_hex_id(statue.ref), statue.start), None


def _right(statue: Statue, angle: float) -> bool:
    return any(statue.low < angle % ROUND + more < statue.high for more in (0.0, ROUND))  # 360 is saved as 0


def _of(session: Any, ref: str | None) -> tuple[Statue, float] | None:
    statue = (getattr(session, "statues", None) or {}).get(ref)
    known = world_memory(session).turned.get(statue.ref) if statue else None
    return (statue, known[0]) if known else None


def left(session: Any, ref: str | None) -> int | None:
    """How often this handle has to be pulled yet. None when it turns nothing, or no pull gets it right."""
    if not (known := _of(session, ref)):
        return None
    statue, angle = known
    if _right(statue, angle):
        return 0
    most = math.ceil(ROUND / math.gcd(max(1, round(abs(statue.step))), round(ROUND)))
    return next((n for n in range(1, most + 1) if _right(statue, angle + n * statue.step)), None)


def observe(session: Any, before: dict[str, Any], text: str) -> None:
    """Somebody pulled a handle: its statue turns, unless it was still at it."""
    from vibqa.play import skills

    if f"key_down 0x{P.KEY_DIK['activate']:02X}" not in text:
        return
    if known := _of(session, skills._target_ref(before)):
        statue, angle = known
        if _still(session, statue, frame := _frame(before)):
            angle += statue.step
            world_memory(session).turned[statue.ref] = (
                statue.goal if _right(statue, angle) else angle, frame)


def note(session: Any, ref: str | None) -> dict[str, Any]:
    """What a row says of a handle or of a statue."""
    if (n := left(session, ref)) is not None:
        return {"pulls_left": n, **({} if n else {"used": True})}
    handle = next((h for h, s in (getattr(session, "statues", None) or {}).items() if s.ref == ref), None)
    n = left(session, handle)
    return {} if n is None else {"stands_right": not n, "turned_by": handle}


def work(session: Any, ref: str) -> dict[str, Any]:
    """Pull this handle until its statue stands right. Each pull waits for the one before it."""
    from vibqa.play import skills

    statue, pulls, frames, steps = session.statues[ref], 0, 0, 0
    tries = left(session, ref) or 0
    if not tries:
        return {"outcome": RIGHT, "steps": 0, "frames": 0,
                "hint": "Its statue stands as it has to. One more pull would turn it away again."}

    def step(action: dict[str, Any]) -> bool:
        """Whether nothing came between."""
        nonlocal frames, steps
        hp = session.cur.get("hp")
        obs = session.step(P.compile_action(action, session.seq), "handle")
        frames, steps = frames + int(obs.get("frames_run") or 0), steps + 1
        return (obs.get("mode") == 1 and not (hp is not None and (obs.get("hp") or 0) < hp)
                and not skills._hostiles(obs, skills.HOSTILE_NEAR))

    def rest() -> bool:
        return all(step({"type": "wait", "ms": SLICE}) for _ in range(math.ceil(statue.seconds + SPARE)))

    free = _still(session, statue, _frame(session.cur)) or rest()
    while free and pulls < tries and skills._target_ref(session.cur) == ref:
        before = left(session, ref)
        free = step({"type": "activate"})
        if left(session, ref) == before:
            return {"outcome": UNMOVED, "steps": steps, "frames": frames, "pulls": pulls,
                    "pulls_left": before}
        pulls += 1
        free = free and rest()
    if not (now := left(session, ref)):
        skills.place_changed(session, session.cur)
    return {"outcome": "interrupted" if now else OVER, "steps": steps, "frames": frames, "pulls": pulls,
            "pulls_left": now, **({} if now else {"hint": "Its statue stands right now. Leave this handle."})}
