"""Which quest she is on, and when she may put it down.

She stays on her active quest and expedition until its journal entry moves or a `leaves` predicate is
verified mechanically against game data (`journal`, `needs_thing`, `needs_hour`, `too_strong`,
`no_way_left`, `compass`). Omitting `"quest"` or chasing a town chore under the quest's label does not
bypass commitment, and a bounded `surrender` escape hatch prevents permanent soft-locks when consecutive
refusals bring zero new ways or evidence.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from vibqa.rt_play import commitment

STAY = "you changed quests, and nothing stands in the way of the one she is on: "


@dataclass(frozen=True, slots=True)
class LeaveVerdict:
    allowed: bool
    surrender: bool = False
    reason: str = ""
    message: str = ""


@dataclass(slots=True)
class Focus:
    quest: str
    entry: str  # what the journal said of it then
    turned_down: str | None = None  # the last other quest or omitted quest turned down
    rejections: int = 0
    last_reject_sig: str = ""

    def holds(self, journal: Mapping[str, str]) -> bool:
        return journal.get(self.quest) == self.entry

    def strays(self, quest: str | None, journal: Mapping[str, str]) -> bool:
        """Whether a plan's target quest strays from the active quest while its journal entry holds.

        `quest is None` (omitted `"quest"`) counts as straying while an active quest holds; there is no
        1-turn unconditional `turned_down` auto-pass.
        """
        if not self.holds(journal) or quest == self.quest:
            return False
        self.turned_down = quest
        return True

    def to_dict(self) -> dict[str, Any]:
        return {
            "quest": self.quest,
            "entry": self.entry,
            "turned_down": self.turned_down,
            "rejections": self.rejections,
            "last_reject_sig": self.last_reject_sig,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any] | None) -> Focus | None:
        if not isinstance(data, Mapping):
            return None
        quest = str(data.get("quest") or "").strip()
        if not quest:
            return None
        td = data.get("turned_down")
        return cls(
            quest=quest,
            entry=str(data.get("entry") or ""),
            turned_down=str(td) if isinstance(td, str) and td else None,
            rejections=max(0, int(data.get("rejections") or 0)),
            last_reject_sig=str(data.get("last_reject_sig") or ""),
        )

    def admit_leave(
        self,
        *,
        leaves_spec: Any = None,
        expedition: commitment.Expedition | None = None,
        journal: Mapping[str, str] | None = None,
        journal_moved: bool = False,
        session: Any = None,
        obs: Mapping[str, Any] | None = None,
        untried_ways: Sequence[str] = (),
        way_left: str | None = None,
        way_back_later: str | None = None,
        waits_text: str = "",
        depart_why: str = "",
        **verify_kw: Any,
    ) -> LeaveVerdict:
        """Verify `leaves_spec` mechanically or apply bounded `surrender` when zero new ways exist."""
        ways = [str(w).strip() for w in untried_ways if str(w).strip()]
        verify_kw.setdefault("quest", expedition.quest if expedition is not None else self.quest)
        ok, detail = commitment.verify_leave(
            leaves_spec,
            expedition,
            journal=journal,
            journal_moved=journal_moved,
            session=session,
            obs=obs,
            untried_ways=ways,
            **verify_kw,
        )
        if ok:
            self.rejections = 0
            self.last_reject_sig = ""
            if expedition is not None:
                expedition.rejections = 0
                expedition.last_reject_sig = ""
            return LeaveVerdict(allowed=True, surrender=False, reason=detail)

        holder: Focus | commitment.Expedition = expedition if expedition is not None else self
        sig = (
            expedition.evidence_sig(ways, extra=f"{way_left or ''}|{way_back_later or ''}")
            if expedition is not None
            else f"{self.quest}|{self.entry}|{'|'.join(sorted(set(ways)))}|{way_left or ''}"
        )
        threshold = (
            commitment.MAX_REJECTIONS if ways else commitment.EMPTY_WAYS_REJECTIONS
        )
        prior = holder.rejections if holder.last_reject_sig == sig else 0
        if prior >= threshold:
            self.rejections = 0
            self.last_reject_sig = ""
            if expedition is not None:
                expedition.rejections = 0
                expedition.last_reject_sig = ""
            return LeaveVerdict(
                allowed=True,
                surrender=True,
                reason=detail or depart_why or "surrender_after_repeated_refusal",
            )

        new_count = prior + 1
        holder.rejections = new_count
        holder.last_reject_sig = sig
        if holder is not self:
            self.rejections = new_count
            self.last_reject_sig = sig

        parts = [f"{STAY}{self.quest}"]
        if waits_text:
            parts.append(f". It only waits for this: {waits_text}")
        if ways:
            parts.append(f". not tried: {', '.join(ways[:4])}")
        routes = [
            label
            for label in (
                f"way_left: {way_left}" if way_left else "",
                f"way_back_later: {way_back_later}" if way_back_later else "",
            )
            if label
        ]
        if routes:
            parts.append(f" ({'; '.join(routes)})")
        if isinstance(leaves_spec, Mapping) and detail:
            parts.append(f" [leaves rejected: {detail}]")
        return LeaveVerdict(
            allowed=False,
            surrender=False,
            reason=detail or depart_why or "unverified_leave",
            message="".join(parts),
        )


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
