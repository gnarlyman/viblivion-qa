"""Staffs that hurt at a distance: what they do, and how many shots are left in them (AI-496).

The Test of Resolve takes everything from her and gives her a battle axe, a claymore, armor and a Staff of
Lightning, against two minotaurs. life_01_044 took the staff in hand, put it away again for the axe "as a
melee backup", and died with 14 blows struck. The staff does 40 at a shot and has 24 of them: ten kill both.

A staff that somebody else has used is not full. Mankar Camoran had left 9 of 5,000 in his, and Veyra
fought on with it for the 263 shots of a full one (AI-900). The save tells the charge.
"""

from __future__ import annotations

import struct
from functools import lru_cache
from pathlib import Path
from typing import Any, NamedTuple

from vibqa.play import esm_names as E
from vibqa.play import protocol as P

STAFF = 4  # the kind of weapon in its DATA
TARGET = 2  # the range of an effect that flies
FEW = 3  # fewer shots than this are not worth taking it in hand for, nor carrying it
ELEMENTS = {b"DGHE": "", b"FIDG": "fire", b"FRDG": "frost", b"SHDG": "shock"}


class Staff(NamedTuple):
    form: str
    name: str
    damage: int  # of one shot
    element: str
    area: int  # feet. She must not stand in it herself
    shots: int  # with a full charge
    cost: int = 0  # of one shot, out of the charge
    charge: int = 0  # when full


def load(master: Path) -> dict[str, Staff]:
    stat = master.stat()
    return _load(master, stat.st_size, stat.st_mtime_ns)


@lru_cache(maxsize=2)
def _load(master: Path, size: int, mtime_ns: int) -> dict[str, Staff]:
    buf = memoryview(master.read_bytes())
    held, spells = [], {}
    for tag, form, record in E.group_records({b"WEAP", b"ENCH"}, buf, 0, len(buf)):
        rows = list(E._subrecords(record))
        row = dict(reversed(rows))
        if tag == b"ENCH" and len(row.get(b"ENIT", b"")) >= 16:
            spells[form] = struct.unpack_from("<3I", row[b"ENIT"])[2], [
                struct.unpack_from("<4s5I", data) for kind, data in rows
                if kind == b"EFIT" and len(data) >= 24]
        elif tag == b"WEAP" and len(row.get(b"DATA", b"")) == 30 and len(row.get(b"ENAM", b"")) == 4 and (
                struct.unpack_from("<I", row[b"DATA"])[0] == STAFF):
            charge = struct.unpack_from("<H", row[b"ANAM"])[0] if len(row.get(b"ANAM", b"")) >= 2 else 0
            held.append((form, E._zstr(row.get(b"FULL", b"")).strip(), struct.unpack("<I", row[b"ENAM"])[0],
                         charge))
    out = {}
    for form, name, spell, charge in held:
        cost, effects = spells.get(spell, (0, []))
        hurts = [e for e in effects if e[0] in ELEMENTS and e[4] == TARGET]
        if name and cost and charge >= cost and hurts:
            key = P.fmt_id(form)
            out[key] = Staff(key, name, sum(e[1] * max(1, e[3]) for e in hurts), ELEMENTS[hurts[0][0]],
                             max(e[2] for e in hurts), charge // cost, cost, charge)
    return out


def _used(session: Any) -> dict[str, int]:
    state = getattr(session, "_stash", None)
    return state.setdefault("staff_shots", {}) if isinstance(state, dict) else {}


def fired(session: Any, staff: Staff, shots: int = 1) -> None:
    """The save tells the charge, and until the next one the shots are counted."""
    used, charges = _used(session), getattr(session, "saved_charge", None) or {}
    used[staff.form] = min(staff.shots, used.get(staff.form, 0) + shots)
    if staff.form in charges:
        charges[staff.form] = max(0.0, charges[staff.form] - shots * staff.cost)


def filled(session: Any, form: str) -> None:
    """A soul has gone into it: from here on the charge counts."""
    _used(session).pop(form, None)


def carried(session: Any) -> list[tuple[Staff, int, bool]]:
    """(staff, shots left, whether in hand) of those with a shot left, the one that can do the most first."""
    known, used = getattr(session, "staffs", None), _used(session)
    charges = getattr(session, "saved_charge", None) or {}
    if not isinstance(known, dict):
        return []
    rows = []
    for item in ((getattr(session, "cur", None) or {}).get("possessions") or {}).get("items") or ():
        staff = known.get(P.fmt_id(P.parse_hex_id(item.get("id"))) or "")
        if staff and (item.get("count") or 0) > 0:
            left = staff.shots * item["count"] - used.get(staff.form, 0)
            if staff.cost and staff.form in charges:  # it is not full
                left = min(left, int(charges[staff.form] // staff.cost))
            if left > 0:
                rows.append((staff, left, item.get("equipped") is True))
    return sorted(rows, key=lambda r: (-r[0].damage * min(r[1], 10), r[0].name))


def useful(session: Any) -> set[str]:
    """Those that stay in her pack."""
    from vibqa.play import recharge  # it imports this module

    keep = {staff.form for staff, left, held in carried(session) if held or left >= FEW}
    return keep | {form for form in [recharge.staff_to_fill(session)] if form}


def annotate(session: Any, view: dict[str, Any]) -> None:
    """A staff among what she fights with. The list said "nothing: you fight bare-handed" with the Staff of
    Lightning in her hand, and life_01_044 changed it for the axe."""
    weapon = (view.get("gear_priorities") or {}).get("1_weapon")
    if not isinstance(weapon, dict):
        return
    rows = [(held, f"{staff.name}: {staff.damage} {staff.element + ' ' if staff.element else ''}damage a "
                   f"shot from a distance, {left} shots left") for staff, left, held in carried(session)]
    if in_hand := next((text for held, text in rows if held), None):
        weapon["wielding"] = in_hand
    if others := [text for held, text in rows if not held]:
        weapon["carried_staffs"] = others[:2]
    if rows:
        weapon["staff_use"] = "attack shoots with it and keeps away from them; in a hard fight it takes a " \
                              "carried staff by itself"
