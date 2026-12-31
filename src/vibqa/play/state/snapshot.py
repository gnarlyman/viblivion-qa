"""One observation of the shim as a value that cannot change (`WorldSnapshot`).

It holds what the game told and nothing worked out from it. A field is None when this shim does not tell it:
that is not the same as "no" or zero, and whoever reads it has to decide what to do without. Form IDs are
eight hex digits without 0x, however the shim wrote them.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from enum import IntEnum
from typing import Any

Vec3 = tuple[float, float, float]
FORM_DOOR, FORM_CONTAINER = 24, 23


class CharState(IntEnum):
    """hkpCharacterStateType: what the engine's character controller is doing."""

    ON_GROUND = 0
    JUMPING = 1
    IN_AIR = 2
    CLIMBING = 3
    FLYING = 4
    SWIMMING = 5


class Support(IntEnum):
    """hkpSurfaceInfo::SupportedState: what is under the feet."""

    NONE = 0
    SLIDING = 1
    FIRM = 2


@dataclass(frozen=True, slots=True)
class StackView:
    """Things of one form in one condition. Two pieces of one form that differ are two stacks.

    With `WorldSnapshot.stacks_detailed` the game has no record of its own for a None: such a piece is as
    good as new (`health`), full (`charge`), as its form says (`soul`) or without `poison`."""

    form: str
    index: int  # which of the stacks of this form, in the game's order
    form_type: int | None
    count: int
    worn: bool
    health: float | None = None
    charge: float | None = None
    soul: int | None = None
    poison: str | None = None
    name: str | None = None
    weight: float | None = None
    gold_value: int | None = None
    rating: float | None = None
    slot: str | None = None
    skill: str | None = None
    quest_item: bool | None = None
    enchanted: bool | None = None
    max_health: int | None = None
    max_charge: int | None = None


@dataclass(frozen=True, slots=True)
class PhysicsView:
    char_state: CharState | None = None
    support: Support | None = None
    ground_normal: Vec3 | None = None
    fall_time: float | None = None

    @property
    def on_ground(self) -> bool | None:
        return None if self.char_state is None else self.char_state is CharState.ON_GROUND


@dataclass(frozen=True, slots=True)
class DoorLockView:
    """A door or container near her."""

    ref: str
    base: str | None
    is_door: bool
    pos: Vec3 | None
    locked: bool | None = None  # False: unlocked; True: locked; None: shim did not tell or read failed
    lock_level: int | None = None
    key: str | None = None
    link: str | None = None  # the door on the other side
    dest_pos: Vec3 | None = None  # where one comes out
    open_state: int | None = None


@dataclass(frozen=True, slots=True)
class FurnitureView:
    ref: str
    base: str | None
    pos: Vec3 | None


@dataclass(frozen=True, slots=True)
class QuestProgressView:
    quest: str
    stage: int | None
    completed: bool | None = None
    done_stages: frozenset[int] | None = None


@dataclass(frozen=True, slots=True)
class WorldSnapshot:
    seq: int | None
    world_frame: int | None
    cell: str | None
    pos: Vec3 | None
    hp: float | None
    mp: float | None
    physics: PhysicsView
    stacks: tuple[StackView, ...] | None  # None: her pack was not told
    stacks_detailed: bool  # whether health, charge, soul and poison were looked at
    stacks_complete: bool  # False: there was no room to tell all of them
    locks: tuple[DoorLockView, ...]
    furniture: tuple[FurnitureView, ...] | None
    quests: tuple[QuestProgressView, ...] | None
    quests_complete: bool
    active_quest: str | None

    @classmethod
    def from_obs(cls, obs: Mapping[str, Any]) -> WorldSnapshot:
        pack = obs.get("possessions") or {}
        detailed = isinstance(pack.get("stacks"), list)
        rows = pack.get("stacks") if detailed else pack.get("items")
        nearby = [r for r in obs.get("nearby") or () if r.get("ft") in (FORM_DOOR, FORM_CONTAINER)]
        chairs, quests = obs.get("nearby_furn"), obs.get("active_quests")
        return cls(
            seq=_int(obs.get("seq")), world_frame=_int(obs.get("world_frame")),
            cell=_form(obs.get("cell_id")), pos=_vec(obs.get("pos")),
            hp=_float(obs.get("hp")), mp=_float(obs.get("mp")),
            physics=_physics(obs.get("body") or {}),
            stacks=None if rows is None else _stacks(rows), stacks_detailed=detailed,
            stacks_complete=pack.get("stacks_complete" if detailed else "items_complete") is True,
            locks=tuple(view for r in nearby if (view := _lock(r))),
            furniture=None if chairs is None else tuple(
                FurnitureView(ref, _form(r.get("base")), _vec(r.get("pos")))
                for r in chairs if (ref := _form(r.get("ref")))),
            quests=None if quests is None else tuple(
                _quest(q, r) for r in quests if (q := _form(r.get("id")))),
            quests_complete=obs.get("active_quests_complete", quests is not None) in (True, 1),
            active_quest=_form(obs.get("active_quest")))

    def held(self, form: str) -> tuple[StackView, ...]:
        """Her stacks of one form."""
        wanted = _form(form)
        return tuple(s for s in self.stacks or () if s.form == wanted)

    def count(self, form: str) -> int | None:
        return None if self.stacks is None else sum(s.count for s in self.held(form))

    def lock(self, ref: str) -> DoorLockView | None:
        wanted = _form(ref)
        return next((view for view in self.locks if view.ref == wanted), None)

    def quest(self, form: str) -> QuestProgressView | None:
        wanted = _form(form)
        return next((view for view in self.quests or () if view.quest == wanted), None)


def _text(value: Any) -> str | None:
    return (value.strip() or None) if isinstance(value, str) else None


def _quantity(value: Any) -> int | None:
    return value if type(value) is int and value >= 0 else None


def _measure(value: Any) -> float | None:
    if type(value) in (int, float) and math.isfinite(value) and value >= 0:
        return float(value)
    return None


_last_pack: tuple[list[dict[str, Any]], tuple[StackView, ...]] = ([], ())


def _stacks(rows: Any) -> tuple[StackView, ...]:
    """The same pack is read up to ten times in one look at the world, and is seldom another one at the next:
    the last one is kept. To compare it takes a tenth of the time to read it."""
    global _last_pack
    known, views = _last_pack
    if known != rows:
        views = _read_stacks(rows)
        _last_pack = [dict(r) for r in rows], views
    return views


def _read_stacks(rows: Any) -> tuple[StackView, ...]:
    out: list[StackView] = []
    seen: dict[str, int] = {}
    for r in rows:
        if (form := _form(r.get("id"))) is None:
            continue
        index = seen[form] = seen.get(form, -1) + 1
        out.append(StackView(
            form, index, _int(r.get("ft")), _int(r.get("count")) or 0, bool(r.get("worn", r.get("equipped"))),
            _float(r.get("health")), _float(r.get("charge")), _int(r.get("soul")),
            _form(r.get("poison")) or r.get("poison") or None,
            name=_text(r.get("name")), weight=_measure(r.get("weight")),
            gold_value=_quantity(r.get("gold_value")), rating=_measure(r.get("rating")),
            slot=_text(r.get("slot")), skill=_text(r.get("skill")),
            quest_item=_flag(r.get("quest_item")), enchanted=_flag(r.get("enchanted")),
            max_health=_quantity(r.get("max_health")), max_charge=_quantity(r.get("max_charge")),
        ))
    return tuple(out)


def _physics(body: Mapping[str, Any]) -> PhysicsView:
    state, support = body.get("char_state"), body.get("support")
    return PhysicsView(CharState(state) if state in tuple(CharState) else None,
                       Support(support) if support in tuple(Support) else None,
                       _vec(body.get("ground_normal")), _float(body.get("fall_time")))


def _lock(r: Mapping[str, Any]) -> DoorLockView | None:
    if (ref := _form(r.get("ref"))) is None:
        return None
    return DoorLockView(ref, _form(r.get("base")), r.get("ft") == FORM_DOOR, _vec(r.get("pos")),
                        _flag(r.get("locked")), _int(r.get("lock_level")), _form(r.get("key")),
                        _form(r.get("link")), _vec(r.get("dest_pos")), _int(r.get("open_state")))


def _quest(form: str, r: Mapping[str, Any]) -> QuestProgressView:
    stages = r.get("done_stages")
    return QuestProgressView(form, _int(r.get("stage")), _flag(r.get("completed")),
                             None if stages is None else frozenset(int(s) for s in stages))


def _form(value: Any) -> str | None:
    """None for no form at all: the game writes that as 0."""
    try:
        number = int(str(value), 16)
    except ValueError:
        return None
    return f"{number:08X}" if number else None


def _int(value: Any) -> int | None:
    return int(value) if isinstance(value, int | float) else None


def _float(value: Any) -> float | None:
    return float(value) if isinstance(value, int | float) else None


def _flag(value: Any) -> bool | None:
    return bool(value) if isinstance(value, int | float) else None


def _vec(value: Any) -> Vec3 | None:
    if not isinstance(value, list | tuple) or len(value) != 3 or any(_float(v) is None for v in value):
        return None
    return float(value[0]), float(value[1]), float(value[2])
