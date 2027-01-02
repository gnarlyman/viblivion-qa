"""Small, on-demand answers from one live inventory and spell snapshot."""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Collection
from functools import lru_cache
from itertools import combinations
from typing import Any

from vibqa.play import care
from vibqa.play import protocol as P

_PAGE_SIZE = 6
_KINDS = {
    "WEAP": "weapon",
    "ARMO": "armor",
    "ALCH": "alchemy",
    "KEYM": "key",
    "CLOT": "clothing",
    "AMMO": "ammunition",
    "BOOK": "book",
    "INGR": "ingredient",
    "APPA": "apparatus",
    "LIGH": "light",
    "MISC": "misc",
}
_INVENTORY_CATEGORIES = {
    term: kind
    for kind, plural in (
        ("ingredient", "ingredients"), ("apparatus", "apparatuses"), ("potion", "potions"),
        ("scroll", "scrolls"),
    )
    for term in (kind, plural)
}


def inventory_change(before: dict, after: dict, name_of: Any) -> dict:
    """Bounded, signed stack changes. A click alone says nothing about a transfer."""
    snapshots = []
    keys = set()
    for obs in (before, after):
        state = obs.get("possessions") or {}
        if state.get("items_complete") is not True or not isinstance(state.get("items"), list):
            return {}
        counts = {}
        for row in state["items"]:
            fid = P.fmt_id(P.parse_hex_id(row.get("id")))
            n = row.get("count")
            if not fid or type(n) is not int or n < 0:
                return {}
            counts[fid] = counts.get(fid, 0) + n
            if P.FORM_TYPES.get(row.get("ft")) == "KEYM":
                keys.add(fid)
        snapshots.append(counts)
    old, new = snapshots
    changed = [fid for fid in old.keys() | new.keys() if old.get(fid, 0) != new.get(fid, 0)]
    if not changed:
        return {}
    rows = []
    for fid in sorted(changed, key=lambda fid: (fid not in keys, fid))[:_PAGE_SIZE]:
        count = new.get(fid, 0)
        rows.append(dict(id=fid, name=name_of(None, fid) or fid, delta=count - old.get(fid, 0), count=count))
    return {"items": rows, "more": len(changed) > len(rows)}


def _cast_debit(before: dict, after: dict, name_of: Any) -> dict:
    """One unambiguous item debit; catalog classification is a separate check."""
    for obs in (before, after):
        if not isinstance(obs, dict):
            return {}
        state = obs.get("possessions") or {}
        if not isinstance(state, dict):
            return {}
        rows = state.get("items")
        if state.get("items_complete") is not True or not isinstance(rows, list):
            return {}
        seen = set()
        for row in rows:
            if not isinstance(row, dict):
                return {}
            fid = P.fmt_id(P.parse_hex_id(row.get("id")))
            count = row.get("count")
            if not fid or fid in seen or type(count) is not int or count < 0:
                return {}
            seen.add(fid)
    delta = inventory_change(before, after, name_of)
    rows = delta.get("items", [])
    if delta.get("more") or len(rows) != 1 or rows[0]["delta"] != -1:
        return {}
    return delta


def cast_result(before: dict, after: dict, magic: Any, name_of: Any) -> dict:
    """Confirm a single scroll debit, without inferring a hit or applied effect."""
    if magic is None or not (delta := _cast_debit(before, after, name_of)):
        return {}
    rows = delta["items"]
    if magic.describe(rows[0]["id"]).get("kind") != "scroll":
        return {}
    return {
        "inventory_change": delta,
        "cast_check": "One scroll consumed. Hit and effect unconfirmed. Please verify before casting again.",
    }


def after_reply(last: dict, rec: dict, settled: dict, name_of: Any) -> dict:
    """A topic script can run after the click, while the speaker delivers the answer."""
    result = last.get("result") or {}
    first, click = rec["before"], rec["after"]
    if (
        last.get("action") not in ("activate", "menu_select", "wait")
        or click.get("top_menu") != 1009 or not first.get("cell_id")
        or not first["cell_id"] == click.get("cell_id") == settled.get("cell_id")
        or not inventory_change(click, settled, name_of)
    ):
        return result
    # Keep the raw click and sub-turns intact for replay. Never sum two snapshots of the same reward.
    combined = {k: v for k, v in result.items() if k not in ("inventory_change", "during")}
    if delta := inventory_change(first, settled, name_of):
        combined.update(inventory_change=delta, during="dialogue")
    return combined


def pending_trade(menu: dict, action: dict, result: dict, after: dict) -> dict:
    """Carry just the clicked barter row while its quantity dialog stays open."""
    if after.get("top_menu") != 1016:
        return {}
    if menu.get("kind") == "quantity" and action.get("type") in ("set_quantity", "consult", "wait"):
        return menu.get("offer", {})
    side = menu.get("showing")
    if (
        menu.get("kind") != "container" or not menu.get("barter")
        or side not in ("container", "inventory")
        or action.get("type") != "menu_select" or result.get("outcome") != "clicked"
    ):
        return {}
    row = next((r for r in menu.get("options", []) if r.get("i") == action.get("option")), {})
    stats = row.get("stats") or {}
    price, count = stats.get("value"), stats.get("count")
    buying = side == "container"
    balance = menu["barter"].get("your_gold" if buying else "merchant_gold")
    if (
        not row.get("label") or type(price) is not int or price < 0
        or type(count) is not int or count < 1 or type(balance) is not int or balance < 0
    ):
        return {}
    offer = {
        "side": "buy" if buying else "sell", "item": row["label"],
        "unit_price": price, "stack": count, **menu["barter"],
    }
    if buying and price:
        offer["affordable_count"] = min(balance // price, count)
    if row.get("effects"):
        offer["effects"] = row["effects"]
    return offer


def show_trade(menu: dict | None, offer: dict, obs: dict) -> None:
    """Never infer the selected count from a requested slider position or an old observation."""
    if not offer or not menu or menu.get("kind") != "quantity":
        return
    current = [
        str(t.get("s", "")) for t in obs.get("menu_tiles", [])
        if t.get("n") == "quantity_count_text" and t.get("v") and t.get("a", 255) != 0
    ]
    # Remove derived fields if the count is missing on this frame.
    shown = {k: v for k, v in offer.items() if k not in ("selected", "estimated_total", "adjust")}
    if len(current) == 1 and current[0].isdecimal() and 1 <= int(current[0]) <= offer["stack"]:
        count = int(current[0])
        shown.update(selected=count, estimated_total=count * offer["unit_price"])
        if count > offer.get("affordable_count", count):
            shown["adjust"] = "Over budget. Use set_quantity with a smaller count or cancel."
    menu["offer"] = shown


def plant_result(before: dict, after: dict, catalog, name_of) -> dict:
    """Report the expected ingredient's observed change, regardless of message timing."""
    base = P.fmt_id(P.parse_hex_id((before.get("target") or {}).get("base")))
    source = getattr(catalog, "harvests", {}).get(base)
    if not source:
        return {"ingredient": "unknown"}
    for obs in (before, after):
        state = obs.get("possessions") or {}
        if state.get("items_complete") is not True or not isinstance(state.get("items"), list):
            return {"ingredient": "unknown"}
    changes = inventory_change(before, after, name_of)
    for item in changes.get("items", []):
        if item["id"] == source[0] and item["delta"] > 0:
            return {"ingredient": "added", "inventory_change": changes}
    if changes.get("more"):
        return {"ingredient": "unknown"}
    if "You find nothing of use." in (after.get("hud_since") or []):
        return {"ingredient": "nothing_found"}
    return {"ingredient": "no_observed_gain"}


def brewed(before: dict, after: dict, delta: dict) -> bool:
    """Recognize a new alchemy product by signed stack changes, even without a rank gain."""
    if before.get("top_menu") != 1040 or not delta or delta.get("more"):
        return False
    changes = {row["id"]: row["delta"] for row in delta.get("items", [])}
    consumed = any(
        P.FORM_TYPES.get(i.get("ft")) == "INGR" and changes.get(i.get("id"), 0) < 0
        for i in (before.get("possessions") or {}).get("items", [])
    )
    return consumed and any(
        P.FORM_TYPES.get(i.get("ft")) == "ALCH" and changes.get(i.get("id"), 0) > 0
        for i in (after.get("possessions") or {}).get("items", [])
    )


def progress_event(result: dict) -> str | None:
    """Request a quiet save on observed exchange, paid service or new worn gear."""
    changes = (result.get("inventory_change") or {}).get("items", [])
    if result.get("ingredient") == "added" and any(r["delta"] > 0 for r in changes):
        return "ingredient_added"
    gold = next((r["delta"] for r in changes if r["id"] == "0000000F"), 0)
    if gold and any(r["id"] != "0000000F" and r["delta"] * gold < 0 for r in changes):
        return "inventory_exchange"
    if gold < 0:
        return "gold_spent"
    if gold > 0:
        return "gold_received"
    if (result.get("equipment_change") or {}).get("put_on"):
        return "equipment_changed"
    return None


def unarmed_choices(source: dict[str, Any], name_of: Any) -> list[str] | None:
    """A short reminder only when the entire worn state is known, even if the HUD is hidden."""
    if source.get("items_complete") is not True or "items" not in source:
        return None
    choices = []
    for row in source.get("items", []):
        if P.FORM_TYPES.get(row.get("ft")) != "WEAP" or row.get("count", 0) <= 0:
            continue
        if row.get("equipped") is not False:
            return None
        if len(choices) < 3 and (fid := P.fmt_id(P.parse_hex_id(row.get("id")))):
            choices.append(name_of(None, fid) or fid)
    return choices


NOTICES = ("message", "generic")  # kinds of menu
A_THING = 1.0  # what a repair hammer weighs, and more than most plants give


def full(obs: dict[str, Any], weight: float = 0.0) -> bool:
    """Whether she can carry nothing more, or not this. life_01_035 had 0.45 left. It picked five plants on
    its way, could not walk any farther, and had to drop a pearl. Later it did the same with a hammer
    (AI-451)."""
    source = obs.get("possessions") or {}
    load, cap = source.get("carry_weight"), source.get("carry_capacity")
    return isinstance(load, (int, float)) and isinstance(cap, (int, float)) and (
        cap - load <= max(A_THING, weight))


def book_permission(view: dict, may_take: bool, decision: dict | None) -> bool:
    """Carry a clear live pick only into the book menu opened by that activation. A notice about the quest may
    come up before the pages do: shara_after_054 was told that it could not take the journal (AI-452)."""
    target = view.get("target") or {}
    if target.get("type") == "BOOK":
        target["inspection"] = (
            "Nobody owns this copy. To keep it use loot with its ref: that takes it in one action. Activate "
            "opens it to read." if target.get("crime_warning") is False else
            "Activate to read in place even if owned. Exit without taking.")
    menu = view.get("menu") or {}
    if menu.get("kind") not in ("book", *NOTICES):
        return False
    if decision and decision["action"]["type"] == "activate":
        before = decision.get("before") or {}
        raw = before.get("target") or {}
        seen = (decision.get("model_obs") or {}).get("target") or {}
        ref = P.fmt_id(P.parse_hex_id(raw.get("ref")))
        may_take = bool(
            ref and ref == seen.get("ref") and raw.get("form_type") == 21 and seen.get("type") == "BOOK"
            and before.get("crime_warning") is False and seen.get("crime_warning") is False
        )
    if not may_take and menu["kind"] == "book":
        menu["read_in_place"] = "Taking is unavailable. Choose Exit to leave the book here."
    return may_take


def quest_book(session: Any, view: dict, decision: dict | None) -> None:
    """Say of an open book that a quest is after it. shara_after_054 read Gelebourne's Journal, left it where
    it lay, and was told "I have no proof with me" by the guard. It went back, and left it again (AI-452)."""
    from vibqa.play import books

    if decision and decision["action"]["type"] == "activate":
        at = (decision.get("before") or {}).get("target") or {}
        session._opened = P.fmt_id(P.parse_hex_id(at.get("base")))
    menu = view.get("menu") or {}
    if (menu.get("kind") == "book" and not menu.get("read_in_place")
            and books.for_quest(session, getattr(session, "_opened", None))):
        menu["for_a_quest"] = "A quest is after this book, and nobody owns it. Take it along."


def annotate_pickup(view: dict, obs: dict) -> None:
    """A mapped faction match is never enough to take a loose miscellaneous item."""
    target, raw = view.get("target") or {}, obs.get("target") or {}
    if view.get("mode") != "game" or target.get("type") != "MISC":
        return
    if not (
        target.get("ref") and P.fmt_id(P.parse_hex_id(raw.get("ref"))) == target["ref"]
        and raw.get("form_type") == 27 and (obs.get("valid") or {}).get("target") is True
        and obs.get("crime_warning") is False and target.get("crime_warning") is False
    ):
        target["pickup_blocked"] = "No clear live permission. Leave this item."


def check_transfer_action(view: dict, reply: Any) -> None:
    action = reply.get("action") if isinstance(reply, dict) else None
    blocked = (view.get("target") or {}).get("pickup_blocked")
    if blocked and isinstance(action, dict) and action.get("type") == "activate":
        raise P.ActionError(blocked)
    check_book_action(view, reply)


def check_book_action(view: dict, reply: Any) -> None:
    """Keep the engine's option indices intact and reject transfers before dispatch."""
    menu = view.get("menu") or {}
    action = reply.get("action") if isinstance(reply, dict) else None
    if menu.get("kind") != "book" or not menu.get("read_in_place") or not isinstance(action, dict):
        return
    if action.get("type") == "activate" or (
        action.get("type") == "menu_select" and not any(
            o.get("i") == action.get("option") and o.get("label") in ("Exit", "Next", "Previous")
            for o in menu.get("options", [])
        )
    ):
        raise P.ActionError("Read in place. Choose Exit without taking this book.")


def inspect_property(view: dict, inspecting: bool, decision: dict | None = None) -> bool:
    """Carry an observed ownership warning into that container's open menu."""
    target = view.get("target") or {}
    if (
        target.get("type") == "CONT" and target.get("crime_warning") is True
        and not target.get("lock_prompt")
    ):
        target["inspection"] = (
            "Owned. If investigating with permission, you can activate an unlocked container to "
            "look inside without taking anything. Leave locks and contents alone."
        )
    menu = view.get("menu") or {}
    if menu.get("kind") != "container" or menu.get("barter"):
        return False
    if decision and decision["action"]["type"] == "activate":
        previous = (decision.get("model_obs") or {}).get("target") or {}
        inspecting = previous.get("type") == "CONT" and previous.get("crime_warning") is True
    if inspecting:
        menu["inspection"] = "Owned container. Read the contents, then Exit. Taking items is theft."
    return inspecting


def annotate_unarmed(view: dict[str, Any], source: dict[str, Any], name_of: Any) -> None:
    """Distinguish what is still on the container side from gear already in the backpack."""
    menu = view.get("menu") or {}
    loot = menu.get("kind") == "container" and menu.get("showing") == "container"
    if view["mode"] != "game" and menu.get("kind") != "inventory" and not loot:
        return
    choices = unarmed_choices(source, name_of)
    if choices is None:
        return
    if choices:
        view["unarmed_carrying"] = choices
    elif view["mode"] == "game":
        view["unarmed_no_weapon"] = True
    elif loot and not menu.get("inspection") and not menu.get("barter"):
        options = [
            row["i"] for row in menu.get("options", [])
            if row.get("category") == "Weapons" and (row.get("stats") or {}).get("condition") != 0
        ]
        if options:
            view["unarmed_loot_options"] = options[:3]


def _rows(session: Any, source: dict[str, Any], spells: bool):
    training = getattr(session, "training", None)
    profile = training.profile(session.saved_stats) if training else {}
    for item in source.get("spells" if spells else "items", []):
        fid = P.fmt_id(P.parse_hex_id(item.get("id")))
        if not fid or (not spells and item.get("count", 0) <= 0):
            continue
        row: dict[str, Any] = {"id": fid}
        if session.magic:
            row.update(session.magic.describe(fid))
        if "name" not in row:
            row["name"] = session.name_of(None, fid) or "unknown"
        if spells:
            row["selected"] = item.get("selected")
            if row.get("kind") == "power" and fid in (getattr(session, "saved_stats", None) or {}).get(
                "recharging_powers", ()
            ):
                row["recharging_at_last_save"] = True
            if "magicka_cost" in item:
                row["magicka_cost"] = item["magicka_cost"]
        else:
            kind = P.FORM_TYPES.get(item.get("ft"), "unknown")
            row.setdefault("kind", _KINDS.get(kind, kind))
            if getattr(session, "apparel", None) and (piece := session.apparel.by_id.get(fid)):
                row.update(slots=piece.slots(), base_armor=piece.base, weight=piece.weight)
            row.update(count=item["count"], equipped=item.get("equipped"))
        if training and (skill := training.skill(row)):
            row["skill"] = skill
            if profile:
                row["major"] = skill in profile["major_skills"]
        yield row


def training_examples(session: Any, ranks: dict) -> dict:
    """Positive examples only. A short or partial list cannot establish absence."""
    source = session.cur.get("possessions") or {}
    examples = {}
    for spells in (False, True):
        for row in _rows(session, source, spells):
            skill = row.get("skill")
            if skill not in ranks or not (spells or row.get("equipped")):
                continue
            if row["name"] == "unknown":
                continue
            names = examples.setdefault(skill, [])
            if len(names) < 3 and row["name"] not in names:
                names.append(row["name"])
    return examples


def emergency_potion(
    source: dict[str, Any], catalog: Any, *, effect: str = "Restore Health"
) -> dict[str, Any] | None:
    """One observed instant self remedy. A partial sample can prove presence only."""
    if not catalog:
        return None
    options = []
    for item in source.get("items", []):
        if item.get("ft") != 40 or item.get("count", 0) < 1:
            continue
        info = catalog.describe(item.get("id"))
        effects = info.get("effects") or []
        if (
            info.get("kind") == "potion" and info.get("name")
            and len(effects) == 1 and effects[0].get("duration") == 0
            and care.self_restoration(effects, effect)
        ):
            options.append(dict(name=info["name"], count=item["count"], magnitude=effects[0]["magnitude"]))
    return max(options, key=lambda row: row["magnitude"], default=None)


def potion_advice(source: dict[str, Any], catalog: Any) -> dict[str, Any]:
    """Avoid repeated combat menu checks when every carried potion is known."""
    if potion := emergency_potion(source, catalog):
        return {"emergency_potion": potion}
    if not catalog or not source.get("items_complete") or not isinstance(source.get("items"), list):
        return {}
    gradual = []
    for item in source["items"]:
        if item.get("ft") != 40:
            continue
        info = catalog.describe(item.get("id"))
        effects = info.get("effects")
        if not effects or any(e.get("code") is None for e in effects):
            return {}
        if any(e["code"] == "REHE" for e in effects):
            if (
                info.get("kind") != "potion" or not info.get("name") or len(effects) != 1
                or not care.restores_health(effects) or type(effects[0].get("duration")) is not int
                or effects[0]["duration"] <= 0 or type(item.get("count")) is not int or item["count"] <= 0
            ):
                return {}
            gradual.append({
                "name": info["name"], "count": item["count"], "per_second": effects[0]["magnitude"],
                "seconds": effects[0]["duration"],
            })
    if gradual:
        best = max(gradual, key=lambda r: r["per_second"])
        return {"healing_potions": "Gradual only", "gradual_heal": best}
    return {"healing_potions": "None in current inventory"}


def healing_shortage(source: dict, catalog: Any) -> dict:
    """Show a confirmed gap while there is still time to prepare for a fight."""
    status = potion_advice(source, catalog).get("healing_potions")
    if not status:
        return {}
    gold = sum(
        item["count"] for item in source["items"]
        if P.parse_hex_id(item.get("id")) == 0xF and type(item.get("count")) is int and item["count"] > 0
    )
    shortage: dict[str, Any] = {"healing_potions": status, "gold": gold}
    free = free_remedies(source, catalog)
    if free:
        ways = []
        if "heal_spell" in free:
            ways.append(f"cast {free['heal_spell']} between fights")
        if free.get("mortar"):
            ways.append("brew Restore Health from gathered ingredients (consult alchemy Restore Health)")
        advice = (
            "Without spending gold you can " + " or ".join(ways) + ". Loot defeated foes and "
            "unowned containers for potions. Buy only if none of these works before a planned "
            "dangerous fight."
        )
        if "heal_spell" in free:
            advice += (
                " With a heal spell, potions are an optional reserve. Don't make finding them your main "
                "goal. Spend your time on skill practice and work that advances your level."
            )
        shortage["free_sources"] = {**free, "advice": advice}
    return shortage


def point_to_remedies(menu: dict | None, obs: dict, source: dict, catalog: Any) -> None:
    """In the open inventory, say which row is the potion to drink, or that it is further down.

    AI-305: Haiku v17cc opened the inventory eight times to drink a Weak Potion of Sorcery and
    closed it each time. The menu was already on Potions, the potion was below the visible rows,
    and the hint spoke of an "Alchemy tab" that the options did not list.
    """
    if not menu or menu.get("kind") != "inventory" or not catalog:
        return
    hp, mp = obs.get("hp"), obs.get("mp")
    full_hp, full_mp = source.get("max_hp"), source.get("max_mp")
    wanted = []
    if isinstance(hp, (int, float)) and isinstance(full_hp, (int, float)) and hp < full_hp * 0.9:
        wanted.append(("Restore Health", emergency_potion(source, catalog)))
    if isinstance(mp, (int, float)) and isinstance(full_mp, (int, float)) and mp < full_mp / 2:
        wanted.append(("Restore Magicka", emergency_potion(source, catalog, effect="Restore Magicka")))
    options = menu.get("options") or []
    out = []
    for effect, potion in wanted:
        if not potion:
            continue
        name = potion["name"].casefold()
        row = next((o for o in options if str(o.get("label", "")).casefold() == name), None)
        if row is not None:
            out.append({"potion": potion["name"], "effect": effect, "choose_option": row["i"],
                        "how": "menu_select this option to drink it."})
            continue
        scroll = next((o for o in options if o.get("label") == "Scroll down"
                       and name in str(o.get("detail", "")).casefold()), None)
        tab = next((o for o in options if o.get("label") == "Alchemy tab"), None)
        if scroll is not None:
            out.append({"potion": potion["name"], "effect": effect, "choose_option": scroll["i"],
                        "how": "It is further down this list: menu_select Scroll down, then pick it. "
                               "Do not close the inventory."})
        elif tab is not None:
            out.append({"potion": potion["name"], "effect": effect, "choose_option": tab["i"],
                        "how": "menu_select the Alchemy tab, then pick it."})
    if out:
        menu["drink_now"] = out


def advise_injury(
    view: dict, source: dict, catalog: Any, target_hp: float, heal_cost: float | None = None,
) -> None:
    if view["hp"] <= 0:
        return
    injury = view["injury"]
    if view["hp"] <= target_hp / 2 and (
        view.get("mode") == "game" or (view.get("menu") or {}).get("kind") == "inventory"
    ):
        injury.update(potion_advice(source, catalog))
    if view.get("mode") != "game":
        return
    mp, full = view.get("mp"), source.get("max_mp")
    if (
        injury.get("in_danger")
        and isinstance(mp, (int, float))
        and isinstance(full, (int, float))
        and full > 0 and 0 <= mp <= full / 2
        and (potion := emergency_potion(source, catalog, effect="Restore Magicka"))
    ):
        injury["magicka_potion"] = potion
        if isinstance(heal_cost, (int, float)) and mp < heal_cost:
            # AI-302: Haiku v17ca died to two bandits at 0.4 magicka, its heal unaffordable, with
            # two Weak Potions of Sorcery unused. "Consider using it" did not connect the two.
            potion["then"] = (
                f"Your heal costs {heal_cost:.0f} magicka and you have {mp:.0f}: it cannot be cast. Drink "
                f"{potion['name']} now: open inventory and follow menu.drink_now, then heal."
            )


_QUERY_FILLER = {"a", "an", "and", "any", "my", "of", "or", "the"}
# The game's Alchemy tab holds apparatus, ingredients and potions.
_KIND_WORDS = {
    "apparatus": "alchemy apparatus tool", "ingredient": "alchemy", "potion": "alchemy",
    "alchemy": "potion",
}


def _words(text: str) -> set[str]:
    """Casefolded words with a plural s removed, so "Mortar Pestle" finds "Mortar & Pestle"."""
    words = re.findall(r"[a-z0-9]+", text.casefold())
    return {w[:-1] if len(w) > 3 and w.endswith("s") else w for w in words}


def _matches(query: str, row: dict[str, Any], *, any_word: bool = False) -> bool:
    terms = [row["id"], row["name"], row.get("kind", ""), row.get("skill", "")]
    terms.append(_KIND_WORDS.get(row.get("kind", ""), ""))
    if "major" in row:
        terms.append("major" if row["major"] else "minor")
    for effect in row.get("effects", []):
        terms.extend([effect["effect"], effect["range"]])
        if row.get("kind") == "scroll":
            terms.append(effect["effect"] + " scroll")
    text = " ".join(terms).casefold()
    if query in text:
        return True
    words = _words(query) - _QUERY_FILLER
    have = _words(text)
    return bool(words) and (any if any_word else all)(w in have for w in words)


def free_remedies(source: dict[str, Any], catalog: Any) -> dict[str, Any]:
    """Healing the player can get without spending: a known self heal spell or a carried mortar."""
    found: dict[str, Any] = {}
    if not catalog:
        return found
    if source.get("spells_complete") is True and isinstance(source.get("spells"), list):
        for row in source["spells"]:
            fid = P.fmt_id(P.parse_hex_id(row.get("id")))
            info = catalog.describe(fid) if fid else {}
            if info.get("kind") == "spell" and info.get("name") and care.restores_health(info.get("effects")):
                found["heal_spell"] = info["name"]
                break
    if _mortar_held(source, catalog):
        found["mortar"] = True
    return found


_SMALL_WORDS = frozenset(("a", "an", "the", "of", "her", "his", "their", "one"))


@lru_cache(maxsize=8192)
def _name_words(name: str) -> frozenset[str]:
    return frozenset(_words(name) - _SMALL_WORDS)


def lacks(session: Any, what: str) -> bool:
    """She does not carry this thing. False also where that is not known: the list is not whole, or nothing in
    the game is called that."""
    want, held = _name_words(what), session.cur.get("possessions") or {}
    if not want or held.get("items_complete") is not True:
        return False
    known = {_name_words(name) for name in getattr(session, "goods_names", None) or ()}
    if not any(want <= name for name in known):
        return False
    for item in held.get("items") or ():
        name = _name_words(session.name_of(None, P.fmt_id(P.parse_hex_id(item.get("id")))) or "")
        if name and item.get("count") != 0 and (want <= name or want not in known and name <= want):
            return False
    return True


def item_count(source: dict, base: int) -> int | None:
    if not isinstance(source.get("items"), list):
        return None
    count = sum(
        i["count"] for i in source["items"] if P.parse_hex_id(i.get("id")) == base
        and type(i.get("count")) is int and i["count"] > 0
    )
    return count if source.get("items_complete") is True or count else None


JOURNEYMAN = 50  # "Only a journeyman armorer or higher may repair magic items."


def hammers_mend(session: Any, enchanted: Any) -> bool:
    """Whether her hammers take such a piece. batch1_good went through a gate with an enchanted helmet at 0
    percent and Armorer 91: "a smith does, for gold" was all it was told (AI-868)."""
    rank = ((getattr(session, "saved_stats", None) or {}).get("skills") or {}).get("Armorer")
    return not enchanted or type(rank) is int and rank >= JOURNEYMAN


def maintenance(saved: dict, training, inventory: dict, session: Any = None) -> dict:
    """Match the last save to what is still worn. The live Repair menu is authoritative."""
    items = inventory.get("items")
    if not saved or inventory.get("items_complete") is not True or not isinstance(items, list):
        return {}
    gear = getattr(training, "durability", {})
    counts = Counter(item.get("id") for item in items)
    worn = []
    for item in items:
        key = item.get("id")
        if (
            key not in saved or key not in gear or counts[key] != 1 or item.get("equipped") is not True
            or type(item.get("count")) is not int or item["count"] < 1
        ):
            continue
        kind, name, maximum, enchanted = gear[key]
        if P.FORM_TYPES.get(item.get("ft")) == kind and 0 <= saved[key] < maximum:
            worn.append(dict(name=name, condition_pct=int(100 * saved[key] / maximum), enchanted=enchanted))
    if not worn:
        return {}
    worn.sort(key=lambda item: item["condition_pct"])
    hammers = item_count(inventory, 0xC)
    return {
        "worn_at_save": worn[:3], "repair_hammers": hammers,
        "check": (
            "Inventory, Miscellaneous, Repair Hammer. Check live condition and eligible items for Armorer."
            if hammers else "Check a repair service or look for a Repair Hammer for personal repairs."
        ) + (" Hammers do not mend an enchanted piece: a smith does, for gold." if any(
            not hammers_mend(session, item["enchanted"]) for item in worn[:3]) else ""),
    }


def repair_attempt(rec: dict) -> bool:
    """A click can spend a hammer without changing the rank, or repair gear without losing a hammer."""
    action = rec.get("action") or {}
    menu = (rec.get("model_obs") or {}).get("menu") or {}
    if (
        action.get("type") != "menu_select" or menu.get("kind") != "item_selection"
        or "repair_service" in menu or type(menu.get("repair_hammers")) is not int
        or ((rec.get("result") or {}).get("go_to") or {}).get("outcome") != "clicked"
    ):
        return False
    return any(
        row.get("i") == action.get("option")
        and type(value := (row.get("stats") or {}).get("condition")) is int and 0 <= value < 100
        for row in menu.get("options", [])
    )


def gold_count(source: dict) -> int | None:
    return item_count(source, 0xF)


def repair_options(session: Any, source: dict) -> dict:
    """Pair confirmed wear with a prior unit quote, never a claim of live stock or repair success."""
    if getattr(session, "_progress_event", None):
        return {}
    result = maintenance(
        getattr(session, "saved_wear", {}), getattr(session, "training", None), source, session)
    prices = getattr(getattr(session, "progress", None), "affordable_quote", None)
    if (
        not result or result["repair_hammers"] != 0 or not prices
        or not any(hammers_mend(session, row["enchanted"]) for row in result["worn_at_save"])
        or (gold := gold_count(source)) is None
    ):
        return result
    if quote := prices(
        "Repair Hammer", "Misc", gold, getattr(session, "world", None), session.cur.get("cell_id")
    ):
        result["previous_offer"] = dict(quote, gold_after_one=gold - quote["gold_each"])
        result["check"] = (
            "Earlier unit quote. Verify stock and price. For part of a stack use set_quantity, "
            "then check the total. A hammer can break."
        )
    return result


def _supplies(session: Any, source: dict) -> dict:
    """Report confirmed remedy counts and current funds. Leave resupply choices to the driver."""
    if not isinstance(source.get("items"), list):
        return {"outcome": "unavailable", "fallback": "Check the inventory menu."}
    counts = {resource: {"instant": 0, "over_time": 0} for resource in ("health", "magicka")}
    unresolved = 0
    complete = source.get("items_complete") is True
    for item in source["items"]:
        n = item.get("count")
        if type(n) is not int or n <= 0:
            continue
        if item.get("ft") != 40:
            continue
        info = session.magic.describe(item.get("id")) if session.magic else {}
        effects = info.get("effects")
        if not effects:
            unresolved += n
            continue
        if info.get("kind") == "potion" and len(effects) == 1:
            for resource in counts:
                if care.self_restoration(effects, "Restore " + resource.title()):
                    duration = effects[0].get("duration")
                    if type(duration) is int and duration >= 0:
                        counts[resource]["over_time" if duration else "instant"] += n
                    else:
                        unresolved += n
    result = dict(
        outcome="read", complete=complete, gold=gold_count(source),
        known_self_potions=counts, unresolved_bottles=unresolved,
    )
    if (hammers := item_count(source, 0xC)) is not None:
        result["repair_hammers"] = hammers
    training = getattr(session, "training", None)
    if wear := maintenance(getattr(session, "saved_wear", {}), training, source, session):
        result["worn_at_save"] = wear["worn_at_save"]
    if training and (profile := training.profile(session.saved_stats)):
        result.update(profile, alchemy_major="Alchemy" in profile["major_skills"])
    return result


def _ingredient_counts(source: dict) -> dict[str, int]:
    counts = {}
    for item in source.get("items") or []:
        count = item.get("count")
        if item.get("ft") == 25 and type(count) is int and count > 0:
            fid = P.fmt_id(P.parse_hex_id(item.get("id")))
            if fid:
                counts[fid] = counts.get(fid, 0) + count
    return counts


def carried_pairs(ingredients: dict, counts: dict[str, int], slots: int, limit: int = 4) -> list[dict]:
    """Pairs in the pack that share an effect visible at this rank, with no shared harmful effect."""
    def identity(effect: dict) -> tuple:
        # Restore Attribute is one effect code for several distinct attributes.
        # Agility and Personality are NOT a shared effect (the game greys out
        # Create for Fly Amanita Cap + Lavender Sprig). Include the target.
        return (effect["code"], effect.get("skill"), effect.get("attribute"))

    def label(effect: dict) -> str:
        target = effect.get("skill") or effect.get("attribute")
        return f"{effect['effect']} {target}" if target else effect["effect"]

    known = {}
    for fid in counts:
        if item := ingredients.get(fid):
            name, effects, _ = item
            known[fid] = (name, {identity(e): e for e in effects[:slots]})
    pairs = []
    for (_, (a, ea)), (_, (b, eb)) in combinations(sorted(known.items()), 2):
        shared = ea.keys() & eb.keys()
        if a.casefold() == b.casefold() or not shared:
            continue
        if any(ea[k]["hostile"] or ea[k]["detrimental"] for k in shared):
            continue
        pairs.append({"ingredients": [a, b], "effects": sorted(label(ea[k]) for k in shared)})
    # Restoratives first, then alphabetical for a stable answer.
    pairs.sort(key=lambda p: (not any(e.startswith("Restore") for e in p["effects"]), p["ingredients"]))
    return pairs[:limit]


def _with_counts(session: Any, source: dict, ingredients: dict, counts: dict[str, int], slots: int
                 ) -> list[dict]:
    """The pairs with how many she has of each, those that `brew` takes first. batch1_neutral_047 read four
    pairs for Restore Health, and `brew` found nothing to do: she had four to seven of each (AI-845)."""
    from vibqa.play import preparation  # it imports this module

    held = Counter()
    for fid, n in counts.items():
        if fid in ingredients:
            held[ingredients[fid][0]] += n
    ready = [p["ingredients"] for _, p in preparation._batches(session, source)]
    rows = [{**p, "carried": [held[n] for n in p["ingredients"]], "brew_takes_it": p["ingredients"] in ready}
            for p in carried_pairs(ingredients, counts, slots, limit=10**6)]
    return sorted(rows, key=lambda p: not p["brew_takes_it"])[:4]


def _nearby_plants(session, obs: dict) -> dict[str, dict]:
    """Bind a loaded plant to its base record. Presence alone cannot establish yield or ownership."""
    plants = {}
    harvests = getattr(session.magic, "harvests", {})
    attempted = getattr(getattr(session, "progress", None), "plants", ())
    for obj in P.nearby_raw(obs):
        if obj["type"] != "FLOR" or obj["base"] not in harvests or obj["destroyed"]:
            continue
        fid, name = harvests[obj["base"]]
        distance = round(math.dist(obs["pos"], obj["pos"]))
        old = plants.get(fid, {})
        tries = attempted.count(obj["ref"])
        if not old or (bool(tries), distance) < (bool(old.get("recent_attempts")), old["distance"]):
            plants[fid] = {"ref": obj["ref"], "name": name, "distance": distance}
            if tries:
                plants[fid]["recent_attempts"] = tries
    return plants


def _stocked_effects(source: dict, catalog: Any) -> set[str]:
    """One full bar in known instant reserves is enough to retire a passive recipe suggestion."""
    stocked = set()
    reserves = {"REHE": 0, "RESP": 0}
    for item in source.get("items", []):
        count = item.get("count")
        if item.get("ft") != 40 or type(count) is not int or count < 1:
            continue
        info = catalog.describe(item.get("id"))
        effects = info.get("effects") or []
        if info.get("kind") != "potion" or len(effects) != 1 or effects[0].get("duration") != 0:
            continue
        for code, resource in (("REHE", "Health"), ("RESP", "Magicka")):
            if care.self_restoration(effects, "Restore " + resource):
                reserves[code] += count * effects[0]["magnitude"]
    for code, key in (("REHE", "max_hp"), ("RESP", "max_mp")):
        capacity = source.get(key)
        if type(capacity) in (float, int) and 0 < capacity <= reserves[code]:
            stocked.add(code)
    return stocked


def _mortar_held(source: dict, catalog: Any) -> bool:
    mortars = getattr(catalog, "mortars", set())
    return any(
        item.get("ft") == 19 and type(item.get("count")) is int and item["count"] > 0
        and P.fmt_id(P.parse_hex_id(item.get("id"))) in mortars
        for item in source.get("items") or []
    )


def field_recipe(session, obs: dict) -> dict | None:
    """One possible restorative, with two distinct ingredients in the pack or within a cell width."""
    source = obs.get("possessions") or {}
    rank = session.saved_stats.get("skills", {}).get("Alchemy")
    if type(rank) is not int or not 0 <= rank < 100 or not _mortar_held(source, session.magic):
        return None
    distances = {
        fid: row["distance"] for fid, row in _nearby_plants(session, obs).items()
        if row["distance"] <= 4096 and not row.get("recent_attempts")
    }
    distances.update(dict.fromkeys(_ingredient_counts(source), 0))
    candidates = []
    for fid in sorted(distances, key=distances.get):
        if item := session.magic.ingredients.get(fid):
            name, effects, _ = item
            known = {e["code"]: e for e in effects[:1 + rank // 25]}
            candidates.append((name, known))
    stocked = _stocked_effects(source, session.magic)
    for code in ("REHE", "RESP", "REFA"):
        if code in stocked:
            continue
        for (first, a), (second, b) in combinations(candidates, 2):
            if first == second or code not in a or code not in b:
                continue
            if any(a[k]["hostile"] or a[k]["detrimental"] for k in a.keys() & b.keys()):
                continue
            return {"effect": a[code]["effect"], "possible_ingredients": [first, second]}
    return None


def _recipe_sources(candidates: list[tuple[dict, dict]], effect: str, has_mortar: bool) -> dict:
    """Match two distinct, rank-visible ingredients and prefer grounded sources."""
    def local_plant(row: dict) -> bool:
        plant = row.get("possible_harvest")
        return bool(plant and not plant.get("recent_attempts"))

    def wild(row: dict) -> bool:
        # A wild plant counts only when the nearest mapped one is a short walk, or distance is unknown.
        return bool(row.get("harvest_from")) and row.get("nearest_plant_walk", 0) <= REACHABLE_PLANT_WALK

    def free(row: dict) -> bool:
        return bool(row["count"] or local_plant(row) or wild(row))

    def has_source(row: dict) -> bool:
        """Observed: carried, a plant seen nearby or a past shop listing (a wild species is not observed)."""
        return bool(row["count"] or local_plant(row) or row.get("past_merchant_listing"))

    best = min(
        (
            (a, b) for (a, effects_a), (b, effects_b) in combinations(candidates, 2)
            if a["name"].casefold() != b["name"].casefold()
            and not any(
                effects[k]["hostile"] or effects[k]["detrimental"]
                for k in effects_a.keys() & effects_b.keys() for effects in (effects_a, effects_b)
            )
        ),
        key=lambda pair: (
            sum(not (free(row) or has_source(row)) for row in pair),
            sum(not free(row) for row in pair),
            sum(not has_source(row) for row in pair),
            sum(not row["count"] for row in pair),
            sum(not row["count"] and not local_plant(row) for row in pair),
        ),
        default=None,
    )
    if best is None:
        return {"effect": effect, "status": "no_known_pair"}
    recipe = {
        "effect": effect,
        "mortar_held": has_mortar,
        "missing_distinct_ingredients": sum(not row["count"] for row in best),
        "without_observed_source": sum(not has_source(row) for row in best),
        "ingredients": [
            {key: row[key] for key in (
                "name", "count", "possible_harvest", "harvest_from", "nearest_plant_walk",
                "past_merchant_listing",
            ) if key in row}
            for row in best
        ],
    }
    missing = [row for row in best if not row["count"] and not local_plant(row)]
    if plants := [row["harvest_from"][0] for row in missing if wild(row)]:
        recipe["gather"] = (
            f"Free source: survey \"{plants[0]}\" to find one nearby, go_to it and activate to harvest. "
            "A plant can yield nothing; try another. Buy only if no plant is reachable."
        )
    if any(not wild(row) for row in missing):
        recipe["out_of_reach"] = (
            "No reachable free source for every ingredient of this effect here. Don't make a long trip "
            "or a purchase just for this. A known heal spell already covers healing between fights. "
            "Brew whatever pair your carried or nearby ingredients allow for Alchemy practice instead."
        )
    return recipe


def _alchemy(session, source: dict, action: dict) -> dict:
    """Match ingredient effects known at the last saved rank. Brewing still needs the game UI."""
    from vibqa.play import preparation  # it imports this module

    ingredients = getattr(session.magic, "ingredients", None)
    if not ingredients:
        return {"outcome": "unavailable"}
    rank = ((session.saved_stats or {}).get("skills") or {}).get("Alchemy")
    if type(rank) is not int or rank < 0:
        rank = None
    slots = min(4, 1 + (rank or 0) // 25)
    complete = source.get("items_complete") is True and isinstance(source.get("items"), list)
    counts = _ingredient_counts(source)
    local = _nearby_plants(session, session.cur)
    term = action.get("query", "").strip().casefold()
    page = action.get("page", 1)
    # onward_try_012 asked in whole sentences for Aloe Vera and Lady's Mantle for Restore Health, twice, and
    # nothing matched.
    labels = {n.strip().casefold() for name, effects, plants in ingredients.values()
              for n in (name, *plants, *(e["effect"] for e in effects)) if n.strip()}
    asked, named = action.get("query", "").strip(), []
    if term and not any(term in label for label in labels):
        named = sorted((n for n in labels if n in term), key=len, reverse=True)
        effect = next((e["effect"] for n in named for _, effects, _ in ingredients.values() for e in effects
                       if e["effect"].casefold() == n), None)
        if effect:
            asked, term, named = effect, effect.casefold(), []
    plan_pair = complete and rank is not None and rank < 100 and term and page == 1
    names = Counter(name.strip().casefold() for name, _, _ in ingredients.values())
    history = getattr(getattr(session, "progress", None), "past_ingredient_listings", None)
    listings = history({name for name, count in names.items() if count == 1}) if history and term else {}
    matches = []
    candidates = []
    for fid, (name, effects, plants) in ingredients.items():
        known = []
        for effect in effects[:slots]:
            label = effect["effect"]
            if target := effect.get("skill") or effect.get("attribute"):
                label += " " + target
            known.append(label)
        if term and not any(term in value.casefold() or value.casefold() in named
                            for value in [name, *known, *plants]):
            continue
        row = dict(name=name, effects=known, count=counts.get(fid, 0 if complete else None))
        if plants:
            row["harvest_from"] = plants[:2]
        if fid in local:
            row["possible_harvest"] = local[fid]
        if listing := listings.get(name.strip().casefold()):
            row["past_merchant_listing"] = listing
        if (
            plan_pair
            and any(
                e["effect"].casefold() == term and not (e["hostile"] or e["detrimental"])
                for e in effects[:slots]
            )
        ):
            candidates.append((row, {e["code"]: e for e in effects[:slots]}))
        matches.append(row)
    matches.sort(key=lambda r: (
        not r["count"], r.get("possible_harvest", {}).get("distance", math.inf),
        "harvest_from" not in r, "past_merchant_listing" not in r, r["name"],
    ))
    start = (page - 1) * _PAGE_SIZE
    result = dict(
        outcome="read", saved_alchemy=rank, inventory_complete=complete, page=page,
        matches=len(matches), more=len(matches) > start + _PAGE_SIZE, rows=matches[start:start + _PAGE_SIZE],
    )
    if complete and rank is not None and page == 1:
        # Answers "what can I brew right now" without trial and error in the alchemy menu.
        pairs = _with_counts(session, source, ingredients, counts, slots)
        result["carried_pairs"] = pairs or "No two carried ingredients share an effect you know yet."
        if pairs and not all(p["brew_takes_it"] for p in pairs):
            result["a_batch_takes"] = f"{preparation.batch_size(session)} of each"
    if term and page == 1 and not candidates and 0 < len(matches) <= 2 and (
            grounds := _gathering_grounds(session, ingredients, term, slots, only=term)):
        result["grows"] = grounds
        result["hint"] = "Use gather with its name as query: it goes to the nearest of these and picks them."
    if candidates:
        for row, _ in candidates:
            if not row["count"] and "possible_harvest" not in row and row.get("harvest_from"):
                walk = _nearest_plant_walk(session, row["harvest_from"][0])
                if walk is not None:
                    row["nearest_plant_walk"] = walk
        result["recipe"] = _recipe_sources(
            candidates, asked, _mortar_held(source, session.magic),
        )
        recipe = result["recipe"]
        if recipe.get("missing_distinct_ingredients") or recipe.get("status") == "no_known_pair":
            new = sorted(
                name for name, effects, _ in ingredients.values()
                if _gives(effects, term, slots + 1) and not _gives(effects, term, slots)
            ) if slots < 4 else []
            if new and (later := _gathering_grounds(session, ingredients, term, slots + 1)):
                if new := [n for n in new if any(n in row["plants"] for row in later)]:
                    # DeepSeek v15bh (`20261218_201509_ee1c`, Alchemy 16) saw only Lady's Mantle and
                    # Cairn Bolete for Restore Health and called Aloe Vera "not a healing ingredient".
                    recipe["next_rank_unlocks"] = {
                        "at_alchemy": 25 * slots, "also_count": new, "gathering_grounds": later,
                        "hint": f"At Alchemy {25 * slots} you see one more effect per ingredient, and "
                                f"{', '.join(new)} also give {asked}. Brewing trains "
                                "Alchemy toward that rank: stock 10 of each ingredient of a pair, then "
                                "brew the batch.",
                    }
            if grounds := _gathering_grounds(session, ingredients, term, slots):
                recipe["gathering_grounds"] = grounds
                if term == "restore health":
                    recipe.pop("out_of_reach", None)
                    recipe["gather_trip"] = (
                        "Healing potions are what keep you alive in Oblivion gates and dungeons, so a "
                        "gathering trip is worth it. Use gather: it goes to the nearest of these areas, by "
                        "the map if that is far, and picks what grows there. Plants picked bare regrow later."
                    )
    return result


def _gives(effects: list, term: str, slots: int) -> bool:
    return any(
        e["effect"].casefold() == term and not (e["hostile"] or e["detrimental"]) for e in effects[:slots]
    )


def _named(term: str, names: list[str]) -> bool:
    """Whether one of these is what she means, by the plant or by what it yields."""
    return any(term in name.casefold() or name.casefold() in term for name in names if name)


def _gathering_grounds(session: Any, ingredients: dict, term: str, slots: int, *, only: str | None = None,
                       skip: list = (), among: Collection[str] = ()) -> list[dict]:
    """Where in the world the plants for this effect grow thickest (AI-274), or those of `only`, or for the
    ingredients `among`. With a batch of one ingredient in her pack any other will do: life_01_016 carried 22
    Cairn Bolete Caps."""
    from vibqa.play import preparation, world_map  # they import this module

    world, cur = getattr(session, "world", None), session.cur or {}
    if not hasattr(world, "plant_grounds") or not cur.get("cell_id") or not cur.get("pos"):
        return []
    fits = {fid: name for fid, (name, effects, plants) in ingredients.items()
            if (_named(only, [name, *plants]) if only else name in among if among
                else _gives(effects, term, slots))}
    counts = _ingredient_counts(cur.get("possessions") or {})
    held = set() if only or among else {
        fid for fid in fits if counts.get(fid, 0) >= preparation.batch_size(session)}
    wanted = {plant: name for fid, name in fits.items() if fid not in held for plant in ingredients[fid][2]}
    return world.plant_grounds(
        wanted, cur["cell_id"], cur["pos"], kinds=1 if only or among or held else 2, skip=skip,
        picked={P.fmt_id(P.parse_hex_id(ref)) for ref in getattr(session, "gathered_plants", None) or ()},
        stops=world_map.stops_here(session) or ())


# About six exterior cells. Farther plants are a journey, not a free errand.
REACHABLE_PLANT_WALK = 24000


def _nearest_plant_walk(session: Any, plant: str) -> int | None:
    """Estimated walk to the closest mapped plant of this kind, cached per cell. None if unknown."""
    if not getattr(session, "world", None):
        return None
    cache = getattr(session, "_plant_walks", None)
    if cache is None:
        cache = {}
        try:
            session._plant_walks = cache
        except AttributeError:
            pass
    key = (session.cur.get("cell_id"), plant.casefold())
    if key not in cache:
        from vibqa.play import vision

        walks = [
            hit["estimated_walk"] for hit in vision.survey(session, plant)
            if hit.get("type") == "FLOR" and str(hit.get("name", "")).casefold() == plant.casefold()
            and isinstance(hit.get("estimated_walk"), (int, float))
        ]
        cache[key] = round(min(walks)) if walks else None
    return cache[key]


def _spent_scrolls(session: Any, source: dict, term: str, category: str | None) -> list[dict]:
    """Recall branch-local debit evidence only when a complete current sample confirms absence."""
    if source.get("items_complete") is not True or not isinstance(source.get("items"), list):
        return []
    present = set()
    for row in source["items"]:
        if not isinstance(row, dict):
            return []
        fid = P.fmt_id(P.parse_hex_id(row.get("id")))
        count = row.get("count")
        if not fid or type(count) is not int or count < 0:
            return []
        if count:
            present.add(fid)
    catalog = getattr(session, "magic", None)
    if not catalog:
        return []
    found = []
    for debit in reversed(getattr(getattr(session, "progress", None), "consumable_debits", {}).values()):
        fid = debit["id"]
        info = catalog.describe(fid)
        if fid in present or info.get("kind") != "scroll" or not info.get("name"):
            continue
        row = {"id": fid, **info}
        if not (row["kind"] == category if category else _matches(term, row)):
            continue
        found.append({
            **debit, "name": info["name"],
            "check": "A prior cast spent a scroll. None remain in this complete inventory sample. "
                     "Hit and effect unconfirmed. New supplies may be acquired.",
        })
        if len(found) == 3:
            break
    return found


def query(session: Any, action: dict[str, Any]) -> dict[str, Any]:
    """An absent or partial sample must never be interpreted as an empty inventory."""
    obs = session.cur
    source = obs.get("possessions") or {}
    topic = action["topic"]
    if topic == "supplies":
        reply = _supplies(session, source)
        history = getattr(getattr(session, "progress", None), "past_prices", None)
        if history and (prices := history(action.get("query", ""))):
            reply["past_prices"] = prices
        return reply
    if topic == "alchemy":
        return _alchemy(session, source, action)
    if topic == "body":
        stats = {key: obs[key] for key in ("hp", "mp", "fatigue", "body") if key in obs}
        for key in ("carry_weight", "carry_capacity", "max_hp", "max_mp"):
            if key in source:
                stats[key] = source[key]
        return {"outcome": "read" if stats else "unavailable", **stats}
    if not source:
        return {"outcome": "unavailable", "fallback": "Check the inventory or magic menu."}
    rows = []
    complete = True
    term = action.get("query", "").strip().casefold()
    category = _INVENTORY_CATEGORIES.get(term) if topic == "inventory" else None
    if topic == "effects":
        if not source.get("effects_valid"):
            return {"outcome": "unavailable", "fallback": "Check the Active effects tab."}
        complete = source.get("effects_complete") is True
        for effect in source.get("effects", []):
            if not effect.get("active") or effect.get("state") not in ("timed", "ongoing"):
                continue
            row = dict(effect)
            code = row["code"]
            row["name"] = session.magic.effect_name(code) if session.magic else code
            fid = row.get("spell_id")
            if fid and session.magic and (spell := session.magic.describe(fid)):
                row["source"] = spell["name"]
            elif item := row.get("source_id"):
                row["source"] = session.name_of(None, item) or item
            if term in " ".join([code, row["name"], row.get("source", ""), row["state"]]).casefold():
                rows.append(row)
    partial: list[dict] = []
    for spells in () if topic == "effects" else (False, True):
        if topic != "equipment" and spells != (topic == "spells"):
            continue
        key = "spells" if spells else "items"
        complete &= key in source and source.get(key + "_complete", source.get("complete")) is True
        for row in _rows(session, source, spells):
            if topic == "equipment" and row.get("selected" if spells else "equipped") is None:
                complete = False
            if topic == "equipment" and not (row.get("equipped") or row.get("selected")):
                continue
            matches = row.get("kind") == category if category else _matches(term, row)
            if matches:
                rows.append(row)
            elif not category and _matches(term, row, any_word=True):
                partial.append(row)
    # A multi-word query rarely names one row. Show rows matching any word rather than "nothing carried".
    loose = not rows and bool(partial)
    if loose:
        rows = partial
    page = action.get("page", 1)
    start = (page - 1) * _PAGE_SIZE
    reply = {
        "outcome": "read",
        "complete": complete,
        "page": page,
        "matches": len(rows),
        "more": len(rows) > start + _PAGE_SIZE,
        "rows": rows[start : start + _PAGE_SIZE],
    }
    if loose:
        reply["partial_match"] = "No row matched every word. These rows match at least one word."
    if topic == "inventory" and (spent := _spent_scrolls(session, source, term, category)):
        reply["spent_consumables"] = spent
    if topic == "equipment" and page == 1 and (wear := repair_options(session, source)):
        reply["maintenance"] = wear
    return reply
