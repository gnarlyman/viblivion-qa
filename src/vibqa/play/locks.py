"""What a lock costs in lockpicks, and whether it is worth them (AI-487).

Shara stood at the door to the last of Sancre Tor's cursed Blades, with Security 27 and 88 lockpicks. The lock
was Hard, the rule asked for Security 50, and she was told to leave. The game opens such a lock at one try in
25: with 88 picks she gets through almost for sure."""

from __future__ import annotations

import math
import struct
from functools import lru_cache
from pathlib import Path
from typing import Any, NamedTuple

from vibqa.play import alignment, leveling, onlookers, skills, welcome
from vibqa.play import esm_names as E
from vibqa.play import protocol as P
from vibqa.play.state.memory import world_memory

PICK = "0000000A"
TUMBLERS = {"very easy": 1, "easy": 2, "average": 3, "hard": 4, "very hard": 5}
WORTH = 10.0  # tries on average that the inside of a chest is worth
LIKELY = 0.5  # the chance to get through with what she carries, below which it is only a waste of picks
MOST_TRIES = 40  # in one go. The lock is judged anew after each, with the picks and the skill she has then
DOOR = 24
UNSEEN = "It is a crime, and nobody would see it"  # so begins the note on a lock she may still pick


def chance(level: Any, skill: Any) -> float | None:
    """The chance of one Auto Attempt (LockPickMenu::AutoAttempt), or None for "Needs a key"."""
    n = TUMBLERS.get(str(level or "").casefold())
    if n is None or type(skill) is not int:
        return None
    return max(0.0, ((45.0 + 0.3 * min(100, skill)) / 100.0) ** n - 0.04)


def opens(level: Any, skill: Any, picks: int) -> float:
    """The chance that one of so many tries opens it."""
    return 1.0 - (1.0 - (chance(level, skill) or 0.0)) ** max(0, picks)


def worth_it(level: Any, skill: Any, picks: Any, *, door: bool) -> bool:
    """Whether to try. A door is on her way: it may take them all. A chest is one of many: it may take a few
    and leaves her the last pick."""
    p = chance(level, skill)
    if not p or type(picks) is not int:
        return False
    return opens(level, skill, picks) >= LIKELY if door else (
        1.0 / p <= WORTH and opens(level, skill, picks - 1) >= LIKELY)


def any_chance(level: Any, skill: Any, picks: Any) -> bool:
    return type(picks) is int and picks > 0 and bool(chance(level, skill))


def door_worth(session: Any, ref: str | None, level: Any, skill: Any, picks: Any) -> bool:
    """Whoever is told to leave and locked in has nothing better to spend their picks on."""
    return worth_it(level, skill, picks, door=True) or (
        welcome.lets_out(session, ref) and any_chance(level, skill, picks))


def enough(level: Any, skill: Any) -> int | None:
    """The fewest picks with which a door's lock is worth a try."""
    p = chance(level, skill)
    return math.ceil(math.log(1.0 - LIKELY) / math.log(1.0 - p)) if p else None


def says(level: Any, skill: Any, picks: int) -> str:
    p = chance(level, skill) or 0.0
    each = f"one try in {round(1.0 / p)}" if p >= 0.005 else "hardly any try"
    return (f"{level} lock at your Security {skill}: {each} opens it, each other one breaks a pick. "
            f"You carry {picks}")


def picks_carried(session: Any) -> int:
    items = ((getattr(session, "cur", None) or {}).get("possessions") or {}).get("items") or ()
    return sum(i.get("count") or 0 for i in items if P.fmt_id(P.parse_hex_id(i.get("id"))) == PICK)


def security(session: Any) -> int | None:
    return (leveling.current(session).get("skills") or {}).get("Security")


def is_door(session: Any) -> bool:
    """Whether the open lock is a door's: what was under the crosshair before the menu came."""
    return (getattr(session, "_faced", None) or {}).get("form_type") == DOOR


def auto(menu: dict[str, Any], option: Any) -> bool:
    return menu.get("kind") == "lockpick" and any(
        o.get("i") == option and o.get("label") == "Auto Attempt" for o in menu.get("options") or ())


def chosen(menu: dict[str, Any]) -> dict[str, Any] | None:
    """The option that picks the open lock, when her picks and skill will do for a door."""
    lock = menu.get("lock") or {}
    level, skill, picks = lock.get("difficulty"), lock.get("skill_shown"), lock.get("picks_left")
    if type(picks) is not int or not worth_it(level, skill, picks, door=True):
        return None
    return next((o for o in menu.get("options") or () if auto(menu, o.get("i"))), None)


RING = 20  # whoever is listed with more keys than this is the developers' box "All Keys"


def carriers(session: Any, key: str) -> list[str]:
    """Base IDs of those the game data gives this key to."""
    holders = getattr(session, "holders", None) or {}
    memory = world_memory(session)
    if memory.key_carriers is None or memory.key_carriers[0] is not holders:
        memory.key_carriers = holders, {}
    if (found := memory.key_carriers[1].get(key)) is None:
        found = memory.key_carriers[1][key] = _carriers(session, holders, key)
    return found


def _carriers(session: Any, holders: dict[str, Any], key: str) -> list[str]:
    names = getattr(getattr(session, "names_index", None), "names", None) or {}
    keys = set((getattr(getattr(session, "names_index", None), "lock_keys", None) or {}).values())
    return [base for base, items in holders.items()
            if key in items and base in names and len(items & keys) <= RING]


class Lying(NamedTuple):
    ref: str
    cell: int
    pos: tuple[float, float, float]


def load(master: Path, plugins: E.Plugins = None) -> dict[str, tuple[Lying, ...]]:
    """The keys that lie about somewhere, by the key. What a quest switches on is not counted."""
    return _load(*E.active(master, plugins))


@lru_cache(maxsize=2)
def _load(paths: E.Files, _: str) -> dict[str, tuple[Lying, ...]]:
    out: dict[str, tuple[Lying, ...]] = {}
    for key, ref, cell, record in E.standing(paths, {form for _, form, _ in E.records(paths, {b"KEYM"})}):
        row = dict(E._subrecords(record))
        if b"XESP" not in row and len(row.get(b"DATA", b"")) >= 12:
            here = Lying(P.fmt_id(ref), cell or 0, struct.unpack_from("<3f", row[b"DATA"]))
            out[P.fmt_id(key)] = (*out.get(P.fmt_id(key), ()), here)
    return out


def lying(session: Any, key: str) -> list[dict[str, Any]]:
    """Where this key lies about for her to take, as rows of a survey: free, and with a way there."""
    known, obs = (getattr(session, "keys_lying", None) or {}).get(key), getattr(session, "cur", None) or {}
    if not known or not obs.get("pos"):
        return []
    ranks = (getattr(session, "saved_stats", None) or {}).get("faction_ranks") or {}
    name, here = session.name_of(None, key), P.fmt_id(P.parse_hex_id(obs["cell_id"]))
    free = [("KEYM", name, k.ref, k.cell, k.pos) for k in known
            if session.world.owner_match(k.ref, P.fmt_id(k.cell), ranks) is not False]
    return [{**row, "take": name} for row in session.world.spots(free, obs["cell_id"], obs["pos"])
            if row.get("can_approach") or row.get("getting_there") or row.get("cell") == here]


def rows(session: Any, term: str) -> list[dict[str, Any]]:
    """The same for a key by its name."""
    return [row for key in getattr(session, "keys_lying", None) or ()
            if (session.name_of(None, key) or "").casefold() == term for row in lying(session, key)]


def to_fetch(session: Any, ref: str | None) -> str | None:
    """The name of the key to this locked door, when she has none and one lies there for her to take."""
    key = skills.lock_hint(session, session.cur, ref) if ref else None
    return key["name"] if key and key["carried"] is False and lying(session, key["id"]) else None


def whereabouts(session: Any, obs: dict[str, Any], key: str) -> str | None:
    """Who has the key to a door. Shara stood 600 from the bones of Warden Kastav, whose key opens the way to
    the last cursed Blade, and "would not spend more time on his remains" (shara_after_064)."""
    known = {P.parse_hex_id(b): session.name_of(None, b) for b in carriers(session, key)}
    for e in sorted(obs.get("nearby") or (), key=lambda e: e.get("dist") or 0.0):
        if e.get("dead") == 1 and (name := known.get(P.parse_hex_id(e.get("base")))):
            return f"{name} had it and lies dead near here: loot {P.fmt_id(P.parse_hex_id(e.get('ref')))}."
    if around := lying(session, key):
        where = session.world.location_label(around[0]["cell"], around[0]["pos"])
        return f"One lies in {where}: travel with query \"{around[0]['take']}\" goes there and takes it."
    names = sorted({name for name in known.values() if name})
    return f"By the game data {' or '.join(names)} has it." if 0 < len(names) <= 2 else None


def _means(session: Any) -> tuple[int, int]:
    return picks_carried(session), security(session) or 0


def leave(session: Any, ref: str, level: Any) -> str:
    """She named this chest, and it stays shut. Says what it would take, and keeps in mind what she had."""
    obs, skill, picks = session.cur, security(session), picks_carried(session)
    key = skills.lock_key(session, obs, ref)
    has_it = key and whereabouts(session, obs, key["id"])
    text = "It is locked and stays shut. " + (
        f"{says(str(level).capitalize(), skill, picks)}. " if chance(level, skill) is not None else "") + (
        f"Its key is {key['name']}. {has_it or ''}".strip() if key else "") + (
        " Come back with more lockpicks or more Security." if TUMBLERS.get(str(level).casefold()) else "")
    world_memory(session).left_locked[ref] = (*_means(session), " ".join(text.split()))
    return " ".join(text.split())


def refused(session: Any, ref: str, said: str) -> str:
    """She used this chest and it only said something. The Diligence Crux is "frozen shut" until a puzzle is
    solved, and Veyra tried it seven times. No pick, skill or key changes that."""
    text = f'It stays shut and says: "{said}" No lockpick opens it: something else has to be done first.'
    world_memory(session).left_locked[ref] = (math.inf, math.inf, text)
    return text


def opened(session: Any, ref: str) -> None:
    world_memory(session).left_locked.pop(ref, None)


def _shut(session: Any) -> dict[str, list[Any]]:
    """Chests left locked: how hard the lock is, and the picks, the Security and the key she had then. Kept
    with the storage state, so it outlives a session."""
    state = getattr(session, "_stash", None)
    return state.setdefault("locked", {}) if isinstance(state, dict) else world_memory(session).locked_chests


def _has_key(session: Any, ref: str) -> bool:
    return bool((skills.lock_key(session, session.cur, ref) or {}).get("carried"))


def left_shut(session: Any, ref: str, level: Any) -> None:
    _shut(session)[ref] = [str(level or ""), *_means(session), _has_key(session, ref)]


def worth_another_look(session: Any) -> list[str]:
    """Chests whose lock was too much for her then and no longer is. start_01_001 came to a Very Easy one
    without a single pick, found six on the skeleton beside it, and passed the chest by from then on: what
    she had not opened was left alone for a day (AI-759). A key found since counts as well."""
    from vibqa.play import loot

    if not (shut := _shut(session)):
        return []
    picks, skill = _means(session)
    again = [ref for ref, (level, had, knew, key) in shut.items()
             if (picks > had or skill > knew) and loot.can_pick(session, level, skill, picks)
             or not key and _has_key(session, ref)]
    for ref in again:
        del shut[ref]
    return again


def still_shut(session: Any, ref: str | None) -> str | None:
    """Why going there again would change nothing: she has no more picks or skill than last time, and no key.
    rt_life_07 walked up to Falcar's drawers six times within ten seconds (AI-589)."""
    picks, skill, text = world_memory(session).left_locked.get(ref) or (0, 0, None)
    now, then = _means(session), (picks, skill)
    if text is None or now[0] > then[0] or now[1] > then[1] or _has_key(session, ref):
        return None
    return text


def refusal(session: Any, menu: dict[str, Any]) -> dict[str, Any] | None:
    """AI-314: at Security 7 DeepSeek sent Auto Attempt at Hard locks five times. Every try broke a pick, none
    opened, and it ran out of them. The level, the skill and the picks are read from the game's menu."""
    from vibqa.play import quest_things

    faced = P.fmt_id(P.parse_hex_id((getattr(session, "_faced", None) or {}).get("ref")))
    lock, door = menu.get("lock") or {}, is_door(session) or bool(quest_things.kept_in(session, faced))
    level, skill, picks = lock.get("difficulty"), lock.get("skill_shown"), lock.get("picks_left")
    if chance(level, skill) is None or type(picks) is not int or (
            door_worth(session, faced, level, skill, picks) if door
            else worth_it(level, skill, picks, door=False)):
        return None
    return {"outcome": "refused", "steps": 0, "frames": 0, "hint": (
        f"{says(level, skill, picks)}. {'That will hardly do' if door else 'That is not worth it'}. Close "
        "the lock and leave it. Look for its key instead: the owner, or a chest or body nearby, may have "
        "it. Come back with more picks or more Security: every try at a Very Easy or Easy lock trains it.")}


def note(session: Any, target: dict[str, Any] | None) -> str | None:
    """Said at the crosshair, before the lock opens, for one that is not simply opened."""
    if not target or target.get("type") not in ("CONT", "DOOR"):
        return None
    level, skill, picks = target.get("lock_prompt"), security(session), picks_carried(session)
    p, door = chance(level, skill), target["type"] == "DOOR"
    why = ""
    if door and level and target.get("crime_warning"):
        if not (reason := alignment.may_enter_or_pick(session, target.get("ref"))):
            return "To pick this lock is a crime. Look for its key, or for another way."
        if welcome.lets_out(session, target.get("ref")):
            return (f"{reason}. {says(level, skill, picks)}: try with all of them."
                    if any_chance(level, skill, picks) else None)
        if (n := enough(level, skill)) and not worth_it(level, skill, picks, door=True):
            # Elara was told to travel there and pick it, came back six times, and had too few picks for it.
            return (f"{says(level, skill, picks)}. That is too few to try. Come back with {n} or more, "
                    f"or with its key: {reason}.")
        who = alignment.watcher(session)
        if who and onlookers.in_vain(session, target.get("ref")):
            return (f"To pick this lock is a crime, and {who} would see it. You waited here in vain for a "
                    f"moment when nobody looked. {onlookers.OTHER_HOUR}")
        if who:
            return f"To pick this lock is a crime, and {who} would see it. travel to this door " \
                   f"crouches there and picks it when nobody looks: {reason}."
        why = f"{UNSEEN}: {reason}. "
    if p is None or p >= 0.2 and picks > 3:
        return why.strip() or None
    if not worth_it(level, skill, picks, door=door):
        return f"{says(level, skill, picks)}. Not worth it: find the key, or leave it."
    odds = round(100 * opens(level, skill, picks))
    return (f"{why}{says(level, skill, picks)}, enough for a chance of {odds} in 100. Auto Attempt goes on "
            "until it opens.") if door else None


def pick(session: Any, option: int, menu_now: Any) -> dict[str, Any]:
    """Auto Attempt again and again until the lock opens or is no longer worth it, as one decision.
    `menu_now`: reads the menu that is open."""
    out: dict[str, Any] = {"outcome": "no_change", "steps": 0, "frames": 0}
    had, tries = picks_carried(session), 0
    while tries < MOST_TRIES:
        click = skills.menu_select(session, option)
        out = {**click, "steps": out["steps"] + click["steps"], "frames": out["frames"] + click["frames"]}
        tries += 1
        menu = menu_now()
        if click["outcome"] != "clicked" or not auto(menu, option) or refusal(session, menu):
            break
    still = menu_now().get("kind") == "lockpick"
    if not still and (at := (session.cur.get("target") or {}).get("ref")):  # no prompt to wait for (AI-873)
        getattr(session, "keyed_doors", set()).discard(P.fmt_id(P.parse_hex_id(at)))
    return {**out, "tries": tries, "opened": not still, "picks_broken": max(0, had - picks_carried(session)),
            **({"hint": "It is still shut. Close it and look for the key, or come back later."} if still
               else {})}
