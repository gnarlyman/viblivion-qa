"""Where one can walk to, and how. The one place that answers it."""

from __future__ import annotations

from typing import NamedTuple


class NoWay(NamedTuple):
    """No walk leads there."""

    reason: str
    up: int  # units from her feet to the place
    nearest_reachable: str | None = None  # the door to go in by instead
