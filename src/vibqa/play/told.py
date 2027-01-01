"""What a door says instead of opening (AI-513).

"You must have the Hunter's Run keys to open this door." The answer was among the notices she had just read,
and onward_try_053 opened the same door fifteen times. One of the two keys lay on a hunter it had killed."""

from __future__ import annotations

import math
import re
import struct
from functools import lru_cache
from pathlib import Path
from typing import Any, NamedTuple

from vibqa.play import esm_names as E
from vibqa.play import locks, quest_log, quest_spots, quest_things, skills
from vibqa.play import protocol as P
from vibqa.play.state.memory import world_memory
from vibqa.play.ui.memory import ui_memory

USED = {b"DOOR", b"ACTI"}
KINDS = {24: "door", 18: "thing"}  # what can say it, by the form type under the crosshair
BACK = 3  # rows of the record between using it and reading what it says
ACTED = {"attack", "loot", "gather", "ask", "wait_hour", "fast_travel"}  # after these it may answer otherwise
_REFUSAL_WORDS = ("may not exit", "until you have", "cannot leave", "authorized")


Wants = tuple[tuple[tuple[str, str], ...], ...]  # any one of these, and each is all of (item, name)


def load(master: Path, plugins: E.Plugins = None) -> dict[str, Wants]:
    """What a door, a shrine or a lever asks for when it is used, by base ID."""
    return _load(*E.active(master, plugins))


@lru_cache(maxsize=2)
def _load(paths: E.Files, signature: str) -> dict[str, Wants]:
    scripts: dict[int, list[tuple[str, ...]]] = {}
    goods: dict[str, tuple[str, str]] = {}
    used: dict[int, int] = {}
    for tag, form, record in E.records(paths, {b"SCPT"} | USED | quest_things.GOODS):
        row = dict(E._subrecords(record))
        name = E._zstr(row.get(b"EDID", b"")).lower()
        if tag == b"SCPT":
            if asks := wants(E._zstr(row.get(b"SCTX", b""))):
                scripts[form] = asks
        elif tag in USED:
            if len(script := row.get(b"SCRI", b"")) == 4:
                used[form] = struct.unpack("<I", script)[0]
        elif label := E._zstr(row.get(b"FULL", b"")).strip():
            goods[name] = P.fmt_id(form), label
    return {P.fmt_id(form): asks for form, script in used.items()
            if (asks := tuple(tuple(goods[i] for i in every) for every in scripts.get(script, ())
                              if all(i in goods for i in every)))}


def wants(script: str) -> list[tuple[str, ...]]:
    """The items she must have when she uses it, by their names in the script. What one line asks for has to
    be there together. Another line is another way: a shrine takes a bear's pelt or a wolf's."""
    found, using = [], False
    for line in quest_spots._lines(script):
        if line.startswith("begin"):
            using = bool(re.match(r"begin\s+onactivate\b", line))
        elif using and (match := quest_spots._IF.match(line)):
            names = [name for name, op, n in quest_things._HAS.findall(match[2]) if (op, n) != ("==", "0")]
            found += [(name,) for name in names] if "||" in match[2] else [tuple(names)] if names else []
    return [every for every in dict.fromkeys(found) if not any(set(few) < set(every) for few in found)]


_CARRIES = re.compile(r"player\s*\.\s*(getitemcount|getequipped)\s+\"?(\w+)\"?\s*(==|>=|>)\s*(\d+)")
_OPENS = re.compile(r"activate(?:\s+player)?")
_WHO = re.compile(r"(?:isactionref\s+|getactionref\s*==\s*)(\w+)")
_TURNS_ON = re.compile(r"set\s+(\w+)\s+to\s+1")


def seals(script: str) -> list[tuple[str, ...]]:
    """The things without which this door never opens for her, by their names in the script (AI-697). Each row
    is one way to open it. Empty when it opens without any, or when nothing here says that it opens."""
    ways: list[tuple[list[list[str]], str]] = []  # what has to be so, and the variable that it turns on
    stack: list[list[str]] = []  # of every `if` the branches so far, the last is the one we are in
    for line in quest_spots._lines(script):
        if line.startswith("begin"):
            stack = []
        elif match := quest_spots._IF.match(line):
            if match[1] == "if":
                stack.append([match[2]])
            elif stack:
                stack[-1].append(match[2])
        elif line.startswith("endif"):
            stack = stack[:-1]
        elif line.startswith("else") and stack:
            stack[-1].append("")
        elif _OPENS.fullmatch(line) or (_TURNS_ON.fullmatch(line)):
            sets = _TURNS_ON.fullmatch(line)
            ways.append(([list(branch) for branch in stack], sets[1] if sets else ""))

    def needs(branches: list[list[str]], deep: bool = True) -> tuple[str, ...] | None:
        """None: this is not for her."""
        out: list[str] = []
        for *before, now in branches:
            who = _WHO.findall(now)
            if who and "player" not in who or any(
                    _WHO.findall(b) == ["player"] and "&&" not in b for b in before):
                return None
            if "||" not in now:
                out += [name for _, name, op, n in _CARRIES.findall(now) if (op, n) != ("==", "0")]
                for on in re.findall(r"(\w+)\s*==\s*1\b", now) if deep else ():
                    rows = [needs(b, deep=False) for b, name in ways if name == on]
                    out += rows[0] if len(rows) == 1 and rows[0] else ()
            out += [name for b in before if "&&" not in b and "||" not in b
                    for _, name, op, n in _CARRIES.findall(b) if (op, n) == ("==", "0")]
        return tuple(dict.fromkeys(out))

    found = [row for branches, on in ways if not on and (row := needs(branches)) is not None]
    return list(dict.fromkeys(found)) if all(found) else []


_STAGES = re.compile(r"getstage(?:done)?\s+\"?(\w+)")
_LETS_HER = re.compile(r"activate(\s+player(ref)?)?(\s+1)?|player\.moveto\b.*|moveto\s+player\b.*")
_IT_IS = re.compile(r"(?:isactionref|getactionref\s*==)\s*(\w+)\s*(?:==\s*([01]))?")


def on_use(script: str) -> tuple[str, ...]:
    """The lines that run when this is used."""
    found, using = [], False
    for line in quest_spots._lines(script):
        if line.startswith("begin"):
            using = bool(re.match(r"begin\s+onactivate\b", line))
        elif re.match(r"end\b", line):
            using = False
        elif using and line:
            found.append(line)
    return tuple(found)


def _parts(text: str, sign: str) -> list[str]:
    """The text cut at this sign, but not inside brackets."""
    out, deep, start = [], 0, 0
    for i, char in enumerate(text):
        deep += (char == "(") - (char == ")")
        if not deep and text.startswith(sign, i):
            out.append(text[start:i])
            start = i + len(sign)
    return [*out, text[start:]]


def _so(text: str, stages: dict[str, int], done: dict[str, frozenset[int]]) -> bool | None:
    """Whether this is so when she uses the door. None when that depends on more than the stages."""
    text = text.strip()
    for sign, wins in (("||", True), ("&&", False)):
        if len(parts := _parts(text, sign)) > 1:
            said = [_so(part, stages, done) for part in parts]
            return wins if wins in said else None if None in said else not wins
    if text.startswith("(") and text.endswith(")") and ("&&" in text or "||" in text):
        return _so(text[1:-1], stages, done)
    text = " ".join(re.sub(r"[()]", " ", text).split())
    if match := _IT_IS.fullmatch(text):
        return (match[1] in ("player", "playerref")) == (match[2] != "0")
    if (match := quest_spots._STAGE.fullmatch(text)) and match[1] in stages:
        return quest_spots.holds(((match[2], int(match[3])),), math.inf, stages[match[1]])
    if (match := quest_spots._DONE.fullmatch(text)) and match[1] in done:
        return (int(match[2]) in done[match[1]]) == (match[3] == "1")
    return None


def lets_her(lines: tuple[str, ...], stages: dict[str, int], done: dict[str, frozenset[int]]) -> bool:
    """Whether using this can open it for her with the quests where they stand. What hangs on anything else
    is taken to be so."""
    stack: list[tuple[bool | None, bool | None]] = []  # (a branch before this one was taken, this one is)
    for line in lines:
        if match := quest_spots._IF.match(line):
            met = _so(match[2], stages, done)
            if match[1] == "if":
                stack.append((False, met))
                continue
            if not stack:
                continue
            before = _either(*stack.pop())
            stack.append((before, False if before else None if met and before is None else met))
        elif line.startswith("endif"):
            stack = stack[:-1]
        elif line.startswith("else") and stack:
            before = _either(*stack.pop())
            stack.append((before, None if before is None else not before))
        elif any(now is False for _, now in stack):
            continue
        elif _LETS_HER.fullmatch(line) or line.startswith("messagebox") and line.count('"') > 2:
            return True  # or it asks her something, and goes by the answer
        elif line == "return" and all(now for _, now in stack):
            return False
    return False


def _either(a: bool | None, b: bool | None) -> bool | None:
    return True if a or b else None if None in (a, b) else False


class Hold(NamedTuple):
    """A door that a quest keeps shut for some of its stages."""
    use: tuple[str, ...]
    quests: tuple[tuple[str, int, str], ...]  # (its name in the script, form, title)


Sealed = tuple[tuple[tuple[str, str, bool], ...], ...]  # like Wants, and whether she has to wear it


def load_seals(master: Path, plugins: E.Plugins = None) -> dict[str, Sealed]:
    """Every door that never opens for her without a thing, by its own ID."""
    return _load_doors(*E.active(master, plugins))[0]


def load_holds(master: Path, plugins: E.Plugins = None) -> dict[str, Hold]:
    """Every door to another place that opens or not by where a quest stands, by its own ID."""
    return _load_doors(*E.active(master, plugins))[1]


def load_latches(master: Path, plugins: E.Plugins = None) -> frozenset[str]:
    """Every door to another place that its own script locks and unlocks when it is used, by its own ID."""
    return _load_doors(*E.active(master, plugins))[2]


def latch(lines: tuple[str, ...]) -> bool:
    """Whether using this can lock it as well as unlock it: then its lock tells only what it said last."""
    return any(re.match(r"lock\b", line) for line in lines) and "unlock" in lines


def opens_by_use(session: Any, ref: str) -> bool:
    """Whether to use this door whatever its lock says. The Arena locks the way out when somebody tries it
    before the end of the match, and unlocks it at the next try after it. batch1_knight_217 had won, and was
    told that every way out was locked (AI-1180). In a fight it is no way out."""
    return ref in (getattr(session, "door_latches", None) or ()) and not skills._hostiles(
        getattr(session, "cur", None) or {}, 1500.0) and ref not in shut_doors(session)


def as_it_opens(target: dict[str, Any]) -> dict[str, Any]:
    """Such a door as she is told of it. The word for its lock and the mark of a crime both come from the lock
    that goes when she uses it."""
    row = {key: value for key, value in target.items() if key not in ("lock_prompt", "lock_note")}
    return {**row, **({"crime_warning": False} if "crime_warning" in row else {}),
            "opens": "It may open when you activate it, whatever its lock says. If not, it says why."}


@lru_cache(maxsize=2)
def _load_doors(paths: E.Files, signature: str) -> tuple[
        dict[str, Sealed], dict[str, Hold], frozenset[str]]:
    scripts: dict[int, tuple[list[tuple[str, ...]], set[str]]] = {}
    goods: dict[str, tuple[str, str]] = {}
    doors: dict[int, int] = {}
    staged: dict[int, tuple[str, ...]] = {}
    latches: set[int] = set()
    quests: dict[str, tuple[int, str]] = {}
    for tag, form, record in E.records(paths, {b"SCPT", b"DOOR", b"QUST"} | quest_things.GOODS):
        row = dict(E._subrecords(record))
        if tag == b"QUST":
            quests[E._zstr(row.get(b"EDID", b"")).lower()] = form, E._zstr(row.get(b"FULL", b"")).strip()
        elif tag == b"SCPT":
            text = E._zstr(row.get(b"SCTX", b""))
            if _STAGES.search("\n".join(use := on_use(text))):
                staged[form] = use
            if latch(use):
                latches.add(form)
            if ways := seals(text):
                scripts[form] = ways, {name for how, name, _, _ in _CARRIES.findall(text.lower())
                                       if how == "getequipped"}
        elif tag == b"DOOR":
            if len(script := row.get(b"SCRI", b"")) == 4:
                doors[form] = struct.unpack("<I", script)[0]
        elif label := E._zstr(row.get(b"FULL", b"")).strip():
            goods[E._zstr(row.get(b"EDID", b"")).lower()] = P.fmt_id(form), label
    asks: dict[int, Sealed] = {}
    for form, script in doors.items():
        ways, worn = scripts.get(script, ([], set()))
        if ways and all(name in goods for way in ways for name in way):
            asks[form] = tuple(tuple((*goods[name], name in worn) for name in way) for way in ways)
    holds = {form: Hold(use, tuple((name, *quests[name]) for name in dict.fromkeys(
        _STAGES.findall("\n".join(use))) if name in quests))
        for form, script in doors.items() if (use := staged.get(script))}
    latched = {form for form, script in doors.items() if script in latches}
    seals_of, holds_of, latches_of = {}, {}, set()
    for form, ref, _, record in E.standing(paths, asks.keys() | holds.keys() | latched):
        if form in asks:
            seals_of[P.fmt_id(ref)] = asks[form]
        if form in holds.keys() | latched and any(tag == b"XTEL" for tag, _ in E._subrecords(record)):
            if form in holds:
                holds_of[P.fmt_id(ref)] = holds[form]
            if form in latched:
                latches_of.add(P.fmt_id(ref))
    return seals_of, holds_of, frozenset(latches_of)


def held(session: Any) -> dict[str, str]:
    """The doors that a quest keeps shut as it stands now. The one from the bailey of Vitharn to Ebrocca opens
    only when the ghosts are at rest. batch1_neutral_165 was sent through it twice, to a furnace far off and
    to ghosts that wait outside the walls for their next fight."""
    holds = getattr(session, "door_holds", None) or {}
    if not holds:
        return {}
    at, been = quest_log.stages_now(session), quest_log.progress_now(session)
    key = tuple(sorted(at.items())), tuple(sorted((form, row[0]) for form, row in been.items()))
    kept = world_memory(session).held_doors
    if key in kept:
        return kept[key]
    out = {}
    for ref, hold in holds.items():
        done = {name: been[form][0] for name, form, _ in hold.quests if form in been}
        # Not every stage has an entry in the journal.
        stages = {name: max(at[form], *done.get(name, ())) for name, form, _ in hold.quests if form in at}
        if (stages or done) and not lets_her(hold.use, stages, done):
            title = next((title for name, _, title in hold.quests if name in stages or name in done), "")
            out[ref] = "by a door that does not open " + (
                f'as the quest "{title}" stands now' if title else "yet")
    kept.clear()
    kept[key] = out
    return out


def shut(session: Any) -> dict[str, str]:
    """The doors that will not open for her now, each with what it takes. rt_life_41 went for the
    Forbidden Grotto without the Bands of the Chosen, was held up at its smooth door with two Daedra behind
    her, and died there."""
    return (
        held(session)
        | {ref: " or ".join(_takes(session, way) for way in lacks)
           for ref, lacks in _sealed(session).items()}
        | {ref: f'by a door that refused to open ("{text}")'
           for ref, text in refused_doors(session).items()}
    )


def shut_doors(session: Any) -> set[str]:
    """Which doors those are, without the words: a search for a way asks for that only."""
    return held(session).keys() | _sealed(session).keys() | refused_doors(session).keys()


def _sealed(session: Any) -> dict[str, list[list[tuple[str, str, bool]]]]:
    """The doors that ask for things she does not have, with what is missing for each way to open them."""
    asks = getattr(session, "door_seals", None) or {}
    obs = getattr(session, "cur", None) or {}
    if not asks or not (obs.get("possessions") or {}).get("items"):
        return {}
    bag = _bag(session)
    lacks = {ref: [[row for row in way if row[0] not in bag] for way in ways] for ref, ways in asks.items()}
    return {ref: ways for ref, ways in lacks.items() if all(ways)}


def _takes(session: Any, way: list[tuple[str, str, bool]]) -> str:
    text = []
    for form, name, wear in way:
        where = locks.whereabouts(session, session.cur, form) or ""
        if " or " in where:  # one of two: a guess
            where = ""
        text.append(f"by a door that opens only {'while you wear' if wear else 'with'} the {name}. "
                    + f"You do not have it. {where}".strip().rstrip("."))
    return ", and ".join(text)


def put_on_for_it(session: Any) -> list[str]:
    """Put on what the door before her asks for, when she carries it (AI-700). rt_life_43 had the Bands of
    the Chosen, its plan said to wear them, and no step for that was there. It walked to and fro for 110
    seconds until it found them in its pack."""
    from vibqa.play import loot  # it imports this module's callers

    obs = getattr(session, "cur", None) or {}
    target = obs.get("target") or {}
    ref = P.fmt_id(P.parse_hex_id(target.get("ref"))) if target.get("ref") else None
    ways = (getattr(session, "door_seals", None) or {}).get(ref, ())
    items = (obs.get("possessions") or {}).get("items") or ()
    if obs.get("mode") != 1 or not ways or not items:
        return []
    bag, worn = _bag(session), {P.fmt_id(P.parse_hex_id(i.get("id"))) for i in items if i.get("equipped")}
    lacks = [[name for form, name, wear in way if wear and form not in worn]
             for way in ways if all(form in bag for form, _, _ in way)]
    names = min(lacks, key=len, default=[])
    return loot._Search(session).wear(names, blunt=True) if names else []


def on_the_way(session: Any, hit: dict[str, Any]) -> str | None:
    """What shuts her off from this place: a door on the way to it that will not open for her."""
    way = tuple(hit.get("_by_doors") or ())  # each door, and the one that it leads to
    doors = [hit.get("ref") if hit.get("type") == "DOOR" else None, *way]
    closed = shut(session) if any(doors) else {}
    # A quest can hold a door from one side only.
    beyond = held(session).keys() & set(way[1::2]) - {*way[::2], doors[0]}
    return next((closed[ref] for ref in doors if ref in closed and ref not in beyond), None)


def _bag(session: Any) -> frozenset[str | None]:
    items = ((session.cur or {}).get("possessions") or {}).get("items") or ()
    return frozenset(P.fmt_id(P.parse_hex_id(i.get("id"))) for i in items if (i.get("count") or 0) > 0)


def note(session: Any, text: str) -> str | None:
    """Remember that the door she just used said this. Returns what is missing, and who has it."""
    rows = [r for r in (getattr(session, "turns", None) or ())[-BACK:]
            if r.get("actor") == "model" and (r.get("action") or {}).get("type") == "activate"]
    target = ((rows[-1].get("before") or {}).get("target") or {}) if rows else {}
    ref = P.fmt_id(P.parse_hex_id(target.get("ref"))) if target.get("form_type") in KINDS else None
    if not ref:
        return None
    said = world_memory(session).said
    if skills.key_held(session, rows[-1]["before"], ref):
        # "Door opened with Vitharn Armory Key." Twice the ghost inside threw Veyra out and locked the door
        # again. The same words for the third time then passed for a refusal.
        said.pop(ref, None)
        return None
    old = said.get(ref) or {}
    bag, lacks, day = _bag(session), missing(session, target.get("base")), _day(session, text)
    times = old.get("times", 0) + 1 if (old.get("text"), old.get("bag")) == (text, bag) else 1
    cell = (getattr(session, "cur", None) or {}).get("cell_id")
    moves = getattr(getattr(session, "quest_updates", None), "moves", 0)
    said[ref] = {
        "text": text,
        "bag": bag,
        "times": times,
        "use": rows[-1],
        "lacks": lacks,
        "day": day,
        "cell": cell,
        "moves": moves,
        "acted_n": _acted_count(session),
    }
    return lacks or day


def _acted_count(session: Any) -> int:
    seen = ui_memory(session).unsaved.get("told_acted_n")
    if isinstance(seen, int):
        return seen
    return sum(
        1 for row in (getattr(session, "turns", None) or ())
        if row.get("actor") == "model" and (row.get("action") or {}).get("type") in ACTED
    )


def _refusal_active(session: Any, ref: str, row: dict[str, Any]) -> bool:
    if not row or not row.get("text") or row.get("bag") != _bag(session):
        return False
    cur_cell = (getattr(session, "cur", None) or {}).get("cell_id")
    if row.get("cell") and cur_cell and row["cell"] != cur_cell:
        return False
    moves_now = getattr(getattr(session, "quest_updates", None), "moves", 0)
    if "moves" in row and row["moves"] != moves_now:
        return False
    turns = getattr(session, "turns", None) or ()
    use = row.get("use")
    if use in turns:
        return not _acted_since(session, use, ref)
    return False


def refused_doors(session: Any) -> dict[str, str]:
    """Active refused doors (immediate for latched doors or exit/match refusals, or repeated refusals)."""
    said = world_memory(session).said
    if not said:
        return {}
    latches = getattr(session, "door_latches", None) or ()
    out: dict[str, str] = {}
    for ref, row in said.items():
        if not isinstance(row, dict) or not _refusal_active(session, ref, row):
            continue
        text = str(row.get("text") or "").strip()
        if not text:
            continue
        low = text.casefold()
        if (
            ref in latches
            or any(word in low for word in _REFUSAL_WORDS)
            or row.get("times", 0) >= 2
            or row.get("lacks")
        ):
            out[ref] = text
    return out


def _day(session: Any, text: str) -> str | None:
    """The hours of whoever it speaks of. "It appears that Agarmir is home, and the door is barred": Elara
    waited for him until noon, and he goes out at another hour."""
    from vibqa.play import vision  # it imports this module

    for name in dict.fromkeys(re.findall(r"[A-Z][\w'-]+(?: [A-Z][\w'-]+)*", text)):
        if day := vision.day_of(session, name):
            return f"{name}: {'; '.join(day['where'] or ())}. {day['hint']}"
    return None


def missing(session: Any, base: Any) -> str | None:
    """What it asks for that she does not have, and who has it by the game data."""
    asks = getattr(session, "door_asks", None) or {}
    ways, bag = asks.get(P.fmt_id(P.parse_hex_id(base)) if base else None, ()), _bag(session)
    lacks = [[item for item in every if item[0] not in bag] for every in ways]
    if not lacks or not all(lacks):
        return None
    if len(lacks) > 1:
        return "It takes one of these, and you have none: " + "; ".join(
            " and ".join(name for _, name in every) for every in lacks) + "."
    return " ".join(
        f"You do not have the {name}. {locks.whereabouts(session, session.cur, form) or ''}".strip()
        for form, name in lacks[0])


def refusal(session: Any) -> dict[str, Any] | None:
    """The same door, with the same things in her bag and nothing done since: it says the same again."""
    target = (getattr(session, "cur", None) or {}).get("target") or {}
    ref = P.fmt_id(P.parse_hex_id(target.get("ref"))) if target.get("ref") else None
    said = world_memory(session).said.get(ref)
    if not said or not ref or ref not in refused_doors(session):
        return None
    return {"outcome": "says_the_same", "steps": 0, "frames": 0, "said": said["text"],
            "hint": said["lacks"] or said["day"] or (
                "It said this each time, and nothing has changed since. Look for what it asks for, or for "
                "another way.")}


def _acted_since(session: Any, use: dict[str, Any], ref: str | None) -> bool:
    """Whether she has done something since that use of the door after which it may answer otherwise. Only the
    last records are at hand. When that use is no longer among them, much has happened since."""
    for row in reversed(session.turns):
        if row is use:
            return False
        action = row.get("action") or {}
        other = ((row.get("before") or {}).get("target") or {}).get("ref")
        if row.get("actor") == "model" and (action.get("type") in ACTED or action.get("type") == "activate"
                                            and P.parse_hex_id(other) != P.parse_hex_id(ref)):
            return True
    return True
