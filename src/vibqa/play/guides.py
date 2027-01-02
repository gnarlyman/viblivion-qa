"""People who lead her somewhere for a quest, from their packages in the game data (AI-908).

Modryn Oreyn said "I'll lead", and batch1_good_110 took the map to Atatar without him. She killed the bandit
he was after, and his talk about the ring, which ends the quest, exists only while he is in Atatar. Eldamil
said "Follow me" to batch1_neutral_108, who searched a body first, and the ruse in the cages failed (AI-895).
"""

from __future__ import annotations

import struct
from functools import lru_cache
from pathlib import Path
from typing import Any, NamedTuple

from vibqa.play import esm_names as E
from vibqa.play import protocol as P
from vibqa.play import quest_spots, skills
from vibqa.play.combat.movement import WalkResult
from vibqa.play.state.memory import world_memory

ESCORT = 2  # the kind of package in which somebody takes someone along to a place
PLAYER = (0x7, 0x14)
GET_STAGE, IN_CELL = 58, 67  # functions of a condition
_IS = {0: lambda a, b: a == b, 1: lambda a, b: a != b, 2: lambda a, b: a > b, 3: lambda a, b: a >= b,
       4: lambda a, b: a < b, 5: lambda a, b: a <= b}
NEAR = 3000.0  # units from which on they are too far ahead to be followed
IDLE = 4  # times in a row that following them came to nothing, before she decides herself
PAUSE = 3000  # milliseconds before she asks again for a way that there was not
MOST = 40  # legs behind one of them, a minute each at the most


class Ask(NamedTuple):
    function: int
    about: int  # the quest or the cell
    op: int
    value: float
    either: bool  # it or the next one
    cells: frozenset[int] = frozenset()  # all that the cell stands for


class Lead(NamedTuple):
    quest: int
    asks: tuple[Ask, ...]


def load(master: Path, plugins: E.Plugins = None) -> dict[str, tuple[Lead, ...]]:
    """Who leads her when, by the form of the person. Only where a quest's stage says so, and nothing that
    cannot be seen from outside: a variable of a script would leave it open whether they have begun."""
    return _load(*E.active(master, plugins))


@lru_cache(maxsize=2)
def _load(paths: E.Files, signature: str) -> dict[str, tuple[Lead, ...]]:
    leads: dict[int, Lead] = {}
    for _, form, record in E.records(paths, {b"PACK"}):
        kind, whom, asks = None, None, []
        for tag, raw in E._subrecords(record):
            if tag == b"PKDT" and len(raw) >= 4:
                kind = raw[4] if len(raw) >= 8 else raw[2]
            elif tag == b"PTDT" and len(raw) >= 8:
                whom = struct.unpack_from("<I", raw, 4)[0]
            elif tag in (b"CTDA", b"CTDT") and len(raw) >= 16:
                flags, value, function, about = struct.unpack_from("<B3xfII", raw)
                asks.append(Ask(function, about, flags >> 5, value, bool(flags & 1)))
        quests = {a.about for a in asks if a.function == GET_STAGE}
        if kind == ESCORT and whom in PLAYER and len(quests) == 1 and all(
                a.function in (GET_STAGE, IN_CELL) and a.op in _IS for a in asks):
            leads[form] = Lead(quests.pop(), tuple(asks))
    parts = _parts(paths, {a.about for lead in leads.values() for a in lead.asks if a.function == IN_CELL})
    leads = {form: lead._replace(asks=tuple(a._replace(cells=parts.get(a.about, frozenset()))
                                            if a.function == IN_CELL else a for a in lead.asks))
             for form, lead in leads.items()}
    out: dict[str, tuple[Lead, ...]] = {}
    for _, form, record in E.records(paths, {b"NPC_"}):
        theirs = tuple(leads[pack] for tag, raw in E._subrecords(record) if tag == b"PKID" and len(raw) == 4
                       and (pack := struct.unpack("<I", raw)[0]) in leads)
        if theirs:
            out[P.fmt_id(form)] = theirs
    return out


def _parts(paths: E.Files, asked: set[int]) -> dict[int, frozenset[int]]:
    """The cells that each of these stands for. The game compares their editor names, as far as the one in the
    condition goes: "Atatar" is the first room, "Atatar02" to "Atatar04" and "AtatarExterior"."""
    rows = E.placed(paths, {b"CELL"}) if asked else ()
    names = {form: name.casefold() for _, flags, form, _, _, read in rows if not flags & E.DELETED and (
        name := next((E._zstr(raw) for tag, raw in E._subrecords(read()) if tag == b"EDID"), ""))}
    return {cell: frozenset(form for form, name in names.items() if name.startswith(names[cell]))
            for cell in asked & names.keys()}


def holds(lead: Lead, stage: int, cell: int | None) -> bool:
    """Whether this package runs while the quest is at this stage and they are in this cell."""
    met = False
    for i, ask in enumerate(lead.asks):
        have = stage if ask.function == GET_STAGE else int(cell in (ask.cells or (ask.about,)))
        met = _IS[ask.op](have, ask.value) or met and i > 0 and lead.asks[i - 1].either
        if not met and not ask.either:
            return False
    return met


def now(session: Any, obs: dict[str, Any]) -> tuple[str, str, str, int] | None:
    """(reference, name, title of the quest, stage) of whoever leads her at this moment and is near. That the
    game still counts somebody among her followers says nothing: one who has begun to lead stays there until
    she uses a door. Modryn Oreyn stood waiting in Arpenia, and Brienne went to Atatar without him."""
    known, cell = getattr(session, "guides", None), P.parse_hex_id(obs.get("cell_id"))
    if not isinstance(known, dict) or not known:
        return None
    rows = sorted((r for r in P.nearby_raw(obs) if r["base"] in known and not r["dead"] and not r["hostile"]
                  and r["dist"] <= NEAR), key=lambda r: r["dist"])
    if not rows:
        return None
    open_now = {form: (title, stage) for form, title, stage in quest_spots.open_stages(session)}
    for row in rows:
        for lead in known[row["base"]]:
            if lead.quest in open_now and holds(lead, open_now[lead.quest][1], cell):
                return row["ref"], session.name_of(row["ref"], row["base"]) or "them", *open_now[lead.quest]
    return None


def step(session: Any, seen: dict[str, Any]) -> dict[str, Any] | None:
    """She goes with whoever leads her, before anything that can wait. After a few legs without a step of
    theirs whoever plays decides: they may wait for something else."""
    obs = getattr(session, "cur", None) or {}
    if (seen.get("mode") != "game" or any(seen.get(k) for k in ("busy", "stalled", "pursuit"))
            or not obs.get("pos") or skills._hostiles(obs, skills.HOSTILE_NEAR)
            or not (found := now(session, obs))):
        return None
    ref, name, title, stage = found
    legs = world_memory(session).behind_guide.setdefault((ref, title, stage), [0, 0])
    last = seen.get("last") or {}
    follow = WalkResult.read(last.get("result"), "follow") if last.get("action") == "follow" else None
    if follow is not None:
        legs[1] = 0 if follow.followed else legs[1] + 1
    if legs[0] >= MOST or legs[1] >= IDLE:
        return None
    if legs[1] and follow is not None and not follow.receipt.detail.get("frames"):
        return {"action": {"type": "wait", "ms": PAUSE}, "why": f"no way to {name} just now"}
    legs[0] += 1
    return {"action": {"type": "follow", "ref": ref}, "why": f"{name} leads the way for {title}"}
