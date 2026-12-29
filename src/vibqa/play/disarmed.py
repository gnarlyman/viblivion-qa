"""The weapon that a blow knocked out of her hand (AI-807).

The game lets a trained fighter strike the weapon out of your hand. It then lies on the floor, whole. The
harness took it for broken, and nobody went for it.

batch1_good_038 lost Witsplinter that way in the middle of a walk. It lay 85 units away, she passed it once at
33, and fought two fights with her fists until she was dead."""

from __future__ import annotations

import math
from typing import Any

from vibqa.play import protocol as P
from vibqa.play.combat.memory import combat_memory

ROLLS = 500.0  # units from where she stood when it left her hand: it flies, and it can fall down a step
SHOWS = 60 * P.SHIM_FPS // 10  # frames until it must have been seen lying there, else something else took it


def _items(obs: dict[str, Any] | None) -> set[str] | None:
    """The IDs in her pack. None when the list is not whole."""
    source = (obs or {}).get("possessions") or {}
    if source.get("items_complete") is not True:
        return None
    return {P.fmt_id(P.parse_hex_id(i.get("id"))) or "" for i in source.get("items") or ()}


def observe(session: Any, before: dict[str, Any] | None, after: dict[str, Any]) -> None:
    """After every step: whether what she held has left her pack with no menu open."""
    from vibqa.play import immunity

    pack = _items(after)
    if pack is None:
        return
    gone = combat_memory(session).knocked_away
    if gone and gone["id"] in pack:
        gone = combat_memory(session).knocked_away = None  # she has it back, or another one like it
    was = immunity.in_hand(before or {})
    if (was and was not in pack and (before or {}).get("mode") == after.get("mode") == 1
            and (after.get("hp") or 0) > 0 and after.get("pos")):
        combat_memory(session).knocked_away = gone = {
            "id": was, "ref": None, "pos": list(after["pos"]), "cell": after.get("cell_id"),
            "at": after.get("world_frame") or 0}
    if gone and gone["ref"] is None and not (row := _seen(gone, after)):
        if (after.get("world_frame") or 0) - gone["at"] > SHOWS:
            combat_memory(session).knocked_away = None  # a script or a guard took it: it lies nowhere
    elif gone and gone["ref"] is None:
        gone["ref"] = row["ref"]


def _seen(gone: dict[str, Any], obs: dict[str, Any]) -> dict[str, Any] | None:
    rows = [r for r in P.nearby_raw(obs) if r["type"] == "WEAP" and r.get("pos") and P.fmt_id(
        P.parse_hex_id(r["base"])) == gone["id"] and math.dist(r["pos"], gone["pos"]) <= ROLLS]
    return min(rows, key=lambda r: math.dist(r["pos"], gone["pos"]), default=None)


def weapon(session: Any) -> str | None:
    """The ID of the weapon that lies somewhere on a floor and is hers."""
    gone = combat_memory(session).knocked_away or {}
    return gone["id"] if gone.get("ref") else None


def lying(session: Any, obs: dict[str, Any]) -> dict[str, Any] | None:
    """It, where it can be fetched now. With an enemy at hand only when nothing else in her pack can be drawn:
    drawing stops the clock, and bending down does not."""
    from vibqa.play import chores, immunity, loot, skills  # they import this module's callers

    gone = combat_memory(session).knocked_away or {}
    row = next((r for r in P.nearby_raw(obs) if gone.get("ref") and r["ref"] == gone["ref"]), None)
    if row is None or loot.fetches(session, row["ref"]) >= loot.ARM_TRIES or row["dist"] > loot.REACH:
        return None
    foes = [r["dist"] for r in P.nearby_raw(obs) if r["hostile"] and not r["dead"]]
    if not foes or min(foes) > max(skills.HOSTILE_NEAR, row["dist"]):
        return row
    if immunity.in_hand(obs) or chores.empty_hand(session):
        return None
    return row if row["dist"] <= max(min(foes), loot.ARM_IN_FIGHT) else None


def annotate(session: Any, view: dict[str, Any]) -> None:
    """What an attack draws into her empty hand. "Your weapon broke! Open the inventory" stood above every
    attack: disarm_a opened it with a Dremora beside her, clicked the spell icon, and closed it again."""
    from vibqa.play import chores

    gear = (view.get("gear_priorities") or {}).get("1_weapon")
    if not isinstance(gear, dict):
        return
    if str(gear.get("wielding") or "").startswith("nothing") and (name := chores.empty_hand(session)):
        gear["attack_draws"] = name
    if own := weapon(session):
        gear["lies_on_the_floor"] = f"{session.name_of(None, own) or 'your weapon'}: struck out of your hand"
