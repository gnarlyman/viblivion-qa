"""Search every body and unowned container around, and pick up loose supplies, in one action (AI-364).

Shara's first 81 decisions (`nat_01_start`) spent 24 on looting: walk, open, take, close, each a model call of
about 4.6 s. The choices were always the same, so the rules make them: supplies, better gear and light
valuables are taken, robes and rat tails are left. What belongs to others is left alone, unless a quest or her
own gain is worth a theft to one of her alignment, and then only while nobody sees her (AI-553). What was left
is reported, so the player can still go back for it.
"""

from __future__ import annotations

import dataclasses
import re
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
    poisons,
    preparation,
    quest_things,
    shed,
    skills,
    v3,
)
from vibqa.play import protocol as P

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
NAMED = LOOSE | {"BOOK"}  # taken when asked for by name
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
SWAP_FREE = 5.0  # and that stays when a better piece of armor takes the place of a lighter one
SPARE_SHARE = 0.6  # of her weapon's damage, for one that is worth carrying as a spare
PRACTICE_WEIGHT = 20.0  # the most a weapon for practice alone may weigh: a Steel Mace is 19, a Club 8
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
_APPARATUS = ("mortar", "alembic", "retort", "calcinator")
_GRADES = ("novice", "apprentice", "journeyman", "expert", "master")


def _num(value: Any) -> float:
    return float(value) if isinstance(value, (int, float)) else 0.0


def _apparatus(name: str) -> tuple[str, int] | None:
    low = name.casefold()
    kind = next((k for k in _APPARATUS if k in low), None)
    return (kind, next((i for i, g in enumerate(_GRADES) if g in low), 0)) if kind else None


WATCHED_HINT = "Somebody sees you here, so you left it. Come back when they are away or asleep, at night."
TOO_HEAVY = (
    "The quest is about this, but with it you could not move, so it was left there. First carry that much "
    "less: sell, store or put down what you can do without for a while, or use Feather. Then loot it.")


class _Pack:
    """What the player already has, for judging what is worth taking."""

    def __init__(self, session: Any):
        source = session.cur.get("possessions") or {}
        self.complete = source.get("items_complete") is True
        self.room = _num(source.get("carry_capacity")) - _num(source.get("carry_weight"))
        self.tools: dict[str, int] = {}
        self.arm = kit.weapon(session)  # the skill she fights with. Of the other, light ones to practice
        self.best = {"Blade": 0.0, "Blunt": 0.0}
        self.pure = False  # something against ghosts
        self.hammers = 0
        self.arms = 0  # whole one-handed weapons
        self.armor: dict[int, float] = {}  # pieces of her kind by the slots they fill
        self.covered = 0  # slots any armor carried can fill
        self.worn: dict[int, Any] = {}  # those she has on
        catalog = getattr(session, "apparel", None)
        for item in source.get("items") or ():
            fid = P.fmt_id(P.parse_hex_id(item.get("id"))) or ""
            if P.parse_hex_id(fid) == 0xC and type(item.get("count")) is int:
                self.hammers += item["count"]
            if item.get("ft") == 19 and (tool := _apparatus(session.name_of(None, fid) or "")):
                self.tools[tool[0]] = max(tool[1], self.tools.get(tool[0], -1))
            if fid in (getattr(session, "broken_items", None) or ()) and not item.get("equipped"):
                continue  # broken: it fills no slot, so another one is welcome
            if catalog and (weapon := catalog.weapons.get(fid)) and not weapon.two_handed:
                self.pure |= weapon.gets_through
                self.arms += weapon.skill in self.best
                if weapon.skill in self.best and self.light_enough(weapon):
                    self.best[weapon.skill] = max(self.best[weapon.skill], weapon.rating)
            if catalog and (piece := catalog.by_id.get(fid)) and piece.base:
                self.covered |= piece.mask
                if kit.suits(session, piece):
                    self.armor[piece.mask] = max(piece.base, self.armor.get(piece.mask, 0.0))
                    if item.get("equipped") is True:
                        self.worn[piece.mask] = piece

    def light_enough(self, weapon: Any) -> bool:
        return weapon.skill == self.arm or weapon.weight <= PRACTICE_WEIGHT

    def fits(self, weight: float) -> bool:
        """A ring or a book always does. With seven free, life_01_035 left everything (AI-457)."""
        return weight <= self.room - KEEP_FREE or weight <= belongings.A_THING <= self.room - weight


    def swaps(self, piece: Any) -> bool:
        """It is too heavy to add, and not to wear in place of what she has on. life_01_048 left a Dwarven
        Cuirass (40) with room for 33, in a Steel Cuirass of 35 (AI-508). What is kept free of loot may go
        into this: rt_shara_59 left an Ebony Cuirass 7.5 heavier than hers, with 23.5 free (AI-745)."""
        old = self.worn.get(piece.mask) if piece else None
        return bool(old) and piece.heavy == old.heavy and piece.base > self.armor[piece.mask] and (
            piece.weight - old.weight <= max(0.0, self.room - SWAP_FREE))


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
        return "quest" if weight <= pack.room else None  # she could not take a step with it (AI-503)
    if name in errands.short(session):
        return "errand"
    catalog = session.apparel
    pieces = catalog.by_name.get(name.casefold(), set()) if catalog and stats.get("condition") != 0 else set()
    piece = next(iter(pieces)) if len(pieces) == 1 else None
    if not pack.fits(weight):
        return "better armor" if pack.swaps(piece) and "Ceremonial" not in piece.name else None
    if body and row.get("category") == "Books":
        return "papers"
    if row.get("category") == "Books" and books.called(session, name):
        return "book"
    magic = session.magic
    if magic:
        if any(name.casefold() == i[0].casefold() for i in magic.ingredients.values()):
            return "ingredient" if name in preparation.useful_ingredients(session) else None
        if row.get("category") == "Potions":
            effects = magic.lookup(name, potion=True)
            if poisons.worth(session, name):
                return "poison"
            return "potion" if effects and not any(e.get("detrimental") for e in effects) else None
    if tool := _apparatus(name):
        return "alchemy tool" if tool[1] > pack.tools.get(tool[0], -1) else None
    if catalog and stats.get("condition") != 0:
        weapons = catalog.weapons_by_name.get(name.casefold(), set())
        if weapon := next((w for w in weapons if not w.two_handed), None):
            best = pack.best.get(weapon.skill)
            if best is not None and weapon.rating > best and pack.light_enough(weapon):
                return "better weapon"
            if weapon.gets_through and best is not None and not pack.pure and (
                    weapon.weight <= PRACTICE_WEIGHT):
                return "hurts ghosts"
            if pack.arms == 1 and best is not None and weapon.weight <= PRACTICE_WEIGHT and (
                    weapon.rating >= SPARE_SHARE * max(pack.best.values())):
                return "spare weapon"  # for when hers breaks in a fight (AI-506)
        if piece and piece.base and "Ceremonial" in piece.name:
            return None  # for show: armor 1, whatever it is made of
        if piece and kit.suits(session, piece) and piece.base > pack.armor.get(piece.mask, 0.0):
            return "better armor"
        if piece and piece.base and not piece.mask & pack.covered:
            return "better armor"  # not her kind, but the slot is bare: something until that turns up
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


class _Search:
    def __init__(self, session: Any):
        self.s = session
        self.steps = self.frames = 0
        self.locked = False
        self.tries = 0
        self.needed = False  # what a quest waits for lies in here: worth every pick she has
        self.notices: list[str] = []
        self.heavy: dict[str, dict[str, int]] = {}  # quest things left for their weight
        self.enchanted: list[dict[str, Any]] = []

    def step(self, action: dict[str, Any] | None, kind: str, frames: int = 6) -> None:
        turn = P.compile_action(action, self.s.seq) if action else P.TurnFile(self.s.seq, frames, False)
        if kind == "loot_pick_up":
            turn = dataclasses.replace(turn, frames=gather.PICK_LOOK)
        obs = self.s.step(turn, kind)
        self.steps += 1
        self.frames += int(obs.get("frames_run", 0))

    def pick(self, i: int) -> str:
        out = skills.menu_select(self.s, i)
        self.steps += out["steps"]
        self.frames += out["frames"]
        return out["outcome"]

    def bring_up(self, wanted: Any, below: bool = False) -> str:
        """`skills.bring_up`: "shown", "absent" from this list, or "unknown"."""
        out = skills.bring_up(self.s, wanted, below=below)
        self.steps += out["steps"]
        self.frames += out["frames"]
        return out["outcome"]

    def past(self, menu: dict[str, Any]) -> bool:
        """Click away a notice, which has one answer. The game puts it over the mortar and the counter when a
        skill reaches its next rank: rt_life_51 stopped brewing for it, and clicked ten times by hand
        (AI-748)."""
        rows = menu.get("options") or ()
        if len(rows) != 1 or menu.get("kind") not in belongings.NOTICES:
            return False
        self.notices.append(" ".join(map(str, menu.get("text") or ())))
        return self.pick(rows[0]["i"]) == "clicked"

    def open(self) -> bool:
        self.tries = 0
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
                self.s, lock.get("difficulty"), lock.get("skill_shown"), lock.get("picks_left"), self.needed):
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
        unseen = 0
        for _ in range(HIDE_WAITS):
            self.step(None, "hide", 12)
            if not _sneaking(self.s.cur) or self.s.cur.get("mode") != 1:
                continue
            level = (self.s.cur.get("body") or {}).get("detected")
            unseen = unseen + 1 if (level in HIDDEN if level in range(4) else _alone(self.s)) else 0
            if unseen >= 3:  # the eye still shows the last time she crouched for a moment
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

    def read(self) -> dict[str, str]:
        """Open the books in her pack that do something, once each. What each does, by name."""
        todo, out = books.unread(self.s)[:MOST_READ], {}
        if not todo or self.s.cur.get("mode") != 1:
            return out
        self.step({"type": "press", "key": "inventory"}, "loot_read")
        for book in todo:
            row = self.show(book.name, "Miscellaneous tab")
            if row is None or self.pick(row["i"]) != "clicked":
                continue
            for _ in range(OPEN_WAITS):
                if (kind := _menu(self.s).get("kind")) == "book":
                    books.note(self.s, book.form)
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
        for _ in range(3):
            if self.s.cur.get("mode") == 2:
                if self.s.cur.get("top_menu") == 1011:
                    return False  # a message needs its own button: nat_01_b pressed Tab at one 39 times
                self.step({"type": "press", "key": "tab"}, "loot_close")
            for _ in range(OPEN_WAITS):
                if self.s.cur.get("mode") == 1 and not self.s.cur.get("fade_lock"):
                    return True
                if self.s.cur.get("mode") == 2 and _menu(self.s).get("kind") in ("container", "quantity"):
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
        weapons are also listed in `gear`, to be put on afterwards. `hers`: her own things, taken back.
        `stolen`: it is somebody else's, and only these are worth it. Empty: whatever she can use herself."""
        from vibqa.play import onward  # it imports the walk, and the walk this module

        before = belongings_counts(self.s)
        tried: set[str] = set()
        left: dict[str, None] = {}
        scrolled = back = 0
        for _ in range(CLICKS + 2 * len(hers)):
            menu = _menu(self.s)
            if menu.get("kind") == "quantity":
                # The whole stack is already chosen.
                ok = next((o["i"] for o in menu["options"] if o.get("label", "").casefold() == "ok"), None)
                if ok is None or self.pick(ok) != "clicked":
                    break
                continue
            if notice := onward._notice({"menu": menu}):  # taking it moved a quest on
                self.notices.append(notice)
                if self.pick(0) != "clicked":
                    break
                continue
            if menu.get("kind") != "container" or menu.get("showing") == "inventory":
                break
            pack = _Pack(self.s)
            if not pack.complete:
                break
            rows = [o for o in menu["options"] if o.get("category") or o.get("stats")]
            left.update(dict.fromkeys(str(o.get("label")) for o in rows))
            for o in rows:
                self._weigh(o, pack)
            row = next((
                o for o in rows if o["label"] not in tried and (
                    o["label"] in stolen if stolen else
                    o["label"] in hers or (why := wanted(self.s, o, pack, body=body)) and (
                        stolen is None or why != "valuable"))), None)  # no honest merchant buys that
            if row is not None:
                tried.add(row["label"])
                why = wanted(self.s, row, pack, body=body)
                if self.pick(row["i"]) == "clicked" and why in ("better weapon", "better armor"):
                    gear.append(row["label"])
                continue
            # A row half outside the list is clicked on the tab of its kind, and only that kind is shown from
            # then on. Two hunters kept the keys to the next door that way, and their gold (AI-513).
            every = next((o["i"] for o in menu["options"] if o.get("label") == "All items tab"), None)
            if every is not None and back < TABS:
                back, scrolled = back + 1, 0
                if self.pick(every) == "clicked":
                    continue
            down = next((o["i"] for o in menu["options"] if o.get("label") == "Scroll down"), None)
            if down is None or scrolled >= 6 or self.pick(down) not in ("scrolled", "clicked"):
                break
            scrolled += 1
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
        names = [n for n in dict.fromkeys(gear) if blunt or not any(
            w.skill == other for w in catalog.weapons_by_name.get(n.casefold(), ()))]
        if arm and not any(n.casefold() in catalog.weapons_by_name for n in names):
            names.append(arm)
        if not names or self.s.cur.get("mode") != 1:
            return put_on
        if any(_arm(self.s, n) for n in names):
            self.finish_blow()
        if not self.open_pack():
            self.close()
            return put_on
        for name in names:
            row = self.show(name, "Weapons tab" if _arm(self.s, name) else "Armor and clothing tab")
            if row is None:
                self.s.__dict__.setdefault("_not_listed", {})[name] = _hours(self.s)
            else:
                if changed := not row.get("equipped"):
                    self.pick(row["i"])
                self.read_message()
                if _equipped(self.s, name) and (changed or name not in field_repair.better_copies(self.s)):
                    put_on.append(name)
                    field_repair.swapped(self.s, name)
        if not self.close() and self.read_message():
            self.close()
        return put_on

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

        steps = care._close_message(self.s)
        self.steps += steps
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

    def show(self, name: str, tab: str, worn: bool = False, onward: bool = False,
             stack: int = 0) -> dict[str, Any] | None:
        """The row of `name` in the open inventory: its tab first, then the list up and down. Of several, the
        one in the best condition, or the `worn` one. `onward`: down first, for things asked for in the order
        of the list. Up first for each of twenty things was 135 clicks (AI-538). `stack`: how many there are
        of the one that is meant, for two brews can have one name (AI-875).

        The tab that is open has no button. nat_01_u took five pieces of steel and put none on: the armor tab
        was open, its button was looked for in vain, and that was the end of it."""
        moves = [tab, "Scroll down", "Scroll up"] if onward else [tab, "Scroll up", "Scroll down"]
        whole = False
        for _ in range(16):
            menu = _menu(self.s)
            if menu.get("kind") != "inventory":
                return None
            alike = [o for o in menu["options"] if o.get("label") == name]
            if alike and len(alike) < sum(n == name for _, n in menu.get("_rows") or ()) and not whole:
                whole = True  # the others are just out of view
                self.bring_up(name)
                continue
            if alike:
                return max(alike, key=lambda o: (stack == ((o.get("stats") or {}).get("count") or 1),
                                                 worn and bool(o.get("equipped")),
                                                 (o.get("stats") or {}).get("condition") or 0))
            there = self.bring_up(name)
            if there == "shown":
                continue
            if there == "absent":  # not in this list: only the tab of its kind may still have it
                moves = [m for m in moves if m == tab]
            while moves:
                i = next((o["i"] for o in menu["options"] if o.get("label") == moves[0]), None)
                if i is not None and self.pick(i) in ("clicked", "scrolled"):
                    if moves[0] == tab:
                        moves.pop(0)
                    break
                moves.pop(0)
            else:
                return None
        return None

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
    then = (session.__dict__.get("_not_listed") or {}).get(name)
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
    """The book to open and leave where it lies. That is no crime, whoever owns it."""
    book = books.worth(session, row["base"]) if row["type"] == "BOOK" else None
    if not book or book.on_taking:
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
        return bool(book) and (not book.on_taking or (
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
    state = getattr(session, "_stash", None)
    if isinstance(state, dict):
        return state.setdefault("searched", {})
    return session.__dict__.setdefault("_searched", {})


def laid_down(session: Any) -> dict[str, str]:
    """What she put down on purpose, with the cell. Kept like `searched`. brew_lab_2 left the Staff of the
    Everscamp at the altar, and the next search of the room went for it (AI-796)."""
    state = getattr(session, "_stash", None)
    if isinstance(state, dict):
        return state.setdefault("laid_down", {})
    return session.__dict__.setdefault("_laid_down", {})


def unreached(session: Any) -> dict[str, float]:
    """Places that could not be reached or opened, with the hour. Kept like `searched`: nat_01_zc began in the
    basement where nat_01_zb had tried for one hammer seven times, and tried again."""
    state = getattr(session, "_stash", None)
    if isinstance(state, dict):
        return state.setdefault("missed", {})
    return session.__dict__.setdefault("_missed", {})


def _behind(session: Any) -> dict[str, list[str]]:
    """Locked doors, with the places that could not be reached because of them. Kept like `unreached`."""
    state = getattr(session, "_stash", None)
    if isinstance(state, dict):
        return state.setdefault("behind", {})
    return session.__dict__.setdefault("_behind", {})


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
        session.__dict__.get("_wayside_tried", set()).discard(ref)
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
    if GOLD in index[row["base"]] and _pays(session):
        return True
    weights = getattr(session, "weights", None) or {}
    for fid in index[row["base"]]:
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


def places(session: Any, ref: str | None = None, obs: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Bodies, containers and loose supplies in reach that can hold something needed, nearest first."""
    _picks_found(session)
    now, seen = _hours(session), searched(session)
    failed = unreached(session)
    skip = session.__dict__.setdefault("_opened_bodies", set()) | _stores(session) | {
        r for r, hour in seen.items() if now - hour < REFILL_HOURS} | {
        r for r, hour in failed.items() if now - hour < TRY_AGAIN_HOURS}
    rows = P.nearby_raw(session.cur if obs is None else obs)
    if ref:  # however far: she named it. shara_after_061 was told that the body with the key was not there
        return [r for r in rows if r["ref"] == ref and ref not in _stores(session)]
    rows = [r for r in rows if r["dist"] <= REACH and not deadly.holds(session, r.get("pos"))]
    pack = _Pack(session)
    # Nobody robs a dead person who was no enemy before the eyes of others. shara_after_048 went through the
    # pockets of the victim beside his widow and a guard, and was told that the next time is a crime (AI-441).
    foes = getattr(getattr(session, "gains", None), "foes", ())
    if any(r["type"] == "NPC_" and not r["dead"] and not r["hostile"] for r in rows):
        rows = [r for r in rows if r["type"] != "NPC_" or not r["dead"] or r["hostile"] or r["ref"] in foes]
    found = [r for r in rows if r["ref"] not in skip and (
        (r["type"] in ("NPC_", "CREA") and r["dead"] or r["type"] == "CONT") and can_hold(session, r, pack)
        or _loose(session, r, pack))
        and (r["type"] in ("NPC_", "CREA", "BOOK") or not someone_elses(session, r["ref"])
             or alignment.of(session).for_gain and _alone(session))]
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
    return session.__dict__.setdefault("_arm_tries", {}).get(ref, 0)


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


def _walk_to(session: Any, ref: str, risky: bool) -> dict[str, Any]:
    if skills._target_ref(session.cur) == ref and risky:
        return {"outcome": "arrived", "steps": 0, "frames": 0}
    if not risky:
        return skills.go_to(session, ref)
    before = getattr(session, "_walk_under_fire", False)
    session._walk_under_fire = session._fetching = True
    try:
        return skills.go_to(session, ref)
    finally:
        session._walk_under_fire, session._fetching = before, False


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
    """Search `ref`, or everything in reach. Stops for danger with what it has."""
    run = _Search(session)
    risky = bool(ref) and _worth_the_risk(session, ref)
    done = session.__dict__.setdefault("_opened_bodies", set())
    found: list[dict[str, Any]] = []
    skipped: dict[str, int] = {}
    gear: list[str] = []
    opened: dict[str, str] = {}
    unseen: list[dict[str, Any]] = []
    stopped: dict[str, Any] = {}  # what ended the walk: a trap, an enemy
    owned = lost = 0
    everything = False
    level = None
    run.needed = bool(ref and quest_things.kept_in(session, ref))
    hp0 = session.cur.get("hp")
    outcome = "done"

    def not_opened(place: str) -> None:
        """nat_01_q passed a locked chest, and nat_01_r was told it had been searched."""
        done.discard(place)
        searched(session).pop(place, None)
        unreached(session)[place] = _hours(session)

    hour = searched(session).get(ref) if ref else None
    if hour is not None and _hours(session) - hour < REFILL_HOURS and not any(
            r["type"] in NAMED for r in places(session, ref)):  # what still lies there was not taken
        return {"outcome": "already_searched", "steps": 0, "frames": 0, "took": {}, "searched": [],
                "hint": "You searched this one and took what was useful. It refills after three days. Go "
                        "through a door you have not used yet, or leave for another place."}
    room = _indoors_in_town(session) if not ref else None
    if not ref and finished(session):
        return {"outcome": "already_searched", "steps": 0, "frames": 0, "took": {}, "searched": [],
                "hint": "You searched this building already, and it has nothing more for you. Go on with "
                        "something else."}
    while len(found) < MOST and sum(skipped.values()) < MOST_SKIPPED and lost < LOST_WALK:
        if session.cur.get("mode") != 1:
            outcome = "menu_opened"
            break
        if not risky and skills._hostiles(session.cur, skills.HOSTILE_NEAR):
            outcome = "hostile_near"
            break
        here = places(session, ref)
        if owned >= OWNED_LIMIT:
            here = [r for r in here if r["type"] in ("NPC_", "CREA", "BOOK")]
        if not here:
            everything = True
            break
        row, before = here[0], run.frames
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
            if ref and walk.get("outcome") == "out_of_reach":
                stopped = {"hint": walk["hint"]}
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
                    skills.key_held(session, obs, row["ref"]) or can_pick(session, level, needed=run.needed)
                    ) or not run.open():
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
        elif not run.open():
            why, run.locked = "locked" if run.locked else "did not open", False
        if row["type"] not in ("NPC_", "CREA"):
            owned = owned + 1 if why == "owned" else 0
        lost = lost + run.frames - before if why == "out of reach" else 0
        if why:
            not_opened(row["ref"])
            if why == "locked":
                locks.left_shut(session, row["ref"], level)
            if why == "out of reach" and walk.get("blocked_by"):
                _behind(session).setdefault(walk["blocked_by"], []).append(row["ref"])
            skipped[why] = skipped.get(why, 0) + 1
            if why == "did not open":
                run.close()
        elif row["type"] not in NAMED:
            got, left = run.take(gear, row["type"] in ("NPC_", "CREA"), keeper.names(session, row["ref"]),
                                 stolen)
            found.append({"name": name, "took": got, **({"left": left[:6]} if left else {}),
                          **({"stolen": True} if stolen is not None and got else {})})
            if not run.close():
                outcome = "menu_opened"
                break
        if stolen is not None:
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
    had = _Pack(session).worn
    worn = run.dress(gear) if outcome == "done" else []
    if ref and outcome == "done" and skipped.get("locked"):
        outcome, hint = "locked", {"hint": locks.leave(session, ref, level)}
    dropped = shed.let_go(session, [had[m].name for m, p in _Pack(session).worn.items()
                                    if m in had and had[m].name != p.name]) if worn else []
    if risky:
        # Shara was stopped by a fire bowl, a talk and an enemy. Then the dagger lay 34 units away, and her
        # three tries were used up. What comes up on the way says little about the way.
        tries = session.__dict__.setdefault("_arm_tries", {})
        tries[ref] = tries.get(ref, 0) + (1 if outcome == "done" else 0.25)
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
