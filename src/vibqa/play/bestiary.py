"""What the game's data tells of every kind of enemy, the same for each character and driver (AI-639).

The user: "We need general knowledge for different enemy types. Ghosts only attack with cold and shields don't
block it, better to attack than block. Other enemy types as well." And of summoned creatures: "it just gets
resummoned. Going after the one casting it is more beneficial".

Nothing here is entered by hand for a kind. A creature's record says what its claws do, its spells what it
casts at a touch and from afar and what it summons, its abilities what it withstands. A person's race adds to
that.

A shield stops blows and never magic (Actor::AttackHandling asks for the shield, MagicCaster::GetTouchTarget
does not). Over 23,044 recorded hits: a Timber Wolf took 9 health unblocked and 4 blocked, a Ghost 6 and 6, a
Will-o-the-Wisp 22 and 22, and the touch of Gable the Traitor 8 and 9.
"""

from __future__ import annotations

import re
import struct
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

from vibqa.play import esm_names as E
from vibqa.play import protocol as P

SELF, TOUCH, TARGET = 0, 1, 2  # ranges
_DISEASE, _ABILITY = 1, 4  # SPIT types
_SWIMS, _MOVES = 0x10, 0x70  # among the flags of a creature: swims, and swims, flies or walks
ELEMENTS = {"FIDG": "fire", "FRDG": "frost", "SHDG": "shock"}
HARM = {**ELEMENTS, "DGHE": "magic", "ABHE": "magic"}  # costs health
ILLS = {"PARA": "paralyze", "SLNC": "silence", "DIAR": "eat away armor", "DIWE": "eat away weapons",
        "BRDN": "weigh you down", "DGSP": "drain magicka", "ABSP": "drain magicka"}
STANDS = {"FI": "fire", "FR": "frost", "SH": "shock", "MA": "magic", "PO": "poison", "PA": "paralysis",
          "NW": "plain weapons"}
WORDS = {"paralysis": "paralyzing", "plain weapons": "plain weapons"}
NOTHING, LITTLE, MUCH = 100, 50, 20  # percent withstood, and percent more taken
MAGIC_WAYS = (3, 4)  # CombatController::MELEE_MAGIC, RANGED_MAGIC
NAMED = 3  # creatures it summons that are named
AGAIN = 10  # seconds from one cast of a spell to the next, about
# The script of an actor that dies, waits and then brings back itself, not somebody else.
_FALLS = re.compile(r"^\s*begin\s+ondeath\b", re.I | re.M)
_WAITS = re.compile(r"^[^;\n]*[-+]\s*getsecondspassed\b", re.I | re.M)
_RISES = re.compile(r"^\s*resurrect(?:\s+[01])?\s*(?:;.*)?$", re.I | re.M)


@dataclass(frozen=True)
class Kind:
    """One creature or person as it is at the level of the character."""

    name: str = ""
    person: bool = False
    blow: float = 0.0  # what claws or fists do
    armed: bool = False
    touch: dict[str, float] = field(default_factory=dict)  # element: health it costs at most
    far: dict[str, float] = field(default_factory=dict)
    ills: tuple[str, ...] = ()
    stands: dict[str, int] = field(default_factory=dict)  # percent withstood, below 0 for a weakness
    summons: tuple[str, ...] = ()  # base IDs
    regrows: float = 0.0  # health a second that it gets back by itself
    gives_back: int = 0  # percent of a blow
    drains: float = 0.0  # health a second that its touch or spell takes from her and gives to it
    rises: bool = False  # it can stand up again soon after it falls

    @property
    def takes_back(self) -> float:
        """Health a second that it has again while the fight goes on."""
        return self.regrows + self.drains

    @property
    def magic_only(self) -> bool:
        """Its blows do nothing of themselves: all it does is magic, and no shield stops that."""
        return not self.person and self.blow <= 0 and not self.armed and bool(self.touch or self.ills)

    def takes(self, element: str) -> float:
        """The share of a spell's damage that reaches it."""
        share = 1.0 - self.stands.get("magic", 0) / 100.0
        if element in self.stands:
            share *= 1.0 - self.stands[element] / 100.0
        return max(0.0, share)


@dataclass(frozen=True)
class Book:
    actors: dict[int, tuple[str, bool, float, tuple[int, ...], tuple[int, ...]]] = field(default_factory=dict)
    spells: dict[int, tuple[int, tuple[tuple[str, int, int, int], ...]]] = field(default_factory=dict)
    lists: dict[int, tuple[bool, tuple[tuple[int, int], ...]]] = field(default_factory=dict)
    arms: frozenset[int] = frozenset()  # weapons, and lists that hold one
    conjured: dict[str, str] = field(default_factory=dict)  # effect code: the base it summons
    lasting: dict[str, float] = field(default_factory=dict)  # summoned base: seconds it stays at most
    rising: frozenset[int] = frozenset()  # actors whose script brings them back to life
    swimmers: frozenset[int] = frozenset()  # creatures that swim and neither walk nor fly

    def known(self, fid: int, level: int | None, seen: tuple[int, ...] = ()) -> set[int]:
        """The spells behind this entry of a spell list. `level`: hers, None for whatever there is."""
        if fid in self.spells:
            return {fid}
        every, rows = self.lists.get(fid, (True, ()))
        if fid in seen:
            return set()
        if level is not None:
            rows = tuple(r for r in rows if r[0] <= level)
            if not every and rows:
                top = max(r[0] for r in rows)
                rows = tuple(r for r in rows if r[0] == top)
        return set().union(set(), *(self.known(f, level, (*seen, fid)) for _, f in rows))


BOOK = Book()  # the game's own data: one for everybody in this process


def use(book: Book) -> Book:
    global BOOK
    BOOK = book
    for known in (_kind, _summons, healers):
        known.cache_clear()
    return book


def load(master: Path, plugins: E.Plugins = None) -> Book:
    return _load(*E.active(master, plugins))


@lru_cache(maxsize=2)
def _load(paths: E.Files, _: str) -> Book:
    actors: dict[int, tuple] = {}
    races: dict[int, tuple[int, ...]] = {}
    spells: dict[int, tuple] = {}
    lists: dict[int, tuple] = {}
    items: dict[int, tuple[int, ...]] = {}
    weapons: set[int] = set()
    swimmers: set[int] = set()
    conjured: dict[str, str] = {}
    scripts: dict[int, int] = {}
    revive: set[int] = set()
    kinds = {b"SCPT", b"MGEF", b"SPEL", b"LVSP", b"LVLI", b"WEAP", b"RACE", b"CREA", b"NPC_"}

    def links(pairs: list, want: bytes) -> tuple[int, ...]:
        return tuple(struct.unpack_from("<I", raw)[0] for tag, raw in pairs if tag == want and len(raw) >= 4)

    for kind, fid, data in E.records(paths, kinds):
        pairs = [(tag, bytes(raw)) for tag, raw in E._subrecords(data)]
        subs = dict(pairs)
        raw = subs.get(b"DATA", b"")
        if kind == b"WEAP":
            weapons.add(fid)
        elif kind == b"SCPT":
            if rises(E._zstr(subs.get(b"SCTX", b""))):
                revive.add(fid)
        elif kind == b"MGEF":
            code = subs.get(b"EDID", b"")[:4].decode("latin-1")
            if code.startswith("Z") and len(raw) >= 12:
                conjured[code] = P.fmt_id(struct.unpack_from("<I", raw, 8)[0]) or ""
        elif kind == b"SPEL":
            spells[fid] = (struct.unpack_from("<I", subs.get(b"SPIT", b"\0" * 4))[0], tuple(
                (v[:4].decode("latin-1"), *struct.unpack_from("<I", v, 4),
                 *struct.unpack_from("<II", v, 12)) for tag, v in pairs
                if tag == b"EFIT" and len(v) >= 20))
        elif kind in (b"LVSP", b"LVLI"):
            rows = tuple((struct.unpack_from("<H", v)[0], E.level_form(v))
                         for tag, v in pairs if tag == b"LVLO" and len(v) in (8, 12))
            if kind == b"LVLI":
                items[fid] = tuple(f for _, f in rows)
            else:
                lists[fid] = bool((subs.get(b"LVLF") or b"\0")[0] & 1), rows
        elif kind == b"RACE":
            races[fid] = links(pairs, b"SPLO")
        else:
            person, own = kind == b"NPC_", links(pairs, b"SPLO")
            scripts.update((fid, script) for script in links(pairs, b"SCRI"))
            if not person and only_swims(subs.get(b"ACBS")):
                swimmers.add(fid)
            blow = struct.unpack_from("<H", raw, 10)[0] if not person and len(raw) >= 12 else 0
            actors[fid] = (E._zstr(subs.get(b"FULL", b"")), person, float(blow), own,
                           links(pairs, b"CNTO"), links(pairs, b"RNAM") if person else ())
    arms = set(weapons)
    while more := {f for f, holds in items.items() if f not in arms and arms.intersection(holds)}:
        arms |= more
    actors = {fid: (name, person, blow, (*own, *(races.get(race[0], ()) if race else ())), pack)
              for fid, (name, person, blow, own, pack, race) in actors.items()}
    lasting: dict[str, float] = {}
    for _, effects in spells.values():
        for code, _, seconds, _ in effects:
            if (base := conjured.get(code)) and seconds:
                lasting[base] = max(lasting.get(base, 0.0), float(seconds))
    return Book(actors, spells, lists, frozenset(arms), conjured, lasting,
                frozenset(fid for fid, script in scripts.items() if script in revive), frozenset(swimmers))


def only_swims(acbs: bytes | None) -> bool:
    """By the basic data of a creature: a fish."""
    return bool(acbs) and acbs[0] & _MOVES == _SWIMS


def rises(script: str) -> bool:
    """Whether an actor with this script comes back to life by itself a while after its death. Raven and Ruma
    Camoran do 22 s later, as long as their father lives. Urzara killed them again and again beside him."""
    return all(part.search(script) for part in (_FALLS, _WAITS, _RISES))


def _fid(value: Any) -> int:
    return value if isinstance(value, int) else P.parse_hex_id(value) or 0


def _id(value: Any) -> str:
    return P.fmt_id(_fid(value)) or ""


def level_of(session: Any) -> int | None:
    level = (getattr(session, "saved_stats", None) or {}).get("level")
    return int(level) if isinstance(level, (int, float)) and level > 0 else None


def kind(base: Any, level: int | None = None) -> Kind:
    """What is known of this kind. Of one that the data does not know, nothing."""
    return _kind(_fid(base), level)


@lru_cache(maxsize=4096)
def _kind(fid: int, level: int | None) -> Kind:
    if fid not in BOOK.actors:
        return Kind()
    name, person, blow, known, pack = BOOK.actors[fid]
    touch: dict[str, float] = {}
    far: dict[str, float] = {}
    stands: dict[str, int] = {}
    ills: list[str] = []
    regrows, gives_back, drains = 0.0, 0, 0.0
    for spell in sorted(set().union(set(), *(BOOK.known(f, level) for f in known))):
        sort, effects = BOOK.spells[spell]
        if sort == _DISEASE:
            continue
        for code, size, seconds, reach in effects:
            if sort == _ABILITY:
                if (what := STANDS.get(code[2:])) and code[:2] in ("RS", "WK"):
                    stands[what] = stands.get(what, 0) + (size if code[:2] == "RS" else -size)
                regrows += size if code == "REHE" else 0
                gives_back += size if code == "REDG" else 0
            elif reach != SELF:
                if code == "ABHE":
                    drains = max(drains, size * max(1, seconds) / max(AGAIN, seconds))
                if what := HARM.get(code):
                    where = touch if reach == TOUCH else far
                    where[what] = max(where.get(what, 0.0), float(size * max(1, seconds)))
                elif (ill := ILLS.get(code)) and ill not in ills:
                    ills.append(ill)
    return Kind(name, person, blow, bool(BOOK.arms.intersection(pack)), touch, far, tuple(ills), stands,
                _summons(fid), regrows, gives_back, drains, fid in BOOK.rising)


@lru_cache(maxsize=64)
def healers(level: int | None = None) -> dict[str, str]:
    """Base to name of every kind that has health back while the fight goes on."""
    known = {fid: _kind(fid, level) for fid in BOOK.actors}
    return {f"{fid:08X}": k.name for fid, k in known.items() if k.name and k.takes_back > 0}


@lru_cache(maxsize=4096)
def _summons(fid: int) -> tuple[str, ...]:
    """What it can summon at any level."""
    known = BOOK.actors[fid][3] if fid in BOOK.actors else ()
    codes = {e[0] for f in known for s in BOOK.known(f, None) for e in BOOK.spells[s][1]}
    return tuple(sorted({BOOK.conjured[c] for c in codes if c in BOOK.conjured}))


def summons(base: Any) -> tuple[str, ...]:
    return _summons(_fid(base))


def lasts(base: Any) -> float | None:
    """Seconds a summoned creature of this kind stays, None for one that nobody summoned."""
    return BOOK.lasting.get(_id(base))


def magic(base: Any, way: Any = None) -> bool:
    """Whether what it does to her now is magic, which goes through a shield. `way`: its strategy in the fight
    as the game has it."""
    return way in MAGIC_WAYS or kind(base).magic_only


def through(base: Any, code: str) -> float:
    """The share of the damage of a spell with this effect that reaches this kind."""
    return kind(base).takes(HARM.get(code, "magic"))


def caster(rows: list[dict[str, Any]], summoned: Any) -> dict[str, Any] | None:
    """Who of these has summoned a creature of this kind: the nearest to it that can."""
    base, at = _id(summoned.get("base")), summoned.get("pos")
    able = [r for r in rows if r is not summoned and not r.get("dead") and base in summons(r.get("base"))]
    return min(able, default=None, key=lambda r: sum(
        (float(a) - float(b)) ** 2 for a, b in zip(r["pos"][:3], at[:3], strict=False)) if at and r.get("pos")
        else 0.0)


def _list(words: Any) -> str:
    words = list(dict.fromkeys(words))
    return " and ".join(filter(None, (", ".join(words[:-1]), words[-1]))) if words else ""


def tells(base: Any, level: int | None = None) -> str:
    """What to bear in mind in a fight with one of these, in a few short sentences."""
    it, out = kind(base, level), []
    near = [w for w, _ in sorted(it.touch.items(), key=lambda r: -r[1])]
    if it.magic_only:
        what = f" ({_list(near)})" if near else ""
        out.append(f"Its touch{what} goes through a shield: strike, do not block.")
    elif near and not it.person:
        out.append(f"It has a touch of {_list(near)} besides its blows, and no shield stops that.")
    if it.far:
        out.append(f"Throws {_list(it.far)} from afar.")
    if it.ills:
        out.append(f"Can {_list(it.ills)}.")
    if it.summons:
        names = dict.fromkeys(kind(s).name for s in it.summons)
        named = _list(filter(None, names)) if len(names) <= NAMED else "creatures"
        out.append(f"Summons {named}: strike it first, what it summoned goes when it falls.")
    if weak := [w for w, n in sorted(it.stands.items(), key=lambda r: r[1]) if n <= -MUCH]:
        out.append(f"Weak to {_list(weak)}.")
    if none := [w for w, n in it.stands.items() if n >= NOTHING and w != "plain weapons"]:
        out.append(f"Feels no {_list(none)}.")
    if some := [w for w, n in it.stands.items() if LITTLE <= n < NOTHING and w != "plain weapons"]:
        out.append(f"Feels little of {_list(some)}.")
    if it.regrows:
        out.append(f"Heals {it.regrows:g} health a second by itself: stay on it until it falls, or leave it.")
    if it.gives_back:
        out.append(f"{it.gives_back}% of each blow comes back to you.")
    if it.rises:
        out.append("Can stand up again some seconds after it falls: go first for those who stay down.")
    return " ".join(out)


def annotate(session: Any, visible: dict[str, Any]) -> None:
    """The list of what is near says of each kind of enemy how it fights, once a kind."""
    raw = P.nearby_raw(getattr(session, "cur", None) or {})
    rows = {r["ref"]: r for r in raw}
    foes = [r for r in raw if r["type"] in ("CREA", "NPC_") and r["hostile"] and not r["dead"]]
    said: set[str] = set()
    for row in visible.get("nearby") or ():
        it = rows.get(row.get("ref"))
        if it is None or it not in foes:
            continue
        if (stays := lasts(it["base"])) is not None:
            by = caster(foes, it)
            named = getattr(session, "name_of", None)
            who = (named(by["ref"], by["base"]) if named and by else None) or (by and kind(by["base"]).name)
            row["summoned"] = (f"by {who}, who can do it again: strike that one first" if who
                               else f"it goes by itself within {stays:.0f} s")
        if it["base"] not in said and (text := tells(it["base"], level_of(session))):
            row["known"] = text
        said.add(it["base"])
