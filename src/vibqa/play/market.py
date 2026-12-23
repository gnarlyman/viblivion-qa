"""What this character will never use, and selling all of it in one action (AI-364).

The user's rule: loot by need, and sell what will never be used. Shara carried 41 arrows without a bow,
22 rat meat, clothes and spare light armor from the first day."""

from __future__ import annotations

import re
from typing import Any

from vibqa.play import apparel, commerce, loot, preparation
from vibqa.play import protocol as P

CLICKS = 160
TRIES = 2  # a row at the edge of the list may not take the first click
TABS = ("weapons tab", "armor and clothing tab", "alchemy tab", "miscellaneous tab")
WORTH_A_TRIP = 40.0  # gold
WEIGHT_A_TRIP = 30.0
QUEST_THINGS = {"000250A0"}  # the Amulet of Kings cannot leave the pack
WORTH_STORING = 10.0  # weight of spare gear that makes a visit to the storage worth it
_KEPT_POTIONS = ("Restore Health", "Restore Magicka", "Cure Disease", "Cure Paralysis", "Cure Poison")


def _best(rows: list[tuple[float, str]]) -> str | None:
    return max(rows)[1] if rows else None


# Magic arrows have names of their own ("Arrow of Harm"), and the price list leaves ammunition out.
PLAIN_ARROW = re.compile(r"^(iron|steel|silver|dwarven|elven|glass|ebony|daedric) arrow$", re.IGNORECASE)


def kept(session: Any) -> set[str]:
    """Item IDs never sold or stored: the best and the practice weapon of each skill, and the best piece of
    each weight class for each slot."""
    gear: apparel.Catalog | None = getattr(session, "apparel", None)
    if gear is None:
        return set()
    items = [(P.fmt_id(P.parse_hex_id(i.get("id"))) or "", i)
             for i in (session.cur.get("possessions") or {}).get("items") or ()]
    # The weakest of each kind stays too: more blows a foe means more practice (chores.ready_weapon).
    keep = {_best([(-w.rating, f) for f, _ in items if (w := gear.weapons.get(f)) and not w.two_handed
                   and w.skill == skill]) for skill in ("Blade", "Blunt")}
    keep |= {_best([(w.rating, f) for f, _ in items if (w := gear.weapons.get(f)) and not w.two_handed
                   and w.skill == skill]) for skill in ("Blade", "Blunt")}
    # The best piece of each weight for each slot stays. One of them is off at any time: light ones are worn
    # while Strength is trained, and the heavy ones go back on after (chores.ready_armor).
    outfit: dict[tuple[int, bool], tuple[float, str]] = {}
    for fid, _ in items:
        if (piece := gear.by_id.get(fid)) and piece.base:
            key = piece.mask, piece.heavy
            outfit[key] = max(outfit.get(key, (0.0, "")), (piece.base, fid))
    keep |= {fid for _, fid in outfit.values()}
    return {f for f in keep if f}


def spare(session: Any) -> list[tuple[float, str]]:
    """(weight, name) of gear carried but not worn or kept, heaviest first: what storing would free."""
    gear: apparel.Catalog | None = getattr(session, "apparel", None)
    if gear is None:
        return []
    keep, out = kept(session), []
    for item in (session.cur.get("possessions") or {}).get("items") or ():
        fid = P.fmt_id(P.parse_hex_id(item.get("id"))) or ""
        piece = gear.weapons.get(fid) or gear.by_id.get(fid)
        if piece and not item.get("equipped") and fid not in keep | QUEST_THINGS and (
                type(item.get("count")) is int):
            out.append((round(piece.weight * item["count"], 1), piece.name))
    return sorted(out, reverse=True)


def unused(session: Any) -> dict[str, dict[str, Any]]:
    """Name to {why, count, value, weight} for carried things this build never uses. Nothing worn, enchanted,
    scripted or unknown is listed."""
    source = session.cur.get("possessions") or {}
    if source.get("items_complete") is not True or not getattr(session, "apparel", None):
        return {}
    gear: apparel.Catalog = session.apparel
    prices = getattr(session, "commerce", None) or {}
    magic = session.magic
    useful = preparation.useful_ingredients(session)
    items = [(P.fmt_id(P.parse_hex_id(i.get("id"))) or "", i) for i in source.get("items") or ()]
    keep = kept(session)
    worn: dict[int, float] = {}
    for fid, item in items:
        if item.get("equipped") and (piece := gear.by_id.get(fid)) and piece.base:
            worn[piece.mask] = max(piece.base, worn.get(piece.mask, 0.0))
    covered = 0
    for mask in worn:
        covered |= mask
    out: dict[str, dict[str, Any]] = {}
    taken = {session.name_of(None, f) for f, i in items if i.get("equipped")}
    for fid, item in items:
        name, kind, count = session.name_of(None, fid), P.FORM_TYPES.get(item.get("ft")), item.get("count")
        if not name or item.get("equipped") or type(count) is not int or count < 1 or name in taken:
            continue  # a worn thing of the same name could be sold in its place
        price, why = prices.get(fid) or {}, None
        known = gear.weapons.get(fid) or gear.by_id.get(fid)
        if price.get("enchanted") or price.get("scripted") or known and known.enchanted:
            continue
        if kind == "AMMO" and PLAIN_ARROW.search(name):
            why = "no bow"
        elif kind == "WEAP" and price and fid in gear.weapons and fid not in keep:
            why = "a better one is carried"
        elif kind == "ARMO" and fid not in keep and (piece := gear.by_id.get(fid)) and piece.base:
            if piece.mask & covered == piece.mask and (
                    not piece.heavy or piece.base <= worn.get(piece.mask, 0.0)):
                why = "worse than what is worn"
        elif kind == "CLOT" and price:
            why = "clothes"
        elif kind == "MISC" and price:
            why = "goods"
        elif kind == "INGR" and magic and fid in magic.ingredients and name not in useful:
            why = "no use in brewing"
        elif kind == "ALCH" and magic:
            effects = (magic.describe(fid) or {}).get("effects") or []
            if effects and not any(e.get("effect") in _KEPT_POTIONS and not e.get("detrimental")
                                   for e in effects):
                why = "not a potion this build drinks"
        if why:
            buyer = commerce._BUYERS.get({"AMMO": "WEAP"}.get(kind, kind), "general merchant")
            out[name] = {"why": why, "count": count, "buyer": buyer, "value": price.get("base_value") or 0,
                         "weight": price.get("weight") or 0.0}
    return out


def refusals(session: Any) -> dict[str, list[str]]:
    """Merchant to the goods they would not buy. Saved with the storage state."""
    state = getattr(session, "_stash", None)
    return (state if isinstance(state, dict) else session.__dict__).setdefault("refused", {})


def pile(session: Any) -> dict[str, Any] | None:
    """The unused things as one line for the card, once one kind of merchant makes them worth a trip."""
    groups: dict[str, dict[str, dict[str, Any]]] = {}
    for name, row in unused(session).items():
        groups.setdefault(row["buyer"], {})[name] = row
    best = None
    for buyer, rows in groups.items():
        value = sum(r["value"] * r["count"] for r in rows.values())
        weight = sum(r["weight"] * r["count"] for r in rows.values())
        worth = value >= WORTH_A_TRIP or weight >= WEIGHT_A_TRIP
        if worth and (best is None or value > best["base_value"]):
            refused = [m for m, goods in refusals(session).items() if set(rows) <= set(goods)]
            best = {"buyer": buyer, "things": [f"{r['count']} {n}" for n, r in list(rows.items())[:8]],
                    "base_value": round(value), "weight": round(weight),
                    **({"refused_by": refused} if refused else {})}
    return best


def sell(session: Any) -> dict[str, Any]:
    """In a shop's trade menu, sell everything `unused` names that this merchant buys."""
    run = loot._Search(session)
    menu = loot._menu(session)
    if menu.get("kind") != "container" or not menu.get("barter"):
        return {"outcome": "no_shop", "steps": 0, "frames": 0,
                "hint": "Open a merchant's Barter menu first: survey merchant, activate them, pick Barter."}
    rows = unused(session)
    before, gold = loot.belongings_counts(session), menu["barter"].get("your_gold")
    merchant = next(
        (t for t in reversed(menu.get("text") or ()) if not str(t).replace(",", "").isdigit()), "")
    tried: dict[str, int] = {}
    tabs = list(TABS)  # one kind at a time keeps the lists short
    scrolled, outcome = 99, "done"
    for _ in range(CLICKS):
        menu = loot._menu(session)
        kind = menu.get("kind")
        if kind == "quantity":
            ok = _option(menu, "ok")
            if ok is None or run.pick(ok) != "clicked":
                outcome = "stuck"
                break
        elif kind == "message":
            text = " ".join(menu.get("text") or ())
            yes = _option(menu, "yes") if text.startswith("Sell ") and any(n in text for n in tried) else None
            answer = yes if yes is not None else _option(menu, "no", "ok")
            if answer is None or run.pick(answer) != "clicked":
                outcome = "stuck"
                break
        elif kind == "container" and menu.get("barter"):
            if menu.get("showing") != "inventory":
                switch = _option(menu, "show your inventory")
                if switch is None or run.pick(switch) != "clicked":
                    outcome = "stuck"
                    break
                continue
            row = next((o for o in menu["options"] if o.get("label") in rows and scrolled < 99
                        and tried.get(o["label"], 0) < TRIES
                        and not o.get("equipped") and (o.get("category") or o.get("stats"))), None)
            if row is not None:
                tried[row["label"]] = tried.get(row["label"], 0) + 1
                run.pick(row["i"])
                continue
            down = _option(menu, "scroll down")
            if down is not None and scrolled < 12 and run.pick(down) in ("clicked", "scrolled"):
                scrolled += 1
                continue
            tab = next((t for t in iter(lambda: tabs.pop(0) if tabs else None, None)
                        if _option(menu, t) is not None), None)
            if tab is None or run.pick(_option(menu, tab)) not in ("clicked", "scrolled"):
                break
            scrolled = 0
        else:
            outcome = "menu_changed"
            break
    after = loot.belongings_counts(session)
    sold = {session.name_of(None, f) or f: n - after.get(f, 0) for f, n in before.items()
            if after.get(f, 0) < n and f != "0000000F"}
    now = (loot._menu(session).get("barter") or {}).get("your_gold")
    left = [n for n in rows if n not in sold]
    if merchant and outcome == "done":
        refusals(session)[str(merchant)] = left
    return {"outcome": outcome, "steps": run.steps, "frames": run.frames, "sold": sold,
            **({"gold_gained": now - gold} if type(now) is int and type(gold) is int else {}),
            **({"not_bought_here": left[:8]} if left else {})}


def _option(menu: dict[str, Any], *labels: str) -> int | None:
    return next((o["i"] for label in labels for o in menu.get("options") or ()
                 if str(o.get("label", "")).casefold() == label), None)


