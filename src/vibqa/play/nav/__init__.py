"""Where one can walk to, and how. The one place that answers it."""

from __future__ import annotations

from typing import Any, NamedTuple


class NoWay(NamedTuple):
    """No walk leads there."""

    reason: str
    up: int  # units from her feet to the place
    nearest_reachable: str | None = None  # the door to go in by instead


class Way(NamedTuple):
    """How one gets there. Without steps one walks there directly."""

    steps: tuple[tuple[Any, Any], ...]  # the doors to go through and switches to use, each with where from
    walk: float  # units on foot, all in all
    first: float  # of these, to the first step
    second: float  # and to the second one, all in all
    cost: float
    out: Any = None  # the door one comes out of at the end
    # 1: only by a door that leads wherever the lot falls, 2: that a quest has yet to bring, 3: on a floor that
    # something has to open first
    unsure: int = 0
