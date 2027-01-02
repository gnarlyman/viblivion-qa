"""Which places she leaves alone for now, because nothing came of her last visits there (`quests.visits`)."""

from __future__ import annotations

import re
from typing import Any

from vibqa.play import affiliations, afoot, errands, levers, quest_log, quest_spots
from vibqa.play import protocol as P
from vibqa.play import told as _told
from vibqa.play.nav import untried
from vibqa.play.quests.visits import TWICE, Now, Visits, why
from vibqa.play.ui.memory import ledger

SERVED = frozenset({"sell", "buy", "enchant", "stash"})  # and a talk in which one of these was done
DEALS = ("sold", "bought", "repairs", "trained")
TOLD = 6  # places at most, for the planner
NAMED = 3  # doors in the reason
_WORDS = re.compile(r"[^\W_]+")
_ANY_FACTION = frozenset({"the", "of", "faction", "player", "guild"})  # says nothing about which one it is


def _visits(session: Any) -> Visits:
    world = getattr(session, "world", None)
    return Visits(ledger(session).setdefault("visits", {}),
                  getattr(world, "same_space", None) or (lambda a, b: a == b))


def _cell(cell: Any) -> str:
    return P.fmt_id(P.parse_hex_id(cell))


def observe(session: Any, quest: str | None, last: dict[str, Any]) -> None:
    """Called with every decision. `quest`: the one she is on. `last`: her last action, and how it ended."""
    obs = getattr(session, "cur", None) or {}
    if not obs.get("cell_id") or (indoors := P.is_interior(obs)) is None:
        return
    if hasattr(world := getattr(session, "world", None), "behind_gate"):
        untried.note(world, ledger(session), getattr(session, "came_by", None), world.gate_in)
    visits, result = _visits(session), last.get("result") or {}
    updates = getattr(session, "quest_updates", None)
    moves, visits.book["quest"] = getattr(updates, "moves", 0), quest
    before, visits.book["moves"] = visits.book.get("moves", moves), moves  # each session counts anew
    world = getattr(session, "world", None)
    untried_here = bool(
        indoors
        and obs.get("cell_id")
        and hasattr(world, "site")
        and (afoot.open_ways(session, region(session)) or {}).get("untried")
    )
    journal = quest_log.current(session)
    visits.observe(Now(
        cell=_cell(obs["cell_id"]), indoors=indoors, hour=quest_spots._hours(session), quest=quest,
        journal=journal, news=moves > before,
        moved=getattr(updates, "moved", None),
        bound=_behind_gate(session) or bool(_told.refused_doors(session)),
        served=last.get("action") in SERVED and result.get("outcome") in ("done", "complete")
        or any(result.get(deal) for deal in DEALS),
        wanted=lambda: errands.short(session), held=lambda: errands._held(session),
        progress=_progress(session, quest, journal[quest]) if quest in journal else None,
        untried=untried_here,
        opened=[gate.ref for gate in levers.here(session) if levers.is_open(session, gate)]))


def _progress(session: Any, quest: str, entry: str) -> list[list[Any]]:
    """What can be counted of this quest: her ranks where it speaks of them, and what it still asks for."""
    told = set(_WORDS.findall(f"{quest} {entry}".casefold()))
    ranks = (getattr(session, "saved_stats", None) or {}).get("faction_ranks") or {}
    master = getattr(session, "master", None)
    names = affiliations.called(master, session.plugins) if ranks and master else {}
    of = {form: set(_WORDS.findall(names.get(form, "").casefold())) - _ANY_FACTION for form in ranks}
    wanted = {name for name, *_ in errands._named(session, entry, small=True)}
    return [sorted([form, ranks[form]] for form, words in of.items() if words and words <= told),
            sorted([name, n] for name, n in errands.short(session).items() if name in wanted)]


def _behind_gate(session: Any) -> bool:
    """Whether she is in the Deadlands, where the only way on is to the Sigil Stone or back."""
    world, cell = getattr(session, "world", None), (getattr(session, "cur", None) or {}).get("cell_id")
    return bool(cell and hasattr(world, "behind_gate") and world.behind_gate(cell))


def worn(session: Any, quest: str) -> str | None:
    """Why she turns to another quest: a great many decisions for this one, and it did not move."""
    if _behind_gate(session) or not (spent := _visits(session).worn(quest, quest_spots._hours(session))):
        return None
    return (f"you have worked at it for {spent[0]} decisions, and it did not move. Leave it alone, do "
            f"another quest, and come back to it in {max(1, round(spent[1]))} hours with a new idea")


def began(session: Any) -> str | None:
    """The room she came into first on this visit indoors."""
    return next(iter((_visits(session).book.get("visit") or {}).get("cells") or ()), None)


def _resting(session: Any, quest: str | None) -> dict[str, tuple[int, float]]:
    return _visits(session).resting(quest, quest_spots._hours(session)) if quest else {}


def region(session: Any) -> list[str]:
    """Her cell and the rooms she has been in that hang together with it."""
    world, cell = session.world, session.cur["cell_id"]
    site = world.site(cell)
    return [cell, *(room for room in _visits(session).book.get("rooms", ()) if world.space_of(room) in site)]


def _elsewhere(session: Any, quest: str | None) -> list[str]:
    """Behind a gate of Oblivion: the doors she has not been through, when she came back to a room there for
    nothing. While there are any, that one time is enough."""
    from vibqa.play import afoot

    world, cell = getattr(session, "world", None), (getattr(session, "cur", None) or {}).get("cell_id")
    visits = _visits(session)
    if not cell or not hasattr(world, "site") or not world.behind_gate(cell) or not (
            visits.resting(quest, quest_spots._hours(session), 1)):
        return []
    return (afoot.open_ways(session, region(session)) or {}).get("untried") or []


def holds_back(session: Any, quest: str | None) -> bool:
    """Whether a place of this quest is left alone, so that she may turn to another one."""
    return bool(_resting(session, quest))


def in_vain(session: Any, row: dict[str, Any], query: Any = None) -> str | None:
    """Why she does not go to this place, thing or person of a search now. `query`: what she looked for."""
    from vibqa.play import afoot, onward

    obs, visits = getattr(session, "cur", None) or {}, _visits(session)
    quest, world = visits.book.get("quest"), getattr(session, "world", None)
    if world is None or P.is_interior(obs) is not False or str(query).casefold().strip() in onward.BEDS:
        return None
    untried = _elsewhere(session, quest)
    resting = visits.resting(quest, quest_spots._hours(session), 1) if untried else _resting(session, quest)
    if not resting:
        return None
    behind = world.behind(row["ref"]) if row.get("type") == "DOOR" and row.get("ref") else None
    cell = P.fmt_id(behind[0]) if behind else _cell(row["cell"]) if row.get("cell") else None
    if cell not in resting and (cell is None or world.worldspace(cell)):  # outdoors, or a name on the map
        named = {str(row.get(k)).casefold() for k in ("leads_to", "name")}
        cell = next((c for c in resting if world.place(c).casefold() in named), None)
    if cell not in resting:
        return None
    if untried and afoot.goes_on_in(session, quest, frozenset({world.space_of(cell)})):
        untried, resting = [], _resting(session, quest)
        if cell not in resting:
            return None
    left = visits.left(quest, cell, quest_spots._hours(session), row.get("type") in onward.PEOPLE,
                       1 if untried else TWICE)
    if left is None:
        return None
    return why(world.place(cell), quest, resting[cell][0], left, untried[:NAMED])


def told(session: Any) -> list[dict[str, Any]]:
    """For the planner: where not to send her now, and for which quest."""
    place = getattr(getattr(session, "world", None), "place", None) or str
    rows: dict[tuple[str, str], dict[str, Any]] = {}
    for quest in quest_log.current(session):
        for cell, (times, left) in _resting(session, quest).items():
            row = rows.setdefault((quest, place(cell)), {
                "place": place(cell), "for": quest, "visits_without_result": 0, "leave_it_for_hours": 0})
            row["visits_without_result"] = max(row["visits_without_result"], times)
            row["leave_it_for_hours"] = max(row["leave_it_for_hours"], round(left))
    return list(rows.values())[-TOLD:]
