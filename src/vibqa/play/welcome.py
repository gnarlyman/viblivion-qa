"""Is she welcome in this place? Whose home it is, and whether somebody has told her to leave.

vanilla_new_good_041 brought Rythe Lythandas home and waited there for two hours. The household locked up for
the night. Rythe asked twice that the character leave, then attacked, and was killed like any other enemy: by
a good character, whose plan said never to harm the innocent. No code knew what the warnings meant."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any, NamedTuple

from vibqa.play import esm_names as E
from vibqa.play import protocol as P
from vibqa.play.state.memory import world_memory

TOPICS = frozenset({0xE0, 0xEB})  # Trespass and TrespassNoCrime: the game speaks them to nobody else
INTERIOR, PUBLIC = 0x01, 0x20  # flags of a cell
NEAR = 1500.0  # units: somebody who lives here is about
NOTE = ("Somebody who belongs here told you to leave. Go out now: they call the guards or attack those who "
        "stay. They are no enemy: do not hurt them.")
WHY = "you are told to leave, and this is the way out"


class Homes(NamedTuple):
    lines: frozenset[str] = frozenset()  # what is said to those who are not wanted
    private: dict[int, tuple[int, int]] = {}  # cell to its owner and the least rank of a member


NONE = Homes()


def load(master: Path, plugins: E.Plugins = None) -> Homes:
    return _load(*E.active(master, plugins))


@lru_cache(maxsize=2)
def _load(paths: E.Files, _: str) -> Homes:
    """A place is private as `TESObjectCELL::CheckifTrespassing` has it: owned, not public, by no global."""
    lines = {_plain(E._zstr(raw)) for kind, _, topic, record in E.talk(paths)
             if kind == b"INFO" and topic in TOPICS for tag, raw in E._subrecords(record) if tag == b"NAM1"}
    private = {}
    for _, flags, cell, _, _, read in E.placed(paths, {b"CELL"}):
        if flags & E.DELETED:
            continue
        row = dict(E._subrecords(read()))
        kind, owner = row.get(b"DATA", b"\0")[0], int.from_bytes(row.get(b"XOWN", b""), "little")
        if owner and kind & INTERIOR and not kind & PUBLIC and b"XGLB" not in row:
            private[cell] = owner, int.from_bytes(row.get(b"XRNK", b""), "little", signed=True)
    return Homes(frozenset(lines - {""}), private)


def _plain(text: Any) -> str:
    return " ".join(str(text).split()).casefold()


def _homes(session: Any) -> Homes:
    homes = getattr(session, "homes", None)
    return homes if isinstance(homes, Homes) else NONE


def observe(session: Any, obs: dict[str, Any]) -> None:
    """Called on every game step. What was said counts until she has left the room."""
    if not (lines := _homes(session).lines):
        return
    memory, cell = world_memory(session), P.parse_hex_id(obs.get("cell_id"))
    if memory.told_out is not None and cell is not None and memory.told_out != cell:
        memory.told_out = None
    if (hud := obs.get("hud")) and P.is_interior(obs) and any(_plain(line) in lines for line in hud):
        memory.told_out = cell


def told(session: Any) -> bool:
    """Whether somebody told her to leave the room that she is in."""
    out = world_memory(session).told_out if _homes(session).lines else None
    return out is not None and out == P.parse_hex_id((getattr(session, "cur", None) or {}).get("cell_id"))


def _not_hers(session: Any, cell: int | None) -> bool:
    if (owned := _homes(session).private.get(cell)) is None:
        return False
    world, (owner, least) = getattr(session, "world", None), owned
    owner = P.fmt_id(owner)
    ranks = world.ranks() if hasattr(world, "ranks") else {}
    return owner not in (getattr(world, "evil", None) or ()) and owner not in (
        getattr(session, "outlaws", None) or ()) and ranks.get(owner, -1) < least


def guest(session: Any) -> bool:
    """Whether this is the home of others, and one of them is about: no place to spend the day."""
    obs = getattr(session, "cur", None) or {}
    return bool(obs.get("pos")) and _not_hers(session, P.parse_hex_id(obs.get("cell_id"))) and any(
        r["type"] == "NPC_" and not r["dead"] and r.get("hostile") != 1 and r["dist"] <= NEAR
        for r in P.nearby_raw(obs))


def lets_out(session: Any, door: str | None) -> bool:
    """Whether she is told to leave, and this door leads out of these people's rooms."""
    if door is None or not told(session):
        return False
    doors = getattr(getattr(session, "world", None), "_by_ref", None) or {}
    here = doors.get(P.parse_hex_id(door))
    beyond = doors.get(here.link) if here is not None else None
    return beyond is not None and beyond.cell not in _homes(session).private
