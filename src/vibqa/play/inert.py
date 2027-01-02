"""A thing that did nothing when it was used, and when it is worth another try.

A journal in Fallen Rock Cave was used twelve times. No page opened and it stayed on the table, and nobody
told the character so until the run stalled. After a few such tries the next one is refused, with what the
game itself said to them.

That holds only until something moves on. A quest that goes on is one sign, and somebody who speaks another:
a scene plays, and the thing may wait for its end. The strange door in Niben Bay says "This door will not yet
open to you." until a voice has spoken four times. Brienne tried it three times meanwhile, and when the voice
said "Really, do come in" the harness kept her from it.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from typing import Any

from vibqa.play import v3

TRIES = 3
DOOR = 24  # the kind of thing that may be used while swimming


def _key(ref: Any) -> str:
    return str(ref or "").upper().replace("0X", "")


def _target(obs: dict[str, Any]) -> str:
    return _key((obs.get("target") or {}).get("ref"))


def _quests(obs: dict[str, Any]) -> dict[str, tuple[Any, ...]] | None:
    rows = obs.get("active_quests")
    return None if rows is None else {
        ref: (q.get("stage"), q.get("completed"), tuple(q.get("done_stages") or ()))
        for q in rows if isinstance(q, dict) and (ref := _key(q.get("id")))}


def _lines(obs: dict[str, Any]) -> list[str]:
    return [line for line in obs.get("hud_since") or () if isinstance(line, str)]


def _quest_told(obs: dict[str, Any]) -> bool:
    return any(v3.quest_notice(line) for line in _lines(obs)) or bool(v3.quest_popup(obs))


def _moved_on(now: dict[str, tuple[Any, ...]], before: dict[str, Any], after: dict[str, Any]) -> bool:
    """Whether a quest went on, or a new one began, since this try."""
    then = after if after.get("active_quests") is not None else before
    if (quests := _quests(then)) is None:
        return False
    return any(now[q] != quests[q] for q in now.keys() & quests.keys()) or bool(
        then.get("active_quests_complete") and now.keys() - quests.keys())


def tried(turns: Iterable[dict[str, Any]], cur: dict[str, Any], overheard: Any = None
          ) -> tuple[int, str | None]:
    """How often what she aims at was used for nothing since it last worked or something moved on, and what
    the game said each time. A new line that somebody speaks is good for one more try."""
    ref, now = _target(cur), _quests(cur)
    tries, known, said = 0, set(), Counter()
    for row in turns:
        before, after = row.get("before") or {}, row.get("after") or {}
        if tries and now is None and (_quest_told(before) or _quest_told(after)):
            tries = 0
        used = (row.get("action") or {}).get("type") == "activate" and _target(before) == ref
        speech = set(overheard.speech(_lines(after))) if overheard and (tries or used) else set()
        if not used:
            if tries and speech - known:
                tries = min(tries, TRIES - 1)
            known |= speech
            continue
        known |= speech
        if not (after.get("mode") == 1 and not after.get("top_menu") and _target(after) == ref
                and after.get("cell_id") == before.get("cell_id")):
            tries = 0  # it worked at least once since: count only the failures after that
            said.clear()
        elif now is None or not _moved_on(now, before, after):
            tries += 1
            said.update({line for line in _lines(after) if line not in speech})
    if tries and now is None and _quest_told(cur):
        tries = 0
    answer = next((line for line, times in said.most_common(1) if times > 1), None)
    return tries, answer


def refusal(session: Any, action: dict[str, Any]) -> dict[str, Any] | None:
    """The answer to one more use of a thing that opened nothing, changed nothing and stayed where it was."""
    cur = session.cur or {}
    if action.get("type") != "activate" or not getattr(session, "new_game", False) or not _target(cur):
        return None
    tries, answer = tried(getattr(session, "turns", None) or (), cur, getattr(session, "overheard", None))
    target, body = cur["target"], cur.get("body") or {}
    swims = bool(tries) and target.get("form_type") != DOOR and (
        body.get("swimming") == 1 or body.get("underwater") == 1)  # wading in shallows is not swimming
    if tries < TRIES and not swims:
        return None
    name = (session.name_of(target.get("ref"), target.get("base"))
            or session.name_of(_target(cur) or None, _key(target.get("base")) or None)
            or target.get("name") or "the target")
    words = f' Each time the game said: "{answer}"' if answer else ""
    if swims:
        hint = (f"You are swimming, and {name} did not respond from the water. Get out first: go to dry "
                "ground next to it (survey for a shore, ledge or path), or jump at a low edge, then stand by "
                "it and activate.")
    elif tries >= 2 * TRIES:
        hint = (f"{name} has failed {tries} times.{words} It cannot be used from here, and walking closer "
                "will not change that. Stop now: set this task aside in a plan and do other paid work, or "
                "ask the quest giver about it.")
    else:
        hint = (f"You activated {name} {tries} times and nothing happened: no menu opened, it is still there "
                f"and you did not move.{words} Trying again will not help now. If somebody is speaking or a "
                "scene plays, listen until it is over, then try once more. A harvested plant stays empty "
                "until it regrows. Otherwise something blocks it: a quest step that must come first, a "
                "script, or a companion who must be with you. Check the journal, talk to the quest giver or "
                "companion, or leave it and do something else.")
    return {"outcome": "refused", "frames": 0, "steps": 0, "hint": hint}
