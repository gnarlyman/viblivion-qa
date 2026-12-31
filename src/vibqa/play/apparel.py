"""Compare the protection and cost of loot against the character's live worn slots."""

from __future__ import annotations

import struct
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from vibqa.play import esm_names as E
from vibqa.play.state.catalog import blow_rate, current_charge, strikes_left
from vibqa.play.state.snapshot import StackView

_SLOTS = (
    "head",
    "hair",
    "torso",
    "legs",
    "hands",
    "feet",
    "right ring",
    "left ring",
    "neck",
    "weapon",
    "back",
    "side",
    "quiver",
    "shield",
    "torch",
    "tail",
)


@dataclass(frozen=True)
class Piece:
    name: str
    mask: int
    base: float
    weight: float
    enchanted: bool
    heavy: bool = False  # BMDT general flag 0x80 (Iron, Steel, Dwarven ... are heavy)
    health: int = field(default=0, compare=False)

    def slots(self) -> list[str]:
        return [slot for i, slot in enumerate(_SLOTS) if (1 << i) & self.mask]


_WEAPON_KINDS = ("Blade", "Blade", "Blunt", "Blunt", "Staff", "Marksman")


@dataclass(frozen=True)
class Weapon:
    name: str
    skill: str  # Blade, Blunt, Staff or Marksman
    two_handed: bool  # a two-handed weapon leaves no hand for a shield
    damage: int
    speed: float
    health: int
    weight: float
    enchanted: bool
    reach: float = 1.0  # a longsword's. Shortswords 0.8, daggers 0.6
    pure: bool = False  # silver, Daedric, bound: the flag "ignores resistance to normal weapons"
    charge: int = 0  # of its enchantment, when full

    @property
    def gets_through(self) -> bool:
        """Hurts a ghost or a wisp (immunity.py). An enchanted one does while it has charge."""
        return self.pure or self.enchanted

    @property
    def rating(self) -> float:
        return blow_rate(self.damage, self.speed)


def _weapon(subs: dict, label: str) -> Weapon | None:
    raw = subs.get(b"DATA", b"")
    if not label or len(raw) != 30:
        return None
    kind, speed = struct.unpack_from("<If", raw, 0)
    health, weight = struct.unpack_from("<If", raw, 20)
    damage = struct.unpack_from("<H", raw, 28)[0]
    if kind >= len(_WEAPON_KINDS) or not damage or not 0 < speed < 10:
        return None
    return Weapon(
        label, _WEAPON_KINDS[kind], kind in (1, 3, 4), damage, round(speed, 2), health,
        round(weight, 2), b"ENAM" in subs, round(struct.unpack_from("<f", raw, 8)[0], 2),
        bool(raw[12] & 1), int.from_bytes(subs.get(b"ANAM", b"")[:2], "little"),
    )


def read(kind: bytes, subs: dict[bytes, bytes]) -> Piece | Weapon | None:
    """One record of a weapon, a piece of armor or of clothing."""
    label = E._zstr(subs.get(b"FULL", b""))
    if kind == b"WEAP":
        return _weapon(subs, label)
    raw, biped = subs.get(b"DATA", b""), subs.get(b"BMDT", b"")
    if not label or len(biped) < 2 or len(raw) != (14 if kind == b"ARMO" else 8):
        return None
    slots = int.from_bytes(biped[:2], "little")
    rating = int.from_bytes(raw[:2], "little") / 100 if kind == b"ARMO" else 0
    weight = struct.unpack_from("<f", raw, len(raw) - 4)[0]
    if not slots or not 0 <= weight < 1e5:
        return None
    heavy = kind == b"ARMO" and len(biped) > 2 and bool(biped[2] & 0x80)
    return Piece(label, slots, rating, round(weight, 2), b"ENAM" in subs, heavy,
                 int.from_bytes(raw[6:10], "little") if kind == b"ARMO" else 0)


def load(path: Path, plugins: E.Plugins = None) -> Catalog:
    """Of all active files. The Boots of the Crusader come with a plugin, and counted as bare feet."""
    by_id = {}
    weapons = {}
    kinds = {b"ARMO", b"CLOT", b"WEAP"}
    for kind, fid, data in E.records(E.active(path, plugins)[0], kinds):
        if gear := read(kind, dict(E._subrecords(data))):
            (weapons if kind == b"WEAP" else by_id)[f"{fid:08X}"] = gear
    return Catalog(by_id, weapons)


class Catalog:
    def __init__(self, by_id: dict[str, Piece], weapons: dict[str, Weapon] | None = None):
        self.by_id = by_id
        self.by_name: dict[str, set[Piece]] = defaultdict(set)
        for piece in by_id.values():
            self.by_name[piece.name.casefold()].add(piece)
        self.weapons = weapons or {}
        self.weapons_by_name: dict[str, set[Weapon]] = defaultdict(set)
        for weapon in self.weapons.values():
            self.weapons_by_name[weapon.name.casefold()].add(weapon)

    def wielded(self, source: dict[str, Any]) -> tuple[Weapon | None, list[Weapon]]:
        """The equipped weapon and the other carried weapons, from a complete item sample."""
        held, spare = None, []
        for row in source.get("items") or ():
            weapon = self.weapons.get(str(row.get("id")))
            if not weapon or weapon.skill == "Marksman":
                continue
            if row.get("equipped") is True:
                held = weapon
            elif row.get("equipped") is False:
                spare.append(weapon)
        return held, spare

    @staticmethod
    def weapon_compare(
        weapon: Weapon,
        held: Weapon | None,
        ranks: dict[str, int],
        *,
        weapon_rating: float | None = None,
        held_rating: float | None = None,
        held_depleted: bool = False,
    ) -> dict[str, Any]:
        w_rating = weapon.rating if weapon_rating is None else round(weapon_rating, 1)
        h_rating = (held.rating if held_rating is None else round(held_rating, 1)) if held else 0.0
        result: dict[str, Any] = dict(
            skill=weapon.skill, base_damage=weapon.damage, speed=weapon.speed, rating=w_rating,
        )
        if held:
            result["rating_change"] = round(w_rating - h_rating, 1)
            result["replaces"] = held.name
            if held_depleted:
                result["held_depleted"] = True
        if weapon.two_handed:
            result["two_handed"] = "no shield can be worn with it"
        if type(rank := ranks.get(weapon.skill)) is int:
            result["your_skill"] = rank
            if held and type(old := ranks.get(held.skill)) is int and old - rank >= 10:
                result["weaker_skill"] = f"your {held.skill} is {old}; damage scales with skill"
        if weapon.enchanted:
            result["enchanted"] = True
        return result

    def priorities(self, source: dict[str, Any], ranks: dict[str, int]) -> dict[str, Any] | None:
        """Gear in order of value in a fight: a good weapon, then a shield, then armor.

        AI-276 lab: a level-5 Crusader with a Steel Shortsword (about 3 per swing) lost every fight
        with a Mountain Lion, and blocking with a bare sword lost about 20 HP per boar hit.
        """
        worn = self.worn(source)
        if worn is None:
            return None
        held, _ = self.wielded(source)
        out: dict[str, Any] = {}
        weapon: dict[str, Any] = {}
        if held:
            weapon["wielding"] = f"{held.name} ({held.skill}, base damage {held.damage}, speed {held.speed})"
        else:
            weapon["wielding"] = "nothing: you fight bare-handed"
        out["1_weapon"] = weapon
        shield = next((p for p in worn if "shield" in p.slots()), None)
        if shield:
            out["2_shield"] = {"wearing": shield.name, "base_armor": shield.base}
        elif held and held.two_handed:
            out["2_shield"] = {"wearing": None, "note": "a two-handed weapon leaves no hand for a shield"}
        else:
            carried = next(
                (self.by_id[str(i.get("id"))] for i in source["items"]
                 if i.get("equipped") is False and str(i.get("id")) in self.by_id
                 and "shield" in self.by_id[str(i.get("id"))].slots()), None,
            )
            out["2_shield"] = {"wearing": None, "carried": carried.name if carried else None}
        armor = gaps(self, source, ranks)
        armor.pop("check", None)
        if armor.get("bare_armor_slots"):
            armor["bare_armor_slots"] = [s for s in armor["bare_armor_slots"] if s != "shield"]
            if not armor["bare_armor_slots"]:
                armor.pop("bare_armor_slots")
        out["3_armor"] = armor or "every armor slot is covered"
        no_shield = not shield and not (held and held.two_handed)
        if no_shield or armor:
            out["check"] = (
                "Better gear wins fights that skill alone cannot. Seek a stronger weapon first "
                "(higher rating, in a skill you are good at), then a shield (blocking without one "
                "stops far less), then armor for every bare slot. Take them from enemies you "
                "defeat, unowned chests, or a smith's Barter. A broken item (0% condition) will "
                "not equip: pay a smith to repair it (Repair in their dialogue)."
            )
        return out

    def worn(self, source: dict[str, Any]) -> list[Piece] | None:
        if not source.get("items_complete") or "items" not in source:
            return None
        worn = []
        for row in source["items"]:
            if row.get("ft") not in (20, 22) or row.get("equipped") is False:
                continue
            item = self.by_id.get(row["id"])
            if not item or row.get("equipped") is not True:
                return None
            worn.append(item)
        return worn

    @staticmethod
    def compare(
        piece: Piece, worn: list[Piece], source: dict[str, Any], *, loot: bool, stats: dict[str, Any]
    ) -> dict[str, Any]:
        replaced = [old for old in worn if old.mask & piece.mask]
        base = sum(old.base for old in replaced)
        result: dict[str, Any] = dict(
            slots=piece.slots(),
            replaces=[old.name for old in replaced],
            base_armor_change=round(piece.base - base, 2),
        )
        # Menu armor is effective for this player. Never subtract a base rating from a menu rating.
        if base == 0 and "armor" in stats:
            result["armor_change"] = stats["armor"]
        if loot:
            weight = stats.get("weight", piece.weight)
            result["pickup_weight"] = weight
            if "carry_weight" in source and "carry_capacity" in source:
                # Equipping leaves the old item in inventory.
                result["room_after_pickup"] = round(
                    source["carry_capacity"] - source["carry_weight"] - weight, 1
                )
        if piece.enchanted or any(old.enchanted for old in replaced):
            result["check_enchantment"] = True
        if stats.get("condition") == 0:
            result["broken"] = True
        return result

    def annotate(
        self,
        view: dict[str, Any],
        source: dict[str, Any],
        ranks: dict[str, int] | None = None,
        *,
        item_catalog: Any = None,
        charges: dict[str, float] | None = None,
        dull_weapons: Any = (),
    ) -> None:
        menu = view.get("menu") or {}
        loot = menu.get("kind") == "container" and menu.get("showing") == "container"
        worn = self.worn(source)
        if worn is None:
            return
        ranks = ranks or {}
        if self.weapons and (menu.get("kind") == "inventory" or loot):
            from vibqa.play.ui import value_for_me

            held, _ = self.wielded(source)
            held_fid = next(
                (str(row.get("id")) for row in source.get("items") or ()
                 if row.get("equipped") is True and str(row.get("id")) in self.weapons
                 and self.weapons[str(row.get("id"))].skill != "Marksman"),
                "",
            )
            held_rec = item_catalog.get(held_fid) if item_catalog and held_fid else None
            held_rating = None
            held_depleted = False
            if held_fid and (charges is not None or dull_weapons or held_rec is not None):
                h_charge = (charges or {}).get(held_fid)
                h_stack = StackView(held_fid, 0, 33, 1, True, charge=h_charge)
                if held_rec is not None:
                    held_rating = value_for_me(h_stack, held_rec, {}, dull_weapons=dull_weapons)
                    if held_rec.enchanted:
                        held_depleted = (
                            held_fid in dull_weapons
                            or (
                                held_rec.enchant_cost > 0
                                and strikes_left(h_stack, held_rec, dull_weapons) < 1
                            )
                            or current_charge(h_stack, held_rec, dull_weapons) <= 0
                        )
                elif held_fid in dull_weapons or h_charge == 0:
                    held_depleted = True
            for row in menu.get("options", []):
                if row.get("equipped") or row.get("category") != "Weapons":
                    continue
                choices = self.weapons_by_name.get(str(row.get("label", "")).casefold(), set())
                # Steel Longsword has two records that differ only in health: same fight value.
                kinds = {(w.skill, w.two_handed, w.damage, w.speed) for w in choices}
                if len(kinds) == 1 and (weapon := next(iter(choices))).skill != "Marksman":
                    w_rating = None
                    if item_catalog and (w_fid := next(
                        (f for f, w in self.weapons.items() if w == weapon), ""
                    )):
                        if w_rec := item_catalog.get(w_fid):
                            w_charge = None if loot else (charges or {}).get(w_fid)
                            w_stack = StackView(w_fid, 0, 33, 1, False, charge=w_charge)
                            w_rating = value_for_me(
                                w_stack, w_rec, {}, dull_weapons=() if loot else dull_weapons
                            )
                    row["compare"] = self.weapon_compare(
                        weapon, held, ranks,
                        weapon_rating=w_rating, held_rating=held_rating, held_depleted=held_depleted,
                    )
                    if (row.get("stats") or {}).get("condition") == 0:
                        row["compare"]["broken"] = "0% condition: a smith must repair it before use"
        # A transfer does not equip an item. Keep the strongest known base rating
        # for each exact slot set separate from the observed worn comparison.
        packed: dict[int, Piece] = {}
        for item in source["items"]:
            if item.get("ft") != 20 or item.get("equipped") is not False:
                continue
            piece = self.by_id.get(item["id"])
            if piece and piece.base and (piece.mask not in packed or piece.base > packed[piece.mask].base):
                packed[piece.mask] = piece
        if menu.get("kind") == "inventory" or loot:
            for row in menu.get("options", []):
                if row.get("equipped") or row.get("category") not in ("Apparel", "Armor"):
                    continue
                choices = self.by_name.get(row["label"].casefold(), set())
                if len(choices) == 1:
                    piece = next(iter(choices))
                    if piece.base:
                        row["compare"] = self.compare(
                            piece, worn, source, loot=loot, stats=row.get("stats", {})
                        )
                        if loot and (held := packed.get(piece.mask)):
                            row["compare"]["carried_same_slots"] = {
                                "name": held.name,
                                "base_armor_change": round(piece.base - held.base, 2),
                                "weight": held.weight,
                                "enchanted": held.enchanted,
                            }
        if view["mode"] == "game":
            view["armor_pieces_worn"] = sum(piece.base > 0 for piece in worn)
            upgrades = []
            for piece in packed.values():
                comparison = self.compare(piece, worn, source, loot=False, stats={})
                if comparison["base_armor_change"] > 0:
                    upgrades.append((comparison["base_armor_change"], piece.name))
            if upgrades:
                view["carried_armor_to_compare"] = [name for _, name in sorted(upgrades, reverse=True)[:3]]
            # AI-276 lab: Haiku's Fur Shield broke in v17r and stayed in the pack through every later
            # session, so each "block" was made with a bare sword (about 20 HP lost per boar hit).
            # The broken-gear note only lived in the session where it broke.
            if not any("shield" in piece.slots() for piece in worn) and (
                shield := next((p for p in packed.values() if "shield" in p.slots()), None)
            ):
                view["shield_not_worn"] = {
                    "name": shield.name,
                    "hint": f"You carry a {shield.name} but wear no shield, so blocking uses your weapon and "
                            "stops far less. Equip it from Inventory, Armor. If it will not equip it is "
                            "broken (0% condition): pay a smith to repair it (Repair in their dialogue), "
                            "or buy another shield.",
                }
            if self.weapons and (gear := self.priorities(source, ranks)):
                view["gear_priorities"] = gear


_ARMOR_SLOTS = ("head", "torso", "legs", "hands", "feet", "shield")


def gaps(catalog: Catalog, source: dict[str, Any], ranks: dict[str, int]) -> dict[str, Any]:
    """Bare armor slots and armor that does not suit the character's better armor skill.

    AI-264: a Crusader with Heavy Armor 45 fought a boar in fur pieces and a light raiment,
    with nothing on its legs, feet or hands, and lost 18 HP to each hit.
    """
    worn = catalog.worn(source)
    if worn is None:
        return {}
    armor = [piece for piece in worn if piece.base > 0]
    covered = {slot for piece in armor for slot in piece.slots()}
    if "hair" in covered:  # most helmets, the Fur Helmet included, use the hair slot
        covered.add("head")
    bare = [slot for slot in _ARMOR_SLOTS if slot not in covered]
    result: dict[str, Any] = {}
    if bare:
        result["bare_armor_slots"] = bare
    heavy, light = ranks.get("Heavy Armor"), ranks.get("Light Armor")
    if type(heavy) is int and type(light) is int and abs(heavy - light) >= 10:
        better = "Heavy Armor" if heavy > light else "Light Armor"
        want_heavy = better == "Heavy Armor"
        fitting = sum(piece.heavy == want_heavy for piece in armor)
        wrong_pieces = [piece for piece in armor if piece.heavy != want_heavy]
        if fitting < len(armor) / 2 or not armor:
            result["base_armor_total"] = round(sum(piece.base for piece in armor), 1)
            result["armor_skill_unused"] = {
                "skill": better, "rank": max(heavy, light),
                "pieces_of_that_kind_worn": fitting, "armor_pieces_worn": len(armor),
            }
        if wrong_pieces:
            wrong_slots = {slot for piece in wrong_pieces for slot in piece.slots()}
            carried_replacements = sorted({
                catalog.by_id[item["id"]].name
                for item in (source.get("items") or ())
                if item.get("equipped") is False
                and item.get("id") in catalog.by_id
                and catalog.by_id[item["id"]].base > 0
                and catalog.by_id[item["id"]].heavy == want_heavy
                and (set(catalog.by_id[item["id"]].slots()) & wrong_slots)
            })
            wrong_info: dict[str, Any] = {
                "preferred_skill": better,
                "rank": max(heavy, light),
                "wrong_pieces": [p.name for p in wrong_pieces],
            }
            if carried_replacements:
                wrong_info["carried_replacements"] = carried_replacements[:4]
            result["wrong_kind_armor"] = wrong_info
    carried = []
    for item in source.get("items") or ():
        piece = catalog.by_id.get(item.get("id"))
        if item.get("equipped") is False and piece and piece.base > 0 and set(piece.slots()) & set(bare):
            carried.append(piece.name)
    if carried:
        result["carried_pieces_for_bare_slots"] = sorted(set(carried))[:4]
    if result:
        result["check"] = (
            "Every bare slot and every piece of the wrong kind lets hits through and trains nothing. "
            "Wear carried pieces first. Then take armor from bandits and marauders you defeat, or from "
            "unowned chests, before choosing harder fights."
        )
    return result


def changes(before: dict[str, Any], after: dict[str, Any], name_of: Any) -> dict[str, list[str]]:
    """Report only verified changes to the actual equipment, including displaced worn pieces."""
    first, second = [o.get("possessions") or {} for o in (before, after)]
    if not first.get("items_complete") or not second.get("items_complete"):
        return {}
    result = {}

    def equipped(state):
        return {r["id"] for r in state["items"] if r.get("equipped")}

    a, b = equipped(first), equipped(second)
    for key, ids in [("put_on", b - a), ("removed", a - b)]:
        if ids:
            result[key] = [name_of(None, fid) or fid for fid in sorted(ids)]
    return result
