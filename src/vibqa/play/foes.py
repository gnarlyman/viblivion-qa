"""Where armed people wait: bandits and marauders by room, from the master file (AI-364).

They are placed as leveled lists, which the world index leaves out. So "the nearest place with enemies" was a
troll cave and a locked ruin while Shara needed a shield, which bandits carry.

And who keeps the game from letting her do something (AI-409). The user: "it has trouble understanding that it
can't do certain things while enemies are nearby", and of a boar that had no way to her: "i thinks it can't
reach it". The game asks two different questions. For the map, brewing, repairs and reading: is anyone in
combat with her, however far off and whether or not they can get at each other? For waiting and sleeping also:
is anyone within a certain distance who would attack her, had they noticed her? This explains 97 of 108
recorded refusals. In none of the 238 cases where the game allowed it did the rule name anyone."""

from __future__ import annotations

import math
import mmap
import struct
from collections import Counter
from functools import cache, lru_cache
from pathlib import Path
from typing import Any

from vibqa.play import danger
from vibqa.play import esm_names as E
from vibqa.play import protocol as P
from vibqa.play import world as atlas

KINDS = ("Marauder", "Bandit")  # marauders wear heavy armor, bandits mostly light
_ACTORS = {b"NPC_", b"CREA", b"LVLC"}
RUTHLESS = 50  # aggression in the master file: 100 for people from a spawn list, 5 for townspeople and guards
INDOORS, OUTDOORS = 2000.0, 3000.0  # fHostileActorInteriorDistance, fHostileActorExteriorDistance
FLEES = 1500.0  # one who runs from her counts as in combat this near (IsPlayerCharacterInCombat)
PERSONALITY = 40  # hers, where the save did not say
TIMID = 10  # confidence of deer and sheep: 0 to 5
_PLAYER, _PLAYER_FACTION = 0x14, 0x0001DBCD
_PIT = "SpikePit"  # nat_01_r spent 40 decisions falling into the one in Hrotanda Vale


def load(master: Path) -> dict[int, Counter]:
    """Cell to how many placed spawns can be each of KINDS. A place with a spike pit is left out."""
    stat = master.stat()
    return _load(master, stat.st_size, stat.st_mtime_ns)


@lru_cache(maxsize=2)
def _load(master: Path, size: int, mtime_ns: int) -> dict[int, Counter]:
    names: dict[int, str] = {}
    lists: dict[int, list[int]] = {}
    placed: list[tuple[int, int]] = []
    pits: set[int] = set()
    deadly: set[int] = set()
    with master.open("rb") as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as mapping:
        with memoryview(mapping) as buf:
            for kind, fid, data in E.group_records(_ACTORS | {b"ACTI"}, buf, 0, len(buf)):
                pairs = list(E._subrecords(data))
                subs = dict(pairs)
                if kind == b"ACTI":
                    if _PIT in E._zstr(subs.get(b"EDID", b"")):
                        pits.add(fid)
                    continue
                names[fid] = f"{E._zstr(subs.get(b'EDID', b''))} {E._zstr(subs.get(b'FULL', b''))}"
                if kind == b"LVLC":
                    lists[fid] = [struct.unpack_from("<I", raw, 4)[0]
                                  for tag, raw in pairs if tag == b"LVLO" and len(raw) == 12]
            for kind, flags, _, _, cell, body, length in atlas._records(buf, 0, len(buf)):
                # A leveled spawn is an ordinary reference (REFR) to its list, a named one an ACHR.
                if kind in atlas._PLACED_TYPES and not flags & (atlas._DISABLED | 0x20):
                    base = dict(E._subrecords(E._record_data(buf, body, length, flags))).get(b"NAME", b"")
                    fid = struct.unpack("<I", base)[0] if len(base) == 4 else 0
                    if fid in names:
                        placed.append((cell, fid))
                    elif fid in pits:
                        deadly.add(cell)

    @cache
    def kinds(ref: int) -> frozenset[str]:
        found = {k for k in KINDS if k in names.get(ref, "") and "Dead" not in names.get(ref, "")}
        seen, queue = {ref}, list(lists.get(ref, ()))
        while queue:
            child = queue.pop()
            if child not in seen:
                seen.add(child)
                found |= {k for k in KINDS if k in names.get(child, "")}
                queue += lists.get(child, ())
        return frozenset(found)

    out: dict[int, Counter] = {}
    for cell, base in placed:
        if cell not in deadly and (found := kinds(base)):
            out.setdefault(cell, Counter()).update(found)
    return out


def enemies(master: Path) -> frozenset[str]:
    """People who attack on sight: those the game spawns from its lists of bandits, necromancers and such."""
    stat = master.stat()
    return _enemies(master, stat.st_size, stat.st_mtime_ns)


@lru_cache(maxsize=2)
def _enemies(master: Path, size: int, mtime_ns: int) -> frozenset[str]:
    listed: set[int] = set()
    fierce: set[int] = set()
    with master.open("rb") as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as mapping:
        with memoryview(mapping) as buf:
            for kind, fid, data in E.group_records({b"NPC_", b"LVLC"}, buf, 0, len(buf)):
                for tag, raw in E._subrecords(data):
                    if kind == b"LVLC" and tag == b"LVLO" and len(raw) == 12:
                        listed.add(struct.unpack_from("<I", raw, 4)[0])
                    elif kind == b"NPC_" and tag == b"AIDT" and raw and raw[0] >= RUTHLESS:
                        fierce.add(fid)
    return frozenset(P.fmt_id(fid) for fid in listed & fierce)


def tempers(master: Path) -> dict[str, tuple[int, float, int]]:
    """Everyone's aggression, how they feel about a stranger before the stranger's own personality, and their
    confidence. A deer is as aggressive as a troll and runs from everything."""
    stat = master.stat()
    return _tempers(master, stat.st_size, stat.st_mtime_ns)


@lru_cache(maxsize=2)
def _tempers(master: Path, size: int, mtime_ns: int) -> dict[str, tuple[int, float, int]]:
    likes: dict[int, int] = {}
    actors: list[tuple[int, int, int, int, list[int]]] = []
    with master.open("rb") as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as mapping:
        with memoryview(mapping) as buf:
            for kind, fid, data in E.group_records({b"NPC_", b"CREA", b"FACT"}, buf, 0, len(buf)):
                pairs = list(E._subrecords(data))
                if kind == b"FACT":
                    for tag, raw in pairs:
                        if tag == b"XNAM" and struct.unpack_from("<I", raw)[0] == _PLAYER_FACTION:
                            likes[fid] = struct.unpack_from("<i", raw, 4)[0]
                    continue
                subs, at = dict(pairs), 18 if kind == b"CREA" else 31
                mind, traits = subs.get(b"AIDT", b""), subs.get(b"DATA", b"")
                if len(mind) > 1 and len(traits) > at:
                    joined = [struct.unpack_from("<I", raw)[0] for tag, raw in pairs if tag == b"SNAM"]
                    actors.append((fid, mind[0], mind[1], traits[at], joined))
    # AiFormulas::GetActorDispositiontoTarget with the numbers of the master file: 1.5 and 0.5, halved.
    return {P.fmt_id(fid): (aggression, 0.75 * charm + sum(likes.get(f, 0) for f in factions), confidence)
            for fid, aggression, confidence, charm, factions in actors}


def _would_attack(session: Any, row: dict[str, Any], far: float) -> bool:
    """AiFormulas::WantsEngageCombat, as the game asks it before it lets her wait."""
    temper = (getattr(session, "tempers", None) or {}).get(P.fmt_id(P.parse_hex_id(row.get("base"))))
    if not temper or temper[0] <= 0:
        return False
    mine = ((getattr(session, "saved_stats", None) or {}).get("attributes") or {}).get("Personality")
    likes = temper[1] + 0.25 * (mine if isinstance(mine, (int, float)) else PERSONALITY)
    return temper[0] - 5 - max(0, min(100, int(likes))) + min(0.0, 1 - far / 200) > 0


def blockers(session: Any, obs: dict[str, Any] | None = None, *, waiting: bool = False
             ) -> list[dict[str, Any]]:
    """Who keeps the game from allowing the map, brewing, repairs and reading, the nearest first. With
    `waiting` also those who only keep her from waiting and sleeping."""
    obs = obs if obs is not None else getattr(session, "cur", None) or {}
    me, out = obs.get("pos"), []
    limit = INDOORS if P.is_interior(obs) else OUTDOORS
    for row in obs.get("nearby") or () if me else ():
        if (row.get("ft") not in (35, 36) or row.get("dead") or row.get("hp") == 0 or not row.get("pos")
                or P.parse_hex_id(row.get("ref")) == _PLAYER):
            continue
        far = math.dist(row["pos"][:3], me[:3])
        fights = bool(row.get("hostile") == 1 or row.get("hostile_game") or row.get("calm") and far <= FLEES)
        if fights or waiting and far <= limit and _would_attack(session, row, far):
            out.append({"ref": P.fmt_id(P.parse_hex_id(row["ref"])), "base": row.get("base"), "dist": far,
                        "fights": fights,
                        "apart": row.get("away") in ("no_way", "stands_off", "behind_a_gate")})
    return sorted(out, key=lambda r: r["dist"])


def company(session: Any, ref: str, reach: float) -> bool:
    """Whether another one is about who would join a fight with `ref`, noticed or not. No timid animals."""
    known = getattr(session, "tempers", None) or {}

    def bold(row: dict[str, Any]) -> bool:
        temper = known.get(P.fmt_id(P.parse_hex_id(row["base"])))
        return temper is None or temper[2] > TIMID

    return any(r["dist"] <= reach and r["ref"] != P.fmt_id(P.parse_hex_id(ref)) and bold(r)
               for r in blockers(session, waiting=True))


WHOLE = 0.9  # share of full health below which she is told to heal before she walks on
FORBIDS = "fast_travel, brew, repair, reading, wait_hour and sleep"


def view(session: Any, obs: dict[str, Any] | None = None, *, waiting: bool = True) -> dict[str, Any] | None:
    """The same for the card: who it is, what the game refuses because of them, and what to do first."""
    obs = obs if obs is not None else getattr(session, "cur", None) or {}
    rows = blockers(session, obs, waiting=waiting)
    if not rows:
        return None
    named = getattr(session, "name_of", None)

    def line(row: dict[str, Any]) -> str:
        name = named(row["ref"], P.fmt_id(P.parse_hex_id(row["base"]))) if named else None
        what = ("has not noticed you" if not row["fights"] else
                "is after you, but there is no way between you" if row["apart"] else "is in combat with you")
        return f"{name or 'someone'} ({row['ref']}), {row['dist']:.0f} units away, {what}"

    fights = [r for r in rows if r["fights"]]
    limit = INDOORS if P.is_interior(obs) else OUTDOORS
    if not fights:
        first = (f"To wait or sleep, get {limit:.0f} units away from them, or through a door to another "
                 "area. Everything else works. Killing them is no duty")
    elif all(r["apart"] for r in fights):
        full = (obs.get("possessions") or {}).get("max_hp")
        hurt = isinstance(full, (int, float)) and (obs.get("hp") or 0) < WHOLE * full
        # They cannot come, but some shoot: batch1_good_041 read "heal now, which works" for twelve turns on a
        # ledge, and each heal ended with a hit (AI-809).
        hit = danger.assess(obs, getattr(session, "turns", None) or [])["recent_damage_hp"] > 0
        first = ("Do not ask for any of these yet, and do not wait for them to come. "
                 + ("You are losing health here: do not stay to heal. Walk on" if hit else
                    "Use heal now, which works. Then walk on" if hurt else "Walk on")
                 + ", out of their sight and range, or through a door. Then they give up"
                 + (", and you can heal" if hit and hurt else ""))
    else:
        first = "End the fight first, or get away: far off or through a door they give up"
    more = len(rows) - 3
    return {"who": [line(r) for r in rows[:3]] + ([f"and {more} more"] if more > 0 else []),
            "the_game_refuses": FORBIDS if fights else "wait_hour and sleep", "first": first}


def hint(session: Any, *, waiting: bool = False) -> str | None:
    """The same as one text, for an action that the game will not allow."""
    if not (seen := view(session, waiting=waiting)):
        return None
    return (f"The game refuses {seen['the_game_refuses']} now: {'; '.join(seen['who'])}. {seen['first']}.")


def mark(session: Any, obs: dict[str, Any] | None) -> None:
    """The game calls someone hostile only once they have noticed the player. Two characters walked into
    Telepe, read "hostile: false" beside its two bandits, or nothing at 2,500 units, and left again."""
    known = getattr(session, "enemies", None)
    for row in (obs or {}).get("nearby") or () if known else ():
        if (not row.get("dead") and not row.get("hostile") and not row.get("away")
                and P.fmt_id(P.parse_hex_id(row.get("base"))) in known):
            row["unaware"] = 1


def alive(session: Any) -> list[dict[str, Any]]:
    """The living enemies of this place, the nearest first."""
    return [r for r in P.nearby_raw(session.cur) if r["type"] == "NPC_" and not r["dead"]
            and (r["unaware"] or r["hostile"])]


def nearest(world: Any, rooms: dict[int, Counter], pos: list[float], *, skip: set[int] = frozenset(),
            limit: int = 3) -> list[dict[str, Any]]:
    """The closest lairs with a door to the open world, from a point in it. `skip` leaves rooms out."""
    from vibqa.play.outings import _WILDERNESS

    best: dict[str, tuple[float, dict[str, Any]]] = {}
    for (exterior, room), door in world._edges.get(_WILDERNESS, ()):
        if exterior or room in skip or room not in rooms or door.pos is None:
            continue
        name, far = world._cell_name(room), math.dist(pos[:2], door.pos[:2])
        if name and (name not in best or far < best[name][0]):
            best[name] = far, {"place": name, "room": room, "distance": round(far),
                               "foes": dict(rooms[room]), "survey": f"path to {world._name(door)}"}
    return [row for _, row in sorted(best.values(), key=lambda b: b[0])[:limit]]
