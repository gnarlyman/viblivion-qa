"""Movement decisions at the boundary between skill reports and typed receipts.

Several distinct path failures have the same status, cause and retry policy.
Keep the specific observation when a legacy walker supplies one. A native
receipt without that detail uses only its status, cause and goal evidence.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum, auto
from typing import Any

from vibqa.play.results import ActionCause as Cause
from vibqa.play.results import ActionResult
from vibqa.play.results import ActionStatus as Status


class _Event(StrEnum):
    STUCK = auto()
    BLOCKED = auto()
    MOTION_BLOCKED = auto()
    SAME_BLOCKED_ROUTE = auto()
    ARRIVED_NO_TARGET = auto()
    WRONG_FLOOR = auto()
    NODE_ON_OTHER_FLOOR = auto()
    NO_SAFE_ROUTE = auto()
    NO_PATH = auto()
    GROUND_HURTS = auto()
    MENU_OPENED = auto()
    HP_DROP = auto()
    HOSTILE_NEAR = auto()
    HAZARD_NEAR = auto()
    FELL = auto()
    LOW_BREATH = auto()
    COMPANION_ATTACKED = auto()
    FOLLOWED = auto()
    OTHER = auto()


@dataclass(frozen=True, slots=True)
class WalkResult:
    receipt: ActionResult
    event: _Event | None

    @classmethod
    def read(cls, value: ActionResult | Mapping[str, Any] | str | None, action: str = "go_to") -> WalkResult:
        if isinstance(value, ActionResult):
            result = value
        else:
            result = ActionResult.from_legacy(action, {"outcome": value} if isinstance(value, str) else value)
        word = result.detail.get("outcome")
        event = _Event.__members__.get(str(word).upper(), _Event.OTHER) if word else None
        return cls(result, event)

    def _route(self, *events: _Event) -> bool:
        r = self.receipt
        return (
            r.goal_met is not True
            and r.status in (Status.IMPOSSIBLE, Status.FAILED)
            and r.cause is Cause.NO_ROUTE
            and (self.event is None or self.event in events)
        )

    @property
    def timed_out(self) -> bool:
        r = self.receipt
        return r.status is Status.FAILED and r.cause is Cause.TIME and r.goal_met is not True

    @property
    def wedged(self) -> bool:
        return self._route(
            _Event.STUCK, _Event.BLOCKED, _Event.MOTION_BLOCKED, _Event.NO_PATH, _Event.WRONG_FLOOR
        )

    @property
    def failed_approach(self) -> bool:
        return self.timed_out or self._route(_Event.STUCK, _Event.SAME_BLOCKED_ROUTE)

    @property
    def stranded(self) -> bool:
        return self.failed_approach or self._route(
            _Event.BLOCKED, _Event.NODE_ON_OTHER_FLOOR, _Event.NO_SAFE_ROUTE
        )

    @property
    def try_next_seat(self) -> bool:
        return self._route(
            _Event.ARRIVED_NO_TARGET,
            _Event.STUCK,
            _Event.SAME_BLOCKED_ROUTE,
            _Event.NO_SAFE_ROUTE,
            _Event.WRONG_FLOOR,
        )

    def _interrupted(self, cause: Cause, *events: _Event) -> bool:
        return (
            self.receipt.status is Status.INTERRUPTED
            and self.receipt.cause is cause
            and (not events or self.event is None or self.event in events)
        )

    @property
    def interrupted_leg(self) -> bool:
        return self._interrupted(Cause.CELL_CHANGED) or self._interrupted(Cause.ENEMY, _Event.HOSTILE_NEAR)

    @property
    def cut_short(self) -> bool:
        return (
            self.interrupted_leg
            or self._interrupted(Cause.MENU, _Event.MENU_OPENED)
            or self._interrupted(Cause.HURT, _Event.HP_DROP)
        )

    @property
    def ends_trip(self) -> bool:
        return (
            self.cut_short
            or self._interrupted(Cause.FRIEND, _Event.COMPANION_ATTACKED)
            or self._interrupted(Cause.HAZARD, _Event.HAZARD_NEAR, _Event.FELL, _Event.LOW_BREATH)
            or self.event is _Event.GROUND_HURTS
            and self._route(_Event.GROUND_HURTS)
        )

    @property
    def followed(self) -> bool:
        return (
            self.interrupted_leg
            or self.timed_out
            or self.receipt.status is Status.DONE
            and self.receipt.cause is Cause.NONE
            and self.receipt.goal_met is not False
            and self.event in (None, _Event.FOLLOWED)
        )
