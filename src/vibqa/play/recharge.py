"""An enchanted weapon runs out, and a filled soul gem fills it again (AI-898).

Veyra fought Mankar Camoran for five minutes with an empty Daedric Dagger of Frost. A blow took 15 of his
health where it takes 40, he healed himself of 910, and nobody won. Seven filled soul gems lay in the pack.

A staff that does more than her blade is filled too, when the blade does not need the soul (AI-901).

The game does not allow it in a fight, so it is done before: whenever a soul fits into what is missing. The
save tells the charge of each weapon, and the game says when it is not enough for another blow."""

from __future__ import annotations

import math
import struct
from collections.abc import Iterator
from functools import lru_cache
from pathlib import Path
from typing import Any, NamedTuple

from vibqa import probe_saves
from vibqa.play import (
    belongings,
    foes,
    immunity,
    leveling,
    loot,
    market,
    quest_guide,
    sigil,
    skills,
    staffs,
)
from vibqa.play import esm_names as E
from vibqa.play import protocol as P
from vibqa.play.ui import holdings
from vibqa.play.ui.memory import ui_memory

KIND = "menu_1049"
SOULS = holdings.SOULS
CHARGE = 0x2E  # of a thing in the save, when it is not full
SOUL = 0x2F  # of a gem in the save, when she has filled it herself: its size
STAR = "00000193"  # Azura's, which is not used up
AZURA, FROM_LEVEL = "146A2", 2  # the quest that gives it
FILLED = "filled soul gem"  # what market.sold_out calls them
GEM_SHARE = 0.1  # of the purse, the most for souls in one shop
LIKELY = 0.4  # the chance of a filled gem on a shelf that is worth going there for
MARKUPS = 1.0, 5.0  # what a shop asks for a thing worth 1
EMPTY = "does not have enough charge"
LOW = 0.25  # so little left, and any soul will do
UNKNOWN = 1600  # the charge of a weapon that nobody has read yet
TRIES = 2  # failures in a session, and then no more
MOST = 5  # souls in a row


class Need(NamedTuple):
    weapon: str
    name: str
    missing: float
    gems: list[str]  # their names, the best first


@lru_cache(maxsize=2)
def _load(paths: E.Files, _: str) -> dict[str, int]:
    out = {}
    for _, fid, data in E.records(paths, {b"SLGM"}):
        subs = dict(E._subrecords(data))
        soul = subs.get(b"SOUL", b"\0")[0]
        if 0 < soul < len(SOULS) and b"SCRI" not in subs:
            out[f"{fid:08X}"] = SOULS[soul]
    return out


def load(master: Path, plugins: E.Plugins = None) -> dict[str, int]:
    """What the soul in each filled gem gives. One that she filled herself is not told from an empty one."""
    return _load(*E.active(master, plugins))


@lru_cache(maxsize=2)
def _values(paths: E.Files, _: str) -> dict[str, dict[int, int]]:
    out: dict[str, dict[int, int]] = {}
    for _, _, data in E.records(paths, {b"SLGM"}):
        subs = dict(E._subrecords(data))
        soul, raw = subs.get(b"SOUL", b"\0")[0], subs.get(b"DATA", b"")
        if len(raw) == 8 and soul < len(SOULS) and (value := struct.unpack_from("<I", raw)[0]):
            out.setdefault(E._zstr(subs.get(b"FULL", b"")).casefold(), {})[value] = SOULS[soul]
    return {name: kinds for name, kinds in out.items() if any(kinds.values())}


def values(master: Path, plugins: E.Plugins = None) -> dict[str, dict[int, int]]:
    """Name of a gem to what one is worth, empty or filled, with the soul in it. No two are worth the same."""
    return _values(*E.active(master, plugins))


def saved(path: Path) -> dict[str, float]:
    """The charge of each thing that is not full, the least of several alike."""
    try:
        items, _ = probe_saves._player_contents(
            *probe_saves._read_record(path, probe_saves._PLAYER_REF, (50,)), extras=False)
    except (OSError, ValueError, IndexError, struct.error):
        return {}
    return {f"{base:08X}": min(left) for base, count, stacks in items if count and (left := [
        value for stack in stacks for tag, value in stack if tag == CHARGE and math.isfinite(value)])}


def souls(path: Path) -> dict[str, int]:
    """What the souls give that she has caught herself. The gem has the ID of an empty one."""
    try:
        items, _ = probe_saves._player_contents(
            *probe_saves._read_record(path, probe_saves._PLAYER_REF, (50,)), extras=False)
    except (OSError, ValueError, IndexError, struct.error):
        return {}
    return {f"{base:08X}": SOULS[max(sizes)] for base, count, stacks in items if count and (sizes := [
        value for stack in stacks for tag, value in stack if tag == SOUL and value in range(1, len(SOULS))])}


def _gems(session: Any) -> dict[str, int]:
    """What each filled gem gives, by its ID."""
    return {**(getattr(session, "saved_souls", None) or {}), **(getattr(session, "soul_gems", None) or {})}


def empty(obs: dict[str, Any]) -> bool:
    """The game says it once, at the first blow without magic."""
    return any(EMPTY in str(line).casefold() for line in obs.get("hud_since") or ())


def observe(session: Any, obs: dict[str, Any], before: dict[str, Any] | None = None) -> None:
    holdings.look(session, obs)
    # The line stays for a few looks, and by the last of them she may hold another weapon.
    if empty(obs) and not empty(before or {}) and (arm := immunity.in_hand(obs)):
        _charges(session)[arm] = 0.0
        ui_memory(session).dull_weapons.add(arm)


def _charges(session: Any) -> dict[str, float]:
    if getattr(session, "saved_charge", None) is None:
        session.saved_charge = {}
    return session.saved_charge


def annotate(session: Any, view: dict[str, Any], obs: dict[str, Any]) -> None:
    """How much magic is left in what she can fight with. "261 shots left", the model read of a staff that
    had none (AI-900). The save tells it, so a fight since then is not in it, but for the last drop."""
    weapon = (view.get("gear_priorities") or {}).get("1_weapon")
    if not isinstance(weapon, dict):
        return
    charges, rods = _charges(session), getattr(session, "staffs", None) or {}
    arms = getattr(getattr(session, "apparel", None), "weapons", None) or {}
    held, rows, dry = immunity.in_hand(obs), {}, False
    for item in (obs.get("possessions") or {}).get("items") or ():
        form = P.fmt_id(P.parse_hex_id(item.get("id"))) or ""
        rod, arm = rods.get(form), arms.get(form)
        full, left = getattr(rod or arm, "charge", 0) or 0, charges.get(form)
        if item.get("ft") != immunity.WEAPON or not item.get("count") or (
                left is None and not (full and form == held)):
            continue
        name = (rod or arm).name if rod or arm else session.name_of(None, form) or f"item {form}"
        text = "full" if left is None else f"{left:.0f} of {full}" if full else f"{left:.0f} left"
        spent = left is not None and (left < rod.cost if rod else left <= 0)
        rows[name] = text + (": empty, " + ("it does not shoot" if rod else "it strikes without magic")
                             if spent else "")
        if spent and rod and form == held:
            weapon["wielding"] = f"{name}: empty, it does not shoot. Any blade is better"
        dry = dry or left is not None and (spent or bool(full) and left <= LOW * full)
    if rows:
        weapon["charge_at_last_save"] = rows
    if dry and (way := to_fill(session, obs)):
        weapon["to_fill_it"] = way


def _filled_in(session: Any) -> bool:
    """Whether a gem with a soul is in her pack."""
    known = _gems(session)
    return any(form in known and (item.get("count") or 0) > 0 for form, item in sigil._carried(session))


def _arm(session: Any) -> tuple[float, str, Any]:
    """(damage, ID, what it is) of the one she fights with."""
    arm = holdings.main_arm(session)
    return (arm.record.rating, arm.form, arm.record) if arm else (0.0, "", None)


def lacks(session: Any) -> list[float]:
    """What is missing from the weapon she fights with, and from each good staff, when it is nearly empty and
    no soul is in her pack."""
    source = (getattr(session, "cur", None) or {}).get("possessions") or {}
    if source.get("items_complete") is not True or _filled_in(session):
        return []
    rating, form, weapon = _arm(session)
    rows = [(form, weapon.max_charge or UNKNOWN)] if weapon and weapon.enchanted else []
    rows += [(rod.form, rod.charge) for rod in _staffs(session, rating)]
    known = _charges(session)
    return [full - known[f] for f, full in rows if f in known and known[f] <= LOW * full]


def _sellers(session: Any, least: float) -> dict[str, str]:
    """Reference to name of the merchants who may have a filled gem and were not looked through lately."""
    stock, forms = getattr(session, "shelves", None), getattr(session, "soul_gems", None)
    if not stock or not forms:
        return {}
    level = (getattr(session, "saved_stats", None) or {}).get("level") or 1
    odds = stock.having(frozenset(int(f, 16) for f in forms), level)
    names = {P.fmt_id(row.ref): row.name for row in
             getattr(getattr(session, "world", None), "_providers", None) or ()}
    return {ref: names[ref] for ref, n in odds.items()
            if n >= least and ref in names and not market.sold_out(session, names[ref], FILLED)}


def _budget(session: Any) -> float:
    """What she may spend on souls in one shop: "they can be expensive". Nothing when no gem is so cheap."""
    gold = belongings.gold_count((getattr(session, "cur", None) or {}).get("possessions") or {}) or 0
    least = min((v for kinds in (getattr(session, "gem_values", None) or {}).values()
                 for v, soul in kinds.items() if soul), default=math.inf)
    return GEM_SHARE * gold if GEM_SHARE * gold >= least else 0.0


def sold_by(session: Any, merchant: str) -> bool:
    """Whether to look through this merchant's gems for a weapon of hers that is empty."""
    return bool(_budget(session) and lacks(session) and merchant in _sellers(session, 0.0).values())


def souls_of(rows: Any, worth: dict[str, dict[int, int]]) -> dict[tuple[str, float], int]:
    """What is in each gem of a shop, by (label, price). An empty Grand Soul Gem and a filled one read alike.
    But a shop has one markup for everything, and 264, 351 and 877 are 1.755 times what one is worth with a
    common soul, with none and with a grand one. Where two markups explain all rows and disagree about a gem,
    that gem is left out."""
    rows = [(label, price, worth[label.casefold()]) for label, price in rows]

    def read(markup: float) -> list[int | None]:
        return [next((soul for value, soul in kinds.items() if abs(value * markup - price) <= 1.0), None)
                for _, price, kinds in rows]

    readings = [found for _, price, kinds in rows for value in kinds
                if MARKUPS[0] <= price / value <= MARKUPS[1] and None not in (found := read(price / value))]
    return {row[:2]: souls[0] for row, *souls in zip(rows, *readings, strict=True)
            if souls and len(set(souls)) == 1}


def choose(goods: dict[tuple[str, float], tuple[int, int]], missing: list[float],
           budget: float) -> dict[tuple[str, float], int]:
    """How many of each gem to buy: `goods` has the soul and how many there are. The cheapest charge first, no
    soul that is greater than what is missing."""
    out: dict[tuple[str, float], int] = {}
    for lack in missing:
        for (label, price), (soul, there) in sorted(
                goods.items(), key=lambda kv: (kv[0][1] / kv[1][0], -kv[1][0])):
            n = min(there - out.get((label, price), 0), int(lack // soul), int(budget // price))
            if n > 0:
                out[label, price] = out.get((label, price), 0) + n
                lack, budget = lack - n * soul, budget - n * price
    return out


def buy(session: Any) -> dict[str, Any]:
    """In an open shop, buy the souls that fit her empty weapons. They are used in the next quiet moment."""
    run, worth = loot._Search(session), getattr(session, "gem_values", None) or {}
    seen: dict[tuple[str, float], int] = {}
    for menu in market._pages(run, market.TOOLS_TAB):
        for row in menu.get("options") or ():
            stats = row.get("stats") or {}
            if str(row.get("label")).casefold() in worth and stats.get("value"):
                seen[row["label"], stats["value"]] = int(stats.get("count") or 1)
    goods = {key: (soul, seen[key]) for key, soul in souls_of(seen, worth).items() if soul}
    want = choose(goods, lacks(session), _budget(session))
    before = loot.belongings_counts(session)

    def got(filled: bool) -> dict[str, int]:
        known, now = getattr(session, "soul_gems", None) or {}, loot.belongings_counts(session)
        out: dict[str, int] = {}
        for form, n in now.items():
            name = session.name_of(None, form) or form
            if n > before.get(form, 0) and (form in known) is filled and name.casefold() in worth:
                out[name] = out.get(name, 0) + n - before.get(form, 0)
        return out

    for menu in market._pages(run, market.TOOLS_TAB) if want else ():
        here = [o for o in menu.get("options") or () if market._in_view(o)]
        for key in [k for k in want if any(o.get("label") == k[0] and market._costs(o, k[1]) for o in here)]:
            if market._purchase(run, key[0], want[key], key[1]) == "bought":
                del want[key]
        if not want or got(False):  # an empty one: the prices were read wrongly
            break
    purse = (loot._menu(session).get("barter") or {}).get("your_gold")
    return {"outcome": "done", "bought": {f"{name} (filled)": n for name, n in got(True).items()},
            "your_gold": purse, "steps": run.steps, "frames": run.frames,
            **({"empty_ones_bought": wrong} if (wrong := got(False)) else {})}


def shop_text(session: Any) -> str:
    """Who sells souls that she can pay for. Asked for at every look, so it is kept for an hour. It was worked
    out anew in every cell, and out of doors she runs into the next one every few seconds."""
    obs = getattr(session, "cur", None) or {}
    if not _budget(session) or not lacks(session):
        return ""
    key = int(obs.get("game_hour") or 0), len(ui_memory(session).sold_out)
    kept = ui_memory(session).gem_shop
    if kept is None or kept[0] != key:
        shop = market._open_shop(session, set(_sellers(session, LIKELY)))
        kept = ui_memory(session).gem_shop = key, market._shop_text(*shop) if shop else ""
    return kept[1]


def to_fill(session: Any, obs: dict[str, Any]) -> str:
    """How she gets a soul for it, when none is in her pack. The user: soul gems "are a major aspect of the
    game. However they can be expensive. Finding azura's star is something the agents should strive for."
    Three characters of levels 20 to 33 fought with empty weapons, and none had heard of it (AI-911)."""
    if _filled_in(session) or skills._hostiles(obs, skills.HOSTILE_NEAR):
        return ""  # she sees to it herself as soon as nobody is near
    shop = shop_text(session)
    buying = f"A soul gem that has a soul in it: talk to {shop}, you buy what fits. " if shop else ""
    level = leveling.current(session).get("level")
    if isinstance(level, int) and level < FROM_LEVEL or any(f == STAR for f, _ in sigil._carried(session)):
        return buying.strip()
    status, now = quest_guide.toward(session, AZURA)
    if status == "done":
        return buying.strip()
    begin = "Go on with the quest Azura" if status == "open" else (
        "The quest Azura is worth setting out for once nothing more urgent is under way")
    return f"{buying}Azura's Star is a soul gem that is never used up. {begin}: {now}"


def need(session: Any) -> Need | None:
    """The weapon she fights with, when a soul in her pack fits into what it is missing. Then her staffs."""
    return next(_needs(session), None)


def staff_to_fill(session: Any) -> str | None:
    """The staff that a soul in her pack is for, when her weapon has got its own."""
    rods = getattr(session, "staffs", None) or {}
    return next((n.weapon for n in _needs(session) if n.weapon in rods), None)


def _needs(session: Any) -> Iterator[Need]:
    known, bound = _gems(session), holdings.bound(session)
    source = (getattr(session, "cur", None) or {}).get("possessions") or {}
    if not known or source.get("items_complete") is not True:
        return
    held = {f: i.get("count") or 0 for f, i in sigil._carried(session)
            if f in known and f not in bound and (i.get("count") or 0) > 0}
    _, arm, weapon = _arm(session)
    if weapon and weapon.enchanted:
        if now := _fits(session, arm, weapon.name, weapon.max_charge or UNKNOWN, held):
            yield now
        if held:  # one soul stays for it, the greatest
            best = max(held, key=known.get)
            held = {f: n - (f == best and f != STAR) for f, n in held.items()}
    for staff in _staffs(session, weapon.rating if weapon else 0.0):
        if now := _fits(session, staff.form, staff.name, staff.charge, {f: n for f, n in held.items() if n}):
            yield now


def _staffs(session: Any, blow: float) -> list[Any]:
    """Those worth a soul, the best first: a shot does more than a blow, or she has taken it in hand."""
    rods, out = getattr(session, "staffs", None) or {}, []
    for form, item in sigil._carried(session):
        rod = rods.get(form)
        if rod and rod.charge and (rod.damage > blow or item.get("equipped") is True):
            out.append(rod)
    return sorted(out, key=lambda rod: (-rod.damage, rod.form))


def _fits(session: Any, arm: str, name: str, full: int, gems: dict[str, int]) -> Need | None:
    left = _charges(session).get(arm)
    if left is None:
        return None
    held = {f: _gems(session)[f] for f in gems}
    fits = [f for f, soul in held.items() if soul <= full - left]
    if not fits and left <= LOW * full:
        fits = sorted(held, key=held.get)[:1]
    names = [session.name_of(None, f) for f in sorted(fits, key=held.get, reverse=True)]
    return Need(arm, name, full - left, [n for n in dict.fromkeys(names) if n]) if any(names) else None


def ready(session: Any) -> bool:
    obs = getattr(session, "cur", None) or {}
    return (bool(_gems(session)) and obs.get("mode") == 1
            and ui_memory(session).recharges_failed < TRIES
            and not skills._hostiles(obs, skills.HOSTILE_NEAR) and need(session) is not None
            and not foes.hint(session))


def tend(session: Any) -> dict[str, Any] | None:
    """Fill her weapon if there is need and nothing against it now. None: nothing was done."""
    if not ready(session):
        return None
    run = _Work(session)
    done, why = work(run)
    if why:
        ui_memory(session).recharges_failed += 1
    return {"steps": run.steps, "frames": run.frames, "recharged": done, **({"failed": why} if why else {})}


class _Work(sigil._Work):
    """Through the pack to a gem, and from its menu to the weapon."""

    def gems(self, souls: dict[str, int]) -> dict[str, int]:
        return {f: i.get("count") or 0 for f, i in sigil._carried(self.s) if f in souls}

    def fill(self, now: Need) -> str:
        """One soul into this weapon: "done", or where it failed."""
        self.opened = next((name for name in now.gems if self.gem(name)), None)
        if self.opened is None:
            return "gem_not_opened"
        # What is known of the gems can change while the menu is open: a save read then no longer names one.
        souls = _gems(self.s)
        row, had = self.scroll_to(KIND, now.name), self.gems(souls)
        if row is None:
            if (out := self.row(KIND, "Exit", "Cancel")) is not None:
                self.pick(out["i"])
            return "not_listed"
        if self.pick(row["i"]) != "clicked":
            return "not_chosen"
        for _ in range(sigil.loot.OPEN_WAITS):
            used = next((f for f, n in had.items() if self.gems(souls).get(f, 0) < n), None)
            if used is None and self.opened == self.s.name_of(None, STAR) and (  # the star stays in the pack
                    sigil.loot._menu(self.s).get("kind") != KIND):
                used = STAR
            if used:
                _filled(self.s, now, souls[used])
                if getattr(self.s, "saved_souls", None):
                    self.s.saved_souls.pop(used, None)  # the next save tells of a second one
                if (out := self.row(KIND, "Exit", "Cancel")) is not None:  # there is more to recharge
                    self.pick(out["i"])
                return "done" if self.wait_for("inventory") else "menu_stays"
            self.step(None, "recharge_wait")
        return "nothing_used"

    def gem(self, name: str) -> bool:
        """Open the first filled gem of this name. An empty one looks the same, and gives a notice."""
        tried: set[Any] = set()
        for _ in range(8):
            before = len(tried)
            if self.another(name, tried, KIND):
                return True
            while self.past(sigil.loot._menu(self.s)):
                pass
            if len(tried) == before or sigil.loot._menu(self.s).get("kind") != "inventory":
                return False
        return False


def _filled(session: Any, now: Need, soul: int) -> None:
    charges = _charges(session)
    if soul >= now.missing:
        charges.pop(now.weapon, None)
    else:
        charges[now.weapon] = charges.get(now.weapon, 0.0) + soul
    ui_memory(session).dull_weapons.discard(now.weapon)
    staffs.filled(session, now.weapon)


def work(run: _Work) -> tuple[list[str], str | None]:
    """One soul after another. (the weapon, once for each soul; why it ended early)"""
    done: list[str] = []
    why = None
    if not run.open_pack():
        run.close()
        return done, "pack_not_opened"
    for _ in range(MOST):
        if (now := need(run.s)) is None:
            break
        if (why := run.fill(now)) != "done":
            break
        why = None
        done.append(now.name)
    run.leave()
    return done, why
