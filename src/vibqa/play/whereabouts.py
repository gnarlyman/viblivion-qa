"""Where a person really is, from the last save (AI-383).

The master file only knows where people stand when the game begins. After the siege shara_after_004 looked
for Savlian Matius at his barricade, twice, eight decisions. The save had him in the chapel. A player sees
that on the compass.

The save keeps the place of everybody the game has moved, also far away. A person outdoors whose cell is not
loaded has no cell there, but a note of the world (`ExtraPersistentCell`). Quest people and creatures that
start switched off are in the save with their flags once a quest brings them on.

Newer than any save is what she sees herself. shara_after_006 watched Jauffre leave the chapel by its door,
and was led back to where the save had him, 14 decisions. In 60 sessions 66 people vanished beside a door and
were seen again: 49 came back into the room, 16 were behind that door, and one was somewhere else.

And when he is not where the news has him, there are other places: where she saw him last, and where he
spends this hour of the day. rt_life_12 went in and out of one wing of Cloud Ruler Temple four times, because
the save had Martin there, and then to a Martina at the University (AI-615).
"""

from __future__ import annotations

import math
import re
import struct
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path
from typing import Any, NamedTuple

from vibqa.compare import ess_diff
from vibqa.play import protocol as P
from vibqa.play import switches
from vibqa.play.state.memory import world_memory

_ACTORS = (50, 51)  # people and creatures in a save
_OWN_FLAGS, _CREATED, _MOVED, _OTHER_CELL = 0x1, 0x2, 0xC, 0x80000000
_OFF = 0x820  # switched off or deleted
_HOME_WORLD = 0x11  # ExtraPersistentCell
_DEAD = (1, 2)
_MADE = 0xFF000000  # from here on things made while she plays: no file places them
_THING = 49  # a placed thing in a save
_TAKEN = 0x20  # deleted: for a thing with an owner, out of the world and in somebody's pack
_HELD_BY = 0x22  # ExtraReferencePointer: who has the thing, and on theirs the thing itself
_BARE = 0x10000  # the change that a plant was picked and has yet to grow back
_NOWHERE = (0.0, 0.0, 0.0)
_GROUND = 2000.0  # to the nearest point of the path grid
_AT_DOOR = 300.0  # units from a door at which one who vanishes has gone through it
_IN_SIGHT = 3000.0  # outdoors people farther off than this may only have left the loaded area
_JUMP = 600.0  # units in one step: she was moved herself
_HOUR = 1.0  # game hours: news younger than this is good
_LOOK_AGAIN = 3.0  # game hours until one who was not there may have come back


class Place(NamedTuple):
    cell: int  # a room, or the world outdoors. 0 when the save does not say
    pos: tuple[float, float, float]
    flags: int | None  # of the form, when the save has them
    dead: bool
    door: str = ""  # she saw them go through this one
    news: str = ""  # why there, when neither the save nor a door says so
    holder: int = 0  # of a thing: who has it. It is where they are
    kept: bool = False  # ...and that is a chest, nobody who walks about

    @property
    def gone(self) -> bool:
        return bool((self.flags or 0) & _OFF)

    @property
    def brought_on(self) -> bool:
        return self.flags is not None and not self.gone


@lru_cache(maxsize=2)
def _people(path: str, size: int, mtime_ns: int) -> tuple[Any, dict[int, Any]]:
    save = ess_diff.parse_ess(Path(path))
    return save, {rec.form_id: rec for rec in save.change_records if rec.form_type in _ACTORS}


@lru_cache(maxsize=2)
def _spent(path: str, size: int, mtime_ns: int) -> tuple[frozenset[int], frozenset[int]]:
    """The things this save has switched off, and the plants in it that have been picked bare. A Nirnroot is
    switched off when it is picked and never grows again."""
    save, off, bare = _people(path, size, mtime_ns)[0], set(), set()
    for rec in save.change_records:
        if rec.form_type != _THING:
            continue
        if rec.flags & _BARE:
            bare.add(rec.form_id)
        if rec.flags & _OWN_FLAGS and not rec.flags & _CREATED and (
                (ess_diff._parse_world_actor_or_refr(rec, save) or {}).get("form_flags") or 0) & _OFF:
            off.add(rec.form_id)
    return frozenset(off), frozenset(bare)


def _plants(session: Any, path: Path) -> None:
    """batch1_knight_216 walked between two Nirnroots, 421 m apart, that were picked long ago. The files have
    them where they grew, and only the save knows better."""
    plants = getattr(getattr(session, "world", None), "plants_of", None)
    if plants is None:
        return
    try:
        stat = path.stat()
        off, bare = _spent(str(path), stat.st_size, stat.st_mtime_ns)
    except (AttributeError, OSError, ValueError, IndexError, struct.error):
        return
    memory = world_memory(session)
    memory.gathered_plants.update(map(P.fmt_id, plants(off)))
    memory.bare_plants = plants(bare)


def picked(session: Any) -> set[int]:
    """Plants with nothing on them, by the last save and by what she has done since."""
    memory = world_memory(session)
    return {*memory.bare_plants, *filter(None, map(P.parse_hex_id, memory.gathered_plants))}


def _place(save: Any, rec: Any) -> Place | None:
    at = 16 if rec.flags & _OTHER_CELL else 0
    if rec.flags & _CREATED:
        return None
    if not rec.flags & _MOVED:  # where they stood from the start, if the game has not switched them off or on
        known = rec.flags & _OWN_FLAGS and len(rec.data) >= 4
        return Place(0, _NOWHERE, int.from_bytes(rec.data[:4], "little"), False) if known else None
    if len(rec.data) < at + 16:
        return None
    raw, *pos = struct.unpack_from("<I3f", rec.data, at)
    cell = ess_diff.resolve_iref(raw, save.form_ids) if raw else 0
    more = ess_diff._parse_world_actor_or_refr(rec, save) or {}
    tail = more.get("actor_tail")
    if not cell:
        cell = next((row[1] for row in more.get("extras") or () if row[0] == _HOME_WORLD), 0)
    return Place(cell, tuple(pos), more.get("form_flags"),
                 isinstance(tail, dict) and tail.get("life_state") in _DEAD)


def _news(session: Any) -> Callable[[int], Place | None]:
    """Asks the last save about one reference, and where that is silent, the switch that they hang on."""
    last = world_memory(session).last_save
    ask = read(last[0]) if last else None

    def tell(ref: int) -> Place | None:
        place = ask(ref) if ask else None
        if (place is None or place.flags is None) and switches.keeps_out(session, ref):
            return Place(0, _NOWHERE, _OFF, False)
        return place

    return tell


def read(path: Path | None) -> Callable[[int], Place | None] | None:
    """Asks the save about one reference. None when there is no readable save."""
    try:
        stat = path.stat()
        save, people = _people(str(path), stat.st_size, stat.st_mtime_ns)
    except (AttributeError, OSError, ValueError, IndexError, struct.error):
        return None

    def ask(ref: int) -> Place | None:
        rec = people.get(ref)
        return _place(save, rec) if rec is not None else None

    return ask


@lru_cache(maxsize=2)
def _things(path: str, size: int, mtime_ns: int) -> dict[int, Any]:
    """The placed things that have been moved, taken or switched since the game began."""
    return {rec.form_id: rec for rec in _people(path, size, mtime_ns)[0].change_records
            if rec.form_type == _THING and not rec.flags & _CREATED}


@lru_cache(maxsize=256)
def _keeper(path: str, size: int, mtime_ns: int, number: int) -> int | None:
    """Who has a note of this thing on them. Of somebody whom the files do not keep loaded the game writes no
    note on the thing itself. The goblin with the staff of "Goblin Trouble" fell beside Brienne, and was not
    searched: nobody had it any more, she was told."""
    note = struct.pack("<BI", _HELD_BY, number)
    return next((ref for rows in (_people(path, size, mtime_ns)[1], _things(path, size, mtime_ns))
                 for ref, rec in rows.items() if note in bytes(rec.data)), None)


def _thing(session: Any) -> Callable[[int], Place | None]:
    """Asks the last save where a placed thing is now: with whoever has picked it up, or nowhere when nobody
    has it any more. None: as the files have it.

    A goblin chief took the staff that "Goblin Trouble" is about as Mograsha came in. He was killed and not
    searched, and for three sessions they looked where it had stood."""
    last = world_memory(session).last_save
    try:
        stat = last[0].stat()
        key = (str(last[0]), stat.st_size, stat.st_mtime_ns)
        (save, people), things = _people(*key), _things(*key)
    except (TypeError, AttributeError, OSError, ValueError, IndexError, struct.error):
        return lambda ref: None

    def tell(ref: int) -> Place | None:
        if (rec := things.get(ref)) is None:
            return None
        if not rec.flags & (_OWN_FLAGS | _MOVED):
            return None
        more = ess_diff._parse_world_actor_or_refr(rec, save) or {}
        if not (more.get("form_flags") or 0) & _TAKEN:
            place = _place(save, rec)
            return place if place and place.cell and not place.gone else None
        who = next((row[1] for row in more.get("extras") or () if row[0] == _HELD_BY), None)
        # A thing that no record of the save refers to is not in its table of forms: nobody has it.
        number = save.form_ids.index(ref) if ref in save.form_ids else None
        if who is None and number is not None:
            who = _keeper(*key, number)
        theirs = people.get(who) or things.get(who)
        if who == P.PLAYER_REF or theirs is None or number is None or (
                struct.pack("<BI", _HELD_BY, number) not in bytes(theirs.data)):
            return Place(0, _NOWHERE, _OFF, False)
        place = _place(save, theirs)
        cell, pos = (place.cell, place.pos) if place and place.cell else session.world.stood(who)
        return Place(cell, pos, None, False, holder=who, kept=who not in people) if cell else None

    return tell


def thing(session: Any, ref: int | None) -> Place | None:
    """Where this placed thing is by the last save, if not where the files have it."""
    return _thing(session)(ref) if ref else None


def saved(session: Any, path: Path) -> None:
    """The session has a new save, or begins from this one. It knows better than an older sight."""
    memory = world_memory(session)
    memory.last_save = (path, _hours(session))
    _plants(session, path)
    memory.missed = {}
    if left := memory.left:
        ask = read(path)
        memory.left = {ref: at for ref, at in left.items() if not ask or ask(P.parse_hex_id(ref)) is None}


def observe(session: Any, before: dict[str, Any], after: dict[str, Any]) -> None:
    """After each step: who has gone through a door in her sight, and who is back."""
    behind = getattr(getattr(session, "world", None), "behind", None)
    if not behind or any(o.get("mode") != 1 or not o.get("nearby_ok") or not o.get("pos")
                         for o in (before, after)):
        return
    was, now = ({e.get("ref") for e in o.get("nearby") or () if P.FORM_TYPES.get(e.get("ft")) == "NPC_"}
                for o in (before, after))
    _meet(session, after)
    left = world_memory(session).left
    for ref in now if left else ():
        left.pop(P.fmt_id(P.parse_hex_id(ref)), None)
    if not was - now or math.dist(before["pos"][:2], after["pos"][:2]) > _JUMP or not (
            session.world.same_space(before.get("cell_id"), after.get("cell_id"))):
        return
    missing = {P.fmt_id(P.parse_hex_id(ref)) for ref in was - now}
    rows = P.nearby_raw(before)
    for person in rows:
        if person["ref"] not in missing or person["dead"] or (
                person["dist"] > _IN_SIGHT and not P.is_interior(before)):
            continue
        near = sorted((gap, r["ref"]) for r in rows if r["type"] == "DOOR"
                      and (gap := math.dist(r["pos"], person["pos"])) <= _AT_DOOR and behind(r["ref"]))
        if near:
            cell, pos = behind(near[0][1])
            left[person["ref"]] = Place(cell, tuple(pos), 0, False, near[0][1])


def left(session: Any, ref: str) -> Place | None:
    """Where this person went before her eyes."""
    return world_memory(session).left.get(ref)


def not_here(session: Any, hit: dict[str, Any]) -> bool:
    """Whether the news has someone here whom she would see if they still were."""
    obs = session.cur
    return bool(hit.get("at_save") and obs.get("nearby_ok") and obs.get("pos")
                and session.world.same_space(hit.get("cell"), obs.get("cell_id"))
                and (P.is_interior(obs) or math.dist(obs["pos"][:2], hit["pos"][:2]) <= _IN_SIGHT))


def _meet(session: Any, obs: dict[str, Any]) -> None:
    """Where she sees everybody, and when."""
    memory = world_memory(session)
    met, missed = memory.met, memory.missed
    here, hours = P.parse_hex_id(obs.get("cell_id")), _hours(session)
    known, bodies = getattr(session.world, "person", None), _bodies(session)
    for e in obs.get("nearby") or ():
        if P.FORM_TYPES.get(e.get("ft")) == "CREA":  # a beast too. Its kind comes back after days, alive
            ref = P.parse_hex_id(e.get("ref"))
            if ref and ref < _MADE and bool(e.get("dead")) != (ref in bodies):
                (bodies.append if e.get("dead") else bodies.remove)(ref)
            continue
        if e.get("dead") and known and P.FORM_TYPES.get(e.get("ft")) == "NPC_":
            ref = P.parse_hex_id(e.get("ref"))
            if ref not in bodies and known(ref):
                bodies.append(ref)
            continue
        if P.FORM_TYPES.get(e.get("ft")) == "NPC_" and not e.get("dead") and e.get("pos") and here:
            ref = P.parse_hex_id(e.get("ref"))
            met[ref] = (hours, Place(here, tuple(e["pos"]), 0, False, news="where you last saw them"))
            missed.pop(ref, None)


def _bodies(session: Any) -> list[int]:
    """The people and beasts that she has seen dead. Kept with the save, which does not tell it of everybody:
    it had Jayred where he fell, and not a word that he was dead."""
    state = getattr(session, "_stash", None)
    return state.setdefault("seen_dead", []) if isinstance(state, dict) else world_memory(session).seen_dead


def missed(session: Any, hits: list[dict[str, Any]]) -> bool:
    """Take note of everybody who is not where the news has them. Whether there was anybody new."""
    book, new = world_memory(session).missed, False
    for hit in hits:
        if not hit.get("dead") and not_here(session, hit):
            _, spots = book.get(ref := P.parse_hex_id(hit["at_save"]), (0.0, ()))
            spot = (P.parse_hex_id(hit["cell"]), tuple(hit["pos"]))
            new = new or spot not in spots
            book[ref] = (_hours(session), (*spots, spot))
    return new


def _about(session: Any, place: Place, cell: int, pos: Any) -> bool:
    """Whether this is the same room, or in the open within sight of it."""
    world = session.world
    return world.same_space(P.fmt_id(world.cell_at(place.cell, place.pos) or 0), P.fmt_id(cell)) and (
        not world.worldspace(P.fmt_id(cell)) or math.dist(place.pos[:2], pos[:2]) <= _IN_SIGHT)


def _searched(session: Any, place: Place, spots: tuple) -> bool:
    return any(_about(session, place, *spot) for spot in spots)


def _elsewhere(session: Any, ref: int, spots: tuple) -> Place | None:
    """Where else one may be who was not there."""
    met = world_memory(session).met.get(ref)
    day = getattr(session.world, "routine", lambda *_: ())
    routine = day(ref, session.cur.get("game_hour"), stages(session))
    for place in (*([met[1]] if met else ()),
                  *(Place(cell, pos, 0, False, news="where they spend this hour of the day")
                    for cell, pos in routine)):
        if not _searched(session, place, spots):
            return place
    return None


def _by_now(session: Any, ref: int, place: Place, ago: float) -> Place | None:
    """Where the day of this person has taken them since the save, when they kept to it at the time.
    rt_life_14 went to the hall of Castle Anvil at half past six, because the Countess had sat there at nine
    in the morning (AI-632)."""
    hour, day = session.cur.get("game_hour"), getattr(session.world, "routine", None)
    if day is None or ago < _HOUR or not isinstance(hour, (int, float)):
        return None
    then, now = (day(ref, at % 24, stages(session)) for at in (hour - ago, hour))
    if not then or not now or not _about(session, place, *then[0]) or _about(session, place, *now[0]):
        return None
    return Place(*now[0], 0, False, news="where they spend this hour of the day")


def stages(session: Any) -> dict[int, int]:
    """How far each quest is that somebody's day may depend on."""
    return {int(key[1:], 16): value["stage"] for key, value in (session.cur.get("watch") or {}).items()
            if re.fullmatch(r"q[0-9A-Fa-f]{8}", key) and isinstance(value, dict)
            and type(value.get("stage")) is int and 0 <= value["stage"] <= 255}


def _hours(session: Any) -> float:
    state = getattr(session, "_stash", None)
    return float(state.get("hours") or 0.0) if isinstance(state, dict) else 0.0


def of(session: Any) -> Callable[[int], Place | None] | None:
    memory = world_memory(session)
    last, seen, met, book = memory.last_save, memory.left, memory.met, memory.missed
    ask, bodies, thing = _news(session), _bodies(session), _thing(session)

    def tell(ref: int) -> Place | None:
        place = seen.get(P.fmt_id(ref)) or ask(ref) or thing(ref)
        if place and ref in bodies:
            return place._replace(dead=True)
        if place and (place.dead or place.gone):
            return place
        since = last[1] if last else 0.0
        if not (place and place.door) and ref in met and (not last or met[ref][0] > last[1]):
            since, place = met[ref]  # she saw them after that save
        when, spots = book.get(ref, (0.0, ()))
        if place and not place.door and (now := _by_now(session, ref, place, _hours(session) - since)):
            place = now
        if not place or not spots or _hours(session) - when > _LOOK_AGAIN or not (
                _searched(session, place, spots)):
            return place
        return _elsewhere(session, ref, spots) or place._replace(flags=_OFF, door="")

    return tell


def lost(session: Any, ref: int) -> bool:
    """Dead or taken out of the world by the last save. Whoever it says nothing of is as the game began."""
    place = _news(session)(ref)
    return bool(place and (place.dead or place.gone))


def all_dead(session: Any, name: str) -> bool:
    """Everybody of this name is dead for good, by the last save or by what she has seen."""
    people = getattr(getattr(session, "world", None), "people_called", lambda _: ())(name)
    last = world_memory(session).last_save
    ask, bodies = read(last[0]) if last and people else None, _bodies(session)
    rise = getattr(session, "revived", None) or ()  # the quest brings them back (revived.py)
    return bool(people) and not any(P.fmt_id(ref) in rise for ref in people) and all(
        ref in bodies or ask and (place := ask(ref)) and place.dead for ref in people)


def not_in_world(session: Any, name: str) -> bool:
    """Nobody of this name is to be met: each is dead or switched off. An attack on the chapel of Cheydinhal
    takes the healer Ohtesse out of the game, alive, and no script ever brings her back."""
    people = getattr(getattr(session, "world", None), "people_called", lambda _: ())(name)
    memory = world_memory(session)
    if not people or not memory.last_save:
        return False
    bodies, rise, since = _bodies(session), getattr(session, "revived", None) or (), memory.last_save[1]
    return not any(P.fmt_id(ref) in rise or ref in memory.met and memory.met[ref][0] > since for ref in people
                   ) and all(ref in bodies or lost(session, ref) for ref in people)


def label(session: Any, hits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Say how old the news is, and put people outdoors on the ground: the game keeps no height for them
    while they walk far away from her."""
    last = world_memory(session).last_save
    for hit in hits:
        if news := hit.pop("news", None):
            hit["seen"] = news
            continue
        if door := hit.pop("left_by", None):
            hit["seen"] = f"you saw them leave through {session.name_of(door, None) or 'a door'}"
            continue
        if not hit.get("at_save") or not last:
            continue
        if who := hit.pop("held_by", None):
            hit["seen"] = f"{session.name_of(who, None) or 'somebody'} ({who}) has it by the last save"
            continue
        ago = _hours(session) - last[1]
        hit["seen"] = f"{'dead ' if hit.get('dead') else ''}here at the last save, " + (
            f"{ago:.0f} game hours ago" if ago >= 1.5 else "within the last hour or so")
        if hit.get("worldspace") and hit["pos"][2] == 0:
            world = int(hit["worldspace"], 16)
            grid = getattr(getattr(session, "nav", None), "for_world", lambda _: None)(world)
            near = grid.near(*hit["pos"][:2], _GROUND) if grid else []
            if near:
                hit["pos"] = [*hit["pos"][:2], grid.pts[min(near)[1]][2]]
    return hits
