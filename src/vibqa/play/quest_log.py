"""Saved journal evidence and separate, optional reference text. No quest targets."""

from __future__ import annotations

import hashlib
import math
import re
from collections import Counter
from collections.abc import Container
from dataclasses import dataclass, field
from pathlib import Path
from struct import error as StructError
from struct import unpack_from
from typing import Any

from vibqa.compare.ess_diff import (
    CHANGE_QUEST_SCRIPT_ONLY,
    _parse_player_achr_tail,
    _parse_script_locals_prefix,
    parse_ess,
)
from vibqa.play import esm_names, quest_targets, v3
from vibqa.play.quests import QuestIndex
from vibqa.play.state import QuestProgressView, WorldSnapshot

_SOURCE = "saved player journal (Oblivion.esm only)"
_PLAYER = 0x14
_PLAYER_RECORD = 50  # ACHR
_PLAYER_VERSION = 0x7D
_ENTRY_LIMIT = 600
CHANGE_QUEST_FLAGS, COMPLETED = 0x4, 0x2  # TESQuest::SaveGame writes the flags first: one byte
_HISTORY_PAGE_SIZE = 3


@dataclass(frozen=True, slots=True)
class Quest:
    title: str
    # The item byte is a zero-based ordinal across every QSDT in this quest, including
    # entries without text. Retain the stage for a second check against the save.
    entries: tuple[tuple[int | None, str | None], ...]
    # Entry items whose QSDT flags byte has Complete Quest (0x01) set (AI-291).
    completes: frozenset[int] = frozenset()
    branches: bool = False  # its parts can be done in any order (quest_targets.branches)
    # Entry item to the stages of this quest that have to be done, and not to be done, for it to be written.
    asks: dict[int, tuple[frozenset[int], frozenset[int]]] = field(
        default_factory=dict, compare=False, repr=False)


@dataclass(frozen=True, slots=True)
class SavedJournal:
    entries: tuple[tuple[int, int, int], ...]
    active: int
    script_only: frozenset[int] = frozenset()
    # Quests the game has marked as completed. The parts of the main quest end in a stage without a journal
    # entry, so the log alone does not tell. shara_after_047 went to Martin three times to deliver the
    # Mysterium Xarxes, which lay on his table (AI-435).
    done: frozenset[int] = frozenset()
    closed: frozenset[int] = frozenset()  # Oblivion Gates that are closed for good
    destroyed: frozenset[int] = frozenset()  # what the game has marked so: closed gates, and picked plants
    there: frozenset[int] | None = None  # what the game has switched on or left on. None: not known
    off: frozenset[int] = frozenset()  # and what it has switched off
    # Quest to the stages that are done, also those without an entry, and the variables of its script.
    progress: dict[int, tuple[frozenset[int], dict[int, float]]] = field(
        default_factory=dict, compare=False, repr=False)
    gates: dict[int, bool] = field(default_factory=dict, compare=False, repr=False)  # whether they stand open
    angles: dict[int, float] = field(default_factory=dict, compare=False, repr=False)  # of statues


CUT_AT = 300  # characters from which on a line of the screen may be cut off


class Updates:
    """Prefer engine stage bits. Older observations use popup and map text in live."""

    def __init__(self, index: QuestIndex | None = None) -> None:
        self.index = index
        self.quests: dict[int, QuestProgressView] | None = None
        self._variants: dict[int, str] = {}
        self._previous: dict[int, QuestProgressView] | None = None
        self.active = 0
        self.complete = False
        self.revision = 0
        self.pending: set[str] = set()
        self.live: dict[str, str] = {}
        self.newest: str | None = None  # the quest that moved last, for `standing`
        self.moved: str | None = None  # the quest she already had that moved last, for `afoot`
        self.moves = 0  # how often one did
        self.unread: set[str] = set()  # quests that moved since the page of current quests was looked at
        self._showing: set[str] = set()
        self._reached: dict[int, list[int]] = {}  # the stages done while she played, the newest last
        self._read: tuple[tuple[Any, ...], dict[str, str]] | None = None  # see `said_now`

    def observe(self, obs: dict) -> None:
        if obs.get("active_quests") is not None:
            self._observe_quests(obs)
            return
        self.quests = None
        self.complete = False
        showing = {
            line.partition(":")[2].strip().casefold() for line in obs.get("hud_since") or []
            if isinstance(line, str) and v3.quest_notice(line)
        }
        popup = v3.quest_popup(obs)
        further = {
            line.partition(":")[2].strip().casefold() for line in obs.get("hud_since") or []
            if isinstance(line, str) and line.strip().casefold().startswith("quest updated:")
        }
        if title := popup.get("qadd_quest_name"):
            showing.add(title.casefold())
            if str(popup.get("qadd_quest_message")).casefold() == "quest updated":
                further.add(title.casefold())
        showing.discard("")
        for new in showing - self._showing:
            self.pending.add(new)
            self.unread.add(new)
            self.newest = new
            if new in further:
                self.moved, self.moves = new, self.moves + 1
            self.live.pop(new, None)
        if title and popup.get("map_item_body"):
            self.live[title.casefold()] = popup["map_item_body"]
            self.unread.discard(title.casefold())
        self._showing = showing

    def _observe_quests(self, obs: dict) -> None:
        # Project just the journal. Unpacking the entire inventory every frame is expensive.
        world = WorldSnapshot.from_obs({key: obs.get(key) for key in (
            "active_quests", "active_quest", "active_quests_complete") if key in obs})
        rows = {int(q.quest, 16): q for q in world.quests or ()}
        old = self._previous
        self.complete = world.quests_complete
        if not self.complete and old:
            rows = old | rows
        self.active = int(world.active_quest or "0", 16)
        if old == rows:
            rows = old  # the same object tells `said_now` that nothing has moved
        self.quests = self._previous = rows
        self.unread.clear()
        self._showing.clear()
        popup = v3.quest_popup(obs)
        if old and old != rows:
            self._variants = {f: t for f, t in self._variants.items() if f in rows and old.get(f) == rows[f]}
        if popup.get("map_item_body"):
            matches = [f for f in rows if self.title(f) == popup.get("qadd_quest_name")]
            if len(matches) == 1:
                self._variants = {**self._variants, matches[0]: popup["map_item_body"]}
        if old == rows:
            return
        self.revision += 1
        for form, row in rows.items():
            if not (title := self.title(form)):
                continue
            name = title.casefold()
            if old is None:
                if form == self.active and not self.newest:
                    self.newest = name
                continue
            if old.get(form) == row:
                continue
            had, done = (r.done_stages or frozenset() if r else frozenset() for r in (old.get(form), row))
            self._reached[form] = [
                *(s for s in self._reached.get(form, ()) if s in done), *sorted(done - had)]
            self.pending.add(name)
            self.newest = name
            if form in old:
                self.moved, self.moves = name, self.moves + 1

    def title(self, form: int) -> str:
        record = self.index.get(f"{form:08X}") if self.index else None
        return record.name if record else ""

    def said_now(self, master: dict[int, Quest], saved: SavedJournal | None) -> dict[str, str]:
        """Title to entry of all open quests, when the game has told all of them. It was read anew for every
        lever and every door of a place, dozens of times in one look, and took a tenth of the time between
        two decisions."""
        of = self.quests, self._variants, self.index, master, saved
        if self._read is None or any(a is not b for a, b in zip(self._read[0], of, strict=True)):
            self._read = of, {name: entry for form, row in self.quests.items() if not row.completed
                              and (name := self.title(form)) and (entry := self.entry(form, master, saved))}
        return dict(self._read[1])

    def entry(self, form: int, master: dict[int, Quest], saved: SavedJournal | None) -> str | None:
        row = (self.quests or {}).get(form)
        if not row or not self.index:
            return None
        if form in master and (late := self._late(form, master[form], saved)):
            return late
        # A silent stage can follow a logged stage. Never guess a conditional
        # variant from the order of CNAMs in a plugin.
        for number in (row.stage, *sorted(row.done_stages or (), reverse=True)):
            stage = self.index.stage(row.quest, number) if number is not None else None
            if stage and stage.logs:
                if len(set(stage.logs)) == 1:
                    return stage.logs[0]
                if shown := self._variants.get(form):
                    matching = [text for text in stage.logs if text.startswith(shown)]
                    if len(matching) == 1:
                        return matching[0]
                if saved and form in master:
                    for fid, at, item in saved.entries:
                        if fid == form and at == number and (
                                text := _entry_text(master[form], at, item)) in stage.logs:
                            return text
                return None
        return None

    def _late(self, form: int, quest: Quest, saved: SavedJournal | None) -> str | None:
        """The entry of an earlier stage that was written for one who is as far as the highest one. Of a quest
        whose parts can be done in any order, the newest one: Mograsha had the word of Skingrad for Bruma, and
        read on that the Count of Bravil was still to be asked, from a gate closed before."""
        done = self.quests[form].done_stages or frozenset()
        rows = [(s, i) for f, s, i in getattr(saved, "entries", None) or () if f == form and s in done]
        reached = [s for s in self._reached.get(form, ()) if s in done and all(s != at for at, _ in rows)]
        for n, stage in enumerate(reached):
            before = done - set(reached[n:])
            fits = [i for i, (at, text) in enumerate(quest.entries) if at == stage and text and (
                (asks := quest.asks.get(i, (frozenset(), frozenset())))[0] <= before
                and not asks[1] & before)]
            if len(fits) == 1:
                rows.insert(0, (stage, fits[0]))
        if not rows:
            return None
        if quest.branches:
            return _entry_text(quest, *rows[0])
        best = max(rows, key=lambda row: far(quest, *row, done))
        logged = max((s for s, text in quest.entries if text and s in done), default=0)
        return _entry_text(quest, *best) if best[0] < logged <= far(quest, *best, done) else None

    def shown(self, entries: dict[str, str]) -> None:
        """The page of current quests, just read. A quest that is not on it is finished."""
        self.unread.clear()
        self.live.update({title: entries[title] for title in self.pending & entries.keys()})

    def saved(self, before: SavedJournal | None = None, now: SavedJournal | None = None,
              master: dict[int, Quest] | None = None) -> None:
        """A save has all of it. A quest that is further on there than in the save before, its notice never
        seen, has moved all the same: rt_shara_53 closed the gate of Leyawiin, the notice came up while
        the game was saving, and she did not ask the Count for his soldiers again (AI-714)."""
        had = set(before.entries) if before and now and master else set()
        for form, _, item in (now.entries if had else ()):
            quest = master.get(form)
            if (quest is None or (form, _, item) in had or not any(f == form for f, *_ in had)
                    or not (0 <= item < len(quest.entries) and quest.entries[item][1])
                    or (title := quest.title.casefold()) in self.pending):
                continue
            self.pending.add(title)
            self.newest, self.moved, self.moves = title, title, self.moves + 1
        self.pending.clear()
        self.live.clear()
        self.unread.clear()


def _read_quest(record: bytes, form: int | None = None) -> Quest | None:
    names = []
    entries: list[tuple[int | None, str | None]] = []
    completes: set[int] = set()
    settled: list[tuple[bytes, int]] = []
    asks: dict[int, tuple[set[int], set[int]]] = {}
    target = None
    stage = None
    item = None
    for tag, raw in esm_names._subrecords(record):
        if tag == b"FULL":
            names.append(esm_names._zstr(raw).strip())
        elif tag == b"INDX":
            stage = int.from_bytes(raw, "little") if len(raw) == 2 else None
            item = None
        elif tag == b"QSDT":
            entries.append((stage if len(raw) == 1 else None, None))
            item = len(entries) - 1
            if len(raw) == 1 and raw[0] & 0x01:
                completes.add(item)
            seen_text = False
        elif tag == b"CNAM" and item is not None:
            if seen_text:
                entries[item] = None, None
            else:
                text = v3.keys_named(" ".join(esm_names._zstr(raw).split()))
                entries[item] = entries[item][0], text or None
                seen_text = True
        elif tag == b"CTDA" and target is not None and len(raw) >= 20 and (
                int.from_bytes(raw[8:12], "little") == quest_targets.STAGE_DONE):
            settled.append((target, int.from_bytes(raw[16:20], "little")))
        elif tag == b"CTDA" and target is None and item is not None and len(raw) >= 20 and (
                int.from_bytes(raw[8:12], "little") == quest_targets.STAGE_DONE
                and form is not None  # each file counts its own forms: only the last three bytes are the same
                and int.from_bytes(raw[12:15], "little") == form & 0xFFFFFF and raw[0] >> 5 in (0, 1)
                and (wants := unpack_from("<f", raw, 4)[0]) in (0.0, 1.0)):
            asks.setdefault(item, (set(), set()))[(raw[0] >> 5 == 0) != (wants == 1.0)].add(
                int.from_bytes(raw[16:20], "little"))
        elif tag == b"QSTA":
            target = raw[:4]
            item = None
            stage = None
    if len(names) != 1 or not names[0]:
        return None
    if len(entries) > 256:
        return Quest(names[0], ())
    return Quest(names[0], tuple(entries), frozenset(completes), quest_targets.branches(settled),
                 {i: (frozenset(done), frozenset(not_done)) for i, (done, not_done) in asks.items()})


class SessionCatalog(dict[int, Quest]):
    """Keep the three-argument finished() API for callers holding only the session catalog."""

    def __init__(self, master: dict[int, Quest], updates: Updates):
        super().__init__(master)
        self.updates = updates


def finished(master: dict[int, Quest], saved: SavedJournal | None, title: str,
             updates: Updates | None = None) -> bool:
    """Prefer the live completed bit, falling back to verified save entries (AI-291)."""
    term = " ".join(title.casefold().split())
    if updates is None and isinstance(master, SessionCatalog):
        updates = master.updates
    if updates and updates.quests is not None:
        matching = [row for f, row in updates.quests.items()
                    if " ".join(updates.title(f).casefold().split()) == term]
        if len(matching) == 1 and matching[0].completed is not None:
            return matching[0].completed
        if updates.complete or matching:
            return False
    if not saved:
        return False
    forms = [f for f, q in master.items() if " ".join(q.title.casefold().split()) == term]
    if len(forms) != 1:
        return False
    form = forms[0]
    quest = master[form]
    if form in saved.done:
        return True
    for fid, stage, item in saved.entries:
        if fid == form:
            return item in quest.completes and 0 <= item < len(quest.entries) \
                and quest.entries[item][0] == stage
    return False


def stages(saved: SavedJournal | None) -> dict[int, int]:
    """Where each quest in the log stands. A late entry of an early part does not set the game's stage back:
    TESQuest::SetStageDone only ever raises it."""
    out: dict[int, int] = {}
    for form, stage, _ in getattr(saved, "entries", None) or ():
        out[form] = max(stage, out.get(form, stage))
    return out


def progress_now(session: Any) -> dict[int, tuple[frozenset[int], dict[int, float]]]:
    """Take stage bits from the engine. Script locals are only known at the checkpoint."""
    saved = getattr(getattr(session, "saved_journal", None), "progress", None) or {}
    updates = getattr(session, "quest_updates", None)
    if getattr(updates, "quests", None) is None:
        return saved
    out = {} if updates.complete else saved.copy()
    for form, row in updates.quests.items():
        done, variables = saved.get(form, (frozenset(), {}))
        out[form] = (row.done_stages if row.done_stages is not None else done,
                     {} if updates.title(form).casefold() in updates.pending else variables)
    return out


def stages_now(session: Any) -> dict[int, int]:
    """The same, with what the game has shown since the save. A quest that moved on unread is left out."""
    updates = getattr(session, "quest_updates", None)
    out = {} if getattr(updates, "complete", False) else stages(getattr(session, "saved_journal", None))
    if getattr(updates, "quests", None) is not None:
        out.update((f, row.stage) for f, row in updates.quests.items() if row.stage is not None)
        return out
    master, live = getattr(session, "quest_catalog", None) or {}, getattr(updates, "live", None) or {}
    moved = set(getattr(updates, "pending", None) or ()) | set(live)
    for form, quest in master.items() if moved else ():
        if (title := quest.title.casefold()) not in moved:
            continue
        head = " ".join(str(live.get(title) or "").split())
        at = [s for s, text in quest.entries if s is not None and text and head and text.startswith(head)]
        if at:
            out[form] = max(*at, out.get(form, 0))
        else:
            out.pop(form, None)
    return out


def current(session: Any, *, moved_on: bool = False) -> dict[str, str]:
    """Title to what the journal says now, for each quest that is still open. One that moved on without a word
    we have read is left out, unless its last known entry will do (`moved_on`)."""
    master, saved = getattr(session, "quest_catalog", None) or {}, getattr(session, "saved_journal", None)
    updates = getattr(session, "quest_updates", None)
    if getattr(updates, "quests", None) is not None and updates.complete:
        return updates.said_now(master, saved)
    live, moved = getattr(updates, "live", None) or {}, getattr(updates, "pending", None) or ()
    out, closed = {}, over(session)
    if getattr(updates, "quests", None) is not None:
        for form in updates.quests:
            if (form not in closed and (name := updates.title(form))
                    and (entry := updates.entry(form, master, saved))):
                out[name] = entry
    latest: dict[int, tuple[int, int]] = {}
    for form, stage, item in getattr(saved, "entries", None) or ():
        latest.setdefault(form, (stage, item))
    for form, quest in master.items() if live or latest else ():
        title = quest.title.casefold()
        if form in closed or form in (getattr(updates, "quests", None) or {}):
            continue
        if text := live.get(title):
            out[quest.title] = _uncut(quest, text)
        elif form in latest and (moved_on or title not in moved) and (
                text := _entry_text(quest, *latest[form])):
            out[quest.title] = text
    return out


def telling_of(session: Any, words: str) -> str | None:
    """The one open quest whose journal has these words so far. The Grove of Trials has no other name than
    the one it goes by there."""
    words = " ".join(words.casefold().split())
    if " " not in words:  # a single word stands in many of them
        return None
    done, closed = progress_now(session), over(session)
    told = [quest.title for form, quest in (getattr(session, "quest_catalog", None) or {}).items()
            if form in done and form not in closed and any(
                stage in done[form][0] and re.search(rf"\b{re.escape(words)}\b", (text or "").casefold())
                for stage, text in quest.entries)]
    return told[0] if len(told) == 1 else None


def over(session: Any) -> set[int]:
    """The quests that are finished."""
    updates = getattr(session, "quest_updates", None)
    if getattr(updates, "complete", False):
        return {form for form, row in updates.quests.items() if row.completed}
    saved, master = getattr(session, "saved_journal", None), getattr(session, "quest_catalog", None) or {}
    titles = {t.casefold() for t in getattr(session, "completed_quests", None) or ()}
    closed = set(getattr(saved, "done", None) or ()) | {
        form for form, _, item in getattr(saved, "entries", None) or ()
        if form in master and (item in master[form].completes or master[form].title.casefold() in titles)}
    if getattr(updates, "quests", None) is not None:
        for form, row in updates.quests.items():
            if row.completed is True:
                closed.add(form)
            elif row.completed is False:
                closed.discard(form)
    return closed


def catalog(master_path: Path, plugins: esm_names.Plugins = None) -> dict[int, Quest]:
    """The quests of the active files. A form that one file defines twice is left out."""
    paths, _ = esm_names.active(master_path, plugins)
    quests, seen = {}, set()
    for _, form, record in esm_names.records(paths, {b"QUST"}):
        if form in seen:
            quests.pop(form, None)
        elif form and form >> 24 < len(paths):
            if quest := _read_quest(record, form):
                quests[form] = quest
        seen.add(form)
    return quests


CHANGE_QUEST_STAGES, CHANGE_QUEST_SCRIPT = 0x10000000, 0x08000000


def _progress(save: Any) -> dict[int, tuple[frozenset[int], dict[int, float]]]:
    """TESQuest::SaveGame writes the flags, then each stage with whether it is done and its log entries (an
    item and a date), then the variables of the script."""
    out = {}
    for rec in save.change_records:
        if rec.form_type != 59:
            continue
        data, off, done, values = rec.data, 1 if rec.flags & CHANGE_QUEST_FLAGS else 0, set(), {}
        if rec.flags & CHANGE_QUEST_STAGES:
            count, off = data[off], off + 1
            for _ in range(count):
                stage, is_done, entries = data[off:off + 3]
                off += 3 + 5 * entries
                if is_done:
                    done.add(stage)
        if rec.flags & CHANGE_QUEST_SCRIPT:
            found = _parse_script_locals_prefix(data, off, save.form_ids)
            if found is None:
                continue
            values = {var: value for var, (kind, value) in found[0]["vars"].items() if kind == "num"}
            off = found[1]
        if off == len(data):
            out[rec.form_id] = frozenset(done), values
    return out


_SCRIPT, _REFR = b"\x12", 49  # the script of a placed thing in its change record, and what such a thing is


def _closed(save: Any, ends: dict[int, int]) -> frozenset[int]:
    """The doors whose script has set the variable that says so. `ends`: script to variable."""
    marks = {_SCRIPT + save.form_ids.index(script).to_bytes(4, "little"): var
             for script, var in ends.items() if script in save.form_ids}
    out = set()
    for rec in save.change_records if marks else ():
        for mark, var in marks.items() if rec.form_type == _REFR else ():
            at = rec.data.find(mark)
            found = _parse_script_locals_prefix(rec.data, at + len(mark), save.form_ids) if at >= 0 else None
            if found and found[0]["vars"].get(var, ("num", 0.0))[1]:
                out.add(rec.form_id)
    return frozenset(out)


def _gates(save: Any, states: dict[int, tuple[int, int, int]]) -> dict[int, bool]:
    """Whether the gates with a script of their own stand open, by its variable. `states`: see
    `levers.Levers`. Only a gate that something has worked is in a save."""
    out = {}
    for rec in save.change_records:
        if rec.form_type != _REFR or rec.form_id not in states:
            continue
        script, var, free = states[rec.form_id]
        if script not in save.form_ids:
            continue
        at = rec.data.find(mark := _SCRIPT + save.form_ids.index(script).to_bytes(4, "little"))
        if at >= 0 and (found := _parse_script_locals_prefix(rec.data, at + len(mark), save.form_ids)):
            out[rec.form_id] = found[0]["vars"].get(var, ("num", 0.0))[1] == free  # a zero is not written
    return out


def _angles(save: Any, turned: Container[int]) -> dict[int, float]:
    """How these things are turned. One that nothing has moved is not in a save."""
    return {rec.form_id: math.degrees(unpack_from("<f", rec.data, 24)[0]) for rec in save.change_records
            if rec.form_type == _REFR and rec.form_id in turned and rec.flags & _MOVED
            and len(rec.data) >= 28}


_MOVED, _FORM_FLAGS, _DESTROYED, _OFF = 0xC, 0x1, 0x2000, 0x800


def _marked(save: Any) -> dict[int, int]:
    """The placed things whose own flags the game has changed, with these flags."""
    out = {}
    for rec in save.change_records:
        if rec.form_type != _REFR or not rec.flags & _FORM_FLAGS or rec.flags & 0x2:
            continue
        if rec.flags & 0x80000000:
            continue  # brought here from another cell: no gate is
        at = 28 if rec.flags & _MOVED else 4 if rec.flags & 0x00800000 else 0
        if len(rec.data) >= at + 4:
            out[rec.form_id] = int.from_bytes(rec.data[at:at + 4], "little")
    return out


def _destroyed(marked: dict[int, int]) -> frozenset[int]:
    """References with the game's own mark (TESForm::GetDestroyed). A gate has it whatever its script says:
    the ones of Kvatch and of the first siege of Bruma count nothing, and were offered as open (AI-886)."""
    return frozenset(ref for ref, flags in marked.items() if flags & _DESTROYED)


def snapshot(save_path: Path, *, expected_sha256: str | None = None,
             ends: dict[int, int] | None = None,
             states: dict[int, tuple[int, int, int]] | None = None,
             turned: Container[int] = ()) -> SavedJournal | None:
    """Read one archived save. The caller supplies earned provenance or its recorded digest. `ends`: see
    `quest_spots.gate_ends`. `states`: see `levers.Levers`. `turned`: see `turning.refs`."""
    try:
        if expected_sha256 is not None:
            with save_path.open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != expected_sha256:
                    return None
        save = parse_ess(save_path)
        if not save.parse_complete or not save.plugins or save.plugins[0].casefold() != "oblivion.esm":
            return None
        players = [rec for rec in save.change_records if rec.form_id == _PLAYER]
        if len(players) != 1:
            return None
        player = players[0]
        if (
            player.form_type != _PLAYER_RECORD or player.version != _PLAYER_VERSION
            or len(player.data) != player.data_size
        ):
            return None
        tail = _parse_player_achr_tail(player, save)
        if tail is None or any(form == 0 for form, _, _ in tail["quest_log"]):
            return None
        closed, progress = _closed(save, ends or {}), _progress(save)
        marked, gates = _marked(save), _gates(save, states or {})
        angles = _angles(save, turned)
    except (OSError, ValueError, IndexError, OverflowError, StructError):
        return None
    script_only = frozenset(
        rec.form_id for rec in save.change_records
        if rec.form_type == 59 and rec.flags == CHANGE_QUEST_SCRIPT_ONLY
    ).difference(form for form, _, _ in tail["quest_log"])
    done = frozenset(
        rec.form_id for rec in save.change_records
        if rec.form_type == 59 and rec.flags & CHANGE_QUEST_FLAGS and rec.data and rec.data[0] & COMPLETED)
    return SavedJournal(tail["quest_log"], tail["active_quest"], script_only, done, closed,
                        _destroyed(marked), frozenset(r for r, flags in marked.items() if not flags & _OFF),
                        frozenset(r for r, flags in marked.items() if flags & _OFF), progress, gates, angles)


def _entry_text(quest: Quest, stage: int, item: int) -> str | None:
    if not 0 <= item < len(quest.entries):
        return None
    item_stage, text = quest.entries[item]
    if stage != item_stage or not text:
        return None
    if len(text) > _ENTRY_LIMIT:
        return text[:_ENTRY_LIMIT].rsplit(" ", 1)[0] + "…"
    return text


def far(quest: Quest, stage: int, item: int, done: Container[int]) -> int:
    """How far somebody is for whom this entry was written. The parts of a quest can end in another order
    than they are numbered. Fifteen trolls lie dead in Swampy Cave at stage 35, the bodies of the villagers
    are found at stage 40, and "I should report to Drarana Thelis" is written at stage 35 only if 40 is done.
    Urzara was told to kill the remaining trolls for 50 minutes after the last one."""
    return max((stage, *(s for s in quest.asks.get(item, ((),))[0] if s in done)))


def further_on(quest: Quest, recorded: list[tuple[int, int]], live: str | None = None) -> str | None:
    """The entry of the furthest stage, when the newest one belongs to an earlier part of the quest (AI-438).

    onward_try_037 found the last clue and read "I now have enough clues to make an accusation". Then she
    asked the Countess whom to question, which she had not done before. That entry took its place, and she
    went back and forth between two witnesses for 60 decisions."""
    if not recorded or quest.branches:
        return None
    done = {stage for stage, _ in recorded}
    if live is None:
        newest = far(quest, *recorded[0], done)
    else:
        head = " ".join(live.split())
        newest = max((far(quest, s, i, done) for i, (s, text) in enumerate(quest.entries)
                      if s is not None and text and text.startswith(head)), default=None)
    best = max(recorded, key=lambda r: far(quest, *r, done))
    return _entry_text(quest, *best) if newest is not None and far(quest, *best, done) > newest else None


def _further(quest: Quest, recorded: list[tuple[int, int]], live: str | None = None) -> dict[str, str]:
    text = further_on(quest, recorded, live)
    return {"further_on": text, "note": "The newest entry belongs to an earlier part of this quest. "
                                        "You are already as far as further_on says."} if text else {}


def _reference_text(quest: Quest, after: int = -1) -> list[str]:
    """Return variants at the lowest later stage with text, regardless of branch."""
    candidates = [
        (stage, text) for stage, text in quest.entries if stage is not None and stage > after and text
    ]
    if not candidates:
        return []
    first = min(stage for stage, _ in candidates)
    return list(dict.fromkeys(text for stage, text in candidates if stage == first))


def _excerpt(text: str) -> str:
    return text if len(text) <= 300 else text[:299].rsplit(" ", 1)[0] + "…"


def local_leads(
    master: dict[int, Quest], saved: SavedJournal | None, region: str, exclude: set[str], page: int,
) -> dict:
    """Search opening text only. No inference that the player has met an NPC or can earn a reward."""
    if not saved or not region or page < 1:
        return {}
    known = {form for form, _, _ in saved.entries}
    names = Counter(q.title.casefold() for q in master.values())
    place = re.compile(r"(?<!\w)" + re.escape(region) + r"(?!\w)", re.I)
    found = []
    for form, quest in master.items():
        title = quest.title.casefold()
        if form in known or not title or title in exclude or names[title] != 1:
            continue
        match = next((s for s in _reference_text(quest) if place.search(s)), None)
        if not match:
            continue
        # The first record of a guild assignment can assume considerable prior work.
        # Prefer reports, introductions and requests for help over orders or purchases.
        rumor = bool(re.search(r"\b(?:heard|hearing|rumou?r|seems|looking for help)\b", match, re.I))
        if not rumor and not re.search(
            r"\b(?:met|offered me|asking for help|seeking help|needs? my help|looking for assistance)\b",
            match, re.I,
        ):
            continue
        pay = bool(re.search(r"\b(?:reward|pay|payment|gold)\b", match, re.I))
        found.append((not pay, not rumor, quest.title, _excerpt(match)))
    start = (page - 1) * 2
    rows = [dict(title=title, opening=text) for _, _, title, text in sorted(found)[start:start + 2]]
    if not rows:
        return {}
    return {
        "source": "Oblivion.esm reference. Possible openings mentioning this area.",
        "check": "Unverified leads. First-person text can assume unmet prerequisites. "
                 "Verify contacts, access and any payment. Consult guide by title for context.",
        "rows": rows, "more": len(found) > start + 2,
    }


def qualified_title(master: dict[int, Quest], saved: SavedJournal | None, term: str) -> str | None:
    """Find one complete recorded title in a question that also names a subtopic."""
    if not saved or not term:
        return None
    words = " ".join(re.findall(r"\w+", term.casefold()))
    matches = []
    for form in {f for f, _, _ in saved.entries}:
        if quest := master.get(form):
            title = " ".join(re.findall(r"\w+", quest.title.casefold()))
            if " " in title and f" {title} " in f" {words} ":
                matches.append(quest.title)
    if len(matches) == 1 and sum(q.title.casefold() == matches[0].casefold() for q in master.values()) == 1:
        return matches[0]
    return None


def saved_mention(
    master: dict[int, Quest], saved: SavedJournal | None, term: str, completed: list[str], updates: Updates,
) -> str | None:
    """Resolve a guide miss using only text actually recorded on this branch."""
    if not saved or len(term) < 3 or not any(c.isalpha() for c in term):
        return None
    pattern = re.compile(r"(?<!\w)" + re.escape(term) + r"(?!\w)", re.I)
    matches = set()
    for form, stage, item in saved.entries:
        if (quest := master.get(form)) and (text := _entry_text(quest, stage, item)) and pattern.search(text):
            matches.add(form)
            if len(matches) > 1:
                return None
    if not matches:
        return None
    title = " ".join(master[matches.pop()].title.casefold().split())
    if (
        not title or title in updates.pending or title in {s.casefold() for s in completed}
        or sum(" ".join(q.title.casefold().split()) == title for q in master.values()) != 1
    ):
        return None
    return title


def possible_entries(master: dict[int, Quest], saved: SavedJournal | None, title: str) -> dict:
    """Keep unsatisfied branches strictly separate from the saved journal and guide chapters."""
    matches = [f for f, q in master.items() if " ".join(q.title.casefold().split()) == title]
    if not saved or len(matches) != 1:
        return {}
    form = matches[0]
    quest = master[form]
    entries = [(s, i) for fid, s, i in saved.entries if fid == form]
    if entries and not _entry_text(quest, *entries[0]):
        return {}
    possible = _reference_text(quest, entries[0][0] if entries else -1)
    if not possible:
        return {}
    return {
        "source": "Oblivion.esm reference. " + ("Later entries." if entries else "Possible opening."),
        "check": "Hypothetical branches may include failure or skipped events. "
                 "Use the actual journal and dialogue to verify progress.",
        "excerpts": [_excerpt(s) for s in possible[:2]],
    }


def _finding_key(text: str) -> str:
    return " ".join(text.casefold().split())[:60]


def findings(quest: Quest, recorded: list[tuple[int, int]]) -> dict:
    """Order-free findings: the same journal text repeated at several stages, one per finding.

    AI-257: Canvas the Castle records five witness accounts (each at stages 20-35) and three clues
    (each at 40-60) in any order. Models lost track of which accounts were still missing. The save
    lists which entry items were recorded, so name the current set's done and missing members.
    """
    stages: dict[str, set[int]] = {}
    for stage, text in quest.entries:
        if stage is not None and text:
            stages.setdefault(_finding_key(text), set()).add(stage)
    groups: dict[frozenset[int], list[str]] = {}
    for key, seen in stages.items():
        if len(seen) >= 2:
            groups.setdefault(frozenset(seen), []).append(key)
    # Pairs are often alternatives (Paranoia: meet Glarthir at midnight, or after the killings).
    groups = {span: keys for span, keys in groups.items() if len(keys) >= 3}
    if not groups or not recorded:
        return {}
    labels: dict[str, str] = {}
    for _stage, text in quest.entries:
        if text and (key := _finding_key(text)) not in labels:
            labels[key] = text if len(text) <= 90 else text[:90].rsplit(" ", 1)[0] + "…"
    done = {
        _finding_key(text) for stage, item in recorded
        if 0 <= item < len(quest.entries) and quest.entries[item][0] == stage
        and (text := quest.entries[item][1])
    }
    latest = max(stage for stage, _ in recorded)
    for span in sorted(groups, key=min):
        keys = groups[span]
        missing = [k for k in keys if k not in done]
        if not missing or max(span) < latest:
            continue
        return {
            "findings_set": {
                "done": [labels[k] for k in keys if k in done],
                "still_missing": [labels[k] for k in missing],
                "note": "This quest records these findings in any order, one journal entry each, as of "
                        "the last save. Pursue the missing ones; each person or object has its own hours "
                        "or place.",
            }
        }
    return {}


def earlier_entries(master: dict[int, Quest], saved: SavedJournal, row: dict) -> dict:
    """Attach bounded, older journal excerpts to a verified current guide entry."""
    title, current = row.get("title"), row.get("entry")
    if not title or not current or row.get("pending_checkpoint"):
        return {}
    matches = [form for form, quest in master.items() if quest.title.casefold() == title.casefold()]
    if len(matches) != 1:
        return {}
    form = matches[0]
    entries = [
        _entry_text(master[form], stage, item)
        for fid, stage, item in saved.entries if fid == form
    ]
    if not entries or entries[0] != current:
        return {}
    past = list(dict.fromkeys(text for text in entries[1:] if text and text != current))
    if not past:
        return {}
    return {
        "earlier_saved_excerpts": [
            text if len(text) <= 84 else text[:84].rsplit(" ", 1)[0] + "…" for text in past[:4]
        ],
        **({"more_history": True} if len(past) > 4 else {}),
    }


def _uncut(quest: Quest, text: str) -> str:
    """A line on the screen reaches us with 319 characters at most. The master file has the rest of it."""
    head = " ".join(text.split())
    whole = {e for _, e in quest.entries if e and e.startswith(head)} if len(text) >= CUT_AT else ()
    return whole.pop() if len(whole) == 1 else text


def standing(
    master: dict[int, Quest], saved: SavedJournal | None, title: str | None, updates: Updates,
) -> dict:
    """What the journal says now about one quest: its whole entry, and which findings are still missing.
    Nothing for a finished one. She consulted it 53 times: in 35 a notice had taken the entry out of her
    sight, and in 11 it was cut off (AI-379)."""
    read = query(master, saved, title or "", updates=updates) if title else {}
    rows = [r for r in read.get("quests") or () if r["title"].casefold() == title.casefold()] if read else []
    if read.get("outcome") != "read" or len(rows) != 1 or not rows[0].get("entry") or rows[0].get("finished"):
        return {}
    return {"name": rows[0]["title"],
            **{k: rows[0][k] for k in ("entry", "further_on", "findings_set") if k in rows[0]}}


def _live_query(updates: Updates, title: str, limit: int, master: dict[int, Quest],
                saved: SavedJournal | None) -> dict | None:
    term = " ".join(title.casefold().split())
    names = {f: updates.title(f) for f in updates.quests if updates.title(f)}
    titles = {f: " ".join(name.casefold().split()) for f, name in names.items()}
    exact = [f for f, name in titles.items() if name == term]
    if not exact and term.startswith("history "):
        return None  # Only a save records the order of individual journal entries.
    matches = exact or [f for f, name in titles.items() if term in name]
    if not matches and not updates.complete:
        return None
    ambiguous = bool(term and len(matches) > 1)
    matches.sort(key=lambda f: (f != updates.active, titles[f] != updates.newest))
    rows = []
    for form in matches[:max(1, min(8, limit))]:
        view = updates.quests[form]
        row = {"title": names[form], "stage": view.stage, "active": form == updates.active}
        if view.done_stages is not None:
            row["done_stages"] = sorted(view.done_stages)
        if view.completed:
            row["finished"] = True
        if not ambiguous and (text := updates.entry(form, master, saved)):
            row["entry"] = text
            if saved and form in master and not view.completed:
                recorded = [(s, i) for f, s, i in saved.entries if f == form]
                row.update(_further(master[form], recorded, text))
        rows.append(row)
    return {"source": "live quest stages and plugin journal", "quests": rows,
            "active_quest": names.get(updates.active),
            "outcome": "ambiguous" if ambiguous else "read" if rows else "not_in_saved_log",
            **({"more": True} if len(rows) < len(matches) else {})}


def query(
    master: dict[int, Quest], saved: SavedJournal | None, title: str = "", *, limit: int = 5,
    updates: Updates | None = None, page: int = 1,
) -> dict[str, Any]:
    """Read the latest entries, or page through recorded history for one exact quest title."""
    if getattr(updates, "quests", None) is not None and (
            result := _live_query(updates, title, limit, master, saved)):
        return result
    response: dict[str, Any] = {"source": _SOURCE}
    if saved is None or not master:
        return {**response, "outcome": "unavailable", "quests": []}
    if saved.active in master:
        response["active_quest"] = master[saved.active].title
    elif saved.active == 0:
        response["active_quest"] = None
    term = " ".join(title.casefold().split())
    titles = {form: " ".join(quest.title.casefold().split()) for form, quest in master.items()}
    # Preserve a literal exact title if it already begins with "history ".
    history = term.startswith("history ") and term not in titles.values()
    if history:
        term = term.removeprefix("history ")
    exact = {form for form, name in titles.items() if term and name == term}
    matches = exact if history else exact or {form for form, name in titles.items() if term in name}
    live = getattr(updates, "live", {}) if not history else {}
    pending = updates.pending - live.keys() if updates else set()
    if (fresh := [form for form in matches if titles[form] in live]) and (len(fresh) == 1 or not term):
        rows = [{"title": master[form].title, "entry": (text := _uncut(master[form], live[titles[form]])),
                 **_further(master[form], [(s, i) for f, s, i in saved.entries if f == form], text)}
                for form in fresh]
        if term and len(matches) == 1:
            return {**response, "source": "the game, just now", "outcome": "read", "quests": rows}
        response["just_updated"] = rows
    if any(titles[form] in pending for form in matches):
        response["warning"] = (
            "Newer quest notice. Check recent dialogue and briefings, step away safely after conversation "
            "and consult the journal again after a checkpoint."
        )
        if term and all(titles[form] in pending for form in matches):
            return {**response, "outcome": "pending_checkpoint", "quests": []}
    latest = {}
    for form, stage, item in saved.entries:
        if form in matches:
            latest.setdefault(form, (stage, item))
    if not latest:
        return {**response, "outcome": "not_in_saved_log", "quests": []}

    ambiguous = len(latest) > 1 and bool(term)
    if history and not ambiguous:
        form = next(iter(latest))
        quest = master[form]
        # The save supplies chronological order and the ordinal of each recorded
        # variant. Validate every item independently, then paginate only proved text.
        entries = [
            text for form_id, stage, item in saved.entries
            if form_id == form and (text := _entry_text(quest, stage, item))
        ]
        page = max(1, page) if type(page) is int else 1
        start = (page - 1) * _HISTORY_PAGE_SIZE
        end = start + _HISTORY_PAGE_SIZE
        row = {"title": quest.title, "entries": entries[start:end]}
        if "active_quest" in response:
            row["active"] = form == saved.active
        return {
            **response, "outcome": "read", "quests": [row], "page": page,
            **({"more": True} if len(entries) > end else {}),
        }

    page_size = min(8, max(1, limit))
    rows = []
    for form, (stage, item) in list(latest.items())[:page_size]:
        quest = master[form]
        row = {"title": quest.title}
        if "active_quest" in response:
            row["active"] = form == saved.active
        if titles[form] in pending:
            row["pending_checkpoint"] = True
        elif not ambiguous and (text := _entry_text(quest, stage, item)):
            row["entry"] = text
            if item in quest.completes:
                row["finished"] = True
            elif form in saved.done:
                row.update(finished=True, note="This quest is over. Its last entry is no longer to be done.")
            if not row.get("finished"):
                recorded = [(s, i) for fid, s, i in saved.entries if fid == form]
                row.update(_further(quest, recorded))
                if term:
                    row.update(findings(quest, recorded))
        rows.append(row)
    return {
        **response, "outcome": "ambiguous" if ambiguous else "read", "quests": rows,
        **({"more": True} if len(latest) > page_size else {}),
    }
