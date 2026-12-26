"""Who took all her things, and has them (AI-401).

Harrow asks an initiate of the Mythic Dawn for everything she carries: 101 of the 107 kinds of thing Shara had
went to him in one line of dialogue (`shara_after_030` t1738). The cult then turned on her. She fought six of
them bare-handed and died, and nothing told her that her sword, shield and armor were on Harrow, 168 units
away. So the harness watches for it: what goes in one conversation went to whom she spoke with.
"""

from __future__ import annotations

import math
import mmap
import struct
from functools import lru_cache
from pathlib import Path
from typing import Any

from vibqa.play import esm_names as E
from vibqa.play import protocol as P

LEAST_KINDS = 8  # fewer things than this going at once is a sale or a gift
MOST_GONE = 0.6  # of all she had
GOT_BACK = 0.5  # of what was taken: after that nobody "has her things"
PLENTY = 2  # times as many kinds of things as were taken: she is not without her things any more
SPEAKING = 400.0  # how far away the one she spoke with may stand
DIALOGUE = 1009
EVIL = 0x02  # the flag of a faction outside the law
# Whoever shares a faction with the one attacked, and is this near, joins in. The first blow on Harrow moves
# the quest, and that sets the whole Mythic Dawn against her: four guards turned on her at once, the last of
# them 2,740 units away (shara_after_038).
JOIN = 3000.0
FIT = 0.8  # of her health, to begin it


def outlaws(master: Path) -> dict[str, frozenset[int]]:
    """Everyone whose factions are all outside the law, by base ID, and these factions. To attack them is no
    crime: the game asks the same (`TESActorBaseData::IsInEvilFactionsOnly`)."""
    stat = master.stat()
    return _outlaws(master, stat.st_size, stat.st_mtime_ns)


@lru_cache(maxsize=2)
def _outlaws(master: Path, size: int, mtime_ns: int) -> dict[str, frozenset[int]]:
    evil: set[int] = set()
    joined: dict[int, list[int]] = {}
    with master.open("rb") as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as mapping:
        with memoryview(mapping) as buf:
            for kind, fid, data in E.group_records({b"FACT", b"NPC_"}, buf, 0, len(buf)):
                pairs = list(E._subrecords(data))
                if kind == b"FACT":
                    if any(tag == b"DATA" and raw and raw[0] & EVIL for tag, raw in pairs):
                        evil.add(fid)
                else:
                    joined[fid] = [struct.unpack_from("<I", raw)[0] for tag, raw in pairs
                                   if tag == b"SNAM" and len(raw) >= 4]
    return {P.fmt_id(fid): frozenset(sides) for fid, sides in joined.items()
            if sides and evil.issuperset(sides)}


def friends(session: Any, obs: dict[str, Any], row: dict[str, Any]) -> list[dict[str, Any]]:
    """Who would join an outlaw that is attacked: the others of his factions, whether they look or not."""
    sides = getattr(session, "outlaws", None) or {}
    his = sides.get(row.get("base")) or frozenset()
    return [r for r in P.nearby_raw(obs) if r["type"] == "NPC_" and not r["dead"] and r["ref"] != row["ref"]
            and his & (sides.get(r["base"]) or frozenset()) and math.dist(r["pos"], row["pos"]) <= JOIN]


def _counts(obs: dict[str, Any]) -> dict[str, int] | None:
    source = obs.get("possessions") or {}
    if source.get("items_complete") is not True:
        return None
    out: dict[str, int] = {}
    for item in source.get("items") or ():
        fid = P.fmt_id(P.parse_hex_id(item.get("id")))
        if fid and type(item.get("count")) is int and item["count"] > 0:
            out[fid] = out.get(fid, 0) + item["count"]
    return out


def _speaker(obs: dict[str, Any]) -> dict[str, Any] | None:
    here = obs.get("pos")
    if not here:
        return None
    near = [(math.dist(here, r["pos"]), r) for r in P.nearby_raw(obs)
            if r["type"] == "NPC_" and not r["dead"] and r.get("pos")]
    near = [pair for pair in near if pair[0] <= SPEAKING]
    return min(near, key=lambda pair: pair[0])[1] if near else None


def note(session: Any, before: dict[str, Any], after: dict[str, Any]) -> None:
    """After each step: a conversation that took nearly everything, or that everything is back."""
    state = getattr(session, "_stash", None)
    had, have = _counts(before), _counts(after)
    if not isinstance(state, dict) or had is None or have is None:
        return
    if before.get("top_menu") == DIALOGUE:
        gone = {fid: n - have.get(fid, 0) for fid, n in had.items() if n > have.get(fid, 0)}
        # At the end of the dream quest the 24 things of the dream went, and her own 125 came back with the
        # same line. For five sessions Mazgra was told that Henantier had everything she owned (AI-596).
        if len(had) >= LEAST_KINDS and len(gone) >= MOST_GONE * len(had) and len(have) < len(had) and (
                who := _speaker(before)):
            state["keeper"] = {"ref": who["ref"], "base": who["base"], "items": gone,
                               "name": session.name_of(who["ref"], who["base"]) or "someone",
                               "cell": before.get("cell_id")}
            return
    kept = state.get("keeper")
    if kept and (sum(1 for fid in kept["items"] if have.get(fid)) >= GOT_BACK * len(kept["items"])
                 or len(have) >= PLENTY * len(kept["items"])):
        state.pop("keeper")


def of(session: Any) -> dict[str, Any] | None:
    state = getattr(session, "_stash", None)
    return state.get("keeper") if isinstance(state, dict) else None


def names(session: Any, ref: str) -> set[str]:
    """What of hers this one has, by name."""
    kept = of(session)
    if not kept or kept["ref"] != ref:
        return set()
    return {session.name_of(None, fid) or fid for fid in kept["items"]}


def body(session: Any, obs: dict[str, Any]) -> dict[str, Any] | None:
    """He is dead, and lies near."""
    kept = of(session)
    return next((r for r in P.nearby_raw(obs) if kept and r["ref"] == kept["ref"] and r["dead"]), None)


def alone(session: Any, obs: dict[str, Any]) -> dict[str, Any] | None:
    """The one who has her things, at peace, with none of his friends near, when to attack them is no crime.

    Shara played along with the cult and had a dagger. The way out was locked, and Harrow walked behind her
    through empty halls with everything she owned. She went back and forth for 20 decisions."""
    kept, hp = of(session), obs.get("hp")
    full = (obs.get("possessions") or {}).get("max_hp")
    if (not kept or kept.get("base") not in (getattr(session, "outlaws", None) or ()) or obs.get("mode") != 1
            or not isinstance(hp, (int, float)) or not full or hp < FIT * full):
        return None
    people = [r for r in P.nearby_raw(obs) if r["type"] in ("NPC_", "CREA") and not r["dead"]]
    row = next((r for r in people if r["ref"] == kept["ref"] and not r["hostile"]), None)
    if row is None or any(r["hostile"] for r in people) or friends(session, obs, row):
        return None
    return row


def advice(session: Any, obs: dict[str, Any]) -> str | None:
    kept = of(session)
    if not kept:
        return None
    row = next((r for r in P.nearby_raw(obs) if r["ref"] == kept["ref"]), None)
    has = f"{kept['name']} has all your things: your weapons, armor, potions and gold. "
    if row is None:
        return has + "Find them."
    if row["dead"]:
        return has + (f"The body lies {row['dist']:.0f} units away. Take everything back in one action: loot "
                      f"with ref {row['ref']}. The game stands still while you do.")
    if row["hostile"]:
        return has + (f"They are after you, {row['dist']:.0f} units away. This is the one enemy worth "
                      "fighting first: then loot the body, and you have your gear again.")
    has += "You get them back when the quest gives them back, or from the body. "
    if kept.get("base") not in (getattr(session, "outlaws", None) or ()):
        return has.strip()
    has += "To attack them is no crime: they belong to outlaws only. "
    if alone(session, obs):
        return has + (f"None of their friends is near now, so this is the moment: attack ref {row['ref']}, "
                      "then loot the body.")
    n = len(friends(session, obs, row))
    if n:
        has += f"But the first blow brings {n} of their friends too, also from the far end of the hall. "
    return has + ("If they walk behind you, lead them through a door into a place with nobody else, and wait "
                  "for them there.")
