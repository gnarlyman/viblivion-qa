"""What a door says instead of opening (AI-513).

"You must have the Hunter's Run keys to open this door." The answer was among the notices she had just read,
and onward_try_053 opened the same door fifteen times. One of the two keys lay on a hunter it had killed."""

from __future__ import annotations

import re
import struct
from functools import lru_cache
from pathlib import Path
from typing import Any

from vibqa.play import esm_names as E
from vibqa.play import locks, quest_spots, quest_things
from vibqa.play import protocol as P

USED = {b"DOOR", b"ACTI"}
KINDS = {24: "door", 18: "thing"}  # what can say it, by the form type under the crosshair
BACK = 3  # rows of the record between using it and reading what it says
ACTED = {"attack", "loot", "gather", "ask", "wait_hour", "fast_travel"}  # after these it may answer otherwise


Wants = tuple[tuple[tuple[str, str], ...], ...]  # any one of these, and each is all of (item, name)


def load(master: Path) -> dict[str, Wants]:
    """What a door, a shrine or a lever asks for when it is used, by base ID."""
    stat = master.stat()
    return _load(master, stat.st_size, stat.st_mtime_ns)


@lru_cache(maxsize=2)
def _load(master: Path, size: int, mtime_ns: int) -> dict[str, Wants]:
    buf = memoryview(master.read_bytes())
    scripts: dict[int, list[tuple[str, ...]]] = {}
    goods: dict[str, tuple[str, str]] = {}
    used: dict[int, int] = {}
    for tag, form, record in E.group_records({b"SCPT"} | USED | quest_things.GOODS, buf, 0, len(buf)):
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
    said = session.__dict__.setdefault("_said", {})
    old = said.get(ref) or {}
    bag, lacks = _bag(session), missing(session, target.get("base"))
    times = old.get("times", 0) + 1 if (old.get("text"), old.get("bag")) == (text, bag) else 1
    said[ref] = {"text": text, "bag": bag, "times": times, "turn": len(session.turns), "lacks": lacks}
    return lacks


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
    said = session.__dict__.get("_said", {}).get(ref)
    if not said or said["bag"] != _bag(session) or not said["lacks"] and said["times"] < 2:
        return None
    for row in session.turns[said["turn"]:]:
        action = row.get("action") or {}
        used = ((row.get("before") or {}).get("target") or {}).get("ref")
        if row.get("actor") == "model" and (action.get("type") in ACTED or action.get("type") == "activate"
                                            and P.parse_hex_id(used) != P.parse_hex_id(ref)):
            if not said["lacks"]:
                return None
    return {"outcome": "says_the_same", "steps": 0, "frames": 0, "said": said["text"],
            "hint": said["lacks"] or "It said this each time, and nothing has changed since. Look for what "
                                     "it asks for, or for another way."}
