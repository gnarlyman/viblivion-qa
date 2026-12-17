"""Compare the protection and cost of loot against the character's live worn slots."""

from __future__ import annotations

import mmap
import struct
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from vibqa.play import esm_names as E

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

    def slots(self) -> list[str]:
        return [slot for i, slot in enumerate(_SLOTS) if (1 << i) & self.mask]


def load(path: Path) -> Catalog:
    by_id = {}
    with path.open("rb") as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as mapping:
        with memoryview(mapping) as buf:
            for kind, fid, data in E.group_records({b"ARMO", b"CLOT"}, buf, 0, len(buf)):
                subs = dict(E._subrecords(data))
                label = E._zstr(subs.get(b"FULL", b""))
                raw = subs.get(b"DATA", b"")
                biped = subs.get(b"BMDT", b"")
                if not label or len(biped) < 2 or len(raw) != (14 if kind == b"ARMO" else 8):
                    continue
                slots = int.from_bytes(biped[:2], "little")
                rating = int.from_bytes(raw[:2], "little") / 100 if kind == b"ARMO" else 0
                weight = struct.unpack_from("<f", raw, len(raw) - 4)[0]
                if slots and 0 <= weight < 1e5:
                    by_id[f"{fid:08X}"] = Piece(label, slots, rating, round(weight, 2), b"ENAM" in subs)
    return Catalog(by_id)


class Catalog:
    def __init__(self, by_id: dict[str, Piece]):
        self.by_id = by_id
        self.by_name: dict[str, set[Piece]] = defaultdict(set)
        for piece in by_id.values():
            self.by_name[piece.name.casefold()].add(piece)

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

    def annotate(self, view: dict[str, Any], source: dict[str, Any]) -> None:
        menu = view.get("menu") or {}
        loot = menu.get("kind") == "container" and menu.get("showing") == "container"
        worn = self.worn(source)
        if worn is None:
            return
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
