"""What she has set out for, kept until it is done (AI-463).

shara_after_057 and onward_try_040 both heard at Azura's shrine that Azura wants Glow Dust at dawn or dusk.
Both set out for it, were held up by a talk or a fight, and stood at the shrine again without it. The driver
sees its last eight decisions and a note, and the note says what the next step should show. So an errand has
a line of its own in the reply. It comes back with every observation and is saved with the game.

Then shara_after_058 went to The Main Ingredient for Glow Dust. The trade inside `ask` bought practice food,
said nothing of the Glow Dust on the shelf, 71 gold, and she was at the shrine again without it. So the things
an errand names count for the harness as well: bought, taken when found, and neither sold nor brewed (AI-466).
"""

from __future__ import annotations

import re
from typing import Any

from vibqa.play import protocol as P

MOST_WORDS = 50
OLD = 40  # decisions after which she is asked whether it still holds
OVER = {"done", "none", "finished", "given up", "nothing"}
_WORD = re.compile(r"[^\W_]+(?:['\u2019-][^\W_]+)*")
_CLAUSE = re.compile(r"[.;:,!?]|\b(?:and|then|but)\b", re.IGNORECASE)
_SELL = re.compile(r"(?<!not )(?<!never )(?<!n't )\b(?:sell|sold|selling)\b", re.IGNORECASE)
_BREW = re.compile(r"\b(?:brew|brews|brewing|potions?|alchemy)\b", re.IGNORECASE)
_COUNTS = {w: n for n, w in enumerate("two three four five six seven eight nine ten".split(), 2)}
MOST_OF_IT = 20
SHORTEST = 4  # letters. "Ale" and "Oar" are words of a sentence more often than things


def _state(session: Any) -> dict[str, Any]:
    """Saved with the storage state, so it outlives a session and a reload."""
    state = getattr(session, "_stash", None)
    return state if isinstance(state, dict) else session.__dict__


def take(session: Any, said: Any) -> str | None:
    """One accepted reply. A new errand replaces the old one, "done" ends it, and nothing said keeps it."""
    state = _state(session)
    text = " ".join(said.split()[:MOST_WORDS]) if isinstance(said, str) else ""
    kept = state.get("errand")
    if text.casefold().strip(" .\"'") in OVER:
        return "done" if state.pop("errand", None) else None
    if text and text != (kept or {}).get("text"):
        state["errand"] = {"text": text, "decisions": 0}
        return text
    if kept:
        kept["decisions"] += 1
    return None


def view(session: Any) -> dict[str, Any] | None:
    """For the observation."""
    if not (kept := _state(session).get("errand")):
        return None
    out = {"errand": kept["text"], "decisions_since": kept["decisions"]}
    if kept["decisions"] >= OLD:
        out["hint"] = "Go on with it now, write it anew if something changed, or send \"done\" to drop it."
    return out


def _plain(text: str) -> str:
    return " ".join(w.casefold().replace("\u2019", "'") for w in _WORD.findall(text))


def _index(session: Any) -> dict[str, str]:
    """Plain spelling to the game's name of everything that can be carried."""
    names = getattr(session, "goods_names", None) or ()
    kept = session.__dict__.get("_errand_index")
    if kept is None or kept[0] != len(names):
        kept = len(names), {key: n for n in names if len(key := _plain(n)) >= SHORTEST}
        session.__dict__["_errand_index"] = kept
    return kept[1]


def things(session: Any) -> dict[str, int]:
    """Name to how many, for what the errand is about. Things it means to sell are left out.

    One word counts only with a capital, as the game writes it: "a letter" is no Letter."""
    text = (_state(session).get("errand") or {}).get("text") or ""
    out = {seek["name"]: 1} if (seek := _state(session).get("seek")) else {}
    for name, number, start, end in _named(session, text):
        before = [m.end() for m in _CLAUSE.finditer(text, 0, start)]
        after = _CLAUSE.search(text, end)
        if not _SELL.search(text[before[-1] if before else 0:after.start() if after else len(text)]):
            out[name] = min(MOST_OF_IT, int(number) if number.isdecimal() and int(number)
                            else _COUNTS.get(number, 1))
    return out


def _named(session: Any, text: str, small: bool = False) -> list[tuple[str, str, int, int]]:
    """Each thing the text names: its name, the word before it, and where. `small`: one word counts without a
    capital too."""
    index, out = _index(session) if text else {}, []
    words, at = list(_WORD.finditer(text)), 0
    most = max((len(k.split()) for k in index), default=0)
    while at < len(words):
        for size in range(min(most, len(words) - at), 0, -1):
            start, end = words[at].start(), words[at + size - 1].end()
            said = _plain(text[start:end])
            name = index.get(said) or (index.get(said[:-1]) if said.endswith("s") else None)
            if name is None or size == 1 and not (small or text[start].isupper()):
                continue
            out.append((name, words[at - 1].group().casefold() if at else "", start, end))
            at += size - 1
            break
        at += 1
    return out


def seek(session: Any, name: str) -> None:
    """She has set out to a merchant for this thing. It counts like one her errand names, until she has it."""
    if (_state(session).get("seek") or {}).get("name") != name:
        _state(session)["seek"] = {"name": name}


def _held(session: Any) -> dict[str, int]:
    out: dict[str, int] = {}
    for item in ((getattr(session, "cur", None) or {}).get("possessions") or {}).get("items") or ():
        name, count = session.name_of(None, P.fmt_id(P.parse_hex_id(item.get("id")))), item.get("count")
        if name and type(count) is int:
            out[name] = out.get(name, 0) + count
    return out


def in_the_pack(session: Any, text: str) -> dict[str, Any] | None:
    """Which of the things a journal entry names she carries. shara_after_059 read that Sheogorath wants a
    lesser soul gem, a head of lettuce and some yarn, and asked for her pack three times (AI-474). In all
    2,338 texts of the journal the words without a capital that count here are 23, and they are things."""
    names = list(dict.fromkeys(name for name, *_ in _named(session, text, small=True)))
    pack = (getattr(session, "cur", None) or {}).get("possessions") or {}
    if not names or not pack.get("items_complete"):
        return None
    held = _held(session)
    return {"you_carry": {n: held[n] for n in names if held.get(n)},
            "not_in_your_pack": [n for n in names if not held.get(n)]}


def short(session: Any) -> dict[str, int]:
    """Name to how many are still to get. What she has had once is not fetched again: it was handed over."""
    if not (wants := things(session)):
        return {}
    held, state = _held(session), _state(session)
    got = (state.get("errand") or {}).setdefault("got", [])
    got += [name for name, n in wants.items() if held.get(name, 0) >= n and name not in got]
    if (state.get("seek") or {}).get("name") in got:
        del state["seek"]
    return {name: n - held.get(name, 0) for name, n in wants.items() if name not in got}


def saved(session: Any) -> dict[str, int]:
    """Name to how many the mortar leaves alone. An errand to brew something keeps nothing from it."""
    text = (_state(session).get("errand") or {}).get("text") or ""
    return {} if _BREW.search(text) else things(session)


def asked(session: Any) -> dict[str, list[str]]:
    """Merchant to the things looked for in vain on their shelves. It ends with the errand."""
    kept = _state(session).get("errand") or _state(session).get("seek")
    return kept.setdefault("shops", {}) if kept else {}
