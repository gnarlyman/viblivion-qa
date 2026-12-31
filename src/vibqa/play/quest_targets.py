"""Whom a quest points at as it stands now, from the game's own conditions on its targets (AI-730).

"Allies for Bruma" sends her to eight rulers, in any order. Its journal shows the entry written last, and the
goals read "I closed the gate of Leyawiin, I should speak to the Count" long after he had promised his men.
rt_shara_55 and rt_shara_56 asked the rulers of Chorrol and Cheydinhal a second time. The quest itself knows:
a ruler is its target until the stage of their promise is done, and the save has the stages.
"""

from __future__ import annotations

import operator
import re
import struct
from functools import lru_cache
from itertools import groupby
from pathlib import Path
from typing import Any, NamedTuple

from vibqa.play import esm_names as E
from vibqa.play import protocol as P
from vibqa.play.quests.memory import quest_memory

GET_STAGE, STAGE_DONE, VARIABLE = 58, 59, 79  # functions of a condition
_IS = (operator.eq, operator.ne, operator.gt, operator.ge, operator.lt, operator.le)
MOST = 4  # names to give
_WORDS = re.compile(r"[^\W_]+")


class Ask(NamedTuple):
    function: int
    quest: int
    param: int
    compare: int
    value: float
    group: int  # asks of one group are alternatives


Targets = tuple[tuple[int, tuple[Ask, ...]], ...]


def load(master: Path, plugins: E.Plugins = None) -> dict[int, Targets]:
    return _load(*E.active(master, plugins))


@lru_cache(maxsize=2)
def _load(paths: E.Files, signature: str) -> dict[int, Targets]:
    out = {}
    for _, form, quest in E.records(paths, {b"QUST"}):
        found: list[tuple[int, list[Ask]]] = []
        group, open_group = 0, False
        for tag, raw in E._subrecords(quest):
            if tag == b"QSTA" and len(raw) >= 4:
                found.append((struct.unpack_from("<I", raw)[0], []))
                group, open_group = 0, False
            elif tag == b"CTDA" and found and len(raw) >= 20:
                kind, value, function, whose, param = struct.unpack_from("<B3xfIII", raw)
                group += not open_group
                open_group = bool(kind & 1)  # "or" with the next one
                found[-1][1].append(Ask(function, whose, param, min(kind >> 5, 7), value, group))
        if found:
            out[form] = tuple((ref, tuple(asks)) for ref, asks in found)
    return out


def _met(ask: Ask, progress: dict[int, tuple[frozenset[int], dict[int, float]]]) -> bool | None:
    done, variables = progress.get(ask.quest, (frozenset(), {}))
    if ask.function == GET_STAGE:
        have = max(done, default=0)
    elif ask.function == STAGE_DONE:
        have = int(ask.param in done)
    elif ask.function == VARIABLE:
        have = variables.get(ask.param, 0.0)
    else:
        return None
    return _IS[ask.compare](have, ask.value) if ask.compare < len(_IS) else None


def _all_met(asks: tuple[Ask, ...], progress: dict[int, Any]) -> bool | None:
    """None when something decides that is not in the save's record of the quests."""
    out: bool | None = True
    for _, group in groupby(asks, key=lambda a: a.group):
        said = [_met(a, progress) for a in group]
        if True in said:
            continue
        if None not in said:
            return False
        out = None
    return out


def _progress(session: Any, form: int) -> dict[int, Any] | None:
    """What the save says of the quests. Nothing when this one has moved on since."""
    from vibqa.play import quest_log

    saved = quest_log.progress_now(session)
    quest = (getattr(session, "quest_catalog", None) or {}).get(form)
    updates = getattr(session, "quest_updates", None)
    if not saved or form not in saved or quest is None:
        return None
    if form in (getattr(updates, "quests", None) or {}):
        return saved
    moved = {*(getattr(updates, "pending", None) or ()), *(getattr(updates, "live", None) or ())}
    return None if quest.title.casefold() in moved else saved


def finished_with(session: Any, form: int, ref: int) -> bool:
    """Whether a stage that is done has settled this target, whatever else its conditions say. It stays done
    when the quest moves on: rt_shara_59 had just heard Kvatch's promise, and for the next plan nobody was
    known to have promised (AI-738)."""
    from vibqa.play import quest_log

    saved = quest_log.progress_now(session)
    saved = saved if form in saved else {}
    rows = (getattr(session, "quest_targets", None) or {}).get(form, ()) if saved else ()
    asks = [a for target, a in rows if target == ref]
    return bool(asks) and all(any(
        a.function == STAGE_DONE and _met(a, saved) is False
        and sum(b.group == a.group for b in row) == 1 for a in row) for row in asks)


def not_now(session: Any, form: int, ref: int | None) -> bool:
    """Whether the quest's own variables say that this is no target at the moment. Oreyn waits at the guild in
    Leyawiin until he is spoken to, and then he follows: Elara led him out of the ruin and back to the guild,
    twice, because the stage of the journal is the same all the while (AI-887). A variable that is not in the
    save rules nothing out."""
    saved = _progress(session, form)
    noted = {(quest, var) for quest, (_, values) in (saved or {}).items() for var in values}
    rows = (getattr(session, "quest_targets", None) or {}).get(form, ()) if saved else ()
    asks = [a for target, a in rows if target == ref and any(
        x.function == VARIABLE and (x.quest, x.param) in noted for x in a)]
    return bool(asks) and len(asks) == sum(target == ref for target, _ in rows) and all(
        _all_met(a, saved) is False for a in asks)


def people(session: Any, title: str) -> list[tuple[str, str]]:
    """(name, town) of everybody this quest points at now, as far as that is sure."""
    world = getattr(session, "world", None)
    if not hasattr(world, "person"):
        return []
    out = []
    for form, quest in (getattr(session, "quest_catalog", None) or {}).items():
        if quest.title.casefold() != title.casefold() or (saved := _progress(session, form)) is None:
            continue
        for ref, asks in (getattr(session, "quest_targets", None) or {}).get(form, ()):
            if _all_met(asks, saved) and (who := world.person(ref)) and who not in out:
                out.append(who)
    return out


def settled(session: Any) -> dict[str, str]:
    """Name to title: who has given her all that a quest wanted of them, and no open quest wants more."""
    from vibqa.play import quest_log

    world, catalog = getattr(session, "world", None), getattr(session, "quest_catalog", None) or {}
    if not hasattr(world, "person"):
        return {}
    updates = getattr(session, "quest_updates", None)
    key_ = (id(getattr(session, "saved_journal", None)), getattr(updates, "revision", 0),
            *(tuple(sorted(getattr(updates, k, None) or ())) for k in ("pending", "live")))
    if (kept := quest_memory(session).settled) and kept[0] == key_:
        return kept[1]
    entries = getattr(getattr(session, "saved_journal", None), "entries", None) or ()
    still = ({form for form, *_ in entries} | set(quest_log.stages_now(session))) - quest_log.over(session)
    out: dict[str, str] = {}
    wanted: set[str] = set()
    for form, quest in catalog.items():
        if form not in still or not getattr(quest, "branches", False):
            continue
        wanted |= {name for name, _ in people(session, quest.title)}
        for ref in {ref for ref, _ in (getattr(session, "quest_targets", None) or {}).get(form, ())}:
            if finished_with(session, form, ref) and (who := world.person(ref)):
                out[who[0]] = quest.title
    out = {name: title for name, title in out.items() if name not in wanted}
    quest_memory(session).settled = key_, out
    return out


def _named_by(name: str, others: set[str]) -> set[str]:
    """The words that mean this person: the last part of the name. If somebody else has it too, it means
    nobody, and any part that is theirs alone does."""
    words = _WORDS.findall(name.casefold())
    shared = {w for other in others - {name} for w in _WORDS.findall(other.casefold())}
    if words and words[-1] not in shared:
        return {words[-1]}
    return {w for w in words if len(w) > 2} - shared


def done_with(session: Any, text: str) -> list[tuple[str, str]]:
    """(name, title) of those among them whom this text names, if only by the part that others call them by.

    In "Ghosts of Vitharn" everybody is called "...'s Ghost". batch1_good_191 set out to give Althel her
    arrows, and heard that Desideratus Annius' Ghost had given all that was wanted."""
    if not (over := settled(session)):
        return []
    said, titles = set(_WORDS.findall(text.casefold())), {title.casefold() for title in over.values()}
    targets = getattr(session, "quest_targets", None) or {}
    known = {who[0] for form, quest in session.quest_catalog.items() if quest.title.casefold() in titles
             for ref, _ in targets.get(form, ()) if (who := session.world.person(ref))}
    return [(name, title) for name, title in over.items() if said & _named_by(name, known)]


def given(session: Any, title: str) -> str:
    """Who has nothing more to do with this quest, or an empty text."""
    names = sorted(name for name, of in settled(session).items() if of.casefold() == title.casefold())
    return f"Nothing more is wanted of {', '.join(names)}." if names else ""


def how(session: Any, title: str) -> str | None:
    """Who is still to be spoken to for this quest, or who is not, or None."""
    names = [f"{name} ({town})" if town else name for name, town in people(session, title)]
    if not names or len(names) > MOST:
        return given(session, title) or None
    return (f"It points at {names[0]} now." if len(names) == 1 else
            f"It points at these people now, and at nobody else: {', '.join(names)}.")


def branches(asks: list[tuple[bytes, int]]) -> bool:
    """Whether several targets of a quest are each settled by a stage of their own: the order is hers, and a
    higher stage is not further on. `asks`: (target, stage) of the conditions on a stage that is done."""
    return len({ref for ref, _ in asks}) >= 2 and len({stage for _, stage in asks}) >= 2


def key(ref: int) -> str:
    return P.fmt_id(ref) or ""
