"""The quest she is in the middle of (AI-388).

The goals of `tracker` are ranked the same wherever she stands. shara_after_025 had raised the gate, won the
courtyard and followed Savlian into the Great Hall of Castle Kvatch. There she turned round for Chorrol with
full health: a goal wanted two more pounds of room in her pack, and the card for the level told her not to
fight. Errands and the plan of a level are for the time between quests. So this asks: did the journal of a
quest move since she was last in a city, and is she still out there? Then that quest comes first, and what
would take her away from it waits."""

from __future__ import annotations

from typing import Any

from vibqa.play import free_gear, quest_log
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
    from vibqa.play import talk, tracker
    from vibqa.play.nav import ask

    if ask.cut_off_from_home(session, obs):
        return STONE
    title = tracker.memory(session).get("afoot")
    if not title or in_city(session, obs) is not False or _beaten(session):
        return None
    row = next((q for q in talk.open_quests(session) if q["title"].casefold() == title.casefold()), None)
    if row is None:
        return None
    now = quest_log.standing(getattr(session, "quest_catalog", None) or {},
                             getattr(session, "saved_journal", None), row["title"], session.quest_updates)
    return {"title": row["title"], "entry": now.get("entry") or row["entry"]}


def _beaten(session: Any) -> bool:
    """She died out here at this level: then making herself stronger first is the better idea."""
    from vibqa.play import leveling

    losses = (getattr(getattr(session, "opt", None), "career", None) or {}).get("losses") or ()
    level, world = leveling.current(session).get("level"), getattr(session, "world", None)
    here = world.region((session.cur or {}).get("cell_id"))
    return any(r.get("level") == level and r.get("cell") and (
        r["cell"] == (session.cur or {}).get("cell_id") or here and world.region(r["cell"]) == here)
        for r in losses)
