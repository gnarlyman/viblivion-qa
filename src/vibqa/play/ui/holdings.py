"""What is in her pack, and what each thing there is for.

`InventoryModel` decides. This module tells it what it cannot see in the pack: what she fights with, what her
quests speak of, what she brews and drinks, and how worn a piece was at the last save. Whoever wants to sell,
drop, store, loot, wear or mend something asks here, and nobody keeps an opinion of their own.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path
from typing import Any

from vibqa.play import books, kit, leveling, made_gear
from vibqa.play import protocol as P
from vibqa.play.state import ItemCatalog, ItemRecord, StackView, WorldSnapshot
from vibqa.play.ui import (
    MELEE,
    SCRIPTED,
    EvaluatedStack,
    InventoryModel,
    Wants,
    by_name,
    hits_ghosts,
    official,
    value_for_me,
)
from vibqa.play.ui.memory import ui_memory

QUEST_THINGS = frozenset({"000250A0"})  # the Amulet of Kings cannot leave the pack
BREW_VALUE, BREW_WEIGHT = 5, 0.5  # a careful guess for a practice potion: the save does not say
DRINKS = ("Restore Health", "Restore Magicka", "Cure Disease", "Cure Paralysis", "Cure Poison")
# Magic arrows have names of their own ("Arrow of Harm"), and the price list leaves ammunition out.
PLAIN_ARROW = re.compile(r"^(iron|steel|silver|dwarven|elven|glass|ebony|daedric) arrow$", re.IGNORECASE)
_SLOTS = ("head", "hair", "torso", "legs", "hands", "feet", "right_ring", "left_ring", "neck", "weapon",
          "back", "side", "quiver", "shield", "torch", "tail")
_KINDS = {"WEAP": "weapon", "ARMO": "armor", "CLOT": "clothing", "MISC": "misc", "KEYM": "key",
          "SLGM": "soul_gem", "BOOK": "book", "INGR": "ingredient", "ALCH": "potion", "AMMO": "ammo",
          "APPA": "apparatus", "SGST": "sigil_stone", "LIGH": "light"}
_SPECIAL = {"0000000A": "lockpick", "0000000C": "hammer", "0000000F": "gold", "00000193": "azuras_star"}
GEAR = ("WEAP", "ARMO", "CLOT")
_WEARS = frozenset(k for k, tag in P.FORM_TYPES.items() if tag in ("WEAP", "ARMO"))
SOULS = 0, 150, 300, 800, 1200, 1600  # iSoulLevelValue: what each size gives
_TOOLS = ("mortar", "alembic", "retort", "calcinator")
_GRADES = ("novice", "apprentice", "journeyman", "expert", "master")


def tool(name: str) -> tuple[str, int] | None:
    """(which of the four, how good) for a tool to brew with."""
    low = name.casefold()
    kind = next((k for k in _TOOLS if k in low), None)
    return (kind, next((i for i, g in enumerate(_GRADES) if g in low), 0)) if kind else None


def _of_gear(form: str, gear: Any, price: dict[str, Any]) -> ItemRecord:
    """A weapon or a piece to wear from the table of the session, which has what she enchanted herself too."""
    value = price.get("base_value") or 0
    if hasattr(gear, "skill"):
        return ItemRecord(
            form, gear.name, "WEAP", getattr(gear, "weight", 0.0), value, gear.rating,
            "melee" if gear.skill in MELEE else gear.skill, gear.skill, False,
            getattr(gear, "gets_through", False), getattr(gear, "enchanted", False),
            getattr(gear, "charge", 0), getattr(gear, "health", 100), "weapon",
            getattr(gear, "pure", False))
    armor = bool(getattr(gear, "base", 0.0))
    mask = getattr(gear, "mask", 0)
    return ItemRecord(
        form, gear.name, "ARMO" if armor else "CLOT", getattr(gear, "weight", 0.0), value,
        getattr(gear, "base", 0.0),
        "+".join(s for i, s in enumerate(_SLOTS) if mask & (1 << i)),
        ("Heavy Armor" if getattr(gear, "heavy", False) else "Light Armor") if armor else "",
        False, False, getattr(gear, "enchanted", False), 0,
        getattr(gear, "health", 100), "armor" if armor else "clothing")


def _called(session: Any, form: str) -> str | None:
    known = getattr(session, "name_of", None)
    return known(None, form) if known else None


_GEAR_BY_NAME: dict[tuple[int, int], tuple[Any, Any, dict[str, list[tuple[Any, str]]]]] = {}


def _gear_called(gear: Any, low: str) -> list[tuple[Any, str]]:
    key = (id(gear.weapons), id(gear.by_id))
    cached = _GEAR_BY_NAME.get(key)
    if cached is None or cached[0] is not gear.weapons or cached[1] is not gear.by_id:
        if len(_GEAR_BY_NAME) >= 8:
            _GEAR_BY_NAME.clear()
        by_low: dict[str, dict[Any, str]] = {}
        for form, item in {**gear.weapons, **gear.by_id}.items():
            by_low.setdefault(item.name.casefold(), {}).setdefault(item, form)
        cached = (gear.weapons, gear.by_id, {k: list(v.items()) for k, v in by_low.items()})
        _GEAR_BY_NAME[key] = cached
    return cached[2].get(low, [])


_CRUSADER_RE = re.compile(r"of the crusader|crusader['\u2019]s", re.IGNORECASE)


def is_restricted(session: Any, form_id: str = "", name: str = "") -> bool:
    """Whether the game refused to let her equip this item (infamy/Crusader or equip rejection)."""
    mem = ui_memory(session)
    fid = form_id.upper() if form_id else ""
    low = name.casefold().strip()
    if (fid and fid in mem.restricted_gear) or (low and low in mem.restricted_gear):
        return True
    return mem.relics_unfit and bool(_CRUSADER_RE.search(low))


@lru_cache(maxsize=4)
def _load_with_plugins(data_dir: Path, stamp: int, plugins: tuple[str, ...]) -> ItemCatalog:
    return ItemCatalog.load_data_dir(data_dir, plugins)


@lru_cache(maxsize=4)
def _kinds_with_plugins(
    data_dir: Path, stamp: int, plugins: tuple[str, ...]
) -> dict[str, tuple[ItemRecord, ...]]:
    out: dict[str, dict[Any, ItemRecord]] = {}
    for r in _load_with_plugins(data_dir, stamp, plugins).records.values():
        if r.slot:
            alike = r.rating, r.slot, r.skill, r.enchanted, r.weight
            out.setdefault(r.name.casefold(), {}).setdefault(alike, r)
    return {name: tuple(kinds.values()) for name, kinds in out.items()}


def _official_for(
    game_dir: Path | None, plugins: Any
) -> tuple[ItemCatalog | None, dict[str, tuple[ItemRecord, ...]] | None]:
    if plugins is None:
        return official(game_dir), None
    data = Path(game_dir) / "Data" if game_dir else None
    master = data / "Oblivion.esm" if data else None
    if not (master and master.is_file()):
        return None, None
    key = tuple(Path(p).name for p in plugins)
    stamp = master.stat().st_mtime_ns
    return _load_with_plugins(data, stamp, key), _kinds_with_plugins(data, stamp, key)


class Records:
    """What each thing is: by the game's own list, and by what this session knows on top of it."""

    def __init__(self, session: Any):
        self.s = session
        self.folder = getattr(getattr(session, "cfg", None), "game_dir", None)
        plugins = getattr(session, "plugins", None)
        self.game, self._by_name = _official_for(self.folder, plugins)
        self.gear = getattr(session, "apparel", None)
        self.prices = getattr(session, "commerce", None) or {}
        self.shown: dict[str, ItemRecord] = {}  # tools known by their name alone

    def resolve(self, stack: StackView) -> ItemRecord | None:
        form = stack.form
        if form in self.shown:
            return self.shown[form]
        known = self.game.get(form) if self.game else None
        if known is not None:
            return known
        price = self.prices.get(form) or {}
        if gear := (self.gear.weapons.get(form) or self.gear.by_id.get(form)) if self.gear else None:
            return _of_gear(form, gear, price)
        tag = P.FORM_TYPES.get(stack.form_type)
        if tag not in _KINDS or tag in GEAR and not price:
            return None
        name = _called(self.s, form) or price.get("name") or stack.name or ""
        weight = price.get("weight") or (getattr(self.s, "weights", None) or {}).get(form) or 0.0
        record = ItemRecord(form, name, tag, weight, price.get("base_value") or 0,
                            kind=_SPECIAL.get(form, _KINDS[tag]))
        if tag == "ALCH" and form.startswith("FF"):  # her own brew: its form says nothing of this
            return replace(record, weight=weight or BREW_WEIGHT, gold_value=BREW_VALUE)
        if tag == "APPA" and (kind := tool(name)):
            return replace(record, slot=f"apparatus_{kind[0]}", rating=float(1 + kind[1]))
        return record

    def called(self, name: str) -> list[ItemRecord]:
        """Every kind of gear that a menu shows by this name."""
        low = name.casefold()
        table = self._by_name if self._by_name is not None else (by_name(self.folder) if self.game else {})
        if self.game and (found := table.get(low)):
            return list(found)
        if kind := tool(name):
            tag = f"shown:{low}"
            self.shown[tag] = ItemRecord(tag, name, "APPA", kind="apparatus", slot=f"apparatus_{kind[0]}",
                                         rating=float(1 + kind[1]))
            return [self.shown[tag]]
        if self.gear is None:
            return []
        return [
            _of_gear(form, gear, self.prices.get(form) or {})
            for gear, form in _gear_called(self.gear, low)
        ]


def look(session: Any, obs: dict[str, Any]) -> None:
    """Condition, charge and souls of everything as of this moment, for all who knew them from the last save
    alone. Without a word on a thing it is as good as new, and full."""
    source = obs.get("possessions") or {}
    told = source.get("stacks")
    if not isinstance(told, list) or source.get("stacks_complete") is not True:
        return
    alike: dict[str, list[dict[str, Any]]] = {}
    for row in told:
        if row.get("ft") in _WEARS or "charge" in row or "soul" in row:
            alike.setdefault(row["id"], []).append(row)
    wear, whole, spare, broken, charge, souls = {}, set(), {}, set(), {}, {}
    for form, held in alike.items():
        state = [row.get("health") for row in held]
        on = [row.get("health") for row in held if row.get("worn")]
        off = [row.get("health") for row in held if not row.get("worn")]
        if on and on[0] is not None:
            wear[form] = on[0]
        elif on:
            whole.add(form)
        if off:
            spare[form] = None if None in off else max(off)
        if None not in state and max(state) <= 0:
            broken.add(form)
        if left := [row["charge"] for row in held if row.get("charge") is not None]:
            charge[form] = min(left)
        if size := max((row.get("soul") or 0 for row in held), default=0):
            souls[form] = size
    session.saved_wear, session.saved_whole, session.saved_spare = wear, whole, spare
    session.broken_items, session.saved_charge = broken, charge
    session.saved_souls = {form: SOULS[size] for form, size in souls.items() if size < len(SOULS)}


def stacks(session: Any, obs: dict[str, Any] | None = None) -> tuple[StackView, ...]:
    """Her stacks. A shim that lists forms alone knows of no condition: then it is that of the last save, and
    what she wears is a stack of its own beside the copies in the pack."""
    source = ((getattr(session, "cur", None) if obs is None else obs) or {}).get("possessions") or {}
    seen = WorldSnapshot.from_obs({"possessions": source})
    out: list[StackView] = []
    charges, dull = getattr(session, "saved_charge", None) or {}, ui_memory(session).dull_weapons
    if seen.stacks_detailed:
        # What the game has said since the last look counts at once.
        return tuple(replace(s, charge=0.0) if s.form in dull else s for s in seen.stacks or ())
    worn, spare = getattr(session, "saved_wear", None) or {}, getattr(session, "saved_spare", None) or {}
    broken = getattr(session, "broken_items", None) or ()
    for s in seen.stacks or ():
        s = replace(s, charge=0.0 if s.form in dull else charges.get(s.form))
        # What went on or off since that save is still on the other list.
        on = replace(s, count=1, health=worn.get(s.form, spare.get(s.form))) if s.worn else None
        rest = s.count - 1 if on else s.count
        if on:
            out.append(on)
        if rest > 0 or not on:
            health = 0.0 if s.form in broken else spare.get(s.form, None if on else worn.get(s.form))
            out.append(replace(s, count=rest, worn=False, health=health, index=s.index + bool(on)))
    return tuple(out)


def _staffs(session: Any) -> tuple[frozenset[str], frozenset[str]]:
    """(those with enough shots left, the one that a soul in her pack is for)"""
    from vibqa.play import recharge, staffs  # both ask this module

    shoot = frozenset(rod.form for rod, left, held in staffs.carried(session) if held or left >= staffs.FEW)
    dry = recharge.staff_to_fill(session)
    return shoot, frozenset({dry} - {None})


def _useless(session: Any, seen: tuple[StackView, ...], names: dict[str, str]) -> dict[str, str]:
    """The supplies that serve nothing she does, and why."""
    from vibqa.play import poisons, preparation

    magic, out = getattr(session, "magic", None), {}
    brews = preparation.useful_ingredients(session) if magic else ()
    for s in seen:
        kind, name = P.FORM_TYPES.get(s.form_type), names[s.form]
        if kind == "AMMO" and PLAIN_ARROW.search(name):
            out[s.form] = "no bow"
        elif kind == "INGR" and magic and s.form in magic.ingredients and name not in brews:
            out[s.form] = "no use in brewing"
        elif kind == "ALCH" and magic:
            effects = (magic.describe(s.form) or {}).get("effects") or []
            if effects and not drinks(effects) and not poisons.kept(session, s.form):
                out[s.form] = "not a potion this build drinks"
    return out


def drinks(effects: Any) -> bool:
    return any(e.get("effect") in DRINKS and not e.get("detrimental") for e in effects or ())


def bound(session: Any) -> set[str]:
    """Quest items: they stay in the pack, and weigh nothing there."""
    return QUEST_THINGS | (getattr(session, "quest_items", None) or set())


def _stays(session: Any, seen: tuple[StackView, ...], names: dict[str, str],
           records: Records) -> dict[str, str]:
    """What is not to be given away, whatever it is worth, and why."""
    from vibqa.play import errands, sought

    out, about, fixed = {}, errands.at_stake(session), bound(session) | sought.asked_for(session)
    asked = getattr(session, "quest_names", None) or ()
    prices, library = getattr(session, "commerce", None) or {}, getattr(session, "books", None) or {}
    opened = books.read(session) if library else set()
    for s in seen:
        name, record = names[s.form], records.resolve(s)
        kind = record.kind if record else ""
        if s.form in fixed or name in about or name.casefold() in asked:
            out[s.form] = "a quest speaks of it"
        elif kind == "book":
            book = library.get(s.form)
            if book is None or book.quest or s.form not in opened:
                out[s.form] = "nobody knows what it is for"
        elif kind in ("weapon", "armor", "clothing", "misc") and not s.form.startswith("FF") and (
                s.form not in prices or prices[s.form].get("scripted")):
            out[s.form] = SCRIPTED
    return out


def gain(session: Any, effect: dict[str, Any]) -> float:
    """`made_gear.worth` for her: a skill counts for the weapon she fights with, and none above 100."""
    from vibqa.play import bonuses

    raises, value = bonuses._raises(effect), made_gear.worth(effect)
    if effect.get("skill"):
        have = ((getattr(session, "saved_stats", None) or {}).get("skills") or {}).get(raises)
        room = 100 - have if isinstance(have, (int, float)) else 0
        return value * min(1.0, max(0.0, room) / (effect.get("magnitude") or 1)) if (
            raises == kit.weapon(session)) else 0.0
    return value


class _Bonus(dict):
    """What the enchantment of each thing to wear is worth on her, in points of armor."""

    def __init__(self, session: Any):
        super().__init__()
        self.s, self.known = session, getattr(session, "bonus_gear", None) or {}

    def get(self, form: str, default: float = 0.0) -> float:
        if form not in self:
            self[form] = sum(gain(self.s, e) for e in self.known.get(form) or ())
        return self[form]


def _skills(session: Any) -> dict[str, float]:
    ranks = (getattr(session, "saved_stats", None) or {}).get("skills") or {}
    return {k: v for k, v in ranks.items() if isinstance(v, (int, float))}


def _mends(session: Any) -> frozenset[bool]:
    from vibqa.play import belongings  # it asks this module in turn

    source = (getattr(session, "cur", None) or {}).get("possessions") or {}
    if not belongings.item_count(source, 0xC):
        return frozenset()
    return frozenset(magic for magic in (False, True) if belongings.hammers_mend(session, magic))


class Pack:
    """One look at her pack."""

    def __init__(self, session: Any, obs: dict[str, Any] | None = None):
        self.s, self.records, self.skills = session, Records(session), _skills(session)
        source = ((getattr(session, "cur", None) if obs is None else obs) or {}).get("possessions") or {}
        self.complete = source.get("items_complete") is True
        self.stacks = stacks(session, obs)
        gear = getattr(session, "apparel", None)
        self.names = {s.form: self._name(s) for s in self.stacks}
        weapons = gear.weapons if gear else {}
        shoot, dry = _staffs(session)
        restricted = frozenset(
            s.form for s in self.stacks if is_restricted(session, s.form, self.names[s.form])
        )
        self.wants = Wants(
            arm=kit.weapon(session), trains=leveling.trainable(session), armor=kit.armor(session),
            clumsy=frozenset(f for f, w in weapons.items() if w.two_handed),
            restricted=restricted,
            bonus=_Bonus(session), staffs=shoot, to_fill=dry,
            useless=_useless(session, self.stacks, self.names),
            stays=_stays(session, self.stacks, self.names, self.records), mends=_mends(session))
        self.rows = self._view(self.stacks)
        self._judged: dict[tuple[str, float | None], EvaluatedStack | None] = {}

    def _name(self, stack: StackView) -> str:
        record = self.records.resolve(stack)
        return _called(self.s, stack.form) or (record.name if record else "") or stack.name or ""

    def _view(self, held: tuple[StackView, ...],
              incoming: int | None = None) -> tuple[EvaluatedStack, ...]:
        seen = replace(_EMPTY, stacks=held)
        return InventoryModel.view(seen, catalog=self.records, skills=self.skills, wants=self.wants,
                                   incoming=incoming)

    def name(self, row: EvaluatedStack) -> str:
        return self.names[row.form_id]

    def worth(self, record: ItemRecord) -> float:
        """The value of a whole one that is not hers."""
        return value_for_me(StackView(record.form_id, 0, None, 1, False), record, self.skills,
                            bonus=self.wants.bonus.get(record.form_id))

    def best(self, record: ItemRecord) -> EvaluatedStack | None:
        """The best she has for the same place, of the same kind."""
        alike = [r for r in self.rows if r.record and (r.record.slot, r.record.skill) == (
            record.slot, record.skill) and r.value > 0]
        return max(alike, key=lambda r: r.value, default=None)

    def judge(self, name: str, condition: float | None = None) -> EvaluatedStack | None:
        """What a piece of gear or a tool of this name would be for, were it in her pack. Several kinds can
        share a name: then what the least of them would be for. `condition`: percent."""
        asked = name.casefold(), condition
        if asked in self._judged:
            return self._judged[asked]
        out = None
        for record in self.records.called(name):
            known = condition is not None and record.max_health
            health = condition / 100 * record.max_health if known else None
            new = StackView(record.form_id, 99, None, 1, False, health)
            extra_res = (
                {record.form_id}
                if is_restricted(self.s, record.form_id, record.name or name)
                else frozenset()
            )
            restricted = self.wants.restricted | extra_res
            wants = (
                replace(self.wants, restricted=restricted)
                if restricted != self.wants.restricted
                else self.wants
            )
            seen = replace(_EMPTY, stacks=(*self.stacks, new))
            row = InventoryModel.view(
                seen, catalog=self.records, skills=self.skills, wants=wants, incoming=len(self.stacks)
            )[-1]
            if out is None or row.value < out.value:
                out = row
        self._judged[asked] = out
        return out


_EMPTY = WorldSnapshot.from_obs({})


@dataclass(frozen=True, slots=True)
class Arm:
    form: str
    name: str
    value: float
    held: bool
    record: ItemRecord
    stack: StackView

    @property
    def pierces(self) -> bool:
        """It hurts what feels no plain weapon."""
        return hits_ghosts(self.stack, self.record)


def arms(session: Any, broken: bool = False) -> list[Arm]:
    """Every whole one-handed weapon for close fighting in her pack, the best one first. `broken`: those in
    pieces too."""
    gear = getattr(session, "apparel", None)
    if gear is None:
        return []
    records, ranks, out = Records(session), _skills(session), []
    dull = ui_memory(session).dull_weapons
    for s in stacks(session):
        w = gear.weapons.get(s.form)
        if w is None or w.two_handed or w.skill not in MELEE or s.health == 0 and not broken or is_restricted(
                session, s.form, w.name) or not (record := records.resolve(s)):
            continue
        out.append(Arm(s.form, w.name, value_for_me(s, record, ranks, dull_weapons=dull),
                       s.worn, record, s))
    return sorted(out, key=lambda a: (-a.value, not a.held, a.name))


def annotate(session: Any, view: dict[str, Any]) -> None:
    """Which of her weapons would strike harder than the one she holds, with its magic, its edge and her skill
    as they are now."""
    weapon = (view.get("gear_priorities") or {}).get("1_weapon")
    if not isinstance(weapon, dict):
        return
    rows = arms(session)
    held = next((a.value for a in rows if a.held), 0.0)
    if not held and any(s.worn and s.form in session.apparel.weapons for s in stacks(session)):
        return  # a weapon for two hands
    if better := [a for a in rows if a.value > held][:2]:
        weapon["carried_better"] = [{"name": a.name, "skill": a.record.skill, **(
            {"strikes_harder_by": f"{100 * (a.value / held - 1):.0f}%"} if held else {})} for a in better]


def main_arm(session: Any) -> Arm | None:
    """The one she fights with."""
    return next((a for a in arms(session) if a.record.skill == kit.weapon(session)), None)


TABS = {**dict.fromkeys(("WEAP", "AMMO"), "Weapons tab"),
        **dict.fromkeys(("ARMO", "CLOT"), "Armor and clothing tab"),
        **dict.fromkeys(("ALCH", "INGR", "APPA"), "Alchemy tab")}


def tab(row: EvaluatedStack) -> str:
    """Where the inventory lists it."""
    return TABS.get(row.record.form_type if row.record else "", "Miscellaneous tab")


def leaving(pack: Pack) -> Iterator[tuple[EvaluatedStack, str, bool]]:
    """(row, name, whether a better copy of it stays) for what she will never use. Menus show names, so what
    shares one with a different thing that stays is left out: that one could go in its place."""
    staying: dict[str, set[tuple[str, int]]] = {}
    for row in pack.rows if pack.complete else ():
        if row.leaving < row.stack.count:
            staying.setdefault(pack.name(row), set()).add((row.form_id, row.stack_index))
    for row in pack.rows if pack.complete else ():
        name = pack.name(row)
        others = staying.get(name, set()) - {(row.form_id, row.stack_index)}
        if name and row.leaving and all(form == row.form_id for form, _ in others):
            yield row, name, bool(others)
