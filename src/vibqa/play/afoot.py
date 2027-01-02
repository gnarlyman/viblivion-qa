"""The quest she is in the middle of (AI-388).

The goals of `tracker` are ranked the same wherever she stands. shara_after_025 had raised the gate, won the
courtyard and followed Savlian into the Great Hall of Castle Kvatch. There she turned round for Chorrol with
full health: a goal wanted two more pounds of room in her pack, and the card for the level told her not to
fight. Errands and the plan of a level are for the time between quests. So this asks: did the journal of a
quest move since she was last in a city, and is she still out there? Or does one go on in the very cave or
plane she is in? Then that quest comes first, and what would take her away from it waits. In a house in town
nothing has to wait: the smith is next door."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from vibqa.play import free_gear, levers, locks, quest_log, quest_spots
from vibqa.play import protocol as P
from vibqa.play.nav import Way, ask, untried
from vibqa.play.state.memory import world_memory

HERE = {"quests", "finish_level"}  # goals that need no trip. Repairs too, with a hammer in the pack
AT_ONCE = {"loot", "ask", "brew", "repair", "mend_practice_blade", "forage", "finish_level",
           "arm_yourself", "own_things"}  # of `do_now`
AFTER = "After this quest step. It would mean a trip to a town and back."
LEVEL = ("A quest is under way and comes first. Fight as it needs, in your armor. For this level do only "
         "what costs no detour: brew what you carry.")


STONE = {"title": "Take the Sigil Stone", "entry":
         "No way back to the gate is known from here, so no smith, shop or bed can be reached. Survey Sigil "
         "Stone and travel to it: taking it closes the gate and brings you out.", "only": True}


def in_city(session: Any, obs: dict[str, Any]) -> bool | None:
    """Whether she is in one of the towns with shops, halls and beds. None when it is not known."""
    world, cell = getattr(session, "world", None), obs.get("cell_id")
    if not hasattr(world, "region") or not cell:
        return None
    region = world.region(cell)
    return any(city in region for city in free_gear.CITIES)


def note(session: Any, obs: dict[str, Any]) -> None:
    """Remember which quest moved out here, until she is in a city again. Kept with the goals in the save."""
    from vibqa.play import tracker

    updates, city = getattr(session, "quest_updates", None), in_city(session, obs)
    if updates is None or city is None:
        return
    book, seen = tracker.memory(session), world_memory(session).quest_moves
    world_memory(session).quest_moves = updates.moves
    if city:
        book["afoot"] = None
    elif updates.moves != seen:
        book["afoot"] = updates.moved
    else:
        book.setdefault("afoot", updates.newest)  # a save from before this was kept


def quest(session: Any, obs: dict[str, Any]) -> dict[str, Any] | None:
    """{title, entry} of the quest under way here, or None. `only`: errands are out of reach until then.

    Urzara had no way back to the gate, and was told to see a smith in Anvil. They looked for a way there for
    300 decisions, with the Sigil Stone at hand (AI-864)."""
    from vibqa.play import talk
    from vibqa.play.nav import ask

    if ask.cut_off_from_home(session, obs):
        return STONE
    if in_city(session, obs) is not False or _beaten(session):
        return None
    still = {q["title"].casefold(): q for q in talk.open_quests(session)}
    row = still.get((_moved(session) or "").casefold())
    if row is None and (trip := expedition(session, obs)):
        row = still.get(trip["quest"].casefold())
    if row is None or quest_spots.silent(session, row["title"]):
        return None
    now = quest_log.standing(getattr(session, "quest_catalog", None) or {},
                             getattr(session, "saved_journal", None), row["title"], session.quest_updates)
    return {"title": row["title"], "entry": now.get("entry") or row["entry"]}


def expedition(session: Any, obs: dict[str, Any], quest: str | None = None) -> dict[str, Any] | None:
    """The quest that has brought her to this place, with the kind of place and the room or gate it began at.
    None when she is only passing through: a cave she looked into has nothing to do with the quest she is on.
    `quest`: the one she follows. Another one counts only when she follows none."""
    from vibqa.play import revisits

    world, cell = getattr(session, "world", None), P.fmt_id(P.parse_hex_id(obs.get("cell_id")))
    if not cell or not hasattr(world, "site") or not (site := world.site(cell)):
        return None
    behind, journal = world.behind_gate(cell), quest_log.current(session)
    city = in_city(session, obs)
    if city is None and not behind:
        return None
    moved = _moved(session)
    if quest in journal:
        title = quest if goes_on_in(session, quest, site) is not False else None
    else:
        spots = (row["name"] for row in quest_spots.in_here(session))
        title = next((name for name in (*spots, moved) if name in journal
                      and (behind or goes_on_in(session, name, site))), None)
    if behind and title is None:
        # Whatever she is after, this gate stands between it and her.
        title = quest if quest in journal else next(iter(journal), None) if len(journal) == 1 else None
    if title is None or not behind and quest_spots.silent(session, title):
        return None
    gate = world.behind(P.fmt_id(world.gate_in)) if behind and world.gate_in else None
    root = P.fmt_id(gate[0]) if gate else revisits.began(session)
    if root is None or world.space_of(root) not in site:
        root = cell
    return {"quest": title, "root_cell": root,
            "kind": "oblivion" if behind else "city_interior" if city else "dungeon"}


def _moved(session: Any) -> str | None:
    """The title of the quest that moved last out here."""
    from vibqa.play import tracker

    return tracker.memory(session).get("afoot")


def goes_on_in(session: Any, title: str, site: frozenset[Any]) -> bool | None:
    """Whether this quest goes on in one of these rooms. None when nobody knows where it goes on."""
    from vibqa.play import vision

    rows = [row for row in vision.where_it_goes_on(session, title.casefold()) if row.get("cell")]
    return any(session.world.space_of(row["cell"]) in site for row in rows) if rows else None


def open_ways(session: Any, cells: Iterable[str], target: str | None = None) -> dict[str, Any] | None:
    """What is left to try in a region. `untried`: doors she has not been through, the nearest first.
    `way_left`: the next step to where the quest goes on. `way_back_later`: a door that does not open now, and
    what it takes. `target`: the title of the quest, or how its entry in the journal begins."""
    from vibqa.play import told
    from vibqa.play.ui.memory import ledger

    obs = getattr(session, "cur", None) or {}
    cell, plan = P.parse_hex_id(obs.get("cell_id")), ask.atlas(session, obs)
    if plan is None or not obs.get("pos") or cell not in plan.world._cells:
        return None
    shut = _out_of_reach(session) | {
        ref: locks.still_shut(session, ref) or "it is shut, and nothing is known that opens it"
        for ref in levers.doors_off(session)} | told.shut(session) | {
        P.fmt_id(ref): quest_spots.TO_COME for ref in quest_spots.doors_to_come(session)}
    found = untried.doors(plan, (cell, obs["pos"]), cells, ledger(session), shut)
    title = next((name for name, entry in quest_log.current(session).items() if target and (
        name == target or " ".join(entry.split()).startswith(target))), None)
    return {"untried": found.untried, "way_left": _way_on(session, obs, title) if title else None,
            "way_back_later": next(iter(found.later), None)}


def _out_of_reach(session: Any) -> dict[str, str]:
    """The doors that her walks did not get to, and why. The portal to the Grove of Reflection stands right
    behind a locked door. Veyra could not leave the cave while it was told as untried."""
    from vibqa.play import skills

    out, where = {}, getattr(session, "stuck_where", None) or {}
    for ref in getattr(session, "stuck_targets", None) or ():
        door = session.world._by_ref.get(P.parse_hex_id(ref))
        if door is None or door.kind != "DOOR":
            continue
        ends = where.get(ref) or [[]]
        walks = skills.given_up(session, ref, "DOOR", ends[-1][:3] or None)
        if walks and len(ends[-1]) > 3 and ends[-1][3]:
            before = session.world._by_ref.get(P.parse_hex_id(ends[-1][3]))
            name = session.world._name(before) if before else "a door"
            out[ref] = f"it is behind {name} {ends[-1][3]}, and that is locked"
        elif walks > 1:
            out[ref] = f"{walks} walks did not get to it"
    return out


def _way_on(session: Any, obs: dict[str, Any], title: str) -> str | None:
    """The next step to where this quest goes on, when a way there is known."""
    from vibqa.play import vision

    for row in vision.where_it_goes_on(session, title.casefold()):
        if not row.get("cell") or not row.get("pos"):
            continue
        way = ask.way(session, obs, P.parse_hex_id(row["cell"]), row["pos"])
        if not isinstance(way, Way) or way.unsure:
            continue
        name = " ".join(filter(None, (row.get("name"), row.get("ref"))))
        if not way.steps:
            return f"{name}: {round(way.walk)} units on foot, no door between"
        step = ask.steps(session, way, obs["pos"])[0]
        return f"{step['ref']} to {step['leads_to']}: the first of {len(way.steps)} doors to {name}"
    return None


def _beaten(session: Any) -> bool:
    """She died out here at this level: then making herself stronger first is the better idea."""
    from vibqa.play import leveling

    losses = (getattr(getattr(session, "opt", None), "career", None) or {}).get("losses") or ()
    level, world = leveling.current(session).get("level"), getattr(session, "world", None)
    here = world.region((session.cur or {}).get("cell_id"))
    return any(r.get("level") == level and r.get("cell") and (
        r["cell"] == (session.cur or {}).get("cell_id") or here and world.region(r["cell"]) == here)
        for r in losses)
