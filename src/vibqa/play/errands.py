"""What she has set out for, kept until it is done (AI-463).

shara_after_057 and onward_try_040 both heard at Azura's shrine that Azura wants Glow Dust at dawn or dusk.
Both set out for it, were held up by a talk or a fight, and stood at the shrine again without it. The driver
sees its last eight decisions and a note, and the note says what the next step should show. So an errand has
a line of its own in the reply. It comes back with every observation and is saved with the game.

Then shara_after_058 went to The Main Ingredient for Glow Dust. The trade inside `ask` bought practice food,
said nothing of the Glow Dust on the shelf, 71 gold, and she was at the shrine again without it. So the things
an errand names count for the harness as well: bought, taken when found, and neither sold nor brewed (AI-466).

So does what an open quest asks her to bring (AI-474). shara_after_059 went to a shop in Leyawiin for the
yarn Sheogorath wants. She had written no errand, the merchant told her of another quest, and the yarn was
forgotten.
"""

from __future__ import annotations

import re
from typing import Any

from vibqa.play import protocol as P
from vibqa.play import quest_targets
from vibqa.play.ui.memory import ledger, ui_memory

MOST_WORDS = 50
OLD = 40  # decisions after which she is asked whether it still holds
OVER = {"done", "none", "finished", "given up", "nothing"}
_WORD = re.compile(r"[^\W_]+(?:['\u2019-][^\W_]+)*")
_CLAUSE = re.compile(r"[.;:,!?]|\b(?:and|then|but)\b", re.IGNORECASE)
_SELL = re.compile(r"(?<!not )(?<!never )(?<!n't )\b(?:sell|sold|selling)\b", re.IGNORECASE)
_BREW = re.compile(r"\b(?:brew|brews|brewing|potions?|alchemy)\b", re.IGNORECASE)
_COUNTS = {w: n for n, w in enumerate("two three four five six seven eight nine ten".split(), 2)}
_COUNTS |= {"twelve": 12, "twenty": 20}
_MANY = re.compile(rf"\b(\d+|{'|'.join(_COUNTS)})\s+(?:(?:[a-z]+\s+)?of\s+|[a-z]+\s+)?$", re.IGNORECASE)
_SENTENCE = re.compile(r"[.!?]+(?:\s|$)|[\[\]]")
# "Faelian has squandered his fortune away on skooma" asks for none.
_ASKS = re.compile(r"\b(?:need(?:s|ed)?|bring(?:ing)?|offering|collect|gather|acquire|obtain|get|find|"
                   r"retrieve|return|deliver|leave|give|buy|purchase|fetch)\b", re.IGNORECASE)
MOST_OF_IT = 20
SHORTEST = 4  # letters. "Ale" and "Oar" are words of a sentence more often than things
TEXTS = 500  # remembered: what each of them names
_TOWN_CHORE_ERRAND = re.compile(
    r"\b(?:practice\s+(?:weapon|dagger|blade|sword)|weak\s+weapon|iron\s+dagger|"
    r"stash\s+withdraw|withdraw\s+from\s+stash|fighters\s+guild\s+tower|"
    r"buy\s+(?:\d+\s+)?(?:repair\s+)?hammers?|sell\s+(?:spare|loot|unused)|"
    r"sleep\s+(?:to\s+)?level\s+up|train\s+restoration)\b",
    re.IGNORECASE,
)


def _active_expedition(state: dict[str, Any]) -> dict[str, Any] | None:
    exp = state.get("expedition")
    return exp if isinstance(exp, dict) and str(exp.get("quest") or "").strip() else None


def _clobbers_expedition(session: Any, text: str, exp: dict[str, Any]) -> bool:
    quest = str(exp.get("quest") or "").strip()
    if _TOWN_CHORE_ERRAND.search(text):
        return True
    try:
        from vibqa.play import quest_log

        open_titles = list(quest_log.current(session))
    except Exception:
        open_titles = []
    low = text.casefold()
    if quest.casefold() not in low and any(
        title.casefold() != quest.casefold() and title.casefold() in low
        for title in open_titles
    ):
        return True
    return False


def protect_expedition(session: Any, *, active: bool) -> None:
    """Pin or release the active expedition's errand backup in `ledger(session)`."""
    state = ledger(session)
    if active:
        if (kept := state.get("errand")) and "expedition_errand" not in state:
            state["expedition_errand"] = dict(kept)
    else:
        saved = state.pop("expedition_errand", None)
        if state.get("errand") is None and isinstance(saved, dict) and saved.get("text"):
            state["errand"] = dict(saved)


def take(session: Any, said: Any) -> str | None:
    """One accepted reply. A new errand replaces the old one, "done" ends it, and nothing said keeps it."""
    state = ledger(session)
    text = " ".join(said.split()[:MOST_WORDS]) if isinstance(said, str) else ""
    kept = state.get("errand")
    exp = _active_expedition(state)
    if exp is not None and kept and "expedition_errand" not in state and not _clobbers_expedition(
        session, str(kept.get("text") or ""), exp
    ):
        state["expedition_errand"] = dict(kept)
    if text.casefold().strip(" .\"'") in OVER:
        if exp is not None:
            saved = state.get("expedition_errand")
            if isinstance(saved, dict) and saved.get("text"):
                state["errand"] = dict(saved)
            return None
        state.pop("expedition_errand", None)
        return "done" if state.pop("errand", None) else None
    if text and text != (kept or {}).get("text"):
        if exp is not None and _clobbers_expedition(session, text, exp):
            if kept:
                kept["decisions"] += 1
            return None
        state["errand"] = {"text": text, "decisions": 0}
        if exp is not None:
            state["expedition_errand"] = dict(state["errand"])
        return text
    if kept:
        kept["decisions"] += 1
    return None


def view(session: Any) -> dict[str, Any] | None:
    """For the observation."""
    if not (kept := ledger(session).get("errand")):
        return None
    out = {"errand": kept["text"], "decisions_since": kept["decisions"]}
    if kept["decisions"] >= OLD:
        out["hint"] = "Go on with it now, write it anew if something changed, or send \"done\" to drop it."
    if done := quest_targets.done_with(session, kept["text"]):
        # "Seek Chorrol's aid" outlived a life. rt_shara_57 set out for the Countess, who had promised her men
        # long ago, though the goal beside it named the three who had not (AI-734).
        out["hint"] = "Out of date: " + "; ".join(
            f'{name} has given all that "{title}" wants of them' for name, title in done) + ". Write it anew."
    return out


def _plain(text: str) -> str:
    return " ".join(w.casefold().replace("\u2019", "'") for w in _WORD.findall(text))


def _index(session: Any) -> dict[str, str]:
    """Plain spelling to the game's name of everything that can be carried."""
    names = getattr(session, "goods_names", None) or ()
    kept = ui_memory(session).carried_names
    if kept is None or kept[0] != len(names):
        kept = len(names), {key: n for n in names if len(key := _plain(n)) >= SHORTEST}, {}
        ui_memory(session).carried_names = kept
    return kept[1]


def things(session: Any) -> dict[str, int]:
    """Name to how many, for what the errand is about. Things it means to sell are left out.

    One word counts only with a capital, as the game writes it: "a letter" is no Letter. The larger number
    counts: rt_life_50 needed five Ectoplasm, wrote "four confirmed, one more from Claudette", and with four
    in the pack nothing was missing (AI-744)."""
    out = dict(for_quests(session))
    for name, n in _of_errand(session).items():
        out[name] = max(n, out.get(name, 0))
    return out


def the_name(session: Any, said: Any) -> str:
    """The game's name of a thing, as somebody wrote it."""
    index, key = _index(session), _plain(str(said or ""))
    return index.get(key) or (index.get(key[:-1]) if key.endswith("s") else None) or str(said or "")


def planned(session: Any) -> dict[str, int]:
    """Name to how many, for what her plan says to buy."""
    return {the_name(session, said): n for said, n in (getattr(session, "plan_buys", None) or {}).items()}


def _of_errand(session: Any) -> dict[str, int]:
    text = (ledger(session).get("errand") or {}).get("text") or ""
    out = {seek["name"]: 1} if (seek := ledger(session).get("seek")) else {}
    for name, start, end in _named(session, text):
        before = [m.end() for m in _CLAUSE.finditer(text, 0, start)]
        after = _CLAUSE.search(text, end)
        if not _SELL.search(text[before[-1] if before else 0:after.start() if after else len(text)]):
            out[name] = _how_many(text[:start])
    return out


def _how_many(before: str) -> int:
    """By the words before a thing: "20 bear pelts", "six cloves of garlic", "five empty Grand Soul Gems"."""
    if not (many := _MANY.search(before)):
        return 1
    number = many[1].casefold()
    return min(MOST_OF_IT, int(number) or 1 if number.isdecimal() else _COUNTS[number])


def _journal(session: Any) -> tuple[Any, ...]:
    """Another one as soon as an entry of her journal is."""
    updates = getattr(session, "quest_updates", None)
    done = len(getattr(session, "completed_quests", None) or ())
    return (id(getattr(session, "saved_journal", None)), done,
            dict(getattr(updates, "live", None) or {}), set(getattr(updates, "pending", None) or ()))


def standing(session: Any) -> tuple[Any, ...]:
    """Another one as soon as something else may be asked for: by a quest, the errand or a search."""
    kept = ledger(session)
    errand, seek = kept.get("errand") or {}, kept.get("seek") or {}
    return (_journal(session), getattr(getattr(session, "quest_updates", None), "moves", 0),
            errand.get("text"), tuple(errand.get("got") or ()), seek.get("name"),
            tuple(kept.get("quest_got") or ()))


def for_quests(session: Any) -> dict[str, int]:
    """Name to how many, for what the open quests ask her to bring, by the journal."""
    from vibqa.play import quest_log

    now = _journal(session)
    if (kept := ui_memory(session).quest_things) is None or kept[0] != now:
        out: dict[str, int] = {}
        for text in quest_log.current(session).values():
            for name, start, end in _named(session, text, small=True):
                began = max((m.end() for m in _SENTENCE.finditer(text, 0, start)), default=0)
                stop = _SENTENCE.search(text, end)
                if _ASKS.search(text[began:stop.start() if stop else len(text)]):
                    out[name] = max(out.get(name, 0), _how_many(text[began:start]))
        kept = ui_memory(session).quest_things = now, out
    return kept[1]


def at_stake(session: Any) -> set[str]:
    """Names of everything her errand or an open quest speaks of: not to be sold or dropped. Whether the entry
    asks for it does not matter, nor whether the quest has moved on since. Taking the Ring of Burden for
    Falcar moved it on, so its entry no longer counted, and the ring was dropped as spare jewelry (AI-530)."""
    from vibqa.play import quest_log

    entries = quest_log.current(session, moved_on=True).values()
    return set(things(session)) | {
        name for text in entries for name, *_ in _named(session, text, small=True)}


def _named(session: Any, text: str, small: bool = False) -> list[tuple[str, int, int]]:
    """Each thing the text names, and where. `small`: one word counts without a capital too."""
    index, out = _index(session) if text else {}, []
    if not index:
        return out
    found = ui_memory(session).carried_names[2]  # the same few entries are read many times a decision
    if (text, small) in found:
        return found[text, small]
    words, at = list(_WORD.finditer(text)), 0
    most = max((len(k.split()) for k in index), default=0)
    while at < len(words):
        for size in range(min(most, len(words) - at), 0, -1):
            start, end = words[at].start(), words[at + size - 1].end()
            said = _plain(text[start:end])
            name = index.get(said) or (index.get(said[:-1]) if said.endswith("s") else None)
            if name is None or size == 1 and not (small or text[start].isupper()):
                continue
            out.append((name, start, end))
            at += size - 1
            break
        at += 1
    if len(found) >= TEXTS:
        found.clear()
    found[text, small] = out
    return out


def seek(session: Any, name: str) -> None:
    """She has set out to a merchant for this thing. It counts like one her errand names, until she has it."""
    if (ledger(session).get("seek") or {}).get("name") != name:
        ledger(session)["seek"] = {"name": name}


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
    # "Place the staff near it" means the Staff of the Everscamp she has, not one just called Staff (AI-796).
    meant = {n: next((h for h in held if held[h] and set(_plain(n).split()) < set(_plain(h).split())), n)
             for n in names if not held.get(n) and " " not in n}
    names = list(dict.fromkeys(meant.get(n, n) for n in names))
    return {"you_carry": {n: held[n] for n in names if held.get(n)},
            "not_in_your_pack": [n for n in names if not held.get(n)]}


def short(session: Any) -> dict[str, int]:
    """Name to how many are still to get. What she has had once is not fetched again: it was handed over."""
    if not (wants := things(session)):
        return {}
    held, state, quests = _held(session), ledger(session), for_quests(session)
    got = (state.get("errand") or {}).setdefault("got", [])
    got += [name for name, n in wants.items() if held.get(name, 0) >= n and name not in got]
    if (state.get("seek") or {}).get("name") in got:
        del state["seek"]
    # And for the quests, until they ask for it no more.
    if had := [name for name in quests if name in got or name in state.get("quest_got", ())]:
        state["quest_got"] = had
    else:
        state.pop("quest_got", None)
    return {name: n - held.get(name, 0) for name, n in wants.items() if name not in got and name not in had}


def sold_here(session: Any, merchant: str, name: str) -> bool:
    """Whether this merchant may have a thing that only a quest asks for. Any shop is searched for what the
    errand names."""
    goods = getattr(session, "shelves", None)
    if name in _of_errand(session) or not goods or not (key := goods.item(name)):
        return True
    level = (getattr(session, "saved_stats", None) or {}).get("level") or 1
    return any(session.name_of(ref, None) == merchant for ref in goods.sellers(key, level))


def saved(session: Any) -> dict[str, int]:
    """Name to how many the mortar leaves alone. An errand to brew something keeps nothing from it."""
    text = (ledger(session).get("errand") or {}).get("text") or ""
    return for_quests(session) if _BREW.search(text) else things(session)


def asked(session: Any) -> dict[str, list[str]]:
    """Merchant to the things looked for in vain on their shelves. It ends with the errand, and for a quest
    when the shelves are filled again."""
    from vibqa.play import loot

    state = ledger(session)
    kept = state.get("errand") or state.get("seek")
    if kept is None and for_quests(session):
        now, kept = loot._hours(session), state.setdefault("for_quests", {})
        if now - kept.setdefault("since", now) >= loot.REFILL_HOURS:
            kept.update(since=now, shops={})
    return kept.setdefault("shops", {}) if kept is not None else {}
