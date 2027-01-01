"""Local continuation state. The plan dictionary is shared with the travel rules."""

from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class OnwardState:
    plan: dict[str, Any] | None = None
    told: dict[str, Any] = field(default_factory=dict)
    led_by: set[str | None] = field(default_factory=set)
    off_plate: int = 0
    lava_tries: int = 0
    charm_next: str | None = None
    left_here: set[tuple[str, str]] = field(default_factory=set)
    opened: set[str] = field(default_factory=set)  # books opened from her pack without being asked
    lingered: dict[tuple[str, str, str], int] = field(default_factory=dict)
    did_use: set[tuple[str, tuple]] = field(default_factory=set)
    crouched: bool = False  # for a door that nobody may see her open
    sent_away: str | None = None  # the room she was told to leave, and set out from
    watched: dict[str, float] = field(default_factory=dict)  # doors where somebody looked on, and the hour


def _alias(name):
    """Old clients can still replace individual fields between calls."""
    return property(
        lambda self: getattr(self.client, name), lambda self, value: setattr(self.client, name, value)
    )


class _LegacyState(OnwardState):
    """Adapter for older, dict-backed callers that pass continuation fields directly."""

    plan = _alias("_onward")
    told = _alias("_onward_told")
    lava_tries = _alias("_lava_tries")
    off_plate = _alias("_off_plate")
    charm_next = _alias("_charm_next")
    lingered = _alias("_lingered")

    def __init__(self, client):
        self.client = client
        super().__init__(
            plan=getattr(client, "_onward", None),
            told=getattr(client, "_onward_told", {}),
            lava_tries=getattr(client, "_lava_tries", 0),
            off_plate=getattr(client, "_off_plate", 0),
            charm_next=getattr(client, "_charm_next", None),
            lingered=getattr(client, "_lingered", {}),
            led_by=getattr(client, "_led_by", set()),
        )


def onward_state(session: Any) -> OnwardState:
    state = getattr(session, "onward_state", None)
    if not isinstance(state, OnwardState) or isinstance(state, _LegacyState) and state.client is not session:
        # A declared slot can be empty. Only pre-migration clients lack the field altogether.
        state = OnwardState() if hasattr(type(session), "onward_state") else _LegacyState(session)
        session.onward_state = state
    return state
