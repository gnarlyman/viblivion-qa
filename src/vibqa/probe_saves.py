"""Read exact item and life-state evidence from Oblivion probe saves."""

from __future__ import annotations

import math
import re
import struct
from pathlib import Path
from typing import Any

from vibqa.compare.ess_diff import (
    CHANGE_ACTOR_EXTRA_TRESPASS_PACKAGE,
    CHANGE_REFR_INVENTORY_ONLY,
    ChangeRecord,
    EssSaveData,
    _parse_actor_tail_fields,
    _parse_extra_data_list,
    _parse_inventory_changes,
    _parse_world_actor_or_refr,
    _read_iref,
    parse_ess,
)

_SAVE_VERSION = 0x7D
_PLAYER_REF = 0x14
_ACTOR_TYPES = (50, 51)  # ACHR and ACRE
_LIFE_STATE = 0x00000040
_ACTOR_DISPOSITION = 0x00008000
_ACTOR_MODIFIERS = 0x00200000
_ARMOR_HASH = 0x20000000
# The moved-reference data and fixed player-specific fields precede the optional
# inventory changes. The armor hash is serialized later and leaves this offset unchanged.
_PLAYER_INVENTORY_LAYOUT = 0x02000004
# Present on both sides of the arrest in 20261216_033953_7a20. No extra bytes
# precede the inventory. ExtraCrimeGold itself disappears when the sentence is served.
_PLAYER_CRIME_CHANGE = 0x00000080
# The gate and return position are in extra tag 0x3E, after the inventory.
_PLAYER_OBLIVION_ENTRY = 0x00004000
_PLAYER_INVENTORY_OFFSET = 905
# These come with a longer life: people whose opinion of her changed, and a trespass. Both are written after
# the inventory. 379 of 400 AI-play saves have it at 905 whichever of the two is set, and the pack read from
# rt_shara_04 was the pack in the game, 132 of 132 (AI-535).
_PLAYER_LATER = 0x00048000
_COUNT = 0x2A  # of an entry of the pack: how many pieces it stands for


def _form_id(text: str) -> int:
    if not isinstance(text, str) or not re.fullmatch(r"[0-9A-F]{8}", text) or text == "00000000":
        raise ValueError("Expected a nonzero uppercase eight-digit FormID")
    return int(text, 16)


def _read_record(path: Path, form_id: int, types: tuple[int, ...]) -> tuple[EssSaveData, ChangeRecord]:
    try:
        save = parse_ess(path)
    except (OSError, ValueError, IndexError, struct.error) as exc:
        raise ValueError(f"Cannot read save evidence from {path}: {exc}") from exc
    if not save.parse_complete or save.header_version != _SAVE_VERSION:
        raise ValueError(f"Unsupported or incomplete save evidence in {path}")
    records = [record for record in save.change_records if record.form_id == form_id]
    if len(records) != 1 or records[0].form_type not in types:
        raise ValueError(f"Missing or ambiguous change record {form_id:08X} in {path}")
    record = records[0]
    if record.version != _SAVE_VERSION or record.data_size != len(record.data):
        raise ValueError(f"Unsupported or incomplete change record {form_id:08X} in {path}")
    return save, record


def inventory_count(path: Path, item: str) -> int:
    """Return the player's signed saved inventory change for one base FormID."""
    _form_id(item)
    return inventory_counts(path).get(item, 0)


def inventory_counts(path: Path) -> dict[str, int]:
    """Decode the signed inventory changes once, omitting zero entries."""
    save, record = _read_record(path, _PLAYER_REF, (50,))
    return player_inventory(save, record)[0]


def player_inventory(save: EssSaveData, record: ChangeRecord) -> tuple[dict[str, int], tuple]:
    """Read the player inventory and adjacent reference extras from the same validated layout."""
    items, extra = _player_contents(save, record)
    return {f"{base:08X}": count for base, count, _ in items if count}, extra


def inventory_and_wear(path: Path) -> tuple[dict[str, int], dict[str, float | None]]:
    """Read counts and the wear of what is worn together. None means full health, absent means unknown.

    Of several copies the save marks the one that is worn. They were left out here, and batch1_good fought on
    in a cuirass, greaves and gauntlets at 0, with a sound copy of each in the pack (AI-850)."""
    items, _ = _player_contents(*_read_record(path, _PLAYER_REF, (50,)), extras=False)
    result: dict[str, float | None] = {}
    for base, count, stacks in items:
        on = [stack for stack in stacks if any(tag in (0x1B, 0x1C) for tag, _ in stack)]
        if count < 1 or len(on) != 1:
            continue
        worn = [v for tag, v in on[0] if tag in (0x1B, 0x1C)]
        health = [v for tag, v in on[0] if tag == 0x2B]
        if worn == [True] and not health:
            result[f"{base:08X}"] = None
        elif worn == [True] and len(health) == 1 and math.isfinite(health[0]) and health[0] >= 0:
            result[f"{base:08X}"] = health[0]
    return {f"{base:08X}": count for base, count, _ in items if count}, result


def worn_health(path: Path) -> dict[str, float]:
    """Only single worn copies with explicit ExtraHealth. Missing data says nothing about wear."""
    try:
        _, worn = inventory_and_wear(path)
    except (OSError, ValueError, IndexError, struct.error):
        return {}
    return {key: value for key, value in worn.items() if value is not None}


def worn_whole(path: Path) -> set[str]:
    """Single worn copies without ExtraHealth. The game leaves it out at full health: Shara's cuirass was 500
    of 500 in one save and had no entry in the next (nat_01_zzs, zzt)."""
    try:
        _, worn = inventory_and_wear(path)
    except (OSError, ValueError, IndexError, struct.error):
        return set()
    return {key for key, value in worn.items() if value is None}


def _told(stacks: Any) -> int:
    """How many pieces these entries speak of. Copies that are alike share one, with their number in it."""
    return sum(next((v for tag, v in stack if tag == _COUNT), 1) for stack in stacks)


def spare_health(path: Path) -> dict[str, float | None]:
    """Of all that lies in the pack, also beside a worn copy, the health of the best. None: it is whole."""
    try:
        items, _ = _player_contents(*_read_record(path, _PLAYER_REF, (50,)), extras=False)
    except (OSError, ValueError, IndexError, struct.error):
        return {}
    out: dict[str, float | None] = {}
    for base, count, stacks in items:
        off = [stack for stack in stacks if not any(tag in (0x1B, 0x1C) for tag, _ in stack)]
        on = len(stacks) - len(off)
        if count <= on or on > 1:
            continue
        # Arrows on her back are one entry with their number in it: the others are as the worn one.
        health = [next((v for tag, v in stack if tag == 0x2B), None) for stack in off or stacks]
        # A copy with nothing to say about it has no entry.
        out[f"{base:08X}"] = None if count > _told(stacks) or None in health else max(health)
    return out


def broken_gear(path: Path) -> set[str]:
    """Carried items whose saved health is zero: the game takes them off; useless until repaired. One that
    still has a sound copy beside it is not among them (onward_try_015 carried two practice daggers)."""
    try:
        items, _ = _player_contents(*_read_record(path, _PLAYER_REF, (50,)), extras=False)
    except (OSError, ValueError, IndexError, struct.error):
        return set()
    gone = {base: _told([s for s in stacks if any(tag == 0x2B and value <= 0 for tag, value in s)])
            for base, _, stacks in items}
    return {f"{base:08X}" for base, count, _ in items if gone[base] and gone[base] >= count}


def _player_contents(save: EssSaveData, record: ChangeRecord, extras: bool = True) -> tuple[list, tuple]:
    """`extras`: what follows the inventory is needed too. Without it, data there in a form nobody has decoded
    yet (the package of a trespass) does no harm."""
    path = save.path
    if (
        record.form_id != _PLAYER_REF or record.form_type != 50 or record.version != _SAVE_VERSION
        or record.flags & ~(
            _ARMOR_HASH | _PLAYER_CRIME_CHANGE | _PLAYER_OBLIVION_ENTRY | _PLAYER_LATER
            | CHANGE_REFR_INVENTORY_ONLY
        ) != _PLAYER_INVENTORY_LAYOUT
        or len(record.data) < _PLAYER_INVENTORY_OFFSET + 2
        or _read_iref(record.data, 0, save.form_ids)[0] != save.pc_cell_id
    ):
        raise ValueError(f"Unsupported player inventory layout in {path}")
    end = _PLAYER_INVENTORY_OFFSET
    items = []
    if record.flags & CHANGE_REFR_INVENTORY_ONLY:
        parsed = _parse_inventory_changes(record.data, end, save.form_ids, _SAVE_VERSION)
        if parsed is None:
            raise ValueError(f"Could not decode player inventory changes in {path}")
        items, end = parsed
    extra = _parse_extra_data_list(record.data, end, save.form_ids, _SAVE_VERSION)
    ids = {base for base, _, _ in items}
    if extra is None and not extras and record.flags & CHANGE_ACTOR_EXTRA_TRESPASS_PACKAGE:
        extra = (), end
    if extra is None or extra[1] >= len(record.data) or 0 in ids or len(ids) != len(items):
        raise ValueError(f"Invalid or ambiguous player inventory changes in {path}")
    return items, extra[0]


def _actor_tail(record: ChangeRecord, save: EssSaveData) -> dict[str, Any] | None:
    if parsed := _parse_world_actor_or_refr(record, save):
        return parsed.get("actor_tail")
    if record.flags & (_ACTOR_DISPOSITION | _ACTOR_MODIFIERS):
        return None

    # A process payload may be opaque to the full decoder while Actor::SaveGame's
    # suffix is intact. With no disposition or actor modifier list, its only
    # variable parts are the cast-power array and the optional horse/rider fields.
    fixed_size = 46 + int(bool(record.flags & _LIFE_STATE)) + (4 if record.flags & _ARMOR_HASH else 0)
    mount_sizes = (0, 1, 5) if record.form_type == 51 else (0,)
    tails = []
    for mount_size in mount_sizes:
        for power_count in range(65):
            offset = len(record.data) - fixed_size - mount_size - power_count * 8
            if offset < 1:
                break
            candidate = _parse_actor_tail_fields(
                record.data,
                offset,
                record.flags,
                save.form_ids,
                _SAVE_VERSION,
                is_acre=record.form_type == 51,
            )
            if candidate is None or not _valid_life_state(candidate):
                continue
            if len(candidate["cast_powers"]) != power_count or candidate["horse"] != (mount_size != 0):
                continue
            if candidate["horse"] and bool(candidate["rider"]) != (mount_size == 5):
                continue
            tails.append(candidate)
    return tails[0] if len(tails) == 1 else None


def _valid_life_state(tail: dict[str, Any]) -> bool:
    return (
        all(flag in (0, 1) for flag in tail["flags_bytes"])
        and tail["set_on_death"] in (0, 1)
        and tail["dead_flag"] in (0, 1)
        and (
            tail["life_state"] in (1, 2)
            or (tail["life_state"] in (None, 0, 3) and tail["set_on_death"] == tail["dead_flag"] == 0)
        )
    )


def actor_dead(path: Path, ref: str) -> bool:
    """Return the saved death state of the exact actor reference, including dying."""
    ref_id = _form_id(ref)
    save, record = _read_record(path, ref_id, _ACTOR_TYPES)
    tail = _actor_tail(record, save)
    if tail is None or not _valid_life_state(tail):
        raise ValueError(f"Could not establish life state for actor {ref} in {path}")
    return tail["life_state"] in (1, 2)
