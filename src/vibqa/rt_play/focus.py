"""Which quest she is on, and when she may put it down.

She works on one quest until its journal entry moves, a step of it fails or enemies are upon her. A doubt of
the decision model and the end of a plan are no reasons: batch1_neutral_124 stood in the shop that its quest
had sent it to, was told that the plan no longer fits, and flew to Anvil for another quest.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

STAY = "you changed quests, and nothing stands in the way of the one she is on: "


@dataclass(slots=True)
class Focus:
    quest: str
    entry: str  # what the journal said of it then
    turned_down: str | None = None  # the other quest that her planner wanted

    def holds(self, journal: Mapping[str, str]) -> bool:
        return journal.get(self.quest) == self.entry

    def strays(self, quest: str | None, journal: Mapping[str, str]) -> bool:
        """Whether to ask the planner once more. When it names the same other quest again it has a reason that
        is not seen here, such as a shop that is shut, and it gets its way."""
        if quest in (None, self.quest, self.turned_down) or not self.holds(journal):
            return False
        self.turned_down = quest
        return True


def serves(reply: Any, journal: Mapping[str, str]) -> str | None:
    """The quest of the journal that a plan is for: as the planner names it, or the first one that its errand
    or its strategy names. None for a chore."""
    if not isinstance(reply, Mapping):
        return None
    titles = {t.casefold(): t for t in journal}
    if named := titles.get(str(reply.get("quest") or "").strip().casefold()):
        return named
    for text in (reply.get("errand"), reply.get("strategy")):
        at = [(i, -len(t), t) for t in titles if (i := str(text or "").casefold().find(t)) >= 0]
        if at:
            return titles[min(at)[2]]
    return None
