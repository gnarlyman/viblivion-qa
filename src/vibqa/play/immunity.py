"""Enemies that feel no plain weapon: ghosts, wraiths, wisps (AI-464).

onward_try_040 fought a Will-o-the-Wisp at Azura's shrine for minutes. 23 swings of the katana did nothing to
it, it drained her from 235 health to 74, and all her potions went. A Silver Shortsword lay in her pack, and
"Your attack has no effect." stood on the screen.

The game (Actor::AttackHandling): at 100 percent resistance to normal weapons a blow does nothing, unless the
weapon carries the flag for silver, Daedric and bound ones, or its enchantment has charge left.
"""

from __future__ import annotations

import mmap
import struct
from functools import lru_cache
from pathlib import Path
from typing import Any

from vibqa.play import esm_names as E
from vibqa.play import protocol as P

NO_EFFECT = "your attack has no effect"  # sNormalWeaponsResisted
FULL = 100
NEAR = 250.0
WEAPON = 33  # the form type
ONLY = "Only silver, Daedric and enchanted weapons hurt it"
NONE = "you carry none, so keep away from it"
_ABILITY = 4  # SPIT type: always on


def load(master: Path) -> frozenset[str]:
    """Base IDs of everyone who feels no plain weapon."""
    stat = master.stat()
    return _load(master, stat.st_size, stat.st_mtime_ns)


@lru_cache(maxsize=2)
def _load(master: Path, size: int, mtime_ns: int) -> frozenset[str]:
    helps: dict[int, int] = {}
    actors: list[tuple[int, list[int]]] = []
    with master.open("rb") as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as mapping:
        with memoryview(mapping) as buf:
            for kind, fid, data in E.group_records({b"SPEL", b"NPC_", b"CREA"}, buf, 0, len(buf)):
                pairs = [(tag, bytes(raw)) for tag, raw in E._subrecords(data) if tag in (
                    b"SPIT", b"EFIT", b"SPLO")]
                if kind != b"SPEL":
                    actors.append((fid, [struct.unpack("<I", raw)[0] for tag, raw in pairs
                                         if tag == b"SPLO" and len(raw) == 4]))
                elif struct.unpack_from("<I", dict(pairs).get(b"SPIT", b"\0" * 4))[0] == _ABILITY:
                    helps[fid] = sum(struct.unpack_from("<I", raw, 4)[0] for tag, raw in pairs
                                     if tag == b"EFIT" and raw[:4] == b"RSNW")
    return frozenset(P.fmt_id(fid) for fid, known in actors if sum(helps.get(s, 0) for s in known) >= FULL)


def _id(value: Any) -> str:
    return P.fmt_id(P.parse_hex_id(value)) or ""


def proof(session: Any, base: Any) -> bool:
    """Whether a plain weapon does nothing to this kind, by the game data or by what the game has said."""
    return bool(base) and (_id(base) in (getattr(session, "unfeeling", None) or ())
                           or _id(base) in session.__dict__.get("_proved_unfeeling", ()))


def unfelt(obs: dict[str, Any]) -> bool:
    """The game has just said that a blow did nothing."""
    return any(NO_EFFECT in str(line).casefold() for line in obs.get("hud_since") or ())


def _held(session: Any) -> list[tuple[str, Any, bool]]:
    """(ID, weapon, whether in hand) of every whole one-handed weapon she carries, bows left out."""
    gear, gone = getattr(session, "apparel", None), getattr(session, "broken_items", None) or ()
    rows = [(_id(i.get("id")), i.get("equipped") is True)
            for i in ((getattr(session, "cur", None) or {}).get("possessions") or {}).get("items") or ()]
    return [(f, gear.weapons[f], on) for f, on in rows
            if f in gear.weapons and f not in gone and not gear.weapons[f].two_handed
            and gear.weapons[f].skill != "Marksman"] if gear else []


def arms(session: Any) -> list[tuple[tuple[bool, float], str, str, bool]]:
    """(worth, ID, name, whether in hand) of what she carries that hurts them, the best first. Silver before
    magic, which runs out of charge in the middle of a fight."""
    dull = _dull(session)
    return sorted((((w.pure, _worth(session, w)), f, w.name, on) for f, w, on in _held(session)
                   if w.gets_through and f not in dull), reverse=True)


def _worth(session: Any, weapon: Any) -> float:
    rank = ((getattr(session, "saved_stats", None) or {}).get("skills") or {}).get(weapon.skill)
    # fDamageSkillBase 0.2, fDamageSkillMult 1.5
    return round(weapon.rating * (0.2 + 0.015 * (rank if isinstance(rank, (int, float)) else 25)), 2)


def _dull(session: Any) -> set[str]:
    """Weapons whose enchantment has run out: the game said so."""
    return session.__dict__.setdefault("_dull_weapons", set())


def learn(session: Any, base: Any) -> None:
    """A blow did nothing to this one. Whatever else she carries may."""
    session.__dict__.setdefault("_proved_unfeeling", set()).add(_id(base))
    _dull(session).update(f for f, w, on in _held(session) if on and not w.pure)


def draw(session: Any) -> str | None:
    """Take the best weapon in hand that hurts them. The inventory pauses the game."""
    from vibqa.play import loot

    best = next(iter(arms(session)), None)
    if best is None or best[3]:
        return None
    return best[2] if loot._Search(session).wear([best[2]], blunt=True) else None


def in_hand(obs: dict[str, Any]) -> str | None:
    """The ID of the weapon she holds, of whatever kind."""
    items = ((obs or {}).get("possessions") or {}).get("items") or ()
    return next((_id(i.get("id")) for i in items if i.get("ft") == WEAPON and i.get("equipped")), None)


def spare(session: Any, base: Any, gone: str | None = None) -> str | None:
    """The best whole weapon in her pack that hurts this enemy, other than the one that is `gone`."""
    if proof(session, base):
        rows = [(worth, name) for worth, fid, name, _ in arms(session) if fid != gone]
    else:
        rows = [(_worth(session, w), w.name) for f, w, _ in _held(session) if f != gone]
    return max(rows)[1] if rows else None


def another(session: Any, base: Any, broke: str | None) -> tuple[str | None, int, int]:
    """Her hand is empty in the middle of a fight: draw the best whole one left that hurts this enemy, without
    leaving the fight. Returns its name, steps and frames (AI-506). What `broke` is still in her pack. What
    was struck out of her hand is not, and is as good as before (AI-807).

    life_01_048 struck 116 times at three zombies, the last 792 looks of it with bare hands. onward_try_023
    went on so for 1,596 looks with a Silver Shortsword in the pack."""
    from vibqa.play import loot

    pack = {_id(i.get("id")) for i in ((session.cur or {}).get("possessions") or {}).get("items") or ()}
    if broke in pack and (gone := getattr(session, "broken_items", None)) is not None:
        gone.add(broke)
    if (best := spare(session, base, broke)) is None:
        return None, 0, 0
    run = loot._Search(session)
    on = run.wear([best], blunt=True)
    return (on[0] if on else None), run.steps, run.frames


def hopeless(session: Any, base: Any) -> bool:
    """She has nothing in her pack that would hurt it."""
    return proof(session, base) and not arms(session)


def _name(session: Any, row: dict[str, Any]) -> str:
    named = getattr(session, "name_of", None)
    return (named(_id(row.get("ref")), _id(row.get("base"))) if named else None) or "this enemy"


def advice(session: Any, row: dict[str, Any]) -> str:
    if best := next(iter(arms(session)), None):
        return (f"Your blade does nothing to {_name(session, row)}. {ONLY}: your {best[2]} does. It could "
                "not be drawn just now. Attack again, and it will be.")
    return (f"Your weapons do nothing to {_name(session, row)}. {ONLY}, and you carry none. "
            "Do not fight it: walk away, far off or through a door it gives up. Before you come back, find "
            "or buy a silver or enchanted one-handed weapon.")


def refusal(session: Any, ref: str) -> dict[str, Any] | None:
    """A fight that cannot be won is not begun."""
    row = next((r for r in P.nearby_raw(getattr(session, "cur", None) or {}) if r["ref"] == _id(ref)), None)
    if not row or not hopeless(session, row["base"]):
        return None
    return {"outcome": "refused", "frames": 0, "steps": 0, "hint": advice(session, row)}


def annotate(session: Any, visible: dict[str, Any]) -> None:
    """The list of what is near says what hurts it."""
    bases = {r["ref"]: r["base"] for r in P.nearby_raw(getattr(session, "cur", None) or {})}
    for row in visible.get("nearby") or ():
        if row.get("type") in ("CREA", "NPC_") and not row.get("dead") and proof(
                session, bases.get(row.get("ref"))):
            best = next(iter(arms(session)), None)
            row["hurt_by"] = f"{ONLY}: " + (
                f"attack draws your {best[2]}" if best else NONE)


def unhurt(session: Any, ref: str) -> dict[str, Any] | None:
    """Whom the blow without effect was for: one in reach that the game's data says feels none, or the one she
    attacked, or else the nearest. shara_after_060 fought an Undead Blade, and the blow went into a ghost."""
    want = _id(ref)
    rows = [r for r in P.nearby_raw(getattr(session, "cur", None) or {})
            if r["type"] in ("CREA", "NPC_") and not r["dead"] and (r["hostile"] or r["ref"] == want)]
    return min(rows, default=None, key=lambda r: (
        r["dist"] > NEAR, not proof(session, r["base"]), r["ref"] != want, r["dist"]))
