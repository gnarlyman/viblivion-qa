"""What a lock costs in lockpicks, and whether it is worth them (AI-487).

Shara stood at the door to the last of Sancre Tor's cursed Blades, with Security 27 and 88 lockpicks. The lock
was Hard, the rule asked for Security 50, and she was told to leave. The game opens such a lock at one try in
25: with 88 picks she gets through almost for sure.

A spell or a scroll that opens locks does it at once, when it is strong enough. Elara stood at a Hard one with
13 picks and "Open Very Hard Lock" in the pack, and left."""

from __future__ import annotations

import math
import struct
from functools import lru_cache
from pathlib import Path
from typing import Any, NamedTuple

from vibqa.play import alignment, contents, leveling, onlookers, skills
from vibqa.play import esm_names as E
from vibqa.play import protocol as P
from vibqa.play.nav.memory import door_memory
from vibqa.play.quests import struck
from vibqa.play.state.memory import world_memory

PICK = "0000000A"
SKELETON_KEY, NO_END = "0000000B", 1000  # it is a lockpick that never breaks: so many tries are no limit
TUMBLERS = {"very easy": 1, "easy": 2, "average": 3, "hard": 4, "very hard": 5}
OPENS = "OPEN"  # the effect of the spells for it
STRENGTH = (7, 20, 40, 80, 99)  # up to this strength such a spell opens the lock of that number of tumblers
IN_REACH = 600.0  # of a locked door or chest that she means, if it is not the one under the crosshair
WORTH = 10.0  # tries on average that the inside of a chest is worth
LIKELY = 0.5  # the chance to get through with what she carries, below which it is only a waste of picks
MOST_TRIES = 40  # in one go. The lock is judged anew after each, with the picks and the skill she has then
DOOR = 24
UNSEEN = "It is a crime, and nobody would see it"  # so begins the note on a lock she may still pick
UNWATCHED = ("Your quest wants you caught at this lock, and nobody is here to see it now. Leave it shut "
             "until somebody stands near.")
IN_SIGHT = "It is a crime, and you may do it in plain sight"  # or so, see `alignment.in_sight`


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
    return opens(level, skill, picks) >= LIKELY if door or picks >= NO_END else (
        1.0 / p <= WORTH and opens(level, skill, picks - 1) >= LIKELY)


def any_chance(level: Any, skill: Any, picks: Any) -> bool:
    return type(picks) is int and picks > 0 and bool(chance(level, skill))


def _by_picks(session: Any, ref: str | None, level: Any, skill: Any, picks: Any) -> bool:
    """Whoever is locked in has nothing better to spend their picks on, and no more has who stands before what
    a quest waits for. And at a door where she is to be caught, the try is what counts."""
    from vibqa.play import quest_things

    return worth_it(level, skill, picks, door=True) or any_chance(level, skill, picks) and (
        alignment.no_other_way(session, ref) or quest_things.behind(session, ref) is not None)


def door_worth(session: Any, ref: str | None, level: Any, skill: Any, picks: Any) -> bool:
    return _by_picks(session, ref, level, skill, picks) or opener(session, level) is not None


# --- Spells and scrolls that open locks ---

def _tumblers(strength: float) -> int:
    """REFR_LOCK::NumericValueToEnum, which the game asks of the spell and of the lock. 6: needs its key."""
    return 1 + sum(int(strength) > most for most in STRENGTH)


def strongest(session: Any) -> int:
    """The tumblers of the hardest lock that a spell or scroll of hers opens, 0 when she has none."""
    return max((_tumblers(strength) for strength, _ in struck.spells(session, OPENS)), default=0)


def opener(session: Any, level: Any) -> struck.Spell | None:
    """The spell or scroll that opens a lock of this level: her own first, then the weakest that does."""
    n = TUMBLERS.get(str(level or "").casefold())
    return next((it for strength, it in struck.spells(session, OPENS) if _tumblers(strength) >= n), None
                ) if n else None


def _drowned(session: Any, level: Any) -> str:
    """Of a spell that would open this lock and cannot, for it lies under water: from dry ground the spell
    bursts on the surface (`MagicBallProjectile::Update`). Three plans in a row were to cast it there."""
    n = TUMBLERS.get(str(level or "").casefold(), math.inf)
    it = next((it for strength, it in struck.spells(session, OPENS, ashore=True) if _tumblers(strength) >= n),
              None)
    return f"{it.name} does not work on it: nobody casts at a distance while swimming, and from dry ground " \
           "it bursts on the water. " if it and not opener(session, level) else ""


def called(session: Any, what: str) -> tuple[float, struck.Spell] | None:
    """(strength, what) of the spell or scroll of this name, if it opens locks."""
    what = " ".join(what.casefold().split())
    return next((row for row in struck.spells(session, OPENS) if row[1].name.casefold() == what), None)


def _word(obs: dict[str, Any]) -> str | None:
    """What the game calls the lock at the crosshair."""
    return next((str(line).strip() for line in obs.get("hud") or ()
                 if str(line).strip().casefold() in P.LOCK_PROMPTS), None)


def _before_her(session: Any) -> tuple[str, str] | None:
    """(ref, level) of the locked thing at the crosshair, or of the nearest door whose lock she has seen."""
    from vibqa.play.combat.memory import combat_memory

    obs = session.cur
    if (word := _word(obs)) and (ref := skills._target_ref(obs)):
        return ref, word
    words, shut = door_memory(session).lock_words, combat_memory(session).keyed_doors
    near = sorted((row["dist"], row["ref"]) for row in P.nearby_raw(obs)
                  if row["ref"] in words and row["ref"] in shut and row["dist"] <= IN_REACH)
    return (near[0][1], words[near[0][1]]) if near else None


def cast(session: Any, what: str) -> dict[str, Any]:
    """The `cast` action with the name of such a spell or scroll, at the lock before her."""
    strength, it = called(session, what)
    none = {"steps": 0, "frames": 0}
    if (lock := _before_her(session)) is None:
        return {**none, "outcome": "nothing_here", "hint": (
            f"{it.name} opens a lock, and none is before her. Go to the locked door or chest first.")}
    ref, level = lock
    if _tumblers(strength) < TUMBLERS.get(level.casefold(), math.inf):
        other = opener(session, level)
        return {**none, "outcome": "no_effect", "hint": (
            f"This lock is called \"{level}\", and {it.name} is too weak for it. " + (
                f"{other.name} opens it." if other else "No key for it exists: it takes lockpicks."
                if keyless(session, ref) else "Look for its key, or for another way."))}
    if session.cur.get("crime_warning") and skills._target_ref(session.cur) == ref:
        if not alignment.may_enter_or_pick(session, ref):
            return {**none, "outcome": "refused", "hint": (
                "To open this lock is a crime. Look for its key, or for another way.")}
        if not alignment.in_sight(session, ref) and (who := alignment.watcher(session)):
            return {**none, "outcome": "refused", "hint": (
                f"To open this lock is a crime, and {who} would see it.")}
    return _open_with(session, ref, it)


def _open_with(session: Any, ref: str, it: struck.Spell) -> dict[str, Any]:
    from vibqa.play import quest_uses

    own = P.fmt_id(P.parse_hex_id((session.cur.get("possessions") or {}).get("selected_spell")))
    out = {**quest_uses.throw(session, ref, it), "spell": it.name}
    if out["outcome"] == "cast" and session.cur.get("mode") == 1:
        if skills._target_ref(session.cur) == ref and _word(session.cur):
            out.update(outcome="cast_unconfirmed", hint=f"{it.name} was cast, and the lock is still shut.")
        else:
            _no_prompt_left(session, ref)
    more, ran = quest_uses._in_hand_again(session, own if own != it.form else None)
    return {**out, "steps": out["steps"] + more, "frames": out["frames"] + ran}


def _no_prompt_left(session: Any, ref: str) -> None:
    """It is open. Nothing has to wait for the word of its lock to go."""
    from vibqa.play.combat.memory import combat_memory

    combat_memory(session).keyed_doors.discard(ref)
    door_memory(session).lock_words.pop(ref, None)


def enough(level: Any, skill: Any) -> int | None:
    """The fewest picks with which a door's lock is worth a try."""
    p = chance(level, skill)
    return math.ceil(math.log(1.0 - LIKELY) / math.log(1.0 - p)) if p else None


def says(level: Any, skill: Any, picks: int) -> str:
    p = chance(level, skill) or 0.0
    each = f"one try in {round(1.0 / p)}" if p >= 0.005 else "hardly any try"
    if picks >= NO_END:
        return f"{level} lock at your Security {skill}: {each} opens it, and your Skeleton Key never breaks"
    return (f"{level} lock at your Security {skill}: {each} opens it, each other one breaks a pick. "
            f"You carry {picks}")


def keyless(session: Any, ref: str | None) -> bool:
    """Whether the game data has no key for this lock. Told to look for the key of a closet that has none,
    Mograsha went around it for 25 minutes."""
    return bool(ref and getattr(getattr(session, "names_index", None), "lock_keys", None)) and (
        skills.lock_hint(session, session.cur, ref) is None)


def short_of(session: Any, level: Any, ref: str | None = None) -> str:
    """What she lacks to open a door with this lock. Mograsha tried a spell five times that was too weak for
    it: nothing told her so."""
    if (n := enough(level, skill := security(session))) is None:
        return "Only its key opens it. Look for that or for another way, or leave it."
    weak = next((it.name for strength, it in reversed(struck.spells(session, OPENS))), None)
    return (f"{says(str(level).title(), skill, picks_carried(session))}, and {n} would do. "
            + (f"{weak} is too weak for it. " if weak and not opener(session, level) else "")
            + ("No key for it exists. Look for more lockpicks or for another way, or leave it."
               if keyless(session, ref) else
               "Look for more lockpicks, for its key or for another way, or leave it."))


def picks_carried(session: Any) -> int:
    items = ((getattr(session, "cur", None) or {}).get("possessions") or {}).get("items") or ()
    had = {P.fmt_id(P.parse_hex_id(i.get("id"))): i.get("count") or 0 for i in items}
    return NO_END if had.get(SKELETON_KEY) else had.get(PICK, 0)


def picks_left(session: Any, lock: dict[str, Any]) -> Any:
    """How many tries she has at the open lock. Its menu counts the Skeleton Key as one more lockpick."""
    return NO_END if picks_carried(session) == NO_END else lock.get("picks_left")


def security(session: Any) -> int | None:
    return (leveling.current(session).get("skills") or {}).get("Security")


def is_door(session: Any) -> bool:
    """Whether the open lock is a door's: what was under the crosshair before the menu came."""
    return (getattr(session, "_faced", None) or {}).get("form_type") == DOOR


def auto(menu: dict[str, Any], option: Any) -> bool:
    return menu.get("kind") == "lockpick" and any(
        o.get("i") == option and o.get("label") == "Auto Attempt" for o in menu.get("options") or ())


def chosen(menu: dict[str, Any]) -> dict[str, Any] | None:
    """The option that opens this lock, when her picks and skill, or a spell of hers, will do for a door."""
    lock = menu.get("lock") or {}
    level, skill, picks = lock.get("difficulty"), lock.get("skill_shown"), lock.get("picks_left")
    if not lock.get("opens_with") and (
            type(picks) is not int or not worth_it(level, skill, picks, door=True)):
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
    box: str = ""  # the name of the chest that it lies in, and `ref` is the chest


def load(master: Path, plugins: E.Plugins = None) -> dict[str, tuple[Lying, ...]]:
    """The keys that lie somewhere, loose or in a chest, by the key. What a quest switches on is not counted.
    """
    return _load(*E.active(master, plugins))


@lru_cache(maxsize=2)
def _load(paths: E.Files, state: str) -> dict[str, tuple[Lying, ...]]:
    loose, boxes = set(), {}
    for kind, form, data in E.records(paths, {b"KEYM", b"CONT"}):
        if kind == b"KEYM":
            loose.add(form)
        else:
            boxes[form] = E._zstr(dict(E._subrecords(data)).get(b"FULL", b"")) or "chest"
    keys = {P.fmt_id(key) for key in loose}
    inside = {form: held for form, items in contents._load(paths, state).items()
              if (box := P.parse_hex_id(form)) in boxes and 0 < len(held := items & keys) <= RING and box}
    out: dict[str, tuple[Lying, ...]] = {}
    for base, ref, cell, record in E.standing(paths, loose | {P.parse_hex_id(form) for form in inside}):
        row = dict(E._subrecords(record))
        if b"XESP" not in row and len(row.get(b"DATA", b"")) >= 12:
            at = struct.unpack_from("<3f", row[b"DATA"])
            here = Lying(P.fmt_id(ref), cell or 0, at, boxes.get(base, ""))
            for key in sorted(inside.get(P.fmt_id(base), ()) or (P.fmt_id(base),)):
                out[key] = (*out.get(key, ()), here)
    return out


def lying(session: Any, key: str) -> list[dict[str, Any]]:
    """Where this key lies about for her to take, as rows of a survey: free, and with a way there."""
    known, obs = (getattr(session, "keys_lying", None) or {}).get(key), getattr(session, "cur", None) or {}
    if not known or not obs.get("pos"):
        return []
    ranks = (getattr(session, "saved_stats", None) or {}).get("faction_ranks") or {}
    name, here = session.name_of(None, key), P.fmt_id(P.parse_hex_id(obs["cell_id"]))
    free = [("CONT" if k.box else "KEYM", k.box or name, k.ref, k.cell, k.pos) for k in known
            if session.world.owner_match(k.ref, P.fmt_id(k.cell), ranks) is not False]
    boxes = {k.ref: {"from": k.box} for k in known if k.box}
    return [{**row, "take": name, **boxes.get(row["ref"], {})}
            for row in session.world.spots(free, obs["cell_id"], obs["pos"])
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
        box = f"the {around[0]['from']} {around[0]['ref']} in " if around[0].get("from") else ""
        return f"One lies in {box}{where}: travel with query \"{around[0]['take']}\" goes there and takes it."
    names = sorted({name for name in known.values() if name})
    return f"By the game data {' or '.join(names)} has it." if 0 < len(names) <= 2 else None


def bars_the_way(session: Any, ref: str | None) -> str | None:
    """About a locked door that ended a walk to something else. Veyrala swam to the same gate in Nornal five
    times. Each walk said that "a locked door" was in the way, and it was known which key it takes and in
    which chest that lies, so it was taken for a gate that led elsewhere (vanilla_new_evil_100)."""
    obs = session.cur
    if not ref or not (key := skills.lock_hint(session, obs, ref)):
        return None
    name = session.name_of(ref, None) or "door"
    text = f"The locked {name} ({ref}) is in the way there, so the same walk will end here again. "
    if key["carried"]:
        return f"{text}You carry its key ({key['name']}): go to it and activate it."
    rented = "" if lying(session, key["id"]) else (
        "An inn room opens only after you rent it from the innkeeper.")
    return " ".join(filter(None, (
        f"{text}It takes {key['name']}.", whereabouts(session, obs, key["id"]), rented,
        _by_hand(session, door_memory(session).lock_words.get(ref)))))


def _by_hand(session: Any, level: Any) -> str:
    """What it takes to pick this door's lock instead. Veyrala stood before one with 3 picks where 4 would
    do, and heard only that hers would not."""
    skill = security(session)
    if it := opener(session, level):
        return f"Go to it. {_with(session, it)}"
    if (n := enough(level, skill)) is None or picks_carried(session) >= NO_END:
        return "Most locks can also be picked: go to it and activate it, with enough lockpicks."
    told = says(level, skill, picks_carried(session))
    return f"It can also be picked: {told}. {n} or more are worth a try."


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
        "" if not TUMBLERS.get(str(level).casefold()) else " Try again, or come back with more Security."
        if picks >= NO_END else " Come back with more lockpicks or more Security.")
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


def has_key(session: Any, ref: str) -> bool:
    """Whether she carries the key to this chest or door."""
    return bool((skills.lock_key(session, session.cur, ref) or {}).get("carried"))


def left_shut(session: Any, ref: str, level: Any) -> None:
    _shut(session)[ref] = [str(level or ""), *_means(session), has_key(session, ref)]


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
             or not key and has_key(session, ref)]
    for ref in again:
        del shut[ref]
    return again


def still_shut(session: Any, ref: str | None) -> str | None:
    """Why going there again would change nothing: she has no more picks or skill than last time, and no key.
    rt_life_07 walked up to Falcar's drawers six times within ten seconds (AI-589)."""
    picks, skill, text = world_memory(session).left_locked.get(ref) or (0, 0, None)
    now, then = _means(session), (picks, skill)
    if text is None or now[0] > then[0] or now[1] > then[1] or has_key(session, ref):
        return None
    return text


def spell_for(session: Any, menu: dict[str, Any]) -> struck.Spell | None:
    """What opens the lock of this menu when her picks will not do. A scroll is not spent on a mere chest."""
    _, door, level, skill, picks = _open_lock(session, menu)
    it = opener(session, level)
    return it if it and (door or not it.scroll) and not _do(session, menu) else None


def _open_lock(session: Any, menu: dict[str, Any]) -> tuple[str | None, bool, Any, Any, Any]:
    """(ref, whether it counts as a door, level, skill, picks) of the lock whose menu is open."""
    from vibqa.play import quest_things

    faced, lock = P.fmt_id(P.parse_hex_id((getattr(session, "_faced", None) or {}).get("ref"))), menu.get(
        "lock") or {}
    return (faced, is_door(session) or bool(quest_things.kept_in(session, faced)),
            lock.get("difficulty"), lock.get("skill_shown"), picks_left(session, lock))


def _do(session: Any, menu: dict[str, Any]) -> bool:
    """Whether her picks and her skill will do for the lock whose menu is open."""
    faced, door, level, skill, picks = _open_lock(session, menu)
    return chance(level, skill) is None or type(picks) is not int or (
        _by_picks(session, faced, level, skill, picks) if door else worth_it(level, skill, picks, door=False))


def refusal(session: Any, menu: dict[str, Any]) -> dict[str, Any] | None:
    """AI-314: at Security 7 DeepSeek sent Auto Attempt at Hard locks five times. Every try broke a pick, none
    opened, and it ran out of them. The level, the skill and the picks are read from the game's menu."""
    if _do(session, menu) or spell_for(session, menu):
        return None
    _, door, level, skill, picks = _open_lock(session, menu)
    n = enough(level, skill) if door else None
    return {"outcome": "refused", "steps": 0, "frames": 0, "hint": (
        f"{says(level, skill, picks)}. {'That will hardly do' if door else 'That is not worth it'}. "
        f"{_drowned(session, level)}Close the lock and leave it. Look for its key instead: the owner, or a "
        f"chest or body nearby, may have it. Come back with {f'{n} picks or more' if n else 'more picks'}, "
        "or more Security: every try at a Very Easy or Easy lock trains it.")}


def note(session: Any, target: dict[str, Any] | None) -> str | None:
    """Said at the crosshair, before the lock opens, for one that is not simply opened."""
    if not target or target.get("type") not in ("CONT", "DOOR"):
        return None
    level, skill, picks = target.get("lock_prompt"), security(session), picks_carried(session)
    p, door = chance(level, skill), target["type"] == "DOOR"
    it = opener(session, level)
    it = it if it and (door or not it.scroll) else None
    why, ref = "", target.get("ref")
    if level and target.get("crime_warning") and alignment.unwatched(session, ref):
        return UNWATCHED
    if (door or alignment.in_sight(session, ref)) and level and target.get("crime_warning"):
        if not (reason := alignment.may_enter_or_pick(session, target.get("ref"))):
            return "To pick this lock is a crime. Look for its key, or for another way."
        if alignment.in_sight(session, target.get("ref")):
            how = f"{says(level, skill, picks)}: try with all of them." if any_chance(
                level, skill, picks) else _with(session, it) if it else None
            return how and f"{IN_SIGHT}: {reason}. {how}"
        if not it and (n := enough(level, skill)) and not _by_picks(
                session, target.get("ref"), level, skill, picks):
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
    if not (_by_picks(session, target.get("ref"), level, skill, picks) if door
            else worth_it(level, skill, picks, door=False)):
        if it:
            return f"{why}{says(level, skill, picks)}. That will hardly do. {_with(session, it)}"
        return (f"{says(level, skill, picks)}. "
                f"{_drowned(session, level)}Not worth it: find the key, or leave it.")
    odds = round(100 * opens(level, skill, picks))
    return (f"{why}{says(level, skill, picks)}, enough for a chance of {odds} in 100. Auto Attempt goes on "
            "until it opens.") if door else None


def _with(session: Any, it: struck.Spell) -> str:
    """Without a pick the menu of the lock does not open, so there is no Auto Attempt."""
    return (f"Your {'scroll' if it.scroll else 'spell'} \"{it.name}\" opens it at once: cast with that name "
            f"as item{', or Auto Attempt, which then uses it' if picks_carried(session) else ''}.")


def pick(session: Any, option: int, menu_now: Any) -> dict[str, Any]:
    """Auto Attempt again and again until the lock opens or is no longer worth it, as one decision. Then
    comes the spell or scroll that opens it, if she has one. `menu_now`: reads the menu that is open.

    A miss breaks a pick, so the menu changes. With the Skeleton Key it stays as it was: Veyra had it, took
    each miss for a click that had not landed, and left eight locks after one try (AI-1142)."""
    out: dict[str, Any] = {"outcome": "no_change", "steps": 0, "frames": 0}
    had, tries = picks_carried(session), 0
    missed = {"clicked", "unconfirmed"} if had == NO_END else {"clicked"}
    while tries < MOST_TRIES and _do(session, menu_now()):
        click = skills.menu_select(session, option)
        out = {**click, "steps": out["steps"] + click["steps"], "frames": out["frames"] + click["frames"]}
        tries += 1
        menu = menu_now()
        if click["outcome"] not in missed or not auto(menu, option):
            break
    menu = menu_now()
    still = menu.get("kind") == "lockpick"
    if still and (it := spell_for(session, menu)):
        return {**_instead(session, menu, it, out), "tries": tries,
                "picks_broken": max(0, had - picks_carried(session))}
    # The game itself closes the menu over the last one that breaks. The one that opens a lock stays whole.
    spent = not still and picks_carried(session) == 0
    opened, hint = not still and not spent, None
    if opened and (at := P.fmt_id(P.parse_hex_id((session.cur.get("target") or {}).get("ref")))):
        _no_prompt_left(session, at)
    if spent:
        hint = "It is still shut, and that was your last lockpick. Look for the key or for more picks."
    elif still:
        hint = "It is still shut. Close it and look for the key, or come back later."
    return {**out, "tries": tries, "opened": opened, "picks_broken": max(0, had - picks_carried(session)),
            **({"hint": hint} if hint else {})}


def _instead(session: Any, menu: dict[str, Any], it: struck.Spell, out: dict[str, Any]) -> dict[str, Any]:
    """Close the menu of the lock and cast this at it."""
    ref = _open_lock(session, menu)[0]
    shut = next((o["i"] for o in menu.get("options") or () if o.get("label") == "Close"), None)
    click = skills.menu_select(session, shut) if shut is not None and ref else {
        "outcome": "no_option", "steps": 0, "frames": 0}
    steps, frames = out["steps"] + click["steps"], out["frames"] + click["frames"]
    if click["outcome"] != "clicked":
        return {**click, "steps": steps, "frames": frames, "opened": False}
    done = _open_with(session, ref, it)
    return {**done, "steps": steps + done["steps"], "frames": frames + done["frames"],
            "opened": done["outcome"] == "cast"}
