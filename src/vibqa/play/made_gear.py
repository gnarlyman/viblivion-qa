"""Gear that a character has enchanted: a thing of its own, with a form that no master file has (AI-891).

Without this a cuirass would no longer be one the moment it bears an enchantment: not worn, not repaired, and
without a name. The save has the whole record of such a thing, written like one of the master file."""

from __future__ import annotations

import copy
import struct
from pathlib import Path
from typing import Any, NamedTuple

from vibqa.compare import ess_diff
from vibqa.play import apparel, bonuses
from vibqa.play import esm_names as E
from vibqa.play import magic as M
from vibqa.play import protocol as P

KINDS = ("ARMO", "CLOT", "WEAP")
FIRST = 0xFF000000


class Made(NamedTuple):
    kind: str
    gear: apparel.Piece | apparel.Weapon
    effects: list[dict[str, Any]]


def is_made(fid: str | None) -> bool:
    return bool(fid) and fid.startswith("FF")


def from_save(path: Path, bases: dict[bytes, Any]) -> dict[str, Made]:
    """Form to what it is, for all that the save says was made. `bases`: the magic effects of the game."""
    try:
        save = ess_diff.parse_ess(path)
    except (OSError, ValueError, IndexError, OverflowError, struct.error):
        return {}
    return _read(save.raw_extras.get("created_form_bodies", ()), bases) if save.parse_complete else {}


def _read(bodies: Any, bases: dict[bytes, Any]) -> dict[str, Made]:
    things, spells = [], {}
    for kind, fid, flags, raw in bodies:
        if fid < FIRST or flags & 0x20 or kind not in (*KINDS, "ENCH") or not (
                parsed := ess_diff._parse_created_form_subrecords(raw)):
            continue
        subs = [(tag.encode("ascii", errors="replace"), bytes(data)) for tag, data in parsed]
        if kind == "ENCH":
            spells[fid] = M._describe_entries(M._effect_entries(subs), bases)
        else:
            things.append((kind, fid, dict(subs)))
    out = {}
    for kind, fid, subs in things:
        if gear := apparel.read(kind.encode(), subs):
            link = subs.get(b"ENAM", b"")
            out[f"{fid:08X}"] = Made(kind, gear, spells.get(int.from_bytes(link, "little"), [])
                                     if len(link) == 4 else [])
    return out


def unknown(session: Any) -> bool:
    """Whether the pack holds a made thing that nobody has read yet."""
    known = getattr(session, "made_gear", None) or {}
    return any(P.FORM_TYPES.get(item.get("ft")) in KINDS and is_made(fid) and fid not in known
               for item in ((getattr(session, "cur", None) or {}).get("possessions") or {}).get("items") or ()
               if (fid := P.fmt_id(P.parse_hex_id(item.get("id")))))


def adopt(session: Any, made: dict[str, Made]) -> None:
    """From here on these are armor, clothes and weapons like all others. The tables of the master file are
    shared between sessions, and so each is replaced by one that has them too."""
    if not made or getattr(session, "apparel", None) is None:
        return
    session.made_gear = {**(getattr(session, "made_gear", None) or {}), **made}
    old = session.apparel
    session.apparel = apparel.Catalog(
        {**old.by_id, **{f: m.gear for f, m in made.items() if m.kind != "WEAP"}},
        {**old.weapons, **{f: m.gear for f, m in made.items() if m.kind == "WEAP"}})
    session.bonus_gear = {**(getattr(session, "bonus_gear", None) or {}), **{
        f: m.effects for f, m in made.items() if m.kind != "WEAP" and m.effects}}
    session.weights = {**(getattr(session, "weights", None) or {}), **{
        f: m.gear.weight for f, m in made.items()}}
    if (training := getattr(session, "training", None)) is not None:
        training = session.training = copy.copy(training)
        training.gear = {**training.gear, **{f: skill for f, m in made.items() if (skill := _skill(m))}}
        training.durability = {**training.durability, **{
            f: (m.kind, m.gear.name, m.gear.health, True) for f, m in made.items() if m.gear.health}}


def _skill(m: Made) -> str | None:
    if m.kind == "WEAP":
        return m.gear.skill if m.gear.skill != "Staff" else None
    return ("Heavy Armor" if m.gear.heavy else "Light Armor") if m.kind == "ARMO" else None


def name(session: Any, fid: str | None) -> str | None:
    made = (getattr(session, "made_gear", None) or {}).get(fid)
    return made.gear.name if made else None


def bonus(session: Any, fid: str) -> float:
    """What its enchantment is worth, in points of armor. A slightly better plain piece is no better."""
    made = (getattr(session, "made_gear", None) or {}).get(fid)
    return sum(worth(e) for e in made.effects) if made and made.kind != "WEAP" else 0.0


# How much a point of an effect is worth on something she wears all day. What is not here is worth nothing:
# Night-Eye, Light and Detect Life change what she sees, and with Water Walking she cannot dive.
WORTH = {"Shield": 0.5, "Resist Magic": 0.5, "Reflect Damage": 0.6, "Reflect Spell": 0.5,
         "Spell Absorption": 0.5, "Fire Shield": 0.4, "Frost Shield": 0.4, "Shock Shield": 0.4,
         "Fortify Health": 0.3, "Fortify Magicka": 0.12, "Fortify Fatigue": 0.08, "Feather": 0.07,
         "Resist Fire": 0.15, "Resist Frost": 0.15, "Resist Shock": 0.15, "Resist Normal Weapons": 0.5,
         "Resist Paralysis": 0.08, "Resist Poison": 0.08, "Resist Disease": 0.04, "Chameleon": 0.15,
         "Strength": 0.6, "Endurance": 0.6, "Intelligence": 0.5, "Willpower": 0.4, "Agility": 0.4,
         "Speed": 0.4, "Luck": 0.4, "Personality": 0.1, "Blade": 0.6, "Blunt": 0.6}


def worth(effect: dict[str, Any]) -> float:
    if effect.get("detrimental") or effect.get("hostile"):
        return 0.0
    return WORTH.get(bonuses._raises(effect), 0.0) * (effect.get("magnitude") or 0)


__all__ = ["E", "Made", "adopt", "bonus", "from_save", "is_made", "name", "unknown", "worth"]
