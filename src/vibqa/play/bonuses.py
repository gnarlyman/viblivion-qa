"""Enchanted things to wear: put on for good where the slot is free, or worn for one job (AI-364).

The user: she can "wear items to get better bonuses when needed". Shara stored a Robe of Glib Tongues, and
never heard what it was for. Effects come from the master file. Only constant ones on armor and clothing
count."""

from __future__ import annotations

import mmap
import struct
from functools import lru_cache
from pathlib import Path
from typing import Any

from vibqa.play import esm_names as E
from vibqa.play import magic as M
from vibqa.play import protocol as P

# Slots no armor of this build uses. A ring or an amulet there costs nothing.
RINGS = (1 << 6) | (1 << 7)
NECK = 1 << 8
FREE_SLOTS = RINGS | NECK
CONSTANT = 3  # ENIT type of an apparel enchantment
# When a bonus is worth changing clothes for, by what it raises.
WHEN = {
    "Personality": "before you talk, buy or sell", "Mercantile": "before you buy or sell",
    # Not Alchemy: brewing reads the base skill (AlchemyMenu.cpp 454, Codex).
    "Speechcraft": "before you persuade", "Armorer": "before you repair",
    "Restoration": "before you practice healing", "Willpower": "before you wait for magicka",
    "Intelligence": "before you practice healing", "Fortify Magicka": "before you practice healing",
    "Strength": "when you carry too much", "Feather": "when you carry too much",
    "Sneak": "before you sneak", "Security": "before you pick a lock", "Speed": "for a long walk",
    "Athletics": "for a long walk",
}


@lru_cache(maxsize=2)
def _load(master: Path, size: int, mtime_ns: int) -> dict[str, list[dict[str, Any]]]:
    bases, entries, links = {}, {}, {}
    with master.open("rb") as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as mapping:
        with memoryview(mapping) as buf:
            for kind, fid, data in E.group_records({b"MGEF", b"ENCH", b"ARMO", b"CLOT"}, buf, 0, len(buf)):
                subs = list(E._subrecords(data))
                fields = dict(subs)
                if kind == b"MGEF":
                    flags = fields.get(b"DATA", b"")
                    tag, name = fields.get(b"EDID", b"").rstrip(b"\0"), E._zstr(fields.get(b"FULL", b""))
                    if len(tag) == 4 and name and len(flags) >= 4:
                        bases[tag] = M._BaseEffect(name, struct.unpack_from("<I", flags)[0])
                elif kind == b"ENCH":
                    kit = fields.get(b"ENIT", b"")
                    if len(kit) == 16 and struct.unpack_from("<I", kit)[0] == CONSTANT:
                        entries[fid] = M._effect_entries(subs)
                elif len(link := fields.get(b"ENAM", b"")) == 4:
                    links[f"{fid:08X}"] = struct.unpack("<I", link)[0]
    return {fid: found for fid, link in links.items()
            if (found := M._describe_entries(entries.get(link, []), bases))}


def load(master: Path) -> dict[str, list[dict[str, Any]]]:
    """Base ID of each enchanted piece to its effects. A piece with an unknown effect is left out."""
    stat = master.stat()
    return _load(master, stat.st_size, stat.st_mtime_ns)


def _raises(effect: dict[str, Any]) -> str:
    return effect.get("attribute") or effect.get("skill") or effect["effect"]


def _say(effect: dict[str, Any]) -> str:
    size = effect.get("magnitude") or 0
    unit = "%" if effect.get("magnitude_unit") == "percent" else ""
    name = effect["effect"]
    target = effect.get("attribute") or effect.get("skill")
    if target and target not in name:
        name = f"{name.replace(' Attribute', '').replace(' Skill', '')} {target}"
    return f"{name} {size}{unit}" if size else name


def of(session: Any, fid: str) -> dict[str, Any] | None:
    """What one piece gives and when to wear it, wherever it is. None for a plain or a harmful one."""
    piece = getattr(getattr(session, "apparel", None), "by_id", {}).get(fid)
    effects = (getattr(session, "bonus_gear", None) or {}).get(fid)
    if piece is None or not effects or any(e.get("detrimental") or e.get("hostile") for e in effects):
        return None
    always = bool(piece.mask) and not piece.mask & ~FREE_SLOTS
    uses = list(dict.fromkeys(w for e in effects if (w := WHEN.get(_raises(e)))))
    when = "always: no armor goes there" if always else " and ".join(uses[:2])
    return {"name": piece.name, "gives": [_say(e) for e in effects], "wear": when} if when else None


def carried(session: Any) -> list[dict[str, Any]]:
    """`of` for each enchanted piece in the pack, whether it is on, and how many places are free for it."""
    gear = getattr(session, "apparel", None)
    if gear is None or not getattr(session, "bonus_gear", None):
        return []
    book = session.cur.get("possessions") or {}
    # What works on her is on her, whatever the list says. In Henantier's dream the Ring of the Vipereye was
    # neither worn nor in the inventory, and still at work. She opened her pack for it after each of fifteen
    # flowers, books and bones she picked up (AI-637).
    at_work = {e.get("source_id") for e in book.get("effects") or ()
               if isinstance(e, dict) and e.get("active")}
    items = [(fid := P.fmt_id(P.parse_hex_id(i.get("id"))) or "", i.get("equipped") is True or fid in at_work)
             for i in book.get("items") or ()]
    worn = [gear.by_id[f].mask for f, on in items if on and f in gear.by_id]
    # Two hands take a ring each, whatever slot the ring names (Actor.cpp 5506, Codex).
    room = {"ring": 2 - sum(bool(m & RINGS) for m in worn), "neck": 1 - sum(bool(m & NECK) for m in worn)}
    out = []
    for fid, on in items:
        if row := of(session, fid):
            mask = gear.by_id[fid].mask
            slot = None if mask & ~FREE_SLOTS else "ring" if mask & RINGS else "neck"
            out.append({**row, "on": on, "slot": slot, "worth": _worth(session.bonus_gear[fid]),
                        "free": 0 if on else max(0, room.get(slot, 0))})
    return out


def _worth(effects: list[dict[str, Any]]) -> float:
    """What always helps counts in full, what helps with one job a third."""
    return sum((e.get("magnitude") or 0) / (3 if _raises(e) in WHEN else 1) for e in effects)


def to_put_on(session: Any) -> list[str]:
    """Rings and amulets for a place that is empty. They go on without a decision, the best ones first. It was
    left to the planner to choose between two amulets, which has no way to put one on (AI-726)."""
    out: list[str] = []
    for slot in ("ring", "neck"):
        rows = sorted((r for r in carried(session) if r["free"] and r["slot"] == slot),
                      key=lambda r: -r["worth"])
        out += [r["name"] for r in rows[:rows[0]["free"]]] if rows else []
    return out


def view(session: Any) -> list[dict[str, Any]]:
    """For the readiness card."""
    return [{k: r[k] for k in ("name", "gives", "wear", "on")} for r in carried(session)][:6]
