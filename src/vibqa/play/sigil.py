"""Sigil stones: each gate she closes gives one, and each puts an enchantment on a thing of hers, for good
and for nothing (AI-891). The user: use them, "as they improve the characters gear in various ways". Urzara
carried six and Elara eight, and no code knew what they were for.

A stone has one effect for a weapon and another for what is worn. The game takes plain things only, and makes
a new thing of them: in full condition, off, and with the name that was typed."""

from __future__ import annotations

import dataclasses
import mmap
import re
import struct
from functools import lru_cache
from pathlib import Path
from typing import Any, NamedTuple

from vibqa.play import belongings, bonuses, chores, foes, immunity, kit, loot, made_gear, market, skills
from vibqa.play import esm_names as E
from vibqa.play import magic as M
from vibqa.play import protocol as P

KIND = "sigil_stone"  # the menu
TAB = "Miscellaneous tab"
NAME_FIELD, ITEM_FIELD = "sigil_name_background", "sigil_item_enchant_rect"
# What a point of an effect is worth on a weapon, like `made_gear.WORTH` for what is worn. A foe that runs
# away or falls silent is no help to a fighter.
HARMS = {"Absorb Health": 0.5, "Fire Damage": 0.4, "Frost Damage": 0.4, "Shock Damage": 0.4,
         "Damage Health": 0.35, "Absorb Fatigue": 0.06, "Damage Fatigue": 0.05, "Absorb Magicka": 0.06}
LEAST = 1.0  # a use worth less than this is none: a better stone may come for that piece
MOST = 6  # stones in a row
NAMES = {
    "Shield": "Shielding", "Resist Magic": "Warding", "Fire Shield": "Embers", "Frost Shield": "Rime",
    "Shock Shield": "Storms", "Fortify Health": "Vigor", "Fortify Magicka": "Magicka",
    "Fortify Fatigue": "Stamina", "Feather": "Lightness", "Spell Absorption": "Absorption",
    "Resist Disease": "Health", "Chameleon": "Shadows", "Resist Fire": "Fire Warding",
    "Resist Frost": "Frost Warding", "Resist Shock": "Shock Warding", "Absorb Health": "Leeching",
    "Fire Damage": "Fire", "Frost Damage": "Frost", "Shock Damage": "Lightning", "Damage Health": "Wounding",
}


class Stone(NamedTuple):
    name: str  # "Transcendent Sigil Stone": all of one rank bear it, whatever they do
    strike: list[dict[str, Any]]
    wear: list[dict[str, Any]]


class Use(NamedTuple):
    worth: float
    stone: str
    piece: str
    name: str  # of the piece
    called: str  # what it is to be called
    does: list[str]


@lru_cache(maxsize=2)
def _load(master: Path, size: int, mtime_ns: int) -> dict[str, Stone]:
    bases, found = {}, {}
    with master.open("rb") as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as mapping:
        with memoryview(mapping) as buf:
            for kind, fid, data in E.group_records({b"MGEF", b"SGST"}, buf, 0, len(buf)):
                subs = list(E._subrecords(data))
                fields = dict(subs)
                if kind == b"MGEF":
                    flags, tag = fields.get(b"DATA", b""), fields.get(b"EDID", b"").rstrip(b"\0")
                    if len(tag) == 4 and len(flags) >= 4 and (label := E._zstr(fields.get(b"FULL", b""))):
                        bases[tag] = M._BaseEffect(label, struct.unpack_from("<I", flags)[0])
                elif (label := E._zstr(fields.get(b"FULL", b""))) and b"SCRI" not in fields:
                    found[f"{fid:08X}"] = label, M._effect_entries(subs)
    out = {}
    for fid, (label, entries) in found.items():
        effects = M._describe_entries(entries, bases)
        out[fid] = Stone(label, [e for e in effects if e["range"] in ("touch", "target")],
                         [e for e in effects if e["range"] == "self"])
    return {fid: stone for fid, stone in out.items() if stone.strike or stone.wear}


def load(master: Path) -> dict[str, Stone]:
    stat = master.stat()
    return _load(master, stat.st_size, stat.st_mtime_ns)


def _carried(session: Any) -> list[tuple[str, dict[str, Any]]]:
    return [(P.fmt_id(P.parse_hex_id(i.get("id"))) or "", i)
            for i in ((getattr(session, "cur", None) or {}).get("possessions") or {}).get("items") or ()]


def held(session: Any) -> list[str]:
    """The stones she carries, each as often as she has it. One that a quest needs is no stone to use."""
    known, bound = getattr(session, "sigil_stones", None) or {}, market.bound(session)
    return [fid for fid, i in _carried(session) if fid in known and fid not in bound
            for _ in range(i["count"] if type(i.get("count")) is int else 1)]


def _gain(session: Any, effect: dict[str, Any]) -> float:
    """`made_gear.worth` for her: a skill counts for the weapon she fights with, and none above 100."""
    raises, value = bonuses._raises(effect), made_gear.worth(effect)
    if effect.get("skill"):
        have = ((getattr(session, "saved_stats", None) or {}).get("skills") or {}).get(raises)
        room = 100 - have if isinstance(have, (int, float)) else 0
        return value * min(1.0, max(0.0, room) / (effect.get("magnitude") or 1)) if (
            raises == kit.weapon(session)) else 0.0
    return value


def _worths(session: Any, stone: Stone) -> tuple[float, float]:
    """(on a weapon, on what is worn)"""
    return (sum(HARMS.get(e["effect"], 0.0) * (e.get("magnitude") or 0) for e in stone.strike),
            sum(_gain(session, e) for e in stone.wear))


def _pieces(session: Any) -> tuple[list[str], list[str]]:
    """The weapon she fights with, and what she wears, the most precious first. Plain things only, and those
    she can mend herself: a hammer takes an enchanted one from Armorer 50 on. A ring never wears out."""
    gear, gone = session.apparel, getattr(session, "broken_items", None) or ()
    prices, bound = getattr(session, "commerce", None) or {}, market.bound(session)
    mends = belongings.hammers_mend(session, True)
    plain = [(f, i) for f, i in _carried(session) if f not in bound and f not in gone
             and not (prices.get(f) or {}).get("scripted") and not (prices.get(f) or {}).get("enchanted")]
    arms = sorted(((w.rating, f) for f, w, _ in immunity._held(session) if w.skill == kit.weapon(session)),
                  reverse=True) if mends else []
    arm = [arms[0][1]] if arms and arms[0][1] in {f for f, _ in plain} and (
        not gear.weapons[arms[0][1]].enchanted) else []
    worn = [(gear.by_id[f], f) for f, i in plain if i.get("equipped") is True and f in gear.by_id]
    out = [(p.base, f) for p, f in worn if not p.enchanted and (mends and p.base or not p.base)]
    free = {"ring": 2, "neck": 1}
    for f, i in _carried(session):
        if i.get("equipped") is True and (piece := gear.by_id.get(f)):
            for slot, mask in (("ring", bonuses.RINGS), ("neck", bonuses.NECK)):
                free[slot] -= bool(piece.mask & mask)
    for f, i in plain:  # a plain ring from the pack, for a finger that has none
        piece = gear.by_id.get(f)
        if piece is None or piece.enchanted or i.get("equipped") is True or piece.mask & ~bonuses.FREE_SLOTS:
            continue
        slot = "ring" if piece.mask & bonuses.RINGS else "neck"
        if piece.mask and free[slot] > 0:
            free[slot] -= 1
            out.append((0.0, f))
    return arm, [f for _, f in sorted(out, key=lambda row: -row[0])]


def uses(session: Any, but: Any = ()) -> list[Use]:
    """What each stone is best for. The weapon first, for there is one of it. `but`: not on these pieces."""
    stones = getattr(session, "sigil_stones", None) or {}
    source = (getattr(session, "cur", None) or {}).get("possessions") or {}
    if getattr(session, "apparel", None) is None or source.get("items_complete") is not True or not (
            mine := held(session)):
        return []
    arm, wear = ([f for f in kind if f not in but] for kind in _pieces(session))
    left = [(f, *_worths(session, stones[f])) for f in mine]
    pairs: list[tuple[float, str, str, list[dict[str, Any]]]] = []
    if arm and (best := max(left, key=lambda s: (s[1], -s[2])))[1] >= LEAST:
        left.remove(best)
        pairs.append((best[1], best[0], arm[0], stones[best[0]].strike))
    for (fid, _, value), piece in zip(sorted((s for s in left if s[2] >= LEAST), key=lambda s: -s[2]), wear,
                                      strict=False):
        pairs.append((value, fid, piece, stones[fid].wear))
    taken = {session.name_of(None, f) for f, _ in _carried(session)}
    out = []
    for value, fid, piece, effects in pairs:
        plain = session.name_of(None, piece) or (session.apparel.weapons.get(piece)
                                                 or session.apparel.by_id[piece]).name
        called = _call(plain, effects, taken)
        taken.add(called)
        out.append(Use(round(value, 1), fid, piece, plain, called, [bonuses._say(e) for e in effects]))
    return out


def _call(plain: str, effects: list[dict[str, Any]], taken: set[str | None]) -> str:
    """A name of its own, of letters and spaces only, for it is typed."""
    of = " ".join(NAMES.get(e["effect"]) or str(bonuses._raises(e)) for e in effects[:1])
    base = re.sub(r"[^A-Za-z ]", "", f"{plain} of {of}")
    return next(n for n in (base, *(f"{base} {'I' * k}" for k in range(2, 9))) if n not in taken)


def ready(session: Any) -> bool:
    """Whether there is something to do and nothing against it now."""
    obs = getattr(session, "cur", None) or {}
    return (bool(getattr(session, "sigil_stones", None)) and "_sigil_failed" not in session.__dict__
            and obs.get("mode") == 1 and not skills._hostiles(obs, skills.HOSTILE_NEAR)
            and bool(uses(session)) and not foes.hint(session))


def _text(session: Any, *names: str) -> str:
    return " ".join(str(t.get("s") or "") for t in session.cur.get("menu_tiles") or ()
                    if t.get("n") in names and t.get("s"))


def _reads(says: str, effect: dict[str, Any]) -> bool:
    size = effect.get("magnitude") or 0
    return bonuses._raises(effect).casefold() in says and (
        not size or re.search(rf"\b{size}\b", says) is not None)


def opened(session: Any) -> str | None:
    """Which stone the open menu is about. All of one rank have the same name, and it shows what each does."""
    says = _text(session, "sigil_known_effect_text").casefold()
    stones = session.sigil_stones
    alike = [f for f in dict.fromkeys(held(session)) if all(
        _reads(says, e) for e in (*stones[f].strike, *stones[f].wear))]
    return alike[0] if len(alike) == 1 else None


TAP = 6  # frames a letter
CURSOR = " |_\x7f"  # it blinks, and is one or the other
KEYS = {" ": 0x39} | {c: first + i for first, row in ((16, "qwertyuiop"), (30, "asdfghjkl"), (44, "zxcvbnm"))
                      for i, c in enumerate(row)}


def _taps(text: str) -> list[str]:
    """The keys of this name, one after the other."""
    lines = []
    for at, letter in enumerate(text):
        frame, key = TAP * at, KEYS[letter.lower()]
        taps = [f"{frame + 1} key_down 0x{key:02X}", f"{frame + 3} key_up 0x{key:02X}"]
        lines += [f"{frame} key_down 0x2A", *taps, f"{frame + 4} key_up 0x2A"] if letter.isupper() else taps
    return lines


class _Work(chores._Brew):
    """Through the pack, the menu of the stone and the list of what it can be put on."""

    def wait_for(self, *kinds: str) -> str | None:
        for _ in range(loot.OPEN_WAITS):
            kind = loot._menu(self.s).get("kind")
            if kind in kinds:
                return kind
            self.step(None, "sigil_wait")
        return None

    def field(self, name: str) -> dict[str, Any] | None:
        tile = next((t["i"] for t in self.s.cur.get("menu_tiles") or () if t.get("n") == name), None)
        return next((o for o in loot._menu(self.s).get("options") or () if tile is not None
                     and o.get("_tile") == tile), None)

    def another(self, name: str, tried: set[Any], kind: str = KIND) -> bool:
        """Open the next stone of this name, or whatever else opens a menu of its own."""
        if self.show(name, TAB) is None:
            return False
        for _ in range(4):
            rows = [o for o in loot._menu(self.s).get("options") or () if o.get("label") == name]
            if row := next((o for o in rows if o.get("_place") not in tried), None):
                tried.add(row.get("_place"))
                return self.pick(row["i"]) == "clicked" and self.wait_for(kind) == kind
            down = next((o["i"] for o in loot._menu(self.s).get("options") or ()
                         if o.get("label") == "Scroll down"), None)
            if down is None or self.pick(down) not in ("scrolled", "clicked"):
                return False
        return False

    def back(self) -> bool:
        """From the stone to the pack, with nothing done."""
        leave = self.row(KIND, "Exit")
        return leave is not None and self.pick(leave["i"]) == "clicked" and bool(self.wait_for("inventory"))

    def type(self, text: str) -> bool:
        field = self.field(NAME_FIELD)
        if field is None:
            return False
        self.pick(field["i"])
        turn = P.TurnFile(self.s.seq, TAP * len(text) + 12, False, _taps(text))
        self.frames += int(self.s.step(turn, "sigil_name").get("frames_run", 0))
        self.steps += 1
        return _text(self.s, "sigil_name_text").strip(CURSOR) == text

    def put_on(self, use: Use) -> str:
        """The open stone on this piece: "done", or where it failed."""
        field = self.field(ITEM_FIELD)
        if field is None or self.pick(field["i"]) != "clicked" or not self.wait_for("item_selection"):
            return "no_list"
        row = self.scroll_to("item_selection", use.name)
        if row is None:
            if (out := self.row("item_selection", "Cancel", "Exit")) is not None:
                self.pick(out["i"])
            return "not_listed"
        if self.pick(row["i"]) != "clicked" or not self.wait_for(KIND):
            return "not_chosen"
        if not self.type(use.called):
            return "not_named"
        had = {f for f, _ in _carried(self.s)}
        create = self.row(KIND, "Create")
        if create is None or self.pick(create["i"]) != "clicked":
            return "no_button"
        for _ in range(loot.OPEN_WAITS):
            if new := [f for f, _ in _carried(self.s) if made_gear.is_made(f) and f not in had]:
                _note(self.s, new[0], use)
                return "done" if self.wait_for("inventory") else "menu_stays"
            self.step(None, "sigil_wait")
        return "nothing_made"


def _note(session: Any, form: str, use: Use) -> None:
    """The new thing, before any save tells of it: what it was, with a name and an enchantment."""
    stone, arm = session.sigil_stones[use.stone], session.apparel.weapons.get(use.piece)
    gear = dataclasses.replace(arm or session.apparel.by_id[use.piece], name=use.called, enchanted=True)
    kind = "WEAP" if arm else "ARMO" if gear.base else "CLOT"
    made_gear.adopt(session, {form: made_gear.Made(kind, gear, stone.strike if arm else stone.wear)})


def enchant(session: Any) -> dict[str, Any]:
    """Put every stone that is good for something on what it is best for, and wear that again."""
    if session.cur.get("mode") != 1:
        return {"outcome": "menu_opened", "steps": 0, "frames": 0}
    if why := foes.hint(session):
        return {"outcome": "hostile_near", "steps": 0, "frames": 0, "hint": why}
    if not uses(session):
        return {"outcome": "nothing_to_enchant", "steps": 0, "frames": 0, "hint": _why_not(session)}
    run = _Work(session)
    done, failed = work(run)
    if done:  # worth a save, and the save tells what the new pieces are
        session._progress_event = getattr(session, "_progress_event", None) or "sigil_stone"
    return {"outcome": "done" if done else "enchanting_failed", "steps": run.steps, "frames": run.frames,
            "enchanted": done, **({"failed": failed} if failed else {})}


def _why_not(session: Any) -> str:
    if not held(session):
        return "You carry no sigil stone. Each Oblivion Gate you close gives one."
    if not belongings.hammers_mend(session, True):
        return "You cannot mend enchanted gear before Armorer 50. Keep the stones until then."
    return "Nothing plain that you wear or fight with is left for your stones. Keep them for new gear."


def work(run: _Work) -> tuple[list[dict[str, Any]], str | None]:
    """The stones one after another. ([{name, was, does}], why it ended early)

    One stone for each kind of piece: of several alike the game takes one from the pack, and the plain one
    stays on until the end. Elara had four pairs of boots, and three stones went into boots (AI-896)."""
    s, done, wear, tried, why = run.s, [], [], set(), None
    given: set[str] = set()
    on = {f for f, i in _carried(s) if i.get("equipped") is True}
    if any(u.piece in s.apparel.weapons for u in uses(s)):
        run.finish_blow()
    if not run.open_pack():
        run.close()
        return done, "pack_not_opened"
    for _ in range(3 * MOST):
        plan = uses(s, given) if len(done) < MOST else []
        names = list(dict.fromkeys(s.sigil_stones[u.stone].name for u in plan))
        if not names:
            break
        if not any(run.another(name, tried) for name in names[:1]):
            why = "stone_not_opened"
            break
        stone = opened(s)
        use = next((u for u in plan if u.stone == stone), None)
        if use is None:  # one of the same name, and good for nothing
            if not run.back():
                why = "menu_stays"
                break
            continue
        if (why := run.put_on(use)) != "done":
            break
        why = None
        tried.clear()
        given.add(use.piece)
        done.append({"name": use.called, "was": use.name, "does": use.does})
        if use.piece in on or use.piece not in s.apparel.weapons:
            wear.append(use.called)
    if why:
        session_failed(s, why)
    if run.leave() and wear:
        arm = next((n for n in wear if n.casefold() in s.apparel.weapons_by_name), None)
        run.wear(wear, blunt=True, arm=arm)
    return done, why


def session_failed(session: Any, why: str) -> None:
    """Not again by itself in this session: something about the menu is not as expected."""
    session.__dict__["_sigil_failed"] = why
