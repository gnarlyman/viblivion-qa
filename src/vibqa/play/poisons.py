"""Poison on the blade (AI-472).

Rythe gave onward_try_041 six bottles of Turpentine against the Painted Trolls. All six were still in the pack
when the third troll and its neighbour had killed the character: the harness could drink a potion, and knew
nothing of poisons.

The game (PlayerCharacter::CheckPoisonWeapon): using a poison from the pack asks whether to put it on the
weapon in hand. The next hit gives it to whoever is struck. Any weapon takes it but a staff, one at a time.
"""

from __future__ import annotations

import mmap
import re
import struct
from functools import lru_cache
from pathlib import Path
from typing import Any, NamedTuple

from vibqa.play import esm_names as E
from vibqa.play import protocol as P
from vibqa.play.ui.memory import ui_memory

LEAST = 10.0  # health a poison has to cost the enemy to be worth a bottle
WASTE = 0.5  # and the enemy has at least this share of it left
STUN = 15.0  # health a second of paralysis is worth: about two free blows in three seconds
FULL = 100  # percent resistance
_ABILITY = 4  # SPIT type: always on
_WOUNDS = ("Damage Health", "Fire Damage", "Frost Damage", "Shock Damage")
_FOR_ONE = re.compile(r"\bgetisid\s+(\w+)\s*(?:==\s*1)?", re.IGNORECASE)
_TAKES = re.compile(r"\bmod(?:av|actorvalue)\s+health\s+-\s*(\d+)", re.IGNORECASE)


class Poisons(NamedTuple):
    special: dict[str, tuple[frozenset[str], float]]  # made for one kind: whom, and the health it costs
    proof: frozenset[str]  # kinds that no poison harms


def load(master: Path) -> Poisons:
    stat = master.stat()
    return _load(master, stat.st_size, stat.st_mtime_ns)


@lru_cache(maxsize=2)
def _load(master: Path, size: int, mtime_ns: int) -> Poisons:
    scripts: dict[int, str] = {}
    vials: dict[int, int] = {}
    helps: dict[int, int] = {}
    known: dict[int, list[int]] = {}
    ids: dict[str, int] = {}
    with master.open("rb") as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as mapping:
        with memoryview(mapping) as buf:
            kinds = {b"SCPT", b"ALCH", b"SPEL", b"NPC_", b"CREA"}
            for kind, fid, data in E.group_records(kinds, buf, 0, len(buf)):
                pairs = [(tag, bytes(raw)) for tag, raw in E._subrecords(data)]
                subs = dict(pairs)
                if kind == b"SCPT":
                    scripts[fid] = subs.get(b"SCTX", b"").decode("latin-1")
                elif kind == b"ALCH":
                    if len(link := subs.get(b"SCIT", b"")) >= 4:
                        vials[fid] = struct.unpack_from("<I", link)[0]
                elif kind == b"SPEL":
                    if struct.unpack_from("<I", subs.get(b"SPIT", b"\0" * 4))[0] == _ABILITY:
                        helps[fid] = sum(struct.unpack_from("<I", raw, 4)[0] for tag, raw in pairs
                                         if tag == b"EFIT" and raw[:4] == b"RSPO")
                else:
                    ids[E._zstr(subs.get(b"EDID", b"")).casefold()] = fid
                    known[fid] = [struct.unpack("<I", raw)[0] for tag, raw in pairs
                                  if tag == b"SPLO" and len(raw) == 4]
    special = {}
    for fid, script in vials.items():
        text = scripts.get(script, "")
        whom = frozenset(P.fmt_id(ids[n.casefold()]) for n in _FOR_ONE.findall(text) if n.casefold() in ids)
        if whom and (points := _TAKES.search(text)):
            special[P.fmt_id(fid)] = (whom, float(points[1]))
    return Poisons(special, frozenset(
        P.fmt_id(fid) for fid, spells in known.items() if sum(helps.get(s, 0) for s in spells) >= FULL))


def _id(value: Any) -> str:
    return P.fmt_id(P.parse_hex_id(value)) or ""


def harm(session: Any, fid: str, base: Any) -> float:
    """The health this bottle costs an enemy of this kind. 0 for what is no poison, or none for them."""
    data = getattr(session, "poisons", None)
    if data and fid in data.special:
        whom, points = data.special[fid]
        return points if _id(base) in whom else 0.0
    info = session.magic.describe(fid) if getattr(session, "magic", None) else {}
    if info.get("kind") != "poison" or data and _id(base) in data.proof:
        return 0.0
    return _points(info.get("effects") or ())


def _points(effects: Any) -> float:
    return float(sum(
        STUN * e["duration"] if e["effect"] == "Paralyze" else e["magnitude"] * max(1, e["duration"])
        for e in effects if e["effect"] in (*_WOUNDS, "Paralyze")))


def kept(session: Any, fid: str) -> bool:
    """Whether a bottle like this is worth having at all."""
    data = getattr(session, "poisons", None)
    return bool(data and fid in data.special) or harm(session, fid, None) >= LEAST


def worth(session: Any, name: str) -> bool:
    """The same for a row of a menu, which has only the name."""
    data, magic = getattr(session, "poisons", None), session.magic
    if data and any(magic.describe(fid).get("name") == name for fid in data.special):
        return True
    effects = magic.lookup(name, potion=True)
    return bool(effects) and all(e.get("hostile") for e in effects) and _points(effects) >= LEAST


def _in_hand(session: Any, obs: dict[str, Any]) -> str | None:
    """The blade or club in her hand."""
    weapons = getattr(getattr(session, "apparel", None), "weapons", None) or {}
    return next((fid for i in (obs.get("possessions") or {}).get("items") or ()
                 if i.get("equipped") and (fid := _id(i.get("id"))) in weapons), None)


def ready(session: Any, obs: dict[str, Any], base: Any, hp: float | None) -> tuple[str, str, float] | None:
    """(ID, name, harm) of the best bottle for this enemy, while the weapon has none on it."""
    if not (weapon := _in_hand(session, obs)) or (
            ui_memory(session).poison_on or {}).get("weapon") == weapon:
        return None
    return _best(session, obs, base, hp)


def _best(session: Any, obs: dict[str, Any], base: Any, hp: float | None) -> tuple[str, str, float] | None:
    if hp is None:
        return None
    rows = []
    for item in (obs.get("possessions") or {}).get("items") or ():
        fid = _id(item.get("id"))
        if item.get("ft") != 40 or not item.get("count") or not (points := harm(session, fid, base)):
            continue
        if points >= LEAST and hp >= WASTE * points and (name := session.magic.describe(fid).get("name")):
            rows.append((points, fid, name))
    if not rows:
        return None
    points, fid, name = max(rows)
    return fid, name, points


def supply(session: Any, obs: dict[str, Any], base: Any, hp: float | None) -> tuple[str, float, int] | None:
    """(name, harm, how many) of the bottles that would go on her weapon against this enemy."""
    if not (best := _best(session, obs, base, hp)):
        return None
    fid, name, points = best
    items = obs["possessions"]["items"]
    return name, points, sum(i.get("count") or 0 for i in items if _id(i.get("id")) == fid)


def annotate(session: Any, visible: dict[str, Any]) -> None:
    """Say with the enemy what the bottles do to it. onward_try_043 looked three times for the Turpentine in
    its pack, and closed it again, before the fight that used all six."""
    obs = getattr(session, "cur", None) or {}
    raw = {r["ref"]: r for r in P.nearby_raw(obs)}
    for row in visible.get("nearby") or ():
        live = raw.get(row.get("ref")) or {}
        if row.get("dead") or not live or not (row.get("hostile") or live.get("hostile") == 1):
            continue
        if best := supply(session, obs, live.get("base"), live.get("hp")):
            name, points, n = best
            row["poison"] = (f"You carry {n} {name}. Each costs it {points:.0f} health. In a fight they go "
                             "on your weapon by themselves, a new one after every hit.")


def smear(session: Any, vial: tuple[str, str, float]) -> tuple[str | None, int, int]:
    """Put it on the weapon. The pack stops the clock. Returns its name, or None when it did not get there.
    Most often there is something on it already, from before a load: it is left alone until the next hit."""
    from vibqa.play import combat_magic
    from vibqa.play.magic import _key

    fid, name, points = vial
    weapon = _in_hand(session, session.cur)

    def stock() -> int:
        items = (session.cur.get("possessions") or {}).get("items") or ()
        return sum(i.get("count") or 0 for i in items if _id(i.get("id")) == fid)

    put, steps, frames = combat_magic.drink(
        session, name, fits=lambda row: row.get("category") == "Potions" and _key(row["label"]) == _key(name),
        stock=stock, names={_key(name)}, answer="Yes")
    ui_memory(session).poison_on = {"weapon": weapon, "name": name, "harm": points if put else 0.0}
    return put, steps, frames


def spent(session: Any) -> float:
    """A blow has landed, and what was on the weapon went with it. Returns the health it costs."""
    memory = ui_memory(session)
    on, memory.poison_on = memory.poison_on, None
    return float((on or {}).get("harm") or 0.0)
