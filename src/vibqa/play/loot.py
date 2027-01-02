"""Search every body and unowned container around, and pick up loose supplies, in one action (AI-364).

Shara's first 81 decisions (`nat_01_start`) spent 24 on looting: walk, open, take, close, each a model call of
about 4.6 s. The choices were always the same, so the rules make them: supplies, better gear and light
valuables are taken, robes and rat tails are left. What belongs to others is left alone, unless a quest or her
own gain is worth a theft to one of her alignment, and then only while nobody sees her (AI-553). What was left
is reported, so the player can still go back for it.
"""

from __future__ import annotations

import contextlib
import dataclasses
import re
from collections.abc import Iterable
from functools import cached_property, lru_cache
from pathlib import Path
from typing import Any

from vibqa.play import (
    alignment,
    belongings,
    bonuses,
    books,
    care,
    deadly,
    disarmed,
    errands,
    field_repair,
    free_gear,
    gather,
    hazards,
    keeper,
    kit,
    locks,
    onlookers,
    poisons,
    potions,
    preparation,
    quest_guide,
    quest_things,
    quest_uses,
    shed,
    skills,
    sunken,
    v3,
)
from vibqa.play import esm_names as E
from vibqa.play import protocol as P
from vibqa.play.combat import combat_memory
from vibqa.play.state import world_memory
from vibqa.play.ui import LIGHT_ARM, holdings, menus
from vibqa.play.ui.memory import ledger, ui_memory

TOWNS = (*(c.casefold() for c in free_gear.CITIES), "kvatch", "bliss", "crucible")
REACH = 1500.0  # bodies and containers within this distance are visited
MOST = 8  # places searched per action, so the player regains control regularly
MOST_SKIPPED = 12
HAMMERS_FIRST = 10  # until then a hammer in sight comes before everything else
HAMMERS_ENOUGH = 20  # ten for Kvatch and ten to practice with
REFILL_HOURS = 73  # containers and bodies are reset after three days away
FLOOR = 100.0  # a height difference that needs a route: go_to counts only the level distance
SHELF = 220.0  # what lies this far above her feet may be on a shelf of the same room, in reach of her hand
LOOSE = {"MISC", "APPA", "INGR", "ALCH", "ARMO", "WEAP"}  # lying about, worth picking up when `wanted`
NAMED = LOOSE | {"BOOK", "KEYM"}  # taken when asked for by name
BOOK_MENU = 1026
MOST_READ = 5  # books opened at the end of one search
LOOK_AGAIN = 6.0  # hours until she looks again for a piece the inventory did not show
WATCHED = 2000.0  # someone alive this near sees her take a thing off an altar
HIDE_WAITS = 25  # tenths and fifths of a second, five in all, that she crouches until nobody sees her
# What the sneak eye says then: lost, unseen, noticed. Only 3, seen, makes a witness: the game counts whoever
# has a detection level above 0, and there "seen" begins. Noticed is -19 to -1. Until AI-829 it was refused
# too, and batch1_knight_053 left the letter for Garrus three times in a barracks that is never empty.
HIDDEN = (0, 1, 2)
ARM_TRIES = 3  # walks to one weapon while she has none
CLICKS = 40  # menu clicks at one place
TABS = 6  # times it goes back to the whole list from one of its tabs
KEEP_FREE = 20.0  # carry weight never used up by loot, but for what weighs next to nothing
HAIR = 0.01  # with nothing free at all she stands still
SWAP_FREE = 5.0  # and that stays when a better piece of armor takes the place of a lighter one
PRACTICE_WEIGHT = LIGHT_ARM
NEEDED = ("supply", "quest", "errand")  # reasons to take a thing that leave no weight free
WORTH = 10.0  # gold per unit of weight at which a thing is worth carrying off to sell
OWNED_LIMIT = 2  # owned containers met in a row before the rest are left: this is someone's home or shop
TRY_AGAIN_HOURS = 24  # a place that could not be opened is left alone this long, unless it is named
LOCK_TRIES = 20  # lockpicks spent on one chest at most: `can_pick` says after each whether to go on
# Frames walked in a row for places out of reach before a search ends: the rest is on another floor or locked
# away. Four of them cost about 600. Four behind one locked door cost 70, and life_01_006 stopped there, next
# to the room with the guild's steel armor.
LOST_WALK = gather.LOST_WALK
OPEN_WAITS = 12
# Body actions with which the game refuses another weapon: a blow, drawing it back, the two of the bow, the
# raised shield and a blow that bounced off. Real time holds the shield up while a model thinks, so each
# change at the start of a fight was refused (AI-807).
BLOW = (0, 1, 2, 3, 4, 5, 6, 7)  # 0 and 1: she draws it or puts it away, which the game counts too (AI-900)
BLOW_WAITS = 20  # tenths of a second
GOLD, GOLD_ENOUGH = "0000000F", 1000  # until then a place in the wild is worth opening for money alone

_SUPPLY = re.compile(r"^(gold$|lockpick|repair hammer)|\bkey$", re.IGNORECASE)
_UNFIT_RE = re.compile(
    r"unfit to wield the crusader['\u2019]?s? relics|unable to equip the holy",
    re.IGNORECASE,
)
_UNEQUIPPED_RE = re.compile(r"(.+?)\s+was unequipped on you", re.IGNORECASE)
_REPENT_RE = re.compile(
    r"\bforgiven\b|pilgrimage (?:is )?complete|walked the pilgrim['\u2019]?s way|\bredeemed\b",
    re.IGNORECASE,
)
_CRUSADER_RE = re.compile(r"of the crusader|crusader['\u2019]s", re.IGNORECASE)
_TRANSIENT_EQUIP_RE = re.compile(
    r"while attacking|cannot change weapons while|cannot equip while", re.IGNORECASE
)
_ONACTIVATE_BLK_RE = re.compile(r"(?ims)^\s*begin\s+onactivate\b(.*?)^\s*end\b")
_ONACTIVATE_OK_RE = re.compile(r"\b(?:activate|setstage|additem|addspell)\b", re.IGNORECASE)
_CORPSE_REFUSAL_RE = re.compile(
    r"\b(?:may not|cannot|can't|unable to|forbidden|not allowed)\b.*\b(?:loot|search|open|take|tamper)\b"
    r"|\b(?:loot|search|tamper)\b.*\b(?:forbidden|not allowed|crime)\b",
    re.IGNORECASE,
)


def unlootable_actors(master: Path, plugins: E.Plugins = None) -> frozenset[str]:
    """Base NPC_/CREA forms whose OnActivate script never activates or grants quest progress."""
    return _unlootable_actors(*E.active(master, plugins))


@lru_cache(maxsize=2)
def _unlootable_actors(paths: E.Files, signature: str) -> frozenset[str]:
    import struct

    actor_scripts: dict[int, list[str]] = {}
    blocked_scripts: set[int] = set()
    for _tag, form, rec in E.records(paths, {b"NPC_", b"CREA"}):
        subs = dict(E._subrecords(rec))
        scri = subs.get(b"SCRI", b"")
        if len(scri) == 4:
            actor_scripts.setdefault(struct.unpack("<I", scri)[0], []).append(P.fmt_id(form))
    if not actor_scripts:
        return frozenset()
    for _tag, form, rec in E.records(paths, {b"SCPT"}):
        if form not in actor_scripts:
            continue
        subs = dict(E._subrecords(rec))
        sctx = E._zstr(subs.get(b"SCTX", b""))
        blocks = _ONACTIVATE_BLK_RE.findall(sctx)
        if not blocks:
            continue
        cleaned = [
            "\n".join(ln.split(";", 1)[0].strip() for ln in blk.splitlines())
            for blk in blocks
        ]
        if not any(_ONACTIVATE_OK_RE.search(blk) for blk in cleaned):
            blocked_scripts.add(form)
    out: set[str] = set()
    for scri in blocked_scripts:
        out.update(actor_scripts.get(scri, ()))
    return frozenset(out)


def corpse_unlootable(session: Any, base: Any) -> bool:
    """Whether a dead NPC_/CREA base form blocks corpse looting in ESM script data."""
    norm = P.fmt_id(P.parse_hex_id(base)) if base else None
    if not norm or session is None:
        return False
    pre = getattr(session, "unlootable_actors", None)
    if pre is not None:
        return norm in pre
    master = (
        getattr(session, "esm_path", None)
        or getattr(getattr(session, "opt", None), "esm_path", None)
        or getattr(getattr(session, "world", None), "master", None)
    )
    if master is None:
        cfg = getattr(session, "cfg", None)
        gdir = getattr(cfg, "game_dir", None)
        if gdir is not None:
            cand = Path(gdir) / "Data" / "Oblivion.esm"
            if cand.is_file():
                master = cand
    if master is None:
        return False
    plugins = getattr(session, "plugins", None)
    try:
        return norm in unlootable_actors(Path(master), plugins)
    except OSError:
        return False


def observe_restriction(session: Any, text: str) -> None:
    """Update Crusader relic quarantine from a modal notice or HUD line."""
    if not text:
        return
    mem = ui_memory(session)
    if _REPENT_RE.search(text) and not re.search(r"\bnot forgiven\b", text, re.IGNORECASE):
        mem.relics_unfit = False
        crusader_fids = _crusader_forms(session)
        mem.restricted_gear.difference_update(
            {entry for entry in mem.restricted_gear if entry in crusader_fids or _CRUSADER_RE.search(entry)}
        )
        return
    unequipped = _UNEQUIPPED_RE.search(text)
    if _UNFIT_RE.search(text) or (unequipped and _CRUSADER_RE.search(text)):
        mem.relics_unfit = True
        for fid, name in _crusader_items(session):
            mem.restricted_gear.add(fid)
            mem.restricted_gear.add(name.casefold())
        if unequipped and _CRUSADER_RE.search(unequipped.group(1)):
            raw = unequipped.group(1).strip().casefold()
            mem.restricted_gear.add(raw.removeprefix("the ").strip())


def _crusader_items(session: Any) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    items = ((getattr(session, "cur", None) or {}).get("possessions") or {}).get("items") or ()
    for item in items:
        fid = P.fmt_id(P.parse_hex_id(item.get("id"))) or ""
        name = (getattr(session, "name_of", lambda *_: None)(None, fid) or "").strip()
        if fid and name and _CRUSADER_RE.search(name) and fid not in seen:
            out.append((fid.upper(), name))
            seen.add(fid)
    gear = getattr(session, "apparel", None)
    if gear is not None:
        for table in (getattr(gear, "by_id", {}), getattr(gear, "weapons", {})):
            for fid, rec in table.items():
                name = getattr(rec, "name", "")
                if fid and name and _CRUSADER_RE.search(name) and fid.upper() not in seen:
                    out.append((fid.upper(), name))
                    seen.add(fid.upper())
    return out


def _crusader_forms(session: Any) -> set[str]:
    return {fid for fid, _ in _crusader_items(session)}


_CATALOG_BOOK_NAMES: dict[int, tuple[Any, frozenset[str]]] = {}


def _catalog_book_names(catalog: Any) -> frozenset[str]:
    names_cf = getattr(catalog, "_book_names_cf", None)
    if isinstance(names_cf, frozenset):
        return names_cf
    key = id(catalog)
    cached = _CATALOG_BOOK_NAMES.get(key)
    if cached is not None and cached[0] is catalog:
        return cached[1]
    names_cf = frozenset(
        r.name.casefold()
        for r in catalog.records.values()
        if r.form_type == "BOOK" and r.kind == "book"
    )
    with contextlib.suppress(AttributeError, TypeError):
        object.__setattr__(catalog, "_book_names_cf", names_cf)
    if len(_CATALOG_BOOK_NAMES) >= 16:
        _CATALOG_BOOK_NAMES.clear()
    _CATALOG_BOOK_NAMES[key] = (catalog, names_cf)
    return names_cf


def _is_book(session: Any, name: str, pack: _Pack) -> bool:
    """Recognize books even when ContainerMenu 1008 omits category == 'Books'."""
    low = name.casefold()
    if not low:
        return False
    if books.called(session, name):
        return True
    known_books = getattr(session, "books", None) or {}
    if known_books:
        known_cf = getattr(session, "book_names_cf", None)
        valid_cf = (
            isinstance(known_cf, tuple)
            and known_cf[0] is known_books
            and known_cf[1] == len(known_books)
        )
        if not valid_cf:
            known_cf = (
                known_books,
                len(known_books),
                frozenset(getattr(b, "name", "").casefold() for b in known_books.values()),
            )
            with contextlib.suppress(AttributeError, TypeError):
                session.book_names_cf = known_cf
        if low in known_cf[2]:
            return True
    game = getattr(getattr(pack, "held", None), "records", None)
    catalog = getattr(game, "game", None)
    if catalog is not None:
        return low in _catalog_book_names(catalog)
    return False


def inventory_sig(session: Any, obs: dict[str, Any] | None = None) -> int:
    """Fast hashable signature of carried possessions, weights, and gold."""
    cur = (getattr(session, "cur", None) if obs is None else obs) or {}
    source = cur.get("possessions") or {}
    items = tuple(
        (
            i.get("id"),
            i.get("count"),
            bool(i.get("equipped") or i.get("worn")),
            i.get("health"),
        )
        for i in (source.get("items") or ())
        if isinstance(i, dict)
    )
    stacks = tuple(
        (
            s.get("id"),
            s.get("count"),
            bool(s.get("worn") or s.get("equipped")),
            s.get("health"),
            s.get("charge"),
            s.get("soul"),
        )
        for s in (source.get("stacks") or ())
        if isinstance(s, dict)
    )
    gold = (cur.get("watch") or {}).get("i0000000F")
    return hash((
        items,
        stacks,
        bool(source.get("items_complete")),
        bool(source.get("stacks_complete")),
        round(_num(source.get("carry_weight")), 2),
        round(_num(source.get("carry_capacity")), 2),
        gold,
    ))


def _can_hold_store(session: Any) -> dict[str, Any]:
    cache = getattr(session, "_can_hold_cache", None)
    if isinstance(cache, dict):
        return cache
    cache = getattr(session, "can_hold_cache", None)
    if not isinstance(cache, dict):
        cache = {}
        with contextlib.suppress(AttributeError, TypeError):
            session.can_hold_cache = cache
    return cache


def _num(value: Any) -> float:
    return float(value) if isinstance(value, (int, float)) else 0.0


WATCHED_HINT = "Somebody sees you here, so you left it. Come back when they are away or asleep, at night."
TOO_HEAVY = (
    "The quest is about this, but with it you could not move, so it was left there. First carry that much "
    "less: sell, store or put down what you can do without for a while, or use Feather. Then loot it.")


class _Pack:
    """What the player already has, for judging what is worth taking."""

    def __init__(self, session: Any):
        source = (getattr(session, "cur", None) or {}).get("possessions") or {}
        self._session = session
        self.complete = source.get("items_complete") is True
        self.room = _num(source.get("carry_capacity")) - _num(source.get("carry_weight"))
        self.held = holdings.Pack(session)
        self.hammers = sum(s.count for s in self.held.stacks if P.parse_hex_id(s.form) == 0xC)
        self.trained = {r.record.skill for r in self.held.rows if r.role == "practice"}
        self.worn = {r.record.slot: r for r in self.held.rows
                     if r.stack.worn and r.record and r.record.form_type == "ARMO"}
        mem = ui_memory(session)
        magic = getattr(session, "magic", None)
        useful = tuple(sorted(preparation.useful_ingredients(session))) if magic else ()
        raw_skills = ((getattr(session, "saved_stats", None) or {}).get("skills") or {}).items()
        skills_sig = tuple(sorted(raw_skills))
        wear_sig = tuple(sorted((getattr(session, "saved_wear", None) or {}).items()))
        books_read = tuple(sorted(books.read(session))) if getattr(session, "books", None) else ()
        quest_sig = tuple(sorted(getattr(session, "quest_names", None) or ()))
        hold_key = (
            inventory_sig(session),
            bool(_pays(session)),
            round(self.room, 1),
            tuple(sorted(self.short.items())),
            useful,
            books_read,
            quest_sig,
            skills_sig,
            wear_sig,
            mem.relics_unfit,
            tuple(sorted(mem.restricted_gear)),
            tuple(sorted(mem.dull_weapons)),
            tuple(sorted(getattr(session, "broken_items", None) or ())),
        )
        store = _can_hold_store(session)
        if store.get("key") != hold_key:
            store["key"] = hold_key
            store["holds"] = {}
            store["judged"] = {}
        self.holds: dict[Any, bool] = store["holds"]
        self.held._judged = store["judged"]

    @cached_property
    def short(self) -> dict[str, int]:
        """What errands and quests still ask for. It was counted for each thing in each barrel."""
        return errands.short(self._session)

    def fits(self, weight: float) -> bool:
        """A ring or a book always does. With seven free, life_01_035 left everything."""
        return self.how_many(weight, 1) == 1

    def how_many(self, weight: float, count: int, to_the_last: bool = False) -> int:
        """How many of a pile. The game tells the weight of one. vanilla_new_knight_048 took five measures of
        rice at a time for the weight of one, and then could not take a step (AI-1174). `to_the_last`: what
        is taken whatever it is good for, as long as she can still walk."""
        if weight <= 0:
            return count
        free = HAIR if to_the_last else belongings.A_THING if weight <= belongings.A_THING else KEEP_FREE
        return max(0, min(count, int((self.room - free) / weight + 1e-6)))

    def swaps(self, piece: Any) -> bool:
        """It is too heavy to add, and not to wear in place of what she has on. life_01_048 left a Dwarven
        Cuirass (40) with room for 33, in a Steel Cuirass of 35. What is kept free of loot may go into this:
        rt_shara_59 left an Ebony Cuirass 7.5 heavier than hers, with 23.5 free."""
        old = self.worn.get(piece.record.slot) if piece and piece.is_best else None
        return bool(old) and piece.record.skill == old.record.skill and (
            piece.record.weight - old.record.weight <= max(0.0, self.room - SWAP_FREE))


def _pack_at_hand(session: Any) -> _Pack:
    """The same one as long as nothing it is made of is another. To go through 263 stacks takes a third
    of a second, and it was done at every second step past a barrel: she stopped each time (H-538)."""
    mem, store = ui_memory(session), _can_hold_store(session)
    saved = getattr(session, "saved_stats", None) or {}
    now = (
        inventory_sig(session), bool(_pays(session)), errands.standing(session),
        saved.get("level"), dict(saved.get("skills") or {}), dict(saved.get("attributes") or {}),
        *(dict(getattr(session, kept, None) or {}) for kept in (
            "saved_wear", "saved_spare", "saved_charge", "saved_souls")),
        books.read(session) if getattr(session, "books", None) else None,
        set(getattr(session, "quest_names", None) or ()),
        set(getattr(session, "broken_items", None) or ()),
        mem.relics_unfit, set(mem.restricted_gear), set(mem.dull_weapons))
    if store.get("made_of") != now:
        store.update(made_of=now, pack=_Pack(session))
    return store["pack"]


# What a thing has to be for in her pack, to be taken along: not to have one more of what she has.
def _use(piece: Any, pack: _Pack) -> str | None:
    kind = piece.record.kind
    if piece.role == "ghosts":
        return "hurts ghosts"
    if piece.role == "practice":
        return "practice weapon" if kind == "weapon" and piece.record.skill not in pack.trained else None
    if piece.is_best:
        return {"apparatus": "alchemy tool", "clothing": "better jewelry"}.get(kind) or (
            "spare weapon" if piece.role == "best(second)" else f"better {kind}")
    return None


def wanted(session: Any, row: dict[str, Any], pack: _Pack, *, body: bool = False) -> str | None:
    """Why this row is worth taking, or None. One pass changes `pack` nowhere: re-read it after a take.
    `body`: it lies on one, and papers there are what a quest is about. In 409 searches the only book on a
    body was that of the Mythic Dawn agent in The Path of Dawn."""
    name, stats = str(row.get("label", "")), row.get("stats") or {}
    if not stats and not row.get("category"):
        return None  # a tab or button
    weight, value = _num(stats.get("weight")), _num(stats.get("value"))
    if name == "Repair Hammer" and (pack.hammers >= HAMMERS_ENOUGH or pack.room < belongings.A_THING):
        return None
    if _SUPPLY.search(name):
        return "supply"
    if name.casefold() in (getattr(session, "quest_names", None) or ()):
        return "quest" if weight <= pack.room else None  # she could not take a step with it
    if name in pack.short and weight <= pack.room:
        return "errand"
    piece = pack.held.judge(name, stats.get("condition")) if stats.get("condition") != 0 else None
    if not pack.fits(weight):
        return "better armor" if pack.swaps(piece) else None
    is_book = row.get("category") == "Books" or _is_book(session, name, pack)
    if body and is_book:
        return "papers"
    if is_book and books.called(session, name):
        return "book"
    if magic := session.magic:
        if any(name.casefold() == i[0].casefold() for i in magic.ingredients.values()):
            return "ingredient" if name in preparation.useful_ingredients(session) else None
        if row.get("category") == "Potions":
            if poisons.worth(session, name):
                return "poison"
            if holdings.drinks(magic.lookup(name, potion=True)):
                return "potion"
    if piece and (use := _use(piece, pack)):
        return use
    if value >= WORTH and value >= WORTH * weight:
        return "valuable"
    return None


def _menu(session: Any) -> dict[str, Any]:
    obs = session.cur
    if obs.get("mode") != 2:
        return {}
    menu = v3.menu_of(obs, width=session.opt.width, height=session.opt.height, clean=True) or {}
    care.annotate(menu, session.magic)
    return menu


class _Search(menus.Clicks):
    def __init__(self, session: Any):
        super().__init__(session, "loot")
        self.locked = False
        self.tries = 0
        self.needed = False  # what a quest waits for lies in here: worth every pick she has
        self.heavy: dict[str, dict[str, int]] = {}  # quest things left for their weight
        self.enchanted: list[dict[str, Any]] = []
        self.dashed = False  # in plain sight to what is only surely had invisible
        self.gates: set[str] = set()  # the doors that stood open then

    def step(self, action: dict[str, Any] | None, kind: str, frames: int = 6) -> None:
        turn = P.compile_action(action, self.s.seq) if action else P.TurnFile(self.s.seq, frames, False)
        if kind == "loot_pick_up":
            turn = dataclasses.replace(turn, frames=gather.PICK_LOOK)
        obs = self.s.step(turn, kind)
        self.steps += 1
        self.frames += int(obs.get("frames_run", 0))

    def menu(self) -> dict[str, Any]:
        return _menu(self.s)

    def open(self, ref: str, risky: bool = False) -> bool:
        """Whether its list is there. What the game says first is clicked away: to open it can move a quest
        on. vanilla_new_good_020 took that news for a refusal, and left the Mundane Amulet in the chest.

        The list comes at once. Without it, and with the crosshair elsewhere, she had not stood still yet:
        vanilla_new_evil_026 slid five units on, pressed above the lid, and gave the chest up."""
        self.tries = 0
        self.step({"type": "activate"}, "loot_open")
        if self.s.cur.get("mode") == 1 and skills._target_ref(self.s.cur) != ref:
            walk = _walk_to(self.s, ref, risky)
            self.steps += walk.get("steps", 0)
            self.frames += walk.get("frames", 0)
            if self.s.cur.get("mode") == 1 and skills._target_ref(self.s.cur) == ref:
                self.step({"type": "activate"}, "loot_open")
        for _ in range(OPEN_WAITS + LOCK_TRIES):
            menu = _menu(self.s)
            if menu.get("kind") == "lockpick" and self.unlock():
                continue
            if menu.get("kind") == "lockpick":  # its prompt did not show from afar: leave it, search on
                leave = next((o["i"] for o in menu["options"] if o.get("label") == "Close"), None)
                if leave is not None:
                    self.pick(leave)
                self.locked = True
                return False
            if menu and self.past(menu):
                continue
            if menu:
                return menu.get("kind") == "container" and not menu.get("barter")
            self.step(None, "loot_wait")
        return False

    def unlock(self) -> bool:
        """One Auto Attempt at the open lock, while it is within the player's skill. The user: locked chests
        are a major source. Shara carried 60 lockpicks past eleven of them."""
        menu = _menu(self.s)
        lock = menu.get("lock") or {}
        go = next((o["i"] for o in menu.get("options") or () if o.get("label") == "Auto Attempt"), None)
        if go is None or self.tries >= LOCK_TRIES or not can_pick(
                self.s, lock.get("difficulty"), lock.get("skill_shown"), locks.picks_left(self.s, lock),
                self.needed):
            return False
        self.tries += 1
        self.pick(go)
        self.step(None, "loot_wait")
        return True

    def hide(self) -> bool:
        """Crouch until nobody sees her. The game shows it as the sneak eye, and asks the same before it lets
        anyone cry thief. Without that reading: nobody alive in sight."""
        if not _sneaking(self.s.cur):
            self.step({"type": "press", "key": "sneak"}, "hide")

        def step() -> bool:
            self.step(None, "hide", onlookers.LOOK)
            return True

        def watched() -> bool:
            level = (self.s.cur.get("body") or {}).get("detected")
            return not _sneaking(self.s.cur) or self.s.cur.get("mode") != 1 or not (
                level in HIDDEN if level in range(4) else _alone(self.s))

        if onlookers.until(watched, step, HIDE_WAITS):
            return True
        self.stand_up()
        return False

    def stand_up(self) -> None:
        if self.s.cur.get("mode") == 1 and _sneaking(self.s.cur):
            self.step({"type": "press", "key": "sneak"}, "hide")

    def pick_up(self, keep: bool = True) -> dict[str, int] | None:
        """Take the loose thing under the crosshair: what she has now, or None. A book opens first, and has a
        button for it. Without `keep` it is only read: {}."""
        before = belongings_counts(self.s)
        book = P.fmt_id(P.parse_hex_id((self.s.cur.get("target") or {}).get("base")))
        self.step({"type": "activate"}, "loot_pick_up")
        for _ in range(OPEN_WAITS):
            menu = _menu(self.s)
            if menu.get("kind") == "quantity":
                choice = menus.option(menu, "Ok" if keep else "Cancel")
                if choice is None or self.pick(choice) != "clicked":
                    break
                self.step(None, "loot_wait")
                if not keep:
                    return {}
                break
            if menu.get("kind") != "book":
                break
            books.note(self.s, book)
            take = next((o["i"] for o in menu["options"] if o.get("label") == "Take"), None)
            if not keep or take is None or self.pick(take) != "clicked":
                self.shut_book()
                return None if keep else {}
            self.step(None, "loot_wait")
        for _ in range(4):
            got = {self.s.name_of(None, fid) or fid: n - before.get(fid, 0)
                   for fid, n in belongings_counts(self.s).items() if n > before.get(fid, 0)}
            if got or self.s.cur.get("mode") != 1:
                return got or None
            self.step(None, "loot_wait")
        return None

    def read(self, only: books.Book | None = None) -> dict[str, str]:
        """Open the books in her pack that do something, once each, or `only` this one. What each does, by
        name."""
        todo, out = [only] if only else books.unread(self.s)[:MOST_READ], {}
        if not todo or self.s.cur.get("mode") != 1:
            return out
        self.step({"type": "press", "key": "inventory"}, "loot_read")
        for book in todo:
            row = self.show(book.name, "Miscellaneous tab")
            if row is None or self.pick(row["i"]) != "clicked":
                continue
            for _ in range(OPEN_WAITS):
                if (kind := _menu(self.s).get("kind")) == "book":
                    books.note(self.s, book.form, held=True)
                    out[book.name] = books.says(book)
                    if not self.shut_book():
                        return out
                elif out.get(book.name) and kind == "inventory":
                    break
                else:
                    self.step(None, "loot_wait")
        self.close()
        return out

    def shut_book(self) -> bool:
        """Leave the open book by its own button. It does not know the Tab key (book_test_005)."""
        for _ in range(OPEN_WAITS):
            menu = _menu(self.s)
            if menu.get("kind") != "book":
                return True
            leave = next((o["i"] for o in menu["options"] if o.get("label") == "Exit"), None)
            if leave is None or self.pick(leave) != "clicked":
                self.step(None, "loot_wait")
        return False

    def close(self) -> bool:
        if self.s.cur.get("top_menu") == BOOK_MENU:
            self.shut_book()
        for _ in range(5):
            # What she took can move a quest on, and the game says so when the list has closed: inv_lab_loot7
            # stood before that notice, and neither went on searching nor put on what it had found.
            if self.s.cur.get("mode") == 2 and not self.past(self.menu()):
                cur_menu = self.menu()
                if cur_menu.get("kind") == "quantity":
                    cancel = menus.option(cur_menu, "Cancel")
                    if cancel is None or self.pick(cancel) != "clicked":
                        return False
                elif self.s.cur.get("top_menu") == 1011:
                    return False  # a message needs its own button: nat_01_b pressed Tab at one 39 times
                else:
                    self.step({"type": "press", "key": "tab"}, "loot_close")
            for _ in range(OPEN_WAITS):
                if self.s.cur.get("mode") == 1 and not self.s.cur.get("fade_lock"):
                    return True
                if self.s.cur.get("mode") == 2 and self.menu().get("kind") in (
                        "container", "quantity", *belongings.NOTICES):
                    break
                self.step(None, "loot_wait")
        return self.s.cur.get("mode") == 1

    def _weigh(self, row: dict[str, Any], pack: _Pack) -> None:
        """Note a quest's thing that would pin her to the spot. The Ring of Burden weighs 150: twice life_01
        took it at the bottom of a well, could not swim with it, and dropped it again."""
        name, weight = str(row.get("label", "")), _num((row.get("stats") or {}).get("weight"))
        if name.casefold() in (getattr(self.s, "quest_names", None) or ()) and weight > pack.room:
            self.heavy[name] = {"weighs": round(weight), "you_can_take_on": max(0, round(pack.room))}

    def take(self, gear: list[str], body: bool = False, hers: set[str] = frozenset(),
             stolen: set[str] | None = None) -> tuple[dict[str, int], list[str]]:
        """Take what `wanted` names. Names already refused by the game are not tried twice. Better armor and
        weapons are also listed in `gear`, to be put on afterwards. `hers`: her own things, taken back,
        and what a chest here waits for.
        `stolen`: it is somebody else's, and only these are worth it. Empty: whatever she can use herself."""
        before = belongings_counts(self.s)
        tried: set[str] = set()
        left: dict[str, None] = {}

        def due() -> tuple[dict[str, Any], str | None] | None:
            menu, pack = self.menu(), _Pack(self.s)
            if menu.get("kind") != "container" or menu.get("showing") == "inventory" or not pack.complete:
                return None
            rows = [o for o in menu["options"] if o.get("category") or o.get("stats")]
            left.update(dict.fromkeys(str(o.get("label")) for o in rows))
            for o in rows:
                self._weigh(o, pack)
                if o["label"] in tried:
                    continue
                why = wanted(self.s, o, pack, body=body)
                if o["label"] in stolen if stolen else o["label"] in hers or why and (
                        stolen is None or why != "valuable"):  # no honest merchant buys that
                    return o, why
            return None

        # A row half outside the list is clicked on the tab of its kind, and only that kind is shown from then
        # on. Two hunters kept the keys to the next door that way, and their gold.
        for _ in range(TABS):
            for _ in menus.pages(self, "container"):
                while found := due():
                    row, why = found
                    tried.add(row["label"])
                    count, weight = (row.get("stats") or {}).get("count") or 1, _num(
                        (row.get("stats") or {}).get("weight"))
                    if count > 1 and row["label"] not in hers:
                        count = max(1, _Pack(self.s).how_many(weight, count, why in NEEDED))
                    done = menus.obtain(self, "take", row, count)
                    if done.effect.items and why in ("better weapon", "better armor"):
                        gear.append(row["label"])
            every = menus.option(self.menu(), *menus.ALL)
            if every is None or self.pick(every) != "clicked":
                break
        after = belongings_counts(self.s)
        got = {self.s.name_of(None, fid) or fid: n - before.get(fid, 0) for fid, n in after.items()
               if n > before.get(fid, 0)}
        return got, [name for name in left if name not in got]

    def wear(self, gear: list[str], blunt: bool = False, arm: str | None = None) -> list[str]:
        """Put on the found gear that beats what is worn, through the inventory. Returns what the game now
        shows as equipped. A weapon of the other skill, Blunt for most, is only carried. `arm`: this one goes
        in hand, whatever it is."""
        catalog, put_on = self.s.apparel, []
        other = {"Blade": "Blunt", "Blunt": "Blade"}[kit.weapon(self.s)]
        names = [
            n for n in dict.fromkeys(gear)
            if not holdings.is_restricted(self.s, name=n) and (
                blunt or not any(w.skill == other for w in catalog.weapons_by_name.get(n.casefold(), ()))
            )
        ]
        if arm and not holdings.is_restricted(self.s, name=arm) and not any(
                n.casefold() in catalog.weapons_by_name for n in names):
            names.append(arm)
        if not names or self.s.cur.get("mode") != 1:
            return put_on
        if any(_arm(self.s, n) for n in names):
            self.finish_blow()
        if not self.open_pack():
            self.close()
            return put_on
        for name in names:
            tab = "Weapons tab" if _arm(self.s, name) else "Armor and clothing tab"
            row = self.show(name, tab)
            if row is None:
                ui_memory(self.s).not_listed[name] = _hours(self.s)
            elif not row.get("equipped") and (swap := menus.exchange(self, name, tab)) is not None:
                if swap:
                    put_on.append(name)
                    field_repair.swapped(self.s, name)
                else:
                    ui_memory(self.s).not_listed[name] = _hours(self.s)
            else:
                heard_at = len(self.notices)
                picked = None
                if changed := not row.get("equipped"):
                    picked = self.pick(row["i"])
                self.read_message()
                if _equipped(self.s, name) and (changed or name not in field_repair.better_copies(self.s)):
                    put_on.append(name)
                    field_repair.swapped(self.s, name)
                elif (
                    changed
                    and picked == "clicked"
                    and (row.get("stats") or {}).get("condition") != 0
                    and not _equipped(self.s, name)
                ):
                    new_hud = [str(line) for line in (self.s.cur.get("hud_since") or ())]
                    recent = " ".join([*self.notices[heard_at:], *new_hud])
                    broken = getattr(self.s, "broken_items", None) or ()
                    matched_fids = [
                        fid for item in ((self.s.cur.get("possessions") or {}).get("items") or ())
                        if (fid := P.fmt_id(P.parse_hex_id(item.get("id"))))
                        and self.s.name_of(None, fid) == name
                        and item.get("equipped") is not True
                    ]
                    if (
                        not _TRANSIENT_EQUIP_RE.search(recent)
                        and not any(fid in broken for fid in matched_fids)
                    ):
                        mem = ui_memory(self.s)
                        mem.restricted_gear.add(name.casefold())
                        for fid in matched_fids:
                            mem.restricted_gear.add(fid.upper())
        if not self.close() and self.read_message():
            self.close()
        return put_on

    def _observe_hud_restrictions(self) -> None:
        for line in self.s.cur.get("hud_since") or ():
            observe_restriction(self.s, str(line))

    def open_pack(self) -> bool:
        """Open the inventory. A lesson can come up over it, the first time in a new game. start_03_001 took
        that for an inventory without her new cuirass and greaves, and went on in sack cloth (AI-763)."""
        self.step({"type": "press", "key": "inventory"}, "loot_wear")
        if _menu(self.s).get("kind") != "inventory":
            self.read_message()
        return _menu(self.s).get("kind") == "inventory"

    def read_message(self) -> bool:
        """Close what the game says about a thing she puts on: "The Bands glow red briefly as they lock around
        your wrists." The pack stayed open behind it."""
        from vibqa.play import care  # it imports this module

        self._observe_hud_restrictions()
        if self.s.cur.get("mode") == 2:
            view = v3.menu_of(self.s.cur, width=self.s.opt.width, height=self.s.opt.height, clean=True)
            if view and (view.get("kind") == "message" or self.s.cur.get("top_menu") == care.LESSON):
                text = " ".join(map(str, view.get("text") or ())).strip()
                if text:
                    self.notices.append(text)
                    observe_restriction(self.s, text)
        steps = care._close_message(self.s)
        self.steps += steps
        self._observe_hud_restrictions()
        return bool(steps)

    def finish_blow(self) -> None:
        """The game: "You cannot change weapons while attacking." shara_after_060 opened her inventory three
        times in the middle of a blow, and went on at a ghost with the katana it does not feel (AI-489).
        A step without keys also lowers the shield."""
        for _ in range(BLOW_WAITS):
            if (self.s.cur.get("body") or {}).get("act") not in BLOW or self.s.cur.get("mode") != 1:
                return
            self.step(None, "blow_over")

    def dress(self, gear: list[str] = ()) -> list[str]:
        """`wear` what was found, a ring or an amulet for an empty place, better armor from the pack, and a
        weapon for an empty hand. Then her sigil stones go on what she wears (`enchanted`), and a soul into an
        enchanted weapon that is running out."""
        from vibqa.play import chores, recharge, sigil  # they import this module

        names = [n for n in (*gear, *bonuses.to_put_on(self.s), *chores.better_carried(self.s))
                 if not _not_listed(self.s, n)]
        arm = chores.empty_hand(self.s)
        on = self.wear(names, arm=None if arm and _not_listed(self.s, arm) else arm) if names or arm else []
        if sigil.ready(self.s):
            made = sigil.enchant(self.s)
            self.steps += made["steps"]
            self.frames += made["frames"]
            self.enchanted = made.get("enchanted") or []
        if done := recharge.tend(self.s):
            self.steps += done["steps"]
            self.frames += done["frames"]
        return on

    def show(self, name: str, tab: str, worn: bool = False, stack: int = 0) -> dict[str, Any] | None:
        """The row of `name` in the open inventory. Of several, the one in the best condition, or the `worn`
        one. `stack`: how many there are of the one that is meant, for two brews can have one name."""
        alike = menus.rows(self, "inventory", name, tab=tab)
        return max(alike, key=lambda o: (stack == ((o.get("stats") or {}).get("count") or 1),
                                         worn and bool(o.get("equipped")),
                                         (o.get("stats") or {}).get("condition") or 0), default=None)

    def take_off(self, names: list[str]) -> list[str]:
        """Unequip worn pieces through the inventory. Returns what is off now."""
        off = []
        if not names or self.s.cur.get("mode") != 1:
            return off
        if not self.open_pack():
            self.close()
            return off
        for name in names:
            row = self.show(name, "Armor and clothing tab", worn=True)
            if row is not None:
                if _equipped(self.s, name):
                    self.pick(row["i"])
                if not _equipped(self.s, name):
                    off.append(name)
        self.close()
        return off


def _not_listed(session: Any, name: str) -> bool:
    """The open inventory did not show this piece a short while ago. The game keeps some things to itself
    until a quest is over, and each look for one is a stop (AI-637)."""
    then = ui_memory(session).not_listed.get(name)
    return then is not None and 0 <= _hours(session) - then < LOOK_AGAIN


def can_pick(session: Any, level: Any, skill: Any = None, picks: Any = None, needed: bool = False) -> bool:
    """Whether to try this chest's lock: worth its picks, and not into the last major gains of a level, for
    Security is a major skill. All that does not count when a quest waits for what is inside."""
    from vibqa.play import leveling

    if not getattr(session, "new_game", False):
        return False  # the user, 2026-12-23: she may pick any lock that is no crime to open, on any quest
    if type(skill) is not int:
        skill = locks.security(session)
    if type(picks) is not int:
        picks = locks.picks_carried(session)
    if needed:
        return picks > 0 and bool(locks.chance(level, skill))
    now = leveling.plan(leveling.current(session))
    return locks.worth_it(level, skill, picks, door=False) and not (now.get("open") or now).get("hold")


def _arm(session: Any, name: str) -> bool:
    """Whether this is a weapon. The catalog leaves out those without damage of their own, and that is every
    staff: they were looked for among the armor, and no plan ever got one in hand (AI-858)."""
    if name.casefold() in session.apparel.weapons_by_name:
        return True
    return any(P.FORM_TYPES.get(i.get("ft")) == "WEAP"
               and session.name_of(None, P.fmt_id(P.parse_hex_id(i.get("id")))) == name
               for i in (session.cur.get("possessions") or {}).get("items") or ())


def _equipped(session: Any, name: str) -> bool:
    items = (session.cur.get("possessions") or {}).get("items") or ()
    worn = [P.fmt_id(P.parse_hex_id(i.get("id"))) for i in items if i.get("equipped") is True]
    return any(session.name_of(None, fid) == name for fid in worn)


def belongings_counts(session: Any) -> dict[str, int]:
    out: dict[str, int] = {}
    for item in (session.cur.get("possessions") or {}).get("items") or ():
        fid = P.fmt_id(P.parse_hex_id(item.get("id")))
        if fid and type(item.get("count")) is int and item["count"] > 0:
            out[fid] = out.get(fid, 0) + item["count"]
    return out


def _stores(session: Any) -> set[str]:
    """The player's own storage: never emptied by a search."""
    state = getattr(session, "_stash", None)
    return set((state or {}).get("containers") or ()) if isinstance(state, dict) else set()


def _alone(session: Any) -> bool:
    return not any(r["type"] == "NPC_" and not r["dead"] and r["dist"] <= WATCHED
                   for r in P.nearby_raw(session.cur))


def _keeps(session: Any, row: dict[str, Any], pack: _Pack) -> bool:
    """Whether to take a free book along after a look into it: for its quest, or for its price."""
    book = (getattr(session, "books", None) or {}).get(row["base"])
    return bool(book) and (book.quest or (
        book.value >= WORTH and book.value >= WORTH * book.weight and pack.fits(book.weight)))


def _sneaking(obs: dict[str, Any]) -> bool:
    return (obs.get("body") or {}).get("sneaking") == 1


def to_steal(session: Any, row: dict[str, Any], asked: bool) -> set[str] | None:
    """What of somebody else's she takes here: the thing of a quest that is worth it to her, anything of use
    to one who steals for gain (an empty set), or nothing (None)."""
    if row["type"] in ("NPC_", "CREA"):
        return None
    if asked and (thing := quest_things.to_take(session, row["ref"])):
        return {thing[0]}
    return set() if alignment.of(session).for_gain else None


def _only_look(session: Any, row: dict[str, Any], obs: dict[str, Any], asked: bool) -> books.Book | None:
    """The book to open and leave where it lies. That is no crime, whoever owns it. The letter that a quest
    waits for is no such book: Brienne only read it, three times, and never had it for Garrus."""
    book = books.worth(session, row["base"]) if row["type"] == "BOOK" else None
    if not book or book.on_taking or book.from_pack or to_steal(session, row, asked):
        return None
    if obs.get("crime_warning") is False and (asked or _keeps(session, row, _Pack(session))):
        return None
    return book


# Frames until the crosshair shows whether taking a thing is a crime. The sign was up to 14 late.
# Two characters took "The Refugees" off its shelf in First Edition while the sign was still that of the thing
# before. Both paid 12 gold to a guard, and one of them stood at the prison gate after that (AI-430).
SIGN_LATE = 24


def _loose(session: Any, row: dict[str, Any], pack: _Pack) -> bool:
    """A supply or better gear lying about. Its price is not shown, so nothing is picked up to sell."""
    if laid_down(session).get(row["base"]) == (getattr(session, "cur", None) or {}).get("cell_id", ""):
        return False
    if row["type"] == "BOOK":
        if books.for_quest(session, row["base"]) and not someone_elses(session, row["ref"]):
            return True  # read or not: somebody will ask for it (AI-452)
        # The Mysterium Xarxes lies on an altar with a cult around it. Taking that is no part of a search.
        book = books.worth(session, row["base"])
        return bool(book) and (not (book.on_taking or book.from_pack) or (
            _alone(session) and not someone_elses(session, row["ref"])))
    if row["type"] not in LOOSE:
        return False
    name = session.name_of(row["ref"], row["base"])
    category = "Potions" if row["type"] == "ALCH" else "loose"
    stats = {"weight": (getattr(session, "weights", None) or {}).get(row["base"], 0.0)}
    return bool(name and wanted(session, {"label": name, "category": category, "stats": stats}, pack))


def _hours(session: Any) -> float:
    """Game hours played in this campaign, as the storage tests count them."""
    state = getattr(session, "_stash", None)
    return float(state.get("hours") or 0.0) if isinstance(state, dict) else 0.0


def emptied(session: Any) -> set[str]:
    """Bodies and containers she searched so lately that `loot` would turn her away."""
    now = _hours(session)
    return {ref for ref, hour in searched(session).items() if now - hour < REFILL_HOURS}


def searched(session: Any) -> dict[str, float]:
    """Places already looked at, with the hour. Saved with the storage state, so it outlives a session."""
    return ledger(session).setdefault("searched", {})


def laid_down(session: Any) -> dict[str, str]:
    """What she put down on purpose, with the cell. Kept like `searched`. brew_lab_2 left the Staff of the
    Everscamp at the altar, and the next search of the room went for it (AI-796)."""
    return ledger(session).setdefault("laid_down", {})


def unreached(session: Any) -> dict[str, float]:
    """Places that could not be reached or opened, with the hour. Kept like `searched`: nat_01_zc began in the
    basement where nat_01_zb had tried for one hammer seven times, and tried again."""
    return ledger(session).setdefault("missed", {})


def _behind(session: Any) -> dict[str, list[str]]:
    """Locked doors, with the places that could not be reached because of them. Kept like `unreached`."""
    return ledger(session).setdefault("behind", {})


def _doors_opened(session: Any) -> None:
    """What lay behind a locked door counts as new once the door stands open. life_01_006 picked the lock and
    was told that the building had nothing more."""
    shut = _behind(session)
    for door in [d for d in shut if skills.gate_seen(session, d) == "open"]:
        for place in shut.pop(door):
            unreached(session).pop(place, None)
        searched(session).pop(_indoors_in_town(session) or "", None)


def _picks_found(session: Any) -> None:
    """A lock she can try by now is no reason to leave the chest alone any longer."""
    for ref in locks.worth_another_look(session):
        unreached(session).pop(ref, None)
        world_memory(session).wayside_tried.discard(ref)
        searched(session).pop(_indoors_in_town(session) or "", None)


def finished(session: Any) -> bool:
    """This room is a town's, and a search in the last three days left nothing in it."""
    _doors_opened(session)
    room = _indoors_in_town(session)
    return bool(room) and _hours(session) - searched(session).get(room, -REFILL_HOURS) < REFILL_HOURS


def _pays(session: Any) -> bool:
    world, cell = getattr(session, "world", None), (session.cur or {}).get("cell_id")
    return (belongings_counts(session).get(GOLD, 0) < GOLD_ENOUGH and hasattr(world, "region") and bool(cell)
            and not _of_a_town(world, cell))


def _of_a_town(world: Any, cell: str) -> bool:
    """Whether this place belongs to a town. A region has a name in the Shivering Isles and on the planes of
    Oblivion, too: the ruin of Xedilian passed for a house, searched after one look (AI-574)."""
    return world.region(cell).casefold().startswith(TOWNS)


def can_hold(session: Any, row: dict[str, Any], pack: _Pack) -> bool:
    """Whether the game's lists let this place hold something still needed. Gold is a reason to open one in
    the wild, while it is short (the user: loot and pick locks along the way). In town it is not."""
    if row["type"] == "NPC_":
        return True  # armed, and may carry a key
    index = getattr(session, "holders", None)
    if index is None or not row.get("base") or row["base"] not in index:
        return True
    known = pack.holds if pack else {}  # forty barrels of one kind get one answer
    if row["base"] not in known:
        known[row["base"]] = _may_hold(session, index[row["base"]], pack)
    return known[row["base"]]


def _may_hold(session: Any, inside: Iterable[str], pack: _Pack) -> bool:
    if GOLD in inside and _pays(session):
        return True
    weights = getattr(session, "weights", None) or {}
    for fid in inside:
        name = session.name_of(None, fid)
        if not name or name == "Gold" or name == "Lockpick":
            continue
        magic = session.magic
        potion = bool(magic) and (magic.describe(fid) or {}).get("kind") == "potion"
        if wanted(session, {"label": name, "category": "Potions" if potion else "loose",
                            "stats": {"weight": weights.get(fid, 0.0)}}, pack):
            return True
    return False


def _indoors_in_town(session: Any) -> str | None:
    """A key for this room when it is a town's: a hall or shop is searched once in three days. nat_01_zza went
    round the Fighters Guild five times in one visit for a hammer. Saves also hold "room:" marks, from when a
    search that gave up counted as well."""
    world, cell = getattr(session, "world", None), (session.cur or {}).get("cell_id")
    if not hasattr(world, "region") or not cell or not P.is_interior(session.cur) or (
            not _of_a_town(world, cell)):
        return None
    return f"emptied:{cell}"


def someone_elses(session: Any, ref: str) -> bool:
    """The game data gives this thing, or the room it is in, to someone else. Guild property is hers with the
    rank. nat_01_zq walked 209 steps round an inn and 28 round a shop, for nothing it might have taken."""
    lookup = getattr(getattr(session, "world", None), "owner_match", None)
    cell = (session.cur or {}).get("cell_id")
    ranks = (getattr(session, "saved_stats", None) or {}).get("faction_ranks") or {}
    return bool(lookup and cell) and lookup(ref, cell, ranks) is False


def places(session: Any, ref: str | None = None, obs: dict[str, Any] | None = None, *,
           reach: float = REACH, only_refs: set[str] | None = None) -> list[dict[str, Any]]:
    """Bodies, containers and loose supplies in reach that can hold something needed, nearest first."""
    _picks_found(session)
    if only_refs is not None and not only_refs and not ref:
        return []
    now, seen = _hours(session), searched(session)
    failed = unreached(session)
    skip = combat_memory(session).opened_bodies | _stores(session) | {
        r for r, hour in seen.items()
        if now - hour < REFILL_HOURS and not quest_things.kept_in(session, r)
    } | {r for r, hour in failed.items() if now - hour < TRY_AGAIN_HOURS}
    rows = P.nearby_raw(session.cur if obs is None else obs)
    if ref:  # however far: she named it. shara_after_061 was told that the body with the key was not there
        return [r for r in rows if r["ref"] == ref and ref not in _stores(session)]
    all_rows = [r for r in rows if r["dist"] <= max(reach, REACH)]
    rows = [r for r in all_rows if (only_refs is None or r["ref"] in only_refs)
            and r["dist"] <= reach and not deadly.holds(session, r.get("pos"))
            and not (r["dead"] and sunken.gone(session, r["ref"]))]
    # Nobody robs a dead person who was no enemy before the eyes of others. shara_after_048 went through the
    # pockets of the victim beside his widow and a guard, and was told that the next time is a crime (AI-441).
    foes = getattr(getattr(session, "gains", None), "foes", ())
    if any(r["type"] == "NPC_" and not r["dead"] and not r["hostile"] for r in all_rows):
        rows = [r for r in rows if r["type"] != "NPC_" or not r["dead"] or r["hostile"] or r["ref"] in foes]
    steal_ok: bool | None = None

    def allowed(r: dict[str, Any]) -> bool:
        nonlocal steal_ok
        if r["type"] in ("NPC_", "CREA", "BOOK") or not someone_elses(session, r["ref"]):
            return True
        if steal_ok is None:
            steal_ok = bool(alignment.of(session).for_gain and _alone(session))
        return steal_ok

    refused_corpses = {
        norm for r in (ui_memory(session).unsaved.get("refused_corpses") or ())
        if (norm := P.fmt_id(P.parse_hex_id(r)))
    }
    candidates = [r for r in rows if r["ref"] not in skip and (
        r["type"] in ("NPC_", "CREA") and r["dead"]
        and r["ref"] not in refused_corpses
        and not corpse_unlootable(session, r.get("base"))
        or r["type"] == "CONT" or r["type"] in LOOSE
        or r["type"] == "BOOK"
    ) and allowed(r)]
    if not candidates:
        return []
    pack = _pack_at_hand(session)
    found = [r for r in candidates if (
        (r["type"] in ("NPC_", "CREA") and r["dead"] or r["type"] == "CONT") and can_hold(session, r, pack)
        or _loose(session, r, pack))]
    if found and (behind := hazards.trapped(session, session.cur if obs is None else obs, found)):
        found = [r for r in found if r["ref"] not in behind]
    found = skills.next_at_hand(session.cur if obs is None else obs, found)
    if pack.hammers < HAMMERS_FIRST:
        # A hammer in plain sight before a barrel that may hold one. nat_01_za searched 282 steps' worth of
        # containers on the floor below, and left one lying 625 away (Codex).
        height = ((session.cur if obs is None else obs).get("pos") or (0.0, 0.0, 0.0))[2]
        found.sort(key=lambda r: not (P.parse_hex_id(r["base"]) == 0xC and r.get("pos")
                                      and abs(r["pos"][2] - height) <= FLOOR))
    return found


def arms(session: Any, obs: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Weapons lying free in reach, nearest first, while she carries none at all (AI-401).

    Harrow had taken everything Shara owned. A Silver Dagger lay on the altar 78 units away. One search had
    not got to it, with someone standing in between, so it was never offered again, and she fought six
    cultists with her fists."""
    obs = session.cur if obs is None else obs
    known = getattr(getattr(session, "apparel", None), "weapons", None)
    if not known or belongings.unarmed_choices(obs.get("possessions") or {}, session.name_of) != []:
        return []
    if own := disarmed.lying(session, obs):
        return [own]
    rows = [r for r in P.nearby_raw(obs) if r["type"] == "WEAP" and r["dist"] <= REACH and r["base"] in known
            and fetches(session, r["ref"]) < ARM_TRIES and not someone_elses(session, r["ref"])]
    foes = [r["dist"] for r in P.nearby_raw(obs) if r["hostile"] and not r["dead"]]
    if foes:  # in a fight, only what is no farther than the foes are
        rows = [r for r in rows if r["dist"] <= max(min(foes), ARM_IN_FIGHT)]
    return sorted(rows, key=lambda r: r["dist"])


ARM_IN_FIGHT = 400.0


def fetches(session: Any, ref: str) -> float:
    return ui_memory(session).arm_tries.get(ref, 0)


def _worth_the_risk(session: Any, ref: str) -> bool:
    """Fetched with foes about: what is under the crosshair already, a weapon for bare hands, or her own
    things on the body of the one who had them. A search stops the clock, and so does putting gear on."""
    body = keeper.body(session, session.cur)
    return (skills._target_ref(session.cur) == ref and any(
        r["ref"] == ref and r["type"] in NAMED for r in P.nearby_raw(session.cur))
        or any(r["ref"] == ref for r in arms(session)) or bool(body) and body["ref"] == ref
        or (disarmed.lying(session, session.cur) or {}).get("ref") == ref or _at_her_feet(session, ref))


AT_HAND = 250.0  # units: a step or two


def _at_her_feet(session: Any, ref: str) -> bool:
    """The body or chest that she named lies beside her, with an enemy near. Only the step to it takes time.
    batch1_neutral_044 and 046 stood over the thief with the Brush of Truepaint, and were refused it 14 times
    because of one troll, and the quest was over with it (AI-810)."""
    return bool(skills._hostiles(session.cur, skills.HOSTILE_NEAR)) and any(
        r["ref"] == ref and r["dist"] <= AT_HAND and (
            r["dead"] if r["type"] in ("NPC_", "CREA") else
            r["type"] == "CONT" and not someone_elses(session, ref))
        for r in P.nearby_raw(session.cur))


def foe_forbids(session: Any, ref: str | None) -> bool:
    """Whether a search of this one ends before it begins, for an enemy near. Mograsha was offered five
    skeletons beside the Gatekeeper, and was refused all of them 23 times in seven seconds."""
    return bool(skills._hostiles(session.cur, skills.HOSTILE_NEAR)) and not (
        ref and _worth_the_risk(session, ref))


def _walk_to(session: Any, ref: str, risky: bool) -> dict[str, Any]:
    if skills._target_ref(session.cur) == ref:
        return {"outcome": "arrived", "steps": 0, "frames": 0}
    if not risky:
        return skills.go_to(session, ref)
    before = getattr(session, "_walk_under_fire", False)
    session._walk_under_fire = session._fetching = True
    try:
        return skills.go_to(session, ref)
    finally:
        session._walk_under_fire, session._fetching = before, False


INVISIBLE, CHAMELEON = "INVI", "CHML"
DASHED = ("Somebody guards this and throws out whoever he notices near it. You had no potion of invisibility "
          "and nothing to brew one from, so you opened the door and ran for it {tries} times. Each time you "
          "were noticed and put outside. That cost nothing, and it is luck: loot this again, or come back "
          "invisible.")
DASHES = 4  # quick runs in one go: one in ten or so gets there
SWINGS = 40  # looks at a gate that opens, of 15 frames each


def _unbar(run: _Search, door: str) -> dict[str, Any] | None:
    """Open the door to a guarded thing, with its key if it is locked, and stay outside until it stands open.
    None once it does, else what keeps it shut.

    Brienne opened the armory of Vitharn by hand for each run: go there, activate, close the notice, wait,
    loot. That was five decisions for one run, and the guard had locked it again each time."""
    s = run.s
    walk = skills.go_to(s, door, open_gates=False)
    run.steps, run.frames = run.steps + walk.get("steps", 0), run.frames + walk.get("frames", 0)
    if walk["outcome"] != "arrived":
        return {"blocked_by": door, **{k: walk[k] for k in ("outcome", "hostile", "hint") if k in walk}}
    if skills.gate_seen(s, door) != "open":
        if skills.locked_target(s.cur) == door and not locks.has_key(s, door):
            return {"outcome": "locked_door", "blocked_by": door}
        run.step({"type": "activate"}, "open_gate")
    run.gates.add(door)
    for _ in range(SWINGS):
        run.steps += care._close_message(s)  # the game names the key that opened it
        if s.cur.get("mode") != 1:
            return {"outcome": "menu_opened"}
        if skills.stands_open(s, door):
            return None
        run.step(None, "gate_swings", 15)
    return {"outcome": "door_shut", "blocked_by": door, "hint": (
        f"The door {door} on the way to this did not open. Go to it and open it. Do not go in. Then loot "
        "this again from there.")}


def _vanish(run: _Search, row: dict[str, Any]) -> dict[str, Any] | None:
    """Invisible and crouched before the first step to it, or what keeps her from that. To open a door ends
    it, so the shut one on the way is opened first."""
    s = run.s
    if (door := skills.shut_door_on_the_way(s, s.cur, list(row["pos"]))) and (no := _unbar(run, door)):
        return no

    def has(code: str) -> bool:
        return any(e.get("active") and e.get("code") == code
                   for e in (s.cur.get("possessions") or {}).get("effects") or ())

    if not has(INVISIBLE):
        out = potions.drink(s, potions.UNSEEN)
        run.steps, run.frames = run.steps + out["steps"], run.frames + out["frames"]
        if out["outcome"] != "drunk":
            from vibqa.play import chores

            if chores.recipes(s, potions.UNSEEN):
                return {"outcome": out["outcome"], "hint": (
                    "Whoever is seen near this is thrown out. You have no potion of invisibility, and what "
                    f"you carry makes one: brew with query \"{potions.UNSEEN}\", then loot this again.")}
            # To be thrown out costs nothing. Of two quick runs for the arrows of Althel, one got them.
            # Bat of Vitharn has his spell out 150 frames after she comes near. A clean run takes 90, and
            # turning smoothly at three corners took another 60.
            run.dashed = world_memory(s).hurried = True
            run.gates |= {r["ref"] for r in P.nearby_raw(s.cur)
                          if r["type"] == "DOOR" and skills.stands_open(s, r["ref"])}
            if not has(CHAMELEON):  # harder to notice, and a door does not end it
                out = potions.drink(s, potions.BLURRED)
                run.steps, run.frames = run.steps + out["steps"], run.frames + out["frames"]
            return None
    if not _sneaking(s.cur):
        run.step({"type": "press", "key": "sneak"}, "hide")
    return None


def _hide_at(run: _Search, ref: str, risky: bool) -> str | None:
    """Crouch unseen with the thing under the crosshair, or say why not. Crouching lowers the view:
    batch1_neutral_054 aimed at a letter, crouched, and opened the container beside it (AI-830)."""
    for _ in range(2):
        if not run.hide():
            return "watched"
        if skills._target_ref(run.s.cur) == ref:
            return None
        walk = _walk_to(run.s, ref, risky)
        run.steps += walk.get("steps", 0)
        run.frames += walk.get("frames", 0)
        if walk.get("outcome") != "arrived":
            break
    return "out of reach"


def loot(session: Any, ref: str | None = None) -> dict[str, Any]:
    """Search `ref`, or everything in reach. Stops for danger with what it has. Thrown out by a guard after a
    quick run, she runs again at once: that costs nothing, and a decision for each run was all it took."""
    steps = frames = 0
    for tries in range(1, DASHES + 1):
        try:
            out = _search(session, ref)
        finally:
            world_memory(session).hurried = False
        steps, frames = steps + out["steps"], frames + out["frames"]
        if not out.pop("thrown_out", False):
            break
        out["hint"] = DASHED.format(tries=tries)
        if session.cur.get("mode") != 1:
            break
    return {**out, "steps": steps, "frames": frames}


def _search(session: Any, ref: str | None) -> dict[str, Any]:
    run = _Search(session)
    risky = bool(ref) and _worth_the_risk(session, ref)
    done = combat_memory(session).opened_bodies
    found: list[dict[str, Any]] = []
    skipped: dict[str, int] = {}
    gear: list[str] = []
    opened: dict[str, str] = {}
    unseen: list[dict[str, Any]] = []
    stopped: dict[str, Any] = {}  # what ended the walk: a trap, an enemy
    owned = lost = 0
    everything = vanish = False
    level = None
    run.needed = bool(ref and quest_things.kept_in(session, ref))
    hp0 = session.cur.get("hp")
    outcome, says_no = "done", ""

    def not_opened(place: str) -> None:
        """nat_01_q passed a locked chest, and nat_01_r was told it had been searched."""
        done.discard(place)
        searched(session).pop(place, None)
        unreached(session)[place] = _hours(session)

    hour = searched(session).get(ref) if ref else None
    if (
        hour is not None
        and _hours(session) - hour < REFILL_HOURS
        and not run.needed
        and not quest_uses.refills(session, ref)
        and not any(r["type"] in NAMED for r in places(session, ref))  # what still lies there was not taken
    ):
        return {"outcome": "already_searched", "steps": 0, "frames": 0, "took": {}, "searched": [],
                "hint": "You searched this one and took what was useful. It refills after three days. Go "
                        "through a door you have not used yet, or leave for another place."}
    if lid := quest_things.lid(session, ref) if ref else None:
        out = skills.open_door(session, lid)
        run.steps, run.frames = out.get("steps", 0), out.get("frames", 0)
        if out["outcome"] != "opened":
            return {"outcome": out["outcome"], "steps": run.steps, "frames": run.frames, "took": {},
                    "searched": [], "blocked_by": lid, "hint": (
                        f"It lies under the shut lid {lid}. Open that first: go_to it. What is said of its "
                        "lock holds.")}
    room = _indoors_in_town(session) if not ref else None
    if not ref and finished(session):
        return {"outcome": "already_searched", "steps": 0, "frames": 0, "took": {}, "searched": [],
                "hint": "You searched this building already, and it has nothing more for you. Go on with "
                        "something else."}
    while len(found) < MOST and sum(skipped.values()) < MOST_SKIPPED and lost < LOST_WALK:
        if session.cur.get("mode") != 1:
            outcome = "menu_opened"
            break
        if not risky and foe_forbids(session, ref):
            outcome = "hostile_near"
            break
        here = places(session, ref)
        if owned >= OWNED_LIMIT:
            here = [r for r in here if r["type"] in ("NPC_", "CREA", "BOOK")]
        if not here:
            everything = True
            break
        row, before, heard = here[0], run.frames, len(run.notices)
        if ref and (vanish := quest_guide.unseen(ref)) and (no := _vanish(run, row)):
            return {"steps": run.steps, "frames": run.frames, "took": {}, "searched": [], **no}
        done.add(row["ref"])
        seen = searched(session)
        seen[row["ref"]] = _hours(session)
        name = session.name_of(row["ref"], row["base"]) or row["type"]
        walk = {}
        feet = session.cur.get("pos")
        up = row["pos"][2] - feet[2] if feet and row.get("pos") else 0.0
        on_shelf = row["type"] in NAMED and 0 < up <= SHELF  # go_to looks for the way itself, or reaches up
        if abs(up) > FLOOR and not on_shelf and skills._target_ref(session.cur) != row["ref"]:
            # Below the stairs we stand on, or up on the next floor: take the way there first (nat_01_g).
            walk = skills.travel(session, list(row["pos"]))
            run.steps += walk.get("steps", 0)
            run.frames += walk.get("frames", 0)
        if walk.get("outcome") in (None, "arrived"):
            walk = _walk_to(session, row["ref"], risky)
            run.steps += walk.get("steps", 0)
            run.frames += walk.get("frames", 0)
        if walk.get("outcome") == "arrived_no_target" and ref and (
                skills._find(session.cur, ref) or {}).get("dead"):
            walk = skills.rummage(session, ref)
            run.steps += walk["steps"]
            run.frames += walk["frames"]
        if (session.cur.get("crime_warning") is False and skills._target_ref(session.cur) == row["ref"]
                and someone_elses(session, row["ref"])):
            run.step(None, "loot_look", SIGN_LATE)
        obs = session.cur
        why = stolen = level = None  # `level` of the lock
        if walk.get("outcome") == "hazard_near" and not ref:
            skipped["trap near"] = skipped.get("trap near", 0) + 1  # leave that one, search the others
            not_opened(row["ref"])
            continue
        if walk.get("outcome") in ("hostile_near", "hp_drop", "hazard_near", "menu_opened", "fell"):
            done.discard(row["ref"])
            seen.pop(row["ref"], None)
            outcome = walk["outcome"]
            stopped = {k: walk[k] for k in ("hazard", "hostile", "hint") if walk.get(k)}
            break
        if walk.get("outcome") != "arrived" or skills._target_ref(obs) != row["ref"]:
            why = "out of reach"
            unseen.append({"ref": row["ref"], "walk": walk.get("outcome")})
            if ref:
                stopped = {k: walk[k] for k in ("via_ref", "via_leads_to", "door_chain", "blocked_by", "hint")
                           if walk.get(k)}
        elif book := _only_look(session, row, obs, bool(ref)):
            if run.pick_up(keep=False) is None:
                why = "did not open"
            else:
                opened[name] = books.says(book)
        elif obs.get("crime_warning") is not False and (
                obs.get("crime_warning") is None or (stolen := to_steal(session, row, bool(ref))) is None):
            why = "owned"
        elif stolen is not None and (why := _hide_at(run, row["ref"], risky)):
            pass
        elif skills.locked_target(obs) == row["ref"] or row["type"] == "CONT" and any(
                str(line).strip().casefold() in P.LOCK_PROMPTS for line in obs.get("hud") or ()):
            level = next((t for line in obs.get("hud") or ()
                          if (t := str(line).strip().casefold()) in P.LOCK_PROMPTS), None)
            if row["type"] != "CONT" or not (
                    locks.has_key(session, row["ref"]) or can_pick(session, level, needed=run.needed)
                    ) or not run.open(row["ref"], risky):
                why, run.locked = "locked", False
        elif row["type"] in NAMED:
            fresh = books.worth(session, row["base"]) if row["type"] == "BOOK" else None
            if got := run.pick_up():
                found.append({"name": name, "took": got, **({"stolen": True} if stolen is not None else {})})
                if fresh:
                    opened[name] = books.says(fresh)
                if row["type"] in ("ARMO", "WEAP"):
                    gear.append(name)
            else:
                why = "not picked up"
                if session.cur.get("mode") == 2:
                    run.close()  # something else opened in its place
        elif not (
            (is_corpse := row["type"] in ("NPC_", "CREA"))
            and (
                run.open(row["ref"], risky)
                or (
                    not run.locked
                    and not corpse_unlootable(session, row.get("base"))
                    and bool(run.notices[heard:])
                    and not any(_CORPSE_REFUSAL_RE.search(str(m)) for m in run.notices[heard:])
                    and run.open(row["ref"], risky)
                )
            )
            or (not is_corpse and run.open(row["ref"], risky))
        ):
            # A body that tells quest news first (e.g. Zahrasha) opens on the second try;
            # a body whose notice forbids looting is never retried.
            why, run.locked = "locked" if run.locked else "did not open", False
        if row["type"] not in ("NPC_", "CREA"):
            owned = owned + 1 if why == "owned" else 0
        lost = lost + run.frames - before if why == "out of reach" else 0
        if why:
            corpse_refused = (
                why == "did not open"
                and row["type"] in ("NPC_", "CREA")
                and (
                    corpse_unlootable(session, row.get("base"))
                    or any(_CORPSE_REFUSAL_RE.search(str(m)) for m in run.notices[heard:])
                )
            )
            if corpse_refused:
                ui_memory(session).unsaved.setdefault("refused_corpses", set()).add(row["ref"])
            else:
                not_opened(row["ref"])
            if why == "locked":
                locks.left_shut(session, row["ref"], level)
            if why == "out of reach" and walk.get("blocked_by"):
                _behind(session).setdefault(walk["blocked_by"], []).append(row["ref"])
            skipped[why] = skipped.get(why, 0) + 1
            if why == "did not open":
                run.close()
                if row["type"] == "CONT" and (said := run.notices[heard:]):
                    says_no = locks.refused(session, row["ref"], said[-1])
        elif row["type"] not in NAMED:
            got, left = run.take(gear, row["type"] in ("NPC_", "CREA"), keeper.names(session, row["ref"])
                                 | quest_uses.awaited(session, row["ref"]), stolen)
            locks.opened(session, row["ref"])
            found.append({"name": name, "took": got, **({"left": left[:6]} if left else {}),
                          **({"stolen": True} if stolen is not None and got else {})})
            if not run.close():
                outcome = "menu_opened"
                break
        if stolen is not None or vanish:
            run.stand_up()
        if ref:
            break
        hp = session.cur.get("hp")
        if isinstance(hp0, (int, float)) and isinstance(hp, (int, float)) and hp < hp0 * 0.75:
            outcome = "hp_drop"
            break
    if room and everything:
        searched(session)[room] = _hours(session)
    hint = {"hint": WATCHED_HINT} if skipped.get("watched") and not found else {}
    if outcome == "done":
        opened.update(run.read())
    if not found and not skipped and not opened and outcome == "done":
        outcome = "nothing_here"
        hint = {"hint": "Nothing here can hold what you need, or you have searched it. Go somewhere else."}
    had = {slot: r.record.name for slot, r in _Pack(session).worn.items()}
    worn = run.dress(gear) if outcome == "done" else []
    if ref and outcome == "done" and skipped.get("locked"):
        outcome, hint = "locked", {"hint": locks.leave(session, ref, level)}
    if ref and outcome == "done" and says_no:
        outcome, hint = "locked", {"hint": says_no}
    dropped = shed.let_go(session, [had[slot] for slot, r in _Pack(session).worn.items()
                                    if slot in had and had[slot] != r.record.name]) if worn else []
    if risky:
        # Shara was stopped by a fire bowl, a talk and an enemy. Then the dagger lay 34 units away, and her
        # three tries were used up. What comes up on the way says little about the way.
        tries = ui_memory(session).arm_tries
        tries[ref] = tries.get(ref, 0) + (1 if outcome == "done" else 0.25)
    if ref and outcome == "done" and skipped.get("out of reach"):
        # The walk to the one thing she wanted says why, and which door leads there. Brienne stood behind the
        # wall of the room with the Suspicious Letter six times, and each time heard "done".
        end = unseen[-1]["walk"] if unseen else None
        outcome = "not_reached" if end in (None, "arrived") else end
    if run.dashed and not found and (
            outcome == "done" or any(skills.gate_seen(session, gate) == "shut" for gate in run.gates)):
        outcome, hint, stopped = "not_taken", {"thrown_out": True}, {}
    took: dict[str, int] = {}
    for s in found:
        for k, n in s["took"].items():
            took[k] = took.get(k, 0) + n
    return {"outcome": outcome, "steps": run.steps, "frames": run.frames, "took": took, "searched": found,
            **stopped, **hint,
            **({"too_heavy": run.heavy, "hint": TOO_HEAVY} if run.heavy else {}),
            **({"read": opened} if opened else {}), **({"put_on": worn} if worn else {}),
            **({"enchanted": run.enchanted} if run.enchanted else {}),
            **({"left_behind": dropped} if dropped else {}),
            **({"skipped": skipped} if skipped else {}),
            **({"not_reached": unseen} if unseen else {}),
            **({"notices": run.notices} if run.notices else {})}
