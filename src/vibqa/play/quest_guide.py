"""One walkthrough entry per quest (walkthroughs/quests/<line>.json), told from where she stands (AI-585).

The prose guides are searched by words: "Manual of Spellcraft" found a passage called "Opportunities", and
17 of the game's quest titles had a passage of their own. An entry is found by its quest's title, or by the
name of a person, place or thing in it, and says nothing about a quest it does not name.

An entry: title, form, start, steps of {"at": [first, last] journal stage, "do", "branch"?, "spot"?}, watch
(text, or {"at", "do"} to drop it after those stages), reward?, people, places, things. A spot is where to
stand for it, when nothing in the game marks it: {"ref": something close by, "cell", "pos"} (`quest_spots`).
"caught": the references of the doors and chests at whose lock a step wants her seen.
`python -m vibqa.play.quest_guide` lists the quests that have none.
"""

from __future__ import annotations

import json
import re
from difflib import SequenceMatcher
from functools import cache
from itertools import takewhile
from pathlib import Path
from typing import Any

from vibqa.play import esm_names, quest_log, quest_targets, whereabouts

FOLDER = Path(__file__).with_name("walkthroughs") / "quests"
_LINE_PLUGINS = {"Knights of the Nine": "Knights.esp"}
LIMIT = 1700  # characters of JSON of one answer. The pilot cuts at 2,400
BRIEF = 2000  # and of what all open quests want now
_JOURNAL = 280
PARTS, PART = 8, 90  # of what is done of a step with several parts, and characters of each
LABEL, _FORK = 40, 140  # a way called "take" or "spare" needs its first step beside it
_PLAIN = frozenset(
    "a an the of to in at on is are am be i my me do does did how what where who when why which quest "
    "about for and or with from guide walkthrough help find get go next now can should need it this that "
    "s".split())

# Editor IDs that start a quest line, longest first. Everything else counts as "Other".
LINES = (
    ("Dark", "Dark Brotherhood"), ("Arena", "Arena"), ("House", "Houses"), ("Training", "Training"),
    ("MQ", "Main Quest"), ("MG", "Mages Guild"), ("Mg", "Mages Guild"), ("FG", "Fighters Guild"),
    ("TG", "Thieves Guild"), ("SE", "Shivering Isles"), ("SQ", "Freeform"), ("DA", "Daedric"),
    ("MS", "Side Quests"), ("ND", "Knights of the Nine"),
)
# Quests with a name that are no quest to play. Those whose journal has no text are not counted at all.
EXCLUDED = {
    "TestToddQuest": "test quest (Todd's Test Adventure)",
    "E3": "demo left in the file (E3 Demo quest)",
    "MS46FIN": "leftover epilogue record (MS46 FIN)",
    "MS47FIN": "leftover epilogue record",
    "MS22Fin": "leftover epilogue record",
    "Mg09Test": "test quest",
    "TestQA": "test quest",
    "MarkTestCase": "test quest",
    "EmfridDEMO": "demo left in the file",
    "ArenaICGrandChampion": "control script of the last arena match",
    "ArenaSpectator": "control script of the arena crowd",
    "ArenaIC": "control script of arena matches",
}


@cache
def entries() -> tuple[dict[str, Any], ...]:
    out = []
    for path in sorted(FOLDER.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        plugin = data.get("plugin") or _LINE_PLUGINS.get(data["line"])
        out += [{**entry, "line": data["line"], **({"plugin": plugin} if plugin else {})}
                for entry in data["quests"]]
    return tuple(out)


def resolve_form(session: Any, entry: dict[str, Any]) -> int:
    """Resolve a walkthrough entry's FormID against active `session.plugins` and `quest_catalog`."""
    raw = int(entry["form"], 16)
    plugin = (entry.get("plugin") or _LINE_PLUGINS.get(entry.get("line")) or "").casefold()
    resolved = raw
    plugins = getattr(session, "plugins", None)
    if plugin and plugins:
        names = [Path(p).name.casefold() for p in plugins]
        if plugin in names:
            idx = names.index(plugin)
            slot = idx if names[0] == "oblivion.esm" else idx + 1
            resolved = (slot << 24) | (raw & 0x00FFFFFF)
    catalog = getattr(session, "quest_catalog", None)
    if isinstance(catalog, dict) and catalog and resolved not in catalog:
        if raw in catalog:
            return raw
        title = " ".join(entry["title"].casefold().split())
        matches = [form for form, quest in catalog.items()
                   if " ".join(getattr(quest, "title", "").casefold().split()) == title]
        if len(matches) == 1:
            return matches[0]
        edid = str(entry.get("editor_id") or "").casefold()
        if edid:
            by_edid = [form for form, quest in catalog.items()
                       if str(getattr(quest, "editor_id", "")).casefold() == edid]
            if len(by_edid) == 1:
                return by_edid[0]
    return resolved


def _norm(text: str) -> str:
    return " ".join(re.findall(r"\w+", text.casefold().replace("'", "").replace("’", "")))


def _words(text: str) -> list[str]:
    return [w for w in _norm(text).split() if w != "the"]


def _meant(text: str) -> set[str]:
    return {w for w in _norm(text).split() if w not in _PLAIN}


def _close(a: str, b: str) -> bool:
    return a.rstrip("s") == b.rstrip("s") or min(len(a), len(b)) >= 5 and SequenceMatcher(
        None, a, b).ratio() >= 0.8


def titled(query: str) -> list[dict[str, Any]]:
    """The entries whose title is asked for: whole, inside a longer question, or a little differently. Ten
    quests are called "Blood Price"."""
    asked = _words(query)
    exact, near = [], []
    for entry in entries():
        title = _words(entry["title"])
        size = len(title)
        if any(asked[i:i + size] == title for i in range(len(asked) - size + 1)):
            exact.append((size, entry))
        elif size > 1 and any(all(map(_close, asked[i:i + size], title))
                              for i in range(len(asked) - size + 1)):
            near.append((size, entry))
    for found in (exact, near):
        if found:
            longest = max(size for size, _ in found)
            best = [e for size, e in found if size == longest]
            return best if len({e["title"] for e in best}) == 1 else []
    meant = _meant(query)
    if len(meant) < 2:
        return []
    part = [e for e in entries() if meant <= set(_words(e["title"]))]
    return part if len({e["title"] for e in part}) == 1 else []


def _names(entry: dict[str, Any]) -> list[str]:
    return [*entry.get("people", ()), *entry.get("places", ()), *entry.get("things", ())]


def naming(query: str) -> list[dict[str, Any]]:
    """Entries that name what is asked for. Every word of the question has to be part of a name there."""
    asked, meant = f" {_norm(query)} ", _meant(query)
    if not meant:
        return []
    out = []
    for entry in entries():
        names = [_norm(n) for n in _names(entry)]
        known = {w for name in names for w in name.split()}
        if meant <= known and any(f" {name} " in asked or asked in f" {name} " for name in names):
            out.append(entry)
    return out


def relates(query: str, passage: dict[str, Any]) -> bool:
    """Whether a prose passage is about what was asked, and not only shares a common word with it."""
    meant = {w.rstrip("s") for w in _meant(query) if len(w) > 2}
    text = _norm(str(passage.get("instruction", "")))
    found = sum(w in text for w in meant)
    return bool(meant) and found >= (len(meant) if len(meant) <= 2 else (2 * len(meant) + 2) // 3)


def _standing(session: Any, entry: dict[str, Any]) -> tuple[str, int | None]:
    """("open" | "done" | "not begun", journal stage). A stage of None: begun, and not saved since."""
    form, title = resolve_form(session, entry), entry["title"].casefold()
    saved = getattr(session, "saved_journal", None)
    updates = getattr(session, "quest_updates", None)
    moved = set(getattr(updates, "pending", ()) or ()) | set(getattr(updates, "live", ()) or ())
    if form in quest_log.over(session):
        return "done", None
    stage = quest_log.stages_now(session).get(form, quest_log.stages(saved).get(form))
    if stage is None:
        return ("open" if title in moved else "not begun"), None
    return "open", stage


def _span(step: dict[str, Any]) -> tuple[int, int]:
    at = step["at"]
    return at[0], at[-1]


def beyond(session: Any, entry: dict[str, Any]) -> str:
    """Why this quest can no longer be done, or "". `lost_without` names who is needed to the end, and
    `begun_by` those of whom any one can begin it."""
    need, by = entry.get("lost_without") or (), entry.get("begun_by") or ()
    if not need and not by or (status := _standing(session, entry)[0]) == "done":
        return ""
    gone = [name for name in need if whereabouts.not_in_world(session, name)]
    if not gone and by and status == "not begun" and all(whereabouts.not_in_world(session, n) for n in by):
        gone = list(by)
    return f"Lost: {' and '.join(gone)} {'are' if len(gone) > 1 else 'is'} dead or no longer in the world, " \
           "and nobody else can do their part. Leave this quest for good." if gone else ""


def _as_it_stands(session: Any, entry: dict[str, Any], stage: int | None) -> dict[str, Any]:
    """The entry without the parts that are over, and with those still open as something to do now. A step
    with `any_order` is such a part, over with its last stage. In "Ghosts of Vitharn" three defenders want
    help.
    At stage 130 the guide told batch1_neutral_165 to help the third, who was helped already, and not a word
    about the other two."""
    if lost := beyond(session, entry):
        return {**entry, "start": lost, "steps": [], "watch": (), "reward": ""}
    parts = [step for step in entry["steps"] if step.get("any_order")]
    if not parts or stage is None or stage < min(_span(step)[0] for step in parts):
        return entry
    if (done := quest_log.progress_now(session).get(resolve_form(session, entry))) is None:
        return entry
    still = [{**step, "at": [stage]} for step in parts if _span(step)[1] not in done[0]]
    if not still:
        return {**entry, "steps": [step for step in entry["steps"] if step not in parts]}
    ahead = [step for step in entry["steps"] if step not in parts and _span(step)[0] > stage]
    over = [step["any_order"] for step in parts if _span(step)[1] in done[0]]
    if over:
        still[0] = {**still[0], "do": f"Done: {', '.join(over)}. Still to do: {still[0]['do']}"}
    return {**entry, "steps": [*still, *ahead]}


def spots(form: int, stage: int, session: Any = None) -> list[tuple[str, int, tuple[float, float, float]]]:
    """(reference, cell, position) of the spots that the steps of this quest name at this stage."""
    now = [step["spot"] for entry in entries()
           if (resolve_form(session, entry) if session is not None else int(entry["form"], 16)) == form
           for step in entry["steps"]
           if "spot" in step and _span(step)[0] <= stage <= _span(step)[1]]
    return [(s["ref"], int(s["cell"], 16), tuple(s["pos"])) for s in now]


_WATCH_SCENE = re.compile(
    r"\b(?:do not leave|hear the sermon|stay in (?:this|the) (?:room|building))\b|`listen`", re.I,
)


def watch_scene(form: int, stage: int, session: Any = None) -> str | None:
    """Return the active in-room watch/listen directive when a stage expects a scripted scene."""
    for entry in entries():
        eid = resolve_form(session, entry) if session is not None else int(entry["form"], 16)
        if eid != form:
            continue
        for step in entry["steps"]:
            if _span(step)[0] <= stage <= _span(step)[1] and (
                step.get("watch_scene") or _WATCH_SCENE.search(step["do"])
            ):
                return step["do"]
        for watch in entry.get("watch", ()):
            if not isinstance(watch, str) and _span(watch)[0] <= stage <= _span(watch)[1] and (
                _WATCH_SCENE.search(watch["do"])
            ):
                return watch["do"]
    return None


def speaks_of(form: int, stage: int, name: str | None, session: Any = None) -> bool:
    """Whether what this quest says to do at this stage names this person."""
    text = " ".join(
        _norm(step["do"]) for entry in entries()
        if (resolve_form(session, entry) if session is not None else int(entry["form"], 16)) == form
        for step in entry["steps"] if _span(step)[0] <= stage <= _span(step)[1]
    )
    return bool(name and _norm(name)) and f" {_norm(name)} " in f" {text} "


@cache
def _unseen() -> frozenset[str]:
    return frozenset(
        ref for entry in entries() for step in entry["steps"] for ref in step.get("unseen") or ())


def unseen(ref: str | None) -> bool:
    """Whether a script of the game foils whoever is noticed near this thing, so that it is only to be had
    invisible. Bat gro-Orkul threw Veyra out of his armory each time, upright and crouched."""
    return ref in _unseen()


def wants_unseen(session: Any) -> bool:
    """Whether a step that is open now, in any quest, can only be done invisible."""
    for entry in entries():
        if not any(step.get("unseen") for step in entry["steps"]):
            continue
        status, stage = _standing(session, entry)
        if status == "open" and stage is not None and any(
                step.get("unseen") and _span(step)[0] <= stage <= _span(step)[1]
                for step in _as_it_stands(session, entry, stage)["steps"]):
            return True
    return False


def to_be_caught(session: Any, lock: str | None) -> bool:
    """Whether a step that is open now wants her seen at the lock of this door or chest. Jorundr of Bruma
    speaks only to a fellow prisoner. Urzara went to the locked gate of the dungeon three times and was never
    offered the lock, because to pick it is a crime."""
    return lock is not None and any(
        lock in step["caught"] and _span(step)[0] <= stage <= _span(step)[1]
        for entry in entries() if any("caught" in step for step in entry["steps"])
        for status, stage in (_standing(session, entry),) if status == "open" and stage is not None
        for step in _as_it_stands(session, entry, stage)["steps"] if "caught" in step)


def to_bear(session: Any, name: str | None) -> bool:
    """Whether the one of this name only tests her, in a step that is open now: she is to take the blows, and
    one of hers can end it for good. Urzara agreed to be tested with the shield by Andragil, fought, and
    killed the only one who teaches Block beyond 70."""
    return bool(name) and any(
        name in step["bear"] and _span(step)[0] <= stage <= _span(step)[1]
        for entry in entries() if any("bear" in step for step in entry["steps"])
        for status, stage in (_standing(session, entry),) if status == "open" and stage is not None
        for step in _as_it_stands(session, entry, stage)["steps"] if "bear" in step)


def too_soon(session: Any, action: dict[str, Any], title: str | None) -> str | None:
    """Why it is no use to lie in wait for people now: in the quest that the plan is for, they meet at a later
    stage. batch1_knight_171 listened above an alley three times, and nobody had a reason to come yet."""
    if action.get("type") != "listen" or not action.get("unseen") or not title:
        return None
    for entry in entries():
        stage = quest_log.stages_now(session).get(resolve_form(session, entry))
        if stage is None or entry["title"].casefold() != title.casefold():
            continue
        meetings = [_span(step) for step in entry["steps"] if "listen" in step["do"].casefold()]
        if meetings and all(first > stage for first, _ in meetings):
            now = told(entry, "open", stage)["walkthrough_entry"]["now"]
            return f"they meet only later in this quest. First: {' '.join(now)}"
    return None


_BAD_BRANCH = re.compile(
    r"\b(?:theft|steal|stolen|murder|betray|evil|rob|kill|poison|fight|attack)\b", re.I,
)
_GOOD_BRANCH = re.compile(r"\b(?:lawful|honest|spare|protect|help|save|refuse|peace|wish)\b", re.I)


def _branch_fit(align: Any, step: dict[str, Any]) -> bool:
    """Whether a branch step matches the character's moral alignment."""
    text = f"{step.get('branch', '')} {step.get('do', '')}"
    bad = bool(_BAD_BRANCH.search(text))
    good = bool(_GOOD_BRANCH.search(text))
    if getattr(align, "moral", None) == "evil":
        return bad and not good
    if getattr(align, "moral", None) == "good":
        return good and not bad
    if getattr(align, "law", None) == "lawful":
        return good and not re.search(r"\b(?:theft|steal|stolen|murder|rob)\b", text, re.I)
    return False


def _said(step: dict[str, Any], align: Any = None) -> str:
    text = f"{step['branch']}: {step['do']}" if step.get("branch") else step["do"]
    if align is not None and step.get("branch") and _branch_fit(align, step):
        return f"{text} [fits {align.name}]"
    return text


def told(entry: dict[str, Any], status: str, stage: int | None, journal: dict | None = None,
         limit: int = LIMIT, *, align: Any = None) -> dict[str, Any]:
    """The answer about one quest: what to do now, what to watch out for, what comes after."""
    at = f"stage {stage}" if stage is not None else (
        "started since the last save" if status == "open" else status)
    body: dict[str, Any] = {"quest": entry["title"], "at": at}
    answer: dict[str, Any] = {"outcome": "read", "walkthrough_entry": body, **(journal or {})}
    if status == "done":
        body["finished"] = "This quest is over. Nothing is left to do for it."
        return answer
    steps = sorted(entry["steps"], key=_span)
    if stage is None:
        now, later = [], steps
    else:
        now = [s for s in steps if _span(s)[0] <= stage <= _span(s)[1]]
        if not now and (past := [s for s in steps if _span(s)[0] <= stage]):
            now = [s for s in past if _span(s)[0] == _span(past[-1])[0]]
        later = [s for s in steps if _span(s)[0] > stage]
    multi_now = len({s["branch"] for s in now if s.get("branch")}) > 1
    use_align = align if multi_now else None
    if stage is None:
        body["start"] = entry["start"]
    else:
        body["now"] = [_said(s, use_align) for s in now] or [entry["start"]]
        if use_align is not None:
            fit = [s["branch"] for s in now if s.get("branch") and _branch_fit(use_align, s)]
            if fit:
                body["recommended_branch"] = fit[0]
                if _size(answer) > limit:
                    del body["recommended_branch"]
    watch = [w if isinstance(w, str) else w["do"] for w in entry.get("watch", ())
             if isinstance(w, str) or stage is None or stage <= _span(w)[1]]
    if now and later:
        body["order"] = "What is under `then` cannot happen before `now` is done. Plan only `now`."
    multi_later = len({s["branch"] for s in later if s.get("branch")}) > 1
    for key, rows in (("watch", watch), ("then", [_said(s, align if multi_later else None) for s in later])):
        for row in rows:
            body.setdefault(key, []).append(row)
            if _size(answer) > limit:
                body[key].pop()
                body["more"] = f"more {key}: ask again at the next stage"
                while _size(answer) > limit and body[key]:
                    body[key].pop()
                break
        if not body.get(key, True):
            del body[key]
    if reward := entry.get("reward"):
        body["reward"] = reward
        if _size(answer) > limit:
            del body["reward"]
    return answer


def _journal(session: Any, title: str) -> dict[str, Any]:
    master, saved = getattr(session, "quest_catalog", None), getattr(session, "saved_journal", None)
    if not master or saved is None:
        return {}
    read = quest_log.query(master, saved, title, updates=getattr(session, "quest_updates", None))
    rows = [
        {k: _cut(v, _JOURNAL) if isinstance(v, str) and k != "title" else v for k, v in row.items()
         if k in ("title", "entry", "further_on", "finished", "pending_checkpoint")}
        for row in read.get("quests") or () if row["title"].casefold() == title.casefold()
    ][:1]
    return {"journal": read["outcome"], **({"quests": rows} if rows else {})}


def _listed(session: Any, query: str, found: list[dict[str, Any]]) -> dict[str, Any]:
    order = {"open": 0, "not begun": 1, "done": 2}
    rows = []
    for entry in found:
        status, stage = _standing(session, entry)
        entry = _as_it_stands(session, entry, stage)
        steps = [s for s in entry["steps"] if stage is not None and _span(s)[0] <= stage <= _span(s)[1]]
        hint = _said(steps[0]) if steps else "" if status == "done" else entry["start"]
        rows.append((order[status], {
            "quest": entry["title"], "status": f"open, stage {stage}" if stage is not None else status,
            **({"hint": _cut(hint, 260 if status == "open" else 130)} if hint else {}),
        }))
    # Open quests that have no entry yet, when their journal speaks of it.
    have = {entry["title"].casefold() for entry in found}
    name = re.compile(rf"(?<!\w){re.escape(query.strip())}(?!\w)", re.I)
    for title, text in quest_log.current(session).items():
        if title.casefold() not in have and name.search(text):
            rows.append((0, {"quest": title, "status": "open", "journal": _cut(text, _JOURNAL)}))
    answer: dict[str, Any] = {"outcome": "read", "about": query, "quests_naming_it": []}
    for n, (_, row) in enumerate(sorted(rows, key=lambda r: r[0])):
        answer["quests_naming_it"].append(row)
        if _size(answer) > LIMIT - 60:
            answer["quests_naming_it"].pop()
            answer["more"] = f"{len(rows) - n} more. Ask for a quest by its title."
            break
    return answer


def _fork(entry: dict[str, Any], stage: int) -> list[str]:
    """The choice that comes next, before she is in it. Mazgra read about refusing Harrow when she had already
    given him her sword and armor (AI-597)."""
    if any(s.get("branch") for s in entry["steps"] if _span(s)[0] <= stage <= _span(s)[1]):
        return []
    ahead = sorted((s for s in entry["steps"] if _span(s)[0] > stage), key=_span)
    ways = list(takewhile(lambda s: s.get("branch"), ahead))
    said = [s["branch"] if len(s["branch"]) > LABEL else _cut(_said(s), _FORK) for s in ways]
    return ["You choose next. " + " Or: ".join(said)] if len(ways) > 1 else []


def parting(form: int, stage: int, then: int) -> list[str]:
    """The ways of a quest when a step from `stage` to `then` goes past the point where they part: whoever
    takes it has chosen one of them. batch1_good_053 wanted the letter in Ulrich's quarters, asked him about
    everything, "Follow Me" among it, and the game took the letter away (AI-831)."""
    entry = next((e for e in entries() if int(e["form"], 16) == form), None)
    ways = [s for s in entry["steps"] if s.get("branch")] if entry else []
    for at in sorted({_span(s)[0] for s in ways}):
        here = [s for s in ways if _span(s)[0] == at]
        if len({s["branch"] for s in here}) > 1 and at < then and (
                stage <= at or sum(stage < _span(s)[1] for s in here) > 1):
            return [_cut(_said(s), _FORK) for s in here]
    return []


def _so_far(session: Any, form: int, entry: dict[str, Any], stage: int) -> str:
    """What the journal says is done of a step that has several parts. She sees only the newest entry of a
    quest. The Countess of Chorrol had promised her soldiers, and after the next count rt_shara_16 set out to
    ask the Countess for them (AI-602)."""
    quest = (getattr(session, "quest_catalog", None) or {}).get(form)
    step = next((s for s in entry["steps"] if s.get("parts") and _span(s)[0] <= stage <= _span(s)[1]), None)
    if quest is None or step is None:
        return ""
    rows = [quest.entries[item][1] for f, at, item in getattr(
        getattr(session, "saved_journal", None), "entries", None) or ()
        if f == form and _span(step)[0] < at <= _span(step)[1] and 0 <= item < len(quest.entries)]
    said = [_cut(" ".join(text.split()), PART) for text in dict.fromkeys(rows) if text][:PARTS]
    over = quest_targets.given(session, quest.title)
    return (f"{over} " if over else "") + (f"Done of it: {' / '.join(said)} " if said else "")


def _size(value: Any) -> int:
    return len(json.dumps(value, separators=(",", ":"), ensure_ascii=False))


def _cut(text: str, most: int) -> str:
    return text if len(text) <= most else text[:most - 1].rsplit(" ", 1)[0] + "…"


def _allowed_items(session: Any, scope: tuple[dict[str, Any], ...]) -> tuple[set[str], set[int]]:
    """Structured quest item names and FormIDs allowed for `packed` matching."""
    if scope:
        names = {_norm(t) for e in scope for t in e.get("things") or () if _norm(t)}
    else:
        names = {_norm(t) for e in entries() for t in e.get("things") or ()
                 if " " in t.strip() and _norm(t)}
    forms: set[int] = set()
    qthings = getattr(getattr(session, "quest_things", None), "needs", None) or {}
    for e in scope:
        for raw_form in e.get("thing_forms") or ():
            forms.add(int(raw_form, 16) if isinstance(raw_form, str) else int(raw_form))
        if needs := qthings.get(resolve_form(session, e)):
            for thing in getattr(needs, "things", ()):
                if isinstance(getattr(thing, "form", None), int):
                    forms.add(thing.form)
                elif isinstance(getattr(thing, "item", None), int):
                    forms.add(thing.item)
    return names, forms


def packed(session: Any, text: str, entry: dict[str, Any] | None = None,
           *, entries_list: tuple[dict[str, Any], ...] = ()) -> dict[str, int]:
    """What structured quest items the text names and she carries (AI-610, Incident #211)."""
    from vibqa.play import belongings
    from vibqa.play import protocol as P

    source = (getattr(session, "cur", None) or {}).get("possessions") or {}
    if not source:
        return {}
    scope = (entry,) if entry is not None else entries_list
    allowed_names, allowed_forms = _allowed_items(session, scope)
    if not allowed_names and not allowed_forms:
        return {}
    padded, out = f" {_norm(text)} ", {}
    for row in belongings._rows(session, source, False):
        name = _norm(row["name"])
        if name in ("", "unknown", "gold"):
            continue
        row_form = P.parse_hex_id(row.get("id"))
        by_form = row_form is not None and row_form in allowed_forms
        by_name = name in allowed_names or any(
            name.rstrip("s") == target.rstrip("s") for target in allowed_names
        )
        if not by_form and not by_name:
            continue
        if re.search(rf" {re.escape(name.rstrip('s'))}s? ", padded):
            out[row["name"]] = out.get(row["name"], 0) + row["count"]
    return out


def toward(session: Any, form: str) -> tuple[str, str]:
    """("open" | "done" | "not begun", what to do now) for one quest, with what she has for it in her pack."""
    entry = next(e for e in entries() if e["form"] == form)
    status, stage = _standing(session, entry)
    if status == "done":
        return status, ""
    entry = _as_it_stands(session, entry, stage)
    body = told(entry, status, stage, align=getattr(session, "alignment", None))["walkthrough_entry"]
    first = [_said(step) for step in entry["steps"][:1]] if stage is None else []
    text = " ".join([*(body.get("now") or [body["start"]]), *first])
    have = packed(session, text, entry=entry)
    return status, text + (f" In your pack: {', '.join(have)}." if have else "")


def brief(session: Any, wanted: str = "", limit: int = BRIEF) -> dict[str, str]:
    """{title: what to do now} for the open quests, those named in `wanted` first. Mazgra left Erthor in the
    cave and went to report: nobody had asked the guide, which says why Erthor stays (AI-587)."""
    rows, wanted = [], wanted.casefold()
    at, closed = quest_log.stages_now(session), quest_log.over(session)
    align = getattr(session, "alignment", None)
    for entry in entries():
        form = resolve_form(session, entry)
        title, stage = entry["title"], at.get(form)
        if stage is None or form in closed:
            continue
        entry = _as_it_stands(session, entry, stage)
        body = told(entry, "open", stage, align=align)["walkthrough_entry"]
        watch = [w["do"] for w in entry.get("watch", ())
                 if not isinstance(w, str) and _span(w)[0] <= stage <= _span(w)[1]]
        fork = _fork(entry, stage)
        rows.append((title.casefold() not in wanted, title, " ".join((*body["now"], *watch, *fork)),
                     _so_far(session, form, entry, stage), entry))
    out: dict[str, str] = {}
    for other, title, text, done, entry in sorted(rows, key=lambda row: row[0]):
        have = ", ".join(packed(session, text, entry=entry))
        out[title] = done + _cut(text, 260 if other else 600) + (f" In your pack: {have}." if have else "")
        if _size(out) > limit:
            del out[title]
    return out


def consult(session: Any, query: str) -> dict[str, Any] | None:
    """The answer of the entries, or None when none of them is about this."""
    found = titled(query) or naming(query)
    begun = [entry for entry in found if _standing(session, entry)[0] == "open"]
    if len({entry["title"] for entry in found}) == 1 and len(begun) == 1:
        found = begun
    align = getattr(session, "alignment", None) if hasattr(session, "alignment") else None
    if len(found) == 1:
        entry = found[0]
        status, stage = _standing(session, entry)
        answer = told(_as_it_stands(session, entry, stage), status, stage, _journal(session, entry["title"]),
                      align=align)
        if over := quest_targets.given(session, entry["title"]):
            answer["walkthrough_entry"]["over_with"] = over  # its text names all of them, for ever
        have = packed(session, json.dumps(answer.get("walkthrough_entry"), ensure_ascii=False), entry=entry)
    elif found:
        answer = _listed(session, query, found)
        have = packed(session, json.dumps(answer.get("quests_naming_it"), ensure_ascii=False),
                      entries_list=tuple(found))
    else:
        return None
    return {**answer, **({"in_your_pack": have} if have else {})}


def line_of(edid: str) -> str:
    return next((line for start, line in LINES if edid.startswith(start)), "Other")


def quests(master: Path, plugins: esm_names.Plugins = None) -> list[tuple[int, str, str]]:
    """(form, editor ID, title) of every quest that has a name and a journal."""
    out = []
    for _, form, record in esm_names.records(esm_names.active(master, plugins)[0], {b"QUST"}):
        row = dict(esm_names._subrecords(record))
        quest = quest_log._read_quest(record, form)
        if quest and any(text for _, text in quest.entries):
            out.append((form, esm_names._zstr(row.get(b"EDID", b"")), quest.title))
    return out


def coverage(master: Path, plugins: esm_names.Plugins = None) -> dict[str, dict[str, Any]]:
    """{line: {"have": n, "missing": [titles]}} for the quests that can be played."""
    have = {int(entry["form"], 16) for entry in entries()}
    out: dict[str, dict[str, Any]] = {}
    for form, edid, title in quests(master, plugins):
        if edid in EXCLUDED:
            continue
        row = out.setdefault(line_of(edid), {"have": 0, "missing": []})
        if form in have:
            row["have"] += 1
        else:
            row["missing"].append(f"{title} ({edid}, {form:X})")
    return out


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Quests that have no walkthrough entry yet.")
    parser.add_argument("--master", type=Path, default=Path(
        "C:/Program Files (x86)/Steam/steamapps/common/Oblivion/Data/Oblivion.esm"))
    args = parser.parse_args()
    rows = coverage(args.master, esm_names.load_order(args.master, None)[1:])
    for line, row in sorted(rows.items()):
        print(f"{line}: {row['have']} of {row['have'] + len(row['missing'])}")
        for name in sorted(row["missing"]):
            print(f"  {name}")
    have = sum(r["have"] for r in rows.values())
    print(f"all: {have} of {have + sum(len(r['missing']) for r in rows.values())}")
    print("left out:", "; ".join(f"{k}: {v}" for k, v in EXCLUDED.items()))


if __name__ == "__main__":
    main()
