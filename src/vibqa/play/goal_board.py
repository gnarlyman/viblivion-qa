"""What the goals and the readiness card said at the last look, and whether that still holds.

Working them out takes 0.3 to 1.5 s, in which nobody steers. They were worked out for every decision, and once
more for the web page. While she walks, looks round or fights her way on with a plan, nothing in them changes.
The planner always reads them fresh."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

from vibqa.play import quest_log

AGED_S = 3.0  # the planner gets them anew when they are older than this
HOLDS_S = 30.0  # what the basis below does not see, such as a shop that has opened, is at most this old
# Moves after which her goals stand as before, unless her pack, the place or the journal says otherwise.
STEADY = frozenset({
    "attack", "evade", "follow", "go_to", "move", "rejoin_path", "retreat", "surface", "survey", "travel",
    "wait"})


@dataclass(slots=True)
class Board:
    basis: tuple[Any, ...] | None = None
    seq: int = -1
    at: float = 0.0
    rows: list[dict[str, Any]] = field(default_factory=list)
    card: dict[str, Any] | None = None
    carded: tuple[Any, ...] | None = None  # the basis, moment and step of the card

    def aged(self) -> bool:
        return time.monotonic() - self.at > AGED_S

    def after(self, action: Any) -> None:
        """She did something: what is worked out next has to see what came of it."""
        if not isinstance(action, dict) or action.get("type") not in STEADY:
            self.basis = self.carded = None

    def rows_hold(self, basis: tuple[Any, ...], seq: int, lasting: bool) -> bool:
        """`lasting`: what was true some steps ago will do."""
        return _holds(self.basis, self.at, self.seq, basis, seq, lasting)

    def card_holds(self, basis: tuple[Any, ...], seq: int, lasting: bool) -> bool:
        return self.carded is not None and _holds(*self.carded, basis, seq, lasting)

    def put_rows(self, basis: tuple[Any, ...], seq: int, rows: list[dict[str, Any]]) -> None:
        self.basis, self.seq, self.at, self.rows = basis, seq, time.monotonic(), [dict(r) for r in rows]

    def put_card(self, basis: tuple[Any, ...], seq: int, card: dict[str, Any]) -> None:
        self.card, self.carded = card, (basis, time.monotonic(), seq)


def _holds(old: tuple[Any, ...] | None, at: float, then: int, basis: tuple[Any, ...], seq: int,
           lasting: bool) -> bool:
    return old == basis and (then == seq or lasting and time.monotonic() - at < HOLDS_S)


def basis(session: Any, obs: dict[str, Any]) -> tuple[Any, ...]:
    """What the goals rest on, as far as it can change from one step to the next."""
    items = (obs.get("possessions") or {}).get("items") or ()
    hour = obs.get("game_hour")
    return (
        obs.get("cell_id"), int(hour) if isinstance(hour, (int, float)) else None, obs.get("max_hp"),
        obs.get("mode") == 1, getattr(session, "attempt", None), getattr(session, "_ck_parent", None),
        tuple(sorted(str(x) for x in getattr(session, "broken_items", None) or ())),
        tuple((i.get("id"), i.get("count"), bool(i.get("equipped") or i.get("worn"))) for i in items),
        tuple(sorted(quest_log.current(session).items())),
    )
