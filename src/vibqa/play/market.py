"""What this character will never use, and selling all of it in one action (AI-364).

The user's rule: loot by need, and sell what will never be used. Shara carried 41 arrows without a bow,
22 rat meat, clothes and spare light armor from the first day."""

from __future__ import annotations

import math
import re
from collections import Counter
from typing import Any

from vibqa.play import (
    apparel,
    belongings,
    commerce,
    errands,
    field_repair,
    kit,
    leveling,
    loot,
    made_gear,
    poisons,
    preparation,
    readiness,
    skills,
    staffs,
)
from vibqa.play import protocol as P

CLICKS = 160
TRIES = 2  # a row at the edge of the list may not take the first click
TABS = ("weapons tab", "armor and clothing tab", "alchemy tab", "miscellaneous tab")
ARMOR_TAB, TOOLS_TAB = TABS[1], TABS[3]
WORTH_A_TRIP = 40.0  # gold
WEIGHT_A_TRIP = 30.0
RICH_TRIP = 300.0  # with gold to spare. nat_01_zzz had 929 and spent 22 decisions on five Wolf Pelts
BREW_VALUE, BREW_WEIGHT = 5, 0.5  # a careful guess for a practice potion: the save does not say
QUEST_THINGS = {"000250A0"}  # the Amulet of Kings cannot leave the pack
WORTH_STORING = 10.0  # weight of spare gear that makes a visit to the storage worth it
_KEPT_POTIONS = ("Restore Health", "Restore Magicka", "Cure Disease", "Cure Paralysis", "Cure Poison")


def _best(rows: list[tuple[float, str]]) -> str | None:
    return max(rows)[1] if rows else None


# Magic arrows have names of their own ("Arrow of Harm"), and the price list leaves ammunition out.
PLAIN_ARROW = re.compile(r"^(iron|steel|silver|dwarven|elven|glass|ebony|daedric) arrow$", re.IGNORECASE)


def kept(session: Any) -> set[str]:
    """Item IDs never sold or stored: the best and the practice weapon of each skill, and the best piece of
    each weight class for each slot.

    One of each, and no heavy mace: life_01_035 and onward_try_038 each carried one of 43, worth 40 gold, for
    Blunt practice. With 20 always kept free they had no room for a single thing worth taking (AI-457)."""
    gear: apparel.Catalog | None = getattr(session, "apparel", None)
    if gear is None:
        return set()
    items = [(P.fmt_id(P.parse_hex_id(i.get("id"))) or "", i)
             for i in (session.cur.get("possessions") or {}).get("items") or ()]
    arms = [(w, f) for f, _ in items if (w := gear.weapons.get(f)) and not w.two_handed]
    light = [(w, f) for w, f in arms if w.weight <= loot.PRACTICE_WEIGHT]
    mine = kit.weapon(session)
    other = "Blade" if mine == "Blunt" else "Blunt"
    keep = {_best([(w.rating, f) for w, f in arms if w.skill == mine])}
    # The weakest of each kind stays too: more blows a foe means more practice (chores.ready_weapon).
    keep |= {_best([(sign * w.rating, f) for w, f in light if w.skill == skill])
             for skill, sign in ((mine, -1), (other, -1), (other, 1))}
    # And one for ghosts and wisps, which feel no plain blade (immunity.py).
    keep.add(_best([(w.rating, f) for w, f in arms if w.gets_through]))
    keep |= staffs.useful(session)  # while they have a shot (ranged.py)
    # The best piece of each weight for each slot stays. One of them is off at any time: light ones are worn
    # while Strength is trained, and the heavy ones go back on after (chores.ready_armor).
    outfit: dict[tuple[int, bool], tuple[float, str]] = {}
    for fid, _ in items:
        if (piece := gear.by_id.get(fid)) and piece.base:
            key = piece.mask, piece.heavy
            outfit[key] = max(outfit.get(key, (0.0, "")), (piece.base + made_gear.bonus(session, fid), fid))
    keep |= {fid for _, fid in outfit.values()}
    return {f for f in keep if f}


def _worn(session: Any) -> set[str]:
    """Names of what she wears. A spare one may share its name, and the lists show names."""
    return {session.name_of(None, P.fmt_id(P.parse_hex_id(i.get("id"))))
            for i in (session.cur.get("possessions") or {}).get("items") or () if i.get("equipped")}


def stays(session: Any) -> set[str]:
    """Item IDs the storage does not take. Before Kvatch the gear for training goes there too (`to_pack`), and
    only what she wears stays. onward_try_022 went to its crate for that, and "Keep Steel Mace" ended it."""
    keep = kept(session)
    if packing(session):
        worn = _worn(session)
        keep = {fid for fid in keep if session.name_of(None, fid) in worn}
    return keep


def bound(session: Any) -> set[str]:
    """Quest items: they stay in the pack, and weigh nothing there."""
    return QUEST_THINGS | (getattr(session, "quest_items", None) or set())


def spare(session: Any) -> list[tuple[float, str]]:
    """(weight, name) of gear carried but not worn or kept, heaviest first: what storing would free."""
    return [(weight, name) for weight, name, _, _ in _spare(session)]


def to_store(session: Any) -> list[tuple[float, str, str, int]]:
    """(weight, name, ID, count) of the spare gear that is not for sale, heaviest first. In storage, things to
    sell would need another trip."""
    goods = unused(session)
    return [row for row in _spare(session)
            if row[0] and row[1] not in goods and session.name_of(None, row[2]) not in goods]


def _spare(session: Any) -> list[tuple[float, str, str, int]]:
    gear: apparel.Catalog | None = getattr(session, "apparel", None)
    if gear is None:
        return []
    keep, about, out = kept(session), errands.at_stake(session), []
    for item in (session.cur.get("possessions") or {}).get("items") or ():
        fid = P.fmt_id(P.parse_hex_id(item.get("id"))) or ""
        piece = gear.weapons.get(fid) or gear.by_id.get(fid)
        if piece and not item.get("equipped") and fid not in keep | bound(session) and (
                type(item.get("count")) is int and piece.name not in about):
            out.append((round(piece.weight * item["count"], 1), piece.name, fid, item["count"]))
    return sorted(out, reverse=True)


PACK_ROOM = 104  # spare weight to stop at: Kvatch asks for 100, and she picks things up on the way out
TOOL_WEIGHT, LEAF_WEIGHT = 4.0, 0.1  # the usual alchemy tool and plant


def packing(session: Any) -> bool:
    """Everything for Kvatch is ready but the carry weight, so brewing is over (preparation.view)."""
    return getattr(session, "_packing", False) is True


def to_pack(session: Any) -> dict[str, tuple[str, int]]:
    """Name to (ID, count) of what stays in storage while she is at Kvatch: the alchemy tools and ingredients,
    and when that is not enough the gear for training, and then the potions she brewed and never drinks. Two
    clubs, a mace, two daggers and a light outfit were 45 of the 80 weight onward_try had to lose. life_01_026
    was 1.15 too heavy with 27 such potions in the pack."""
    source = session.cur.get("possessions") or {}
    load, cap = source.get("carry_weight"), source.get("carry_capacity")
    if not packing(session) or source.get("items_complete") is not True or None in (load, cap):
        return {}
    rows, gear = [], getattr(session, "apparel", None)
    never = unused(session)
    brews = Counter(session.name_of(None, P.fmt_id(P.parse_hex_id(i.get("id"))))
                    for i in source.get("items") or () if P.FORM_TYPES.get(i.get("ft")) == "ALCH")
    for item in source.get("items") or ():
        kind, count = P.FORM_TYPES.get(item.get("ft")), item.get("count")
        fid = P.fmt_id(P.parse_hex_id(item.get("id"))) or ""
        if kind in ("APPA", "INGR") and fid not in bound(session) and type(count) is int and count > 0 and (
                name := session.name_of(None, fid)):
            rows.append((2, count * (TOOL_WEIGHT if kind == "APPA" else LEAF_WEIGHT), name, fid, count))
        elif kind == "ALCH" and type(count) is int and (name := session.name_of(None, fid)) in never and (
                brews[name] == 1):  # two brews of one name are one row to the eye
            rows.append((0, count * (never[name]["weight"] or BREW_WEIGHT), name, fid, count))
        elif gear and not item.get("equipped") and fid not in bound(session) and type(count) is int and (
                piece := gear.weapons.get(fid) or gear.by_id.get(fid)):
            rows.append((1, count * piece.weight, session.name_of(None, fid) or piece.name, fid, count))
    worn = _worn(session)
    out, short = {}, PACK_ROOM - (cap - load)
    for _, weight, name, fid, count in sorted((r for r in rows if r[2] not in worn), reverse=True):
        if short <= 0:
            break
        out[name] = fid, count
        short -= weight
    return out


def unused(session: Any) -> dict[str, dict[str, Any]]:
    """Name to {why, count, value, weight} for carried things this build never uses. Nothing worn, enchanted,
    scripted or unknown is listed."""
    source = session.cur.get("possessions") or {}
    if source.get("items_complete") is not True or not getattr(session, "apparel", None):
        return {}
    gear: apparel.Catalog = session.apparel
    prices = getattr(session, "commerce", None) or {}
    magic = session.magic
    useful, about = preparation.useful_ingredients(session), errands.at_stake(session)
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
    names = Counter(session.name_of(None, f) for f, _ in items)
    taken = {session.name_of(None, f) for f, i in items if i.get("equipped")}
    # The worse copies of what she wears. The list of a shop shows the condition, and so which one is hers.
    # A Daedric Cuirass worth 4800 stayed in the pack for good, as "a worn thing" (AI-850).
    second = {fid for fid, _, worn, spare in field_repair.copies(session) if spare < worn}
    for fid, item in items:
        # A home-made potion gets an ID of its own, and only the save knows its name. Shara carried 65 of
        # them, practice brews nobody drinks.
        own = (magic.describe(fid) or {}).get("name") if magic and fid.startswith("FF") else None
        name, kind = session.name_of(None, fid) or own, P.FORM_TYPES.get(item.get("ft"))
        count = item.get("count")
        if fid in keep | second and type(count) is int:
            count -= 1
        if (not name or type(count) is not int or count < 1 or name in about or fid in bound(session)
                or fid not in second and (item.get("equipped") or name in taken)):
            continue  # a worn thing of the same name could be sold in its place
        price, why = prices.get(fid) or {}, None
        known = gear.weapons.get(fid) or gear.by_id.get(fid)
        if price.get("enchanted") or price.get("scripted") or known and known.enchanted:
            continue
        if fid in keep | second:  # an enchanted one of the same name could be sold in its place
            why = "one of them is enough" if price and names[name] == 1 else None
        elif kind == "AMMO" and PLAIN_ARROW.search(name):
            why = "no bow"
        elif kind == "WEAP" and price and fid in gear.weapons and fid not in keep:
            why = "a better one is carried"
        elif kind == "ARMO" and fid not in keep and (piece := gear.by_id.get(fid)) and piece.base:
            if piece.mask & covered == piece.mask and (
                    not kit.suits(session, piece) or piece.base <= worn.get(piece.mask, 0.0)):
                why = "worse than what is worn"
        elif kind == "CLOT" and price:
            why = "clothes"
        elif kind == "MISC" and price:
            why = "goods"
        elif kind == "INGR" and magic and fid in magic.ingredients and name not in useful:
            why = "no use in brewing"
        elif kind == "ALCH" and magic:
            effects = (magic.describe(fid) or {}).get("effects") or []
            if effects and not poisons.kept(session, fid) and not any(
                    e.get("effect") in _KEPT_POTIONS and not e.get("detrimental") for e in effects):
                why = "not a potion this build drinks"
        if why:
            buyer = commerce._BUYERS.get({"AMMO": "WEAP"}.get(kind, kind), "general merchant")
            held = out.get(name, {}).get("count", 0)  # two brews of one name are two IDs
            out[name] = {"why": why, "count": held + count, "buyer": buyer,
                         "weight": price.get("weight") or (BREW_WEIGHT if own else 0.0),
                         "value": price.get("base_value") or (BREW_VALUE if own else 0),
                         **({"second": True} if fid in second else {})}
    return out


def rich(session: Any) -> bool:
    """Gold for all that is still to buy: then neither pelts nor a search for hammers is worth the time."""
    return (preparation.belongings.gold_count(session.cur.get("possessions") or {}) or 0) >= RICH


def refusals(session: Any) -> dict[str, list[str]]:
    """Merchant to the goods they would not buy. Saved with the storage state."""
    state = getattr(session, "_stash", None)
    return (state if isinstance(state, dict) else session.__dict__).setdefault("declined", {})


def takers(session: Any, reach: float = 2500.0) -> list[dict[str, Any]]:
    """People near who buy something she never uses, sell at this hour and have not refused it all, nearest
    first."""
    world, goods, obs = getattr(session, "world", None), unused(session), session.cur
    out = []
    for row in P.nearby_raw(obs) if goods and world else ():
        offers = {o.casefold() for o in (world.providers.get(row["ref"]) or {}).get("offers") or ()}
        if (row["dist"] > reach or row.get("dead") or row.get("hostile")
                or world.sells_again(row["ref"], obs.get("game_hour")) is not None):
            continue
        name = session.name_of(row["ref"], row.get("base"))
        if any(g["buyer"] in offers and thing not in (refusals(session).get(name) or ())
               for thing, g in goods.items()):
            out.append({"ref": row["ref"], "name": name, "dist": row["dist"]})
    return sorted(out, key=lambda r: r["dist"])


def smiths(session: Any, reach: float = 2500.0) -> list[dict[str, Any]]:
    """People near who mend gear for gold and are at work at this hour, nearest first."""
    world, obs = getattr(session, "world", None), session.cur
    return [{"ref": r["ref"], "name": session.name_of(r["ref"], r.get("base")), "dist": r["dist"]}
            for r in sorted(P.nearby_raw(obs), key=lambda r: r["dist"]) if world and r["dist"] <= reach
            and not r.get("dead") and not r.get("hostile")
            and "Repair service" in ((world.providers.get(r["ref"]) or {}).get("offers") or ())
            and world.sells_again(r["ref"], obs.get("game_hour")) is None]


def smith_to_go_to(session: Any) -> tuple[str, str]:
    """(name, town) of the nearest smith. The card sent everybody to Rasheda in Chorrol, also from the street
    before Varel Morvayn's shop in Anvil (AI-551)."""
    find, obs = getattr(getattr(session, "world", None), "smiths", None), getattr(session, "cur", None) or {}
    rows = find(obs["cell_id"], obs["pos"][:3]) if find and obs.get("cell_id") and obs.get("pos") else ()
    return next(((r["name"], r.get("region") or "") for r in rows), ("Rasheda", "Chorrol"))


def pile(session: Any) -> dict[str, Any] | None:
    """The unused things as one line for the card, once one kind of merchant makes them worth a trip.

    A smith takes armor and weapons alike. As two piles shara_after_018 had too little of each to sell, and
    too much of both to carry."""
    goods, also = unused(session), getattr(getattr(session, "world", None), "also_buy", None)
    groups = {}
    for buyer in dict.fromkeys(row["buyer"] for row in goods.values()):
        takes = {buyer} | (also(buyer) if also else set())
        groups[buyer] = {name: row for name, row in goods.items() if row["buyer"] in takes}
    best = None
    least = RICH_TRIP if rich(session) else WORTH_A_TRIP
    for buyer, rows in groups.items():
        value = sum(r["value"] * r["count"] for r in rows.values())
        weight = sum(r["weight"] * r["count"] for r in rows.values())
        worth = value >= least or weight >= WEIGHT_A_TRIP
        if worth and (best is None or value > best["base_value"]):
            refused = [m for m, goods in refusals(session).items() if set(rows) <= set(goods)]
            best = {"buyer": buyer, "things": [f"{r['count']} {n}" for n, r in list(rows.items())[:8]],
                    "base_value": round(value), "weight": round(weight),
                    **({"refused_by": refused} if refused else {})}
    return best


def advice(session: Any) -> str:
    """What to sell and to whom, as a sentence, or nothing."""
    if not (heap := pile(session)):
        return ""
    return (f"To sell: {', '.join(heap['things'])}. Worth about {heap['base_value']} gold, weighs "
            f"{heap['weight']}. Survey \"{heap['buyer']}\", open Barter, then use sell."
            + (f" Do not go back to {', '.join(heap['refused_by'])}: refused already."
               if heap.get("refused_by") else ""))


def _their_side(run: Any, tab: str) -> dict[str, Any] | None:
    """The merchant's goods at the top of one tab."""
    for _ in range(4):
        menu = loot._menu(run.s)
        if menu.get("kind") != "container" or not menu.get("barter"):
            return None
        back = _option(menu, "show container contents")
        if menu.get("showing") == "inventory" and back is not None:
            run.pick(back)
            continue
        if (i := _option(menu, tab)) is not None:
            run.pick(i)
        break
    for _ in range(12):
        menu = loot._menu(run.s)
        up = _option(menu, "scroll up")
        if up is None or run.pick(up) not in ("clicked", "scrolled"):
            break
    return loot._menu(run.s)


def _pages(run: Any, tab: str) -> Any:
    """Each page of a tab in turn, to the end of the list."""
    menu = _their_side(run, tab)
    for _ in range(16):
        if not menu or menu.get("kind") != "container":
            return
        yield menu
        menu = loot._menu(run.s)
        down = _option(menu, "scroll down")
        if down is None or run.pick(down) not in ("clicked", "scrolled"):
            return
        menu = loot._menu(run.s)


def _upgrades(session: Any, goods: dict[str, float]) -> list[dict[str, Any]]:
    """Armor of her kind among `goods` that beats what is worn, the largest gain first."""
    gear, gone = session.apparel, getattr(session, "broken_items", None) or ()
    worn: dict[int, tuple[float, str]] = {}
    for item in (session.cur.get("possessions") or {}).get("items") or ():
        fid = P.fmt_id(P.parse_hex_id(item.get("id"))) or ""
        piece = gear.by_id.get(fid)
        # A better piece in the pack counts as worn: it goes on without buying.
        if piece and kit.suits(session, piece) and fid not in gone:
            worn[piece.mask] = max(worn.get(piece.mask, (0.0, "")), (piece.base, piece.name))
    out = []
    for name, price in goods.items():
        pieces = [x for x in gear.by_name.get(name.casefold(), ()) if kit.suits(session, x)]
        if len({(x.mask, x.base) for x in pieces}) != 1 or "Ceremonial" in name:
            continue
        have, held = worn.get(pieces[0].mask, (0.0, "nothing"))
        if pieces[0].base > have:
            out.append({"item": name, "price": price, "slot": "/".join(pieces[0].slots()),
                        "armor": pieces[0].base, "now": held, "armor_now": have})
    return sorted(out, key=lambda r: r["armor_now"] - r["armor"])


SAME_PRICE = 0.03


def _costs(row: dict[str, Any], price: float) -> bool:
    return abs(((row.get("stats") or {}).get("value") or 0) - price) <= SAME_PRICE * price


def _in_view(row: dict[str, Any]) -> bool:
    """Goods wholly on the page. The list moves under a click on a row at its edge, and pages overlap, so each
    row has its turn."""
    return bool(row.get("stats")) and not row.get("_clipped") and not row.get("_scroll_px")


def _purchase(run: Any, label: str, count: int, price: float | None = None) -> str:
    """Click one row on the page and answer what follows. "bought", "gone" or "stuck".

    `price`: of the row that is meant when several have one name. It moves a little when her Mercantile rises.

    A row at the edge of the list only scrolls at the first click. Rice and Wheat Grain, six each, were left
    in the shop for that (nat_01_zzo)."""
    session = run.s
    before = loot.belongings_counts(session)
    for _ in range(3):
        row = next((o for o in loot._menu(session).get("options") or ()
                    if o.get("label") == label and _in_view(o) and (price is None or _costs(o, price))), None)
        if row is None:
            return "gone"
        run.pick(row["i"])
        for _ in range(4):
            asked = loot._menu(session)
            if asked.get("kind") == "quantity":
                most = next((int(t) for t in asked.get("text") or () if str(t).isdigit()), count)
                set_to = skills.set_quantity(session, min(count, most))
                run.steps += set_to["steps"]
                run.frames += set_to["frames"]
                ok = _option(loot._menu(session), "ok")
                if set_to["outcome"] != "set" or ok is None:
                    return "stuck"
                run.pick(ok)
            elif asked.get("kind") == "message":
                text = " ".join(asked.get("text") or ())
                ours = text.startswith("Buy ") and label in text
                answer = _option(asked, "yes") if ours else _option(asked, "no", "ok")
                if answer is None:
                    return "stuck"
                run.pick(answer)
            elif not run.past(asked):
                break
        after = loot.belongings_counts(session)
        if any(n > before.get(f, 0) for f, n in after.items()):
            return "bought"
    return "gone"


def buy(session: Any, item: str | None = None, count: int = 1, *, stay: bool = False,
        share: float | None = None) -> dict[str, Any]:
    """In a shop's trade menu. Without an item, look through the whole stock and name what would help. With
    one, find it on any page and buy it.

    A page shows nine rows. nat_01_zn opened the armor tab four times for a steel shield, saw the list end at
    R and never scrolled (the user noticed)."""
    run = loot._Search(session)

    def end(outcome: str, **more: Any) -> dict[str, Any]:
        return {"outcome": outcome, "steps": run.steps, "frames": run.frames, **more}

    if loot._menu(session).get("kind") == "spell_shop" and item:
        return {**_learn(run, item), "steps": run.steps, "frames": run.frames}
    if not loot._menu(session).get("barter"):
        return end("no_shop", hint="Open a merchant's Barter menu first.")
    if item is None:
        armor: dict[str, float] = {}
        hammers = None
        for menu in _pages(run, ARMOR_TAB):
            armor.update({o["label"]: (o.get("stats") or {}).get("value") for o in menu["options"]
                          if (o.get("stats") or {}).get("armor") is not None})
        for menu in _pages(run, TOOLS_TAB):
            row = next((o for o in menu["options"] if o.get("label") == "Repair Hammer"), None)
            if row is not None:
                hammers = row.get("stats")
                break
        gold = (loot._menu(session).get("barter") or {}).get("your_gold")
        better = _upgrades(session, armor)
        for row in better:
            if row["price"]:
                asked = _prices(session)
                asked[row["slot"]] = min(row["price"], asked.get(row["slot"], row["price"]))
        found = [r for r in better if (r["price"] or 0) <= (gold or 0)]
        return end("looked", your_gold=gold, armor_for_sale=len(armor), better_than_yours=found,
                   **({"repair_hammers": hammers} if hammers else {}),
                   hint="This is all of their armor. To buy: "
                        f"{{\"type\": \"buy\", \"item\": \"{found[0]['item']}\"}}" if found else
                   "This is all of their armor, and nothing you can afford beats yours. Do not look again "
                   "soon.")
    want = item.strip().casefold()
    before = loot.belongings_counts(session)
    for tab in TABS:
        for menu in _pages(run, tab):
            row = next((o for o in menu["options"]
                        if str(o.get("label")).casefold() == want and _in_view(o)), None)
            if row is None:
                continue
            price = row["stats"].get("value")
            purse = (loot._menu(session).get("barter") or {}).get("your_gold")
            if share is not None and None not in (price, purse) and price > share * purse:
                return end("dear", item=row["label"], price=price, your_gold=purse)
            if _purchase(run, row["label"], count) == "stuck":
                return end("stuck")
            after = loot.belongings_counts(session)
            got = sum(max(0, n - before.get(f, 0)) for f, n in after.items()
                      if (session.name_of(None, f) or "").casefold() == want)
            gold = (loot._menu(session).get("barter") or {}).get("your_gold")
            if not got:
                return end("not_bought", item=row["label"], your_gold=gold)
            worn = []
            if not stay and row["stats"].get("armor") is not None and _leave(run):
                from vibqa.play import chores

                worn = run.wear([n for n in chores.better_carried(session) if n.casefold() == want])
            return end("bought", item=row["label"], count=got, your_gold=gold,
                       **({"put_on": worn} if worn else {}))
    return end("not_for_sale", item=item, hint="They do not have it. You saw the whole stock.")


def _leave(run: Any) -> bool:
    from vibqa.play import chores  # it imports loot, as this module does

    return chores._leave_smith(run)


def _fed(session: Any) -> dict[str, float]:
    """Merchant to the hour their food was last bought or looked for."""
    state = getattr(session, "_stash", None)
    return (state if isinstance(state, dict) else session.__dict__).setdefault("fed", {})


def _refilled(session: Any, seen: dict[str, float], merchant: str) -> bool:
    return loot._hours(session) - seen.get(merchant, -math.inf) >= loot.REFILL_HOURS


def _looked(session: Any) -> dict[str, float]:
    """Merchant to the hour their armor was looked through. Saved with the storage state."""
    state = getattr(session, "_stash", None)
    return (state if isinstance(state, dict) else session.__dict__).setdefault("looked", {})


def _prices(session: Any) -> dict[str, float]:
    """Slot to the least a shop has asked for something better there. Saved with the storage state."""
    state = getattr(session, "_stash", None)
    return (state if isinstance(state, dict) else session.__dict__).setdefault("prices", {})


FIELD_HAMMERS, FIELD_GOLD = 3, 150  # to mend a shield in a cave, and the purse that allows them
RICH, RICH_HAMMERS = 300, 10  # what Kvatch asks for. nat_01_zzh set the amount and then answered No
# A gate or two wear out twenty. batch1_good_083 had 7,221 gold and 9 hammers before one, and bought a single
# one. It used up the last in the third tower and died with a helmet, gauntlets and cuirass at 0 (AI-868).
MOST_HAMMERS, HAMMER_SHARE = 25, 0.1  # and the part of the purse that may go into the stock
HAMMER_SELLERS = ("Rasheda", "Sabine Laul")  # when the game's data is not at hand
SAME_TOWN = 12000.0  # units of walking between two shops, for the one that is open to be the better
IDLE_HOURS = 3.0  # somebody who offered no business just now is asked again after that


def _have_hammers(session: Any) -> set[str]:
    """References of the merchants whose shelves always hold repair hammers."""
    from vibqa.play import shelves

    stock = getattr(session, "shelves", None)
    return {ref for ref, odds in stock.sellers("repair hammer", 1).items() if odds >= shelves.SURE} if (
        stock) else set()


def _town(row: dict[str, Any]) -> str:
    return row.get("region") or row.get("cell_name") or ""


def hammer_shop(session: Any) -> tuple[str, str, str]:
    """(who sells repair hammers, where, the hour at which they do so again when it is not now): the nearest
    who is at work. Thirty merchants do. Every card said Sabine Laul, and rt_shara_16 went after her for five
    minutes, past the open shop of Rasheda (AI-605)."""
    return _open_shop(session, _have_hammers(session)) or (HAMMER_SELLERS[1], "Chorrol", "")


def _open_shop(session: Any, refs: set[str]) -> tuple[str, str, str] | None:
    """The nearest of these merchants who is at work, else the nearest, with the hour they are back."""
    world, obs = getattr(session, "world", None), getattr(session, "cur", None) or {}
    if not refs or not hasattr(world, "provider_rows") or not obs.get("cell_id") or not obs.get("pos"):
        return None
    idle, now = _off_duty(session), loot._hours(session)
    rows = []
    for row in world.provider_rows({ref: {} for ref in refs}, obs["cell_id"], obs["pos"][:3], SHOPS_SEEN):
        ref, hour = row["_provider_ref"], obs.get("game_hour")
        opens = world.sells_again(ref, hour)
        opens = world.serves_again(ref, hour) if opens is None else opens
        if opens is None and ref in idle and now - idle[ref] < IDLE_HOURS:
            opens = -1
        rows.append((row.get("estimated_walk", math.inf), opens, row))
    if not rows:
        return None
    near = min(walk for walk, _, _ in rows) + SAME_TOWN
    _, opens, best = min(rows, key=lambda r: (r[0] > near, r[1] is not None, r[0]))
    return best["name"], _town(best), "" if opens is None or opens < 0 else f"{opens:02d}:00"


SHOPS_SEEN = 6


def hammer_shop_text(session: Any) -> str:
    return _shop_text(*hammer_shop(session))


def _shop_text(name: str, town: str, opens: str) -> str:
    return f"{name}{f' in {town}' if town else ''}{f' (sells again from {opens})' if opens else ''}"


FOOD_KINDS = 5  # kinds of food on a shelf that make a visit for them worth it


def food_shop_text(session: Any, heals: bool = False) -> str:
    """The nearest innkeeper whose food she has not just bought, or nothing. `heals`: for healing potions.

    Every goal said Emfrid. rt_life_48 went to her four times in ten game hours, three times to a shelf it had
    emptied itself, with the Oak and Crosier in the same town (AI-727)."""
    stock, world = getattr(session, "shelves", None), getattr(session, "world", None)
    if not stock:
        return ""
    level = (getattr(session, "saved_stats", None) or {}).get("level") or 1
    kinds: dict[str, float] = {}
    seen, least = (_looked(session), 1) if heals else (_fed(session), FOOD_KINDS)
    for name in (healing_food if heals else mind_food)(session)[0]:
        for ref, odds in stock.sellers(stock.item(name) or name, level).items():
            kinds[ref] = kinds.get(ref, 0.0) + odds
    names = {P.fmt_id(row.ref): row.name for row in getattr(world, "_providers", None) or ()}
    shop = _open_shop(session, {
        ref for ref, n in kinds.items()
        if n >= least and _refilled(session, seen, names.get(ref, ""))})
    return _shop_text(*shop) if shop else ""


def _off_duty(session: Any) -> dict[str, float]:
    """Merchants who offered nothing when she spoke to them, with the hour."""
    state = getattr(session, "_stash", None)
    return (state if isinstance(state, dict) else session.__dict__).setdefault("off_duty", {})


def note_off_duty(session: Any, ref: str) -> None:
    _off_duty(session)[ref] = loot._hours(session)


def hammers_short(session: Any, merchant: str) -> int:
    """How many hammers to buy here for the field. nat_01_zr left a mine after one crab, for the smith: its
    shield was worn and it had no hammer. Each strike trains Armorer as well."""
    source = session.cur.get("possessions") or {}
    gold = belongings.gold_count(source) or 0
    names = {row.name for row in getattr(getattr(session, "world", None), "_providers", None) or ()
             if P.fmt_id(row.ref) in _have_hammers(session)} if getattr(session, "shelves", None) else ()
    if merchant not in (names or HAMMER_SELLERS) or gold < FIELD_GOLD or sold_out(
            session, merchant, "Repair Hammer"):
        return 0
    have = loot.belongings_counts(session).get("0000000C", 0)
    want = RICH_HAMMERS if gold >= RICH else FIELD_HAMMERS
    # Past what everybody needs only as far as she can carry them. Two more are not worth a talk.
    more = min(MOST_HAMMERS, have + int(gold * HAMMER_SHARE / readiness.HAMMER_PRICE),
               have + int(loot._Pack(session).room / 2))
    if more > want and more - have >= FIELD_HAMMERS:
        want = more
    return max(0, want - have)


FOOD_PRICE = 6  # gold for one healing ingredient, at most


def healing_food(session: Any) -> tuple[set[str], int]:
    """(foods and plants that heal, how many to buy). Each makes a healing potion with another kind carried.

    nat_01_zzj walked an hour for Lady's Mantle with 24 Cairn Bolete Caps in the pack. An inn sells ham. The
    user ruled out buying potions, and these are brewed at home."""
    magic, source = getattr(session, "magic", None), session.cur.get("possessions") or {}
    rank = (leveling.current(session).get("skills") or {}).get("Alchemy") or 0
    if not getattr(magic, "ingredients", None) or rank < 25:
        return set(), 0
    slots = min(4, 1 + rank // 25)
    heals = {n for n, effects, *_ in magic.ingredients.values()
             if any(e.get("effect") == "Restore Health" for e in effects[:slots])}
    held: dict[str, int] = {}
    for fid, n in belongings._ingredient_counts(source).items():
        if fid in magic.ingredients and magic.ingredients[fid][0] in heals:
            held[magic.ingredients[fid][0]] = held.get(magic.ingredients[fid][0], 0) + n
    have = (readiness.report(session, session.cur)["needs"].get("potions") or {}).get("have") or {}
    short = readiness.POTIONS - (have.get("count") or 0)
    if not held or short <= 0:
        return set(), 0
    # The largest pile waits for partners. What else is carried already is one each.
    pile, most = max(held.items(), key=lambda kv: kv[1])
    return heals - {pile}, max(0, min(short, most) - (sum(held.values()) - most))


MIND_PRICE, POTIONS_A_GAIN, MIND_MOST = 3, 7, 40


def mind_food(session: Any) -> tuple[set[str], int]:
    """(cheap foods that brew with each other or with what she has, how many) while the level waits for
    Intelligence.

    Restore Fatigue potions sell for more than an apple and a loaf cost. Without them the last major gains,
    and Blade with them, wait for wild plants (nat_01_zzn)."""
    magic = getattr(session, "magic", None)
    level = leveling.plan(leveling.current(session))
    missing = ((level.get("open") or level).get("need") or {}).get("Intelligence", 0)
    if not getattr(magic, "ingredients", None) or not missing or not preparation.mind_short(session):
        return set(), 0
    foods = {n for n, effects, *_ in magic.ingredients.values()
             if any(e.get("effect") == "Restore Fatigue" for e in effects[:1])}
    counts = belongings._ingredient_counts(session.cur.get("possessions") or {})
    held = sum(n for f, n in counts.items() if f in magic.ingredients and magic.ingredients[f][0] in foods)
    return foods | set(preparation.mates(session)), max(
        0, min(MIND_MOST, 2 * POTIONS_A_GAIN * missing) - held)


FAIR = 0.5  # of the purse, the most for a thing the errand names. Above that the driver decides
DECIDED = 0.9  # and for one that the plan says to buy


def errand_goods(session: Any, merchant: str) -> dict[str, int]:
    """What the errand names and she has not got, unless this shop's shelves were searched for it before."""
    seen = errands.asked(session).get(merchant) or ()
    out = {name: n for name, n in errands.short(session).items()
           if name not in seen and errands.sold_here(session, merchant, name)}
    for name, n in errands.planned(session).items():
        if not sold_out(session, merchant, name) and not only_a_spell(session, name):
            out[name] = max(n, out.get(name, 0))
    return out


def sold_out(session: Any, merchant: str, name: str) -> bool:
    """Whether she has looked for it on their shelves, and nothing has come in since."""
    seen = session.__dict__.get("_sold_out", {}).get((merchant, name))
    return seen is not None and loot._hours(session) - seen < loot.REFILL_HOURS


def sellers(session: Any, reach: float = 2500.0) -> list[dict[str, Any]]:
    """Merchants near who are at work at this hour, nearest first."""
    world, obs = getattr(session, "world", None), session.cur
    return [{"ref": r["ref"], "name": session.name_of(r["ref"], r.get("base")), "dist": r["dist"]}
            for r in sorted(P.nearby_raw(obs), key=lambda r: r["dist"]) if world and r["dist"] <= reach
            and not r.get("dead") and not r.get("hostile")
            and (world.providers.get(r["ref"]) or {}).get("offers")
            and world.sells_again(r["ref"], obs.get("game_hour")) is None]


SPELLS = "Buy spells"  # what a mage's talk calls it


def _spells_of(session: Any, ref: str) -> list[str]:
    providers = getattr(getattr(session, "world", None), "providers", None) or {}
    return [str(row["name"]) for row in (providers.get(ref) or {}).get("spells") or ()]


def the_spell(session: Any, said: Any) -> str | None:
    """The game's name of a spell that some mage sells, as somebody wrote it: "Protect", "protect spell"."""
    key = re.sub(r"^spell:? | spell$", "", " ".join(str(said or "").split()).casefold())
    providers = getattr(getattr(session, "world", None), "providers", None) or {}
    return next((name for ref in providers for name in _spells_of(session, ref) if name.casefold() == key),
                None) if key else None


def knows(session: Any, spell: str) -> bool:
    catalog, book = getattr(session, "magic", None), (session.cur.get("possessions") or {}).get("spells")
    names = {str((catalog.describe(P.fmt_id(P.parse_hex_id(row.get("id")))) or {}).get("name")).casefold()
             for row in book or ()} if catalog else set()
    return spell.casefold() in names


def only_a_spell(session: Any, said: Any) -> str | None:
    """Some spells share their name with a scroll. Those are goods too."""
    spell = the_spell(session, said)
    return None if spell in (getattr(session, "goods_names", None) or ()) else spell


def who_has(session: Any, said: Any) -> list[dict[str, Any]]:
    """Merchants near who are at work and may have this, nearest first. A spell is taught by few of them."""
    near, spell = sellers(session), the_spell(session, said)
    teach = [r for r in near if spell and spell in _spells_of(session, r["ref"])]
    return teach if teach or only_a_spell(session, said) else near


def to_learn(session: Any) -> list[str]:
    """The spells her plan says to buy, as the plan writes them."""
    return [said for said in errands.planned(session)
            if (spell := the_spell(session, said)) and not knows(session, spell)]


def _learn(run: Any, said: str, most: float | None = None) -> dict[str, Any]:
    """One spell off the open list of a mage, for so much gold at the most."""
    session, want = run.s, (the_spell(run.s, said) or said).casefold()
    purse = loot._menu(session).get("your_gold")
    for _ in range(3):  # a row at the edge of the list only scrolls at the first click
        menu = loot._menu(session)
        row = next((o for o in menu.get("options") or () if o.get("stats")
                    and str(o.get("label")).casefold() == want), None)
        if row is None:
            return {"outcome": "known" if knows(session, want) else "not_for_sale", "item": said}
        name, price, purse = row["label"], row["stats"].get("gold"), menu.get("your_gold")
        if None not in (price, purse) and price > (purse if most is None else min(purse, most)):
            return {"outcome": "dear", "item": name, "price": price, "your_gold": purse}
        run.pick(row["i"])
        for _ in range(4):
            asked = loot._menu(session)
            if asked.get("kind") == "message":
                ours = f"buy {name} for" in " ".join(asked.get("text") or ())
                answer = _option(asked, "yes") if ours else _option(asked, "no", "ok")
                if answer is None:
                    return {"outcome": "stuck", "item": name}
                run.pick(answer)
            elif not run.past(asked):
                break
        if knows(session, name):
            return {"outcome": "bought", "item": name, "count": 1,
                    "your_gold": loot._menu(session).get("your_gold")}
    return {"outcome": "not_bought", "item": said, "your_gold": purse}


def learn(session: Any, names: list[str], most: dict[str, float] | None = None) -> dict[str, Any]:
    """Choose "Buy spells" in a talk, learn these as far as the gold goes, and come back to the talk.

    batch1_knight stood before Trayvond with 588 gold and "buy Heal Major Wounds" as the next step. Five times
    she asked him about everything, saw "Buy spells" and said goodbye, until the run stalled (AI-777)."""
    run = loot._Search(session)
    out: dict[str, Any] = {"outcome": "no_shop"}
    if (at := _option(loot._menu(session), SPELLS.casefold())) is not None and run.pick(at) == "clicked":
        for _ in range(loot.OPEN_WAITS):
            if loot._menu(session).get("kind") == "spell_shop":
                out["outcome"] = "done"
                break
            run.step(None, "shop_wait")
    for said in names if out["outcome"] == "done" else ():
        got = _learn(run, said, (most or {}).get(said))
        out.setdefault("errand", {})[said] = {
            "bought": "bought 1", "known": "she knows it already", "not_for_sale": "they do not teach it",
            "dear": f"it costs {got.get('price')} gold, and she has {got.get('your_gold')}",
        }.get(got["outcome"], "not bought")
        if got["outcome"] == "bought":
            out.setdefault("bought", {})[said] = 1
            out["your_gold"] = got["your_gold"]
    if out["outcome"] == "done" and (leave := _option(loot._menu(session), "exit")) is not None:
        run.pick(leave)
    return {**out, "steps": run.steps, "frames": run.frames}


def business(session: Any, merchant: str) -> tuple[bool, bool, int, dict[str, int], bool]:
    """(something to sell to them, their armor still to look through, hammers to buy, things the errand
    names, souls to buy for an empty weapon). Food counts as a reason to look, once in three days: that is how
    long a shelf stays empty."""
    from vibqa.play import recharge  # it imports this module

    said_no = set(refusals(session).get(merchant) or ())
    missing = ((readiness.report(session, session.cur)["needs"].get("gear") or {}).get("missing"))
    look = (bool(missing) or healing_food(session)[1] > 0) and _refilled(
        session, _looked(session), merchant) or (
        mind_food(session)[1] > 0 and _refilled(session, _fed(session), merchant))
    return (bool(set(unused(session)) - said_no), look, hammers_short(session, merchant),
            errand_goods(session, merchant), recharge.sold_by(session, merchant))


def buy_food(session: Any, names: set[str], count: int, price: float = FOOD_PRICE) -> dict[str, Any]:
    """Up to `count` cheap ingredients from the open shop, whatever kinds they have."""
    run, bought = loot._Search(session), {}
    before = loot.belongings_counts(session)

    def got() -> dict[str, int]:
        now = loot.belongings_counts(session)
        return {session.name_of(None, f) or f: n - before.get(f, 0) for f, n in now.items()
                if n > before.get(f, 0)}

    passed: set[str] = set()
    for _ in _pages(run, TABS[2]):
        while sum(bought.values()) < count:
            row = next((o for o in loot._menu(session).get("options") or ()
                        if o.get("label") in names - passed and _in_view(o)
                        and 0 < (o["stats"].get("value") or 99) <= price), None)
            if row is None:
                break
            if _purchase(run, row["label"], count - sum(bought.values())) != "bought":
                passed.add(row["label"])
            bought = got()
        if sum(bought.values()) >= count:
            break
    steps, frames = run.steps, run.frames
    return {"outcome": "done", "bought": bought, "steps": steps, "frames": frames}


SHARE = 0.3  # of the purse, the most for one missing piece while other things are still to be bought
PURSE = 50  # gold that stays for beds and small repairs


def afford(session: Any, gold: float) -> float:
    """The most for one missing piece: a small part of the purse, or what the rest of the list leaves.

    life_01 had 404 gold and everything but a steel shield and hammers. The shop asked 174, a third of the
    purse was less, and the plan sent her to the next smith."""
    needs = readiness.report(session, session.cur)["needs"]
    short = readiness.HAMMERS - ((needs.get("hammers") or {}).get("have") or 0)
    rest = PURSE + readiness.HAMMER_PRICE * max(0, short) + sum(
        cost for spell, cost in (("heal_spell", preparation.SPELL_GOLD), ("shield_spell", 70))
        if not (needs.get(spell) or {}).get("met"))
    return max(SHARE * gold, gold - rest)


def to_buy(session: Any, better: Any) -> list[dict[str, Any]]:
    """The best offer for each slot Kvatch still needs filled, if she can `afford` it. Looting comes
    first, but nat_01_zza had 620 gold after four levels of it, and left
    Steel Gauntlets at 86 in the shop."""
    need = readiness.report(session, session.cur)["needs"].get("gear") or {}
    most = afford(session, belongings.gold_count(session.cur.get("possessions") or {}) or 0)
    out: dict[str, dict[str, Any]] = {}
    for row in better:  # the largest gain first
        slots = set(str(row["slot"]).split("/"))
        if slots & set(need.get("missing") or ()) and row["slot"] not in out and (
                0 < (row["price"] or 0) <= most):
            out[row["slot"]] = row
    return list(out.values())


def visit(session: Any, option: int) -> dict[str, Any]:
    """Choose Barter in a talk, sell what is never used and look for better armor, in one action.

    nat_01_zp crossed Chorrol to sell 22 potions, opened the trade menu, read the merchant's vegetables and
    left with the potions. By hand a visit was eight decisions. The menu stays open only when they have armor
    worth buying."""
    run = loot._Search(session)
    merchant = str((loot._menu(session).get("text") or [""])[-1])
    selling, looking, hammers, named, souls = business(session, merchant)
    if (picked := run.pick(option)) != "clicked":
        return {"outcome": picked, "steps": run.steps, "frames": run.frames}
    for _ in range(loot.OPEN_WAITS):
        if loot._menu(session).get("barter"):
            break
        run.step(None, "shop_wait")
    out: dict[str, Any] = {"outcome": "done", "merchant": merchant}
    parts = []
    if selling:
        parts.append(sold := sell(session))
        out.update({k: sold[k] for k in ("sold", "gold_gained", "not_bought_here") if sold.get(k)})
        if sold["outcome"] == "merchant_has_no_gold":
            out["merchant_gold"] = 0
            refusals(session)[merchant] = list(unused(session))
        elif sold["outcome"] != "done":
            out["outcome"] = sold["outcome"]
    if looking and out["outcome"] == "done":
        parts.append(seen := buy(session))
        if seen["outcome"] == "looked":
            _looked(session)[merchant] = loot._hours(session)
            out.update({k: seen[k] for k in ("better_than_yours", "armor_for_sale", "your_gold", "hint")
                        if seen.get(k) is not None})
    for name, n in named.items() if out["outcome"] == "done" else ():  # before food takes the gold
        parts.append(got := buy(session, name, n, stay=True, share=(
            DECIDED if name in errands.planned(session) else FAIR)))
        if got["outcome"] == "not_for_sale" or got["outcome"] == "bought" and got["count"] < n:
            session.__dict__.setdefault("_sold_out", {})[merchant, name] = loot._hours(session)
        out.setdefault("errand", {})[name] = (
            f"bought {got['count']}" if got["outcome"] == "bought" else
            f"they have it for {got['price']} gold, more than half of yours. To buy it: Barter, then "
            f"{{\"type\": \"buy\", \"item\": \"{name}\"}}" if got["outcome"] == "dear" else
            "not on their shelves" if got["outcome"] == "not_for_sale" else "not bought")
        if got["outcome"] == "bought":
            out.setdefault("bought", {})[name] = got["count"]
            out["your_gold"] = got["your_gold"]
        errands.asked(session).setdefault(merchant, []).append(name)
    foods, count = healing_food(session) if looking and out["outcome"] == "done" else (set(), 0)
    if count:
        parts.append(got := buy_food(session, foods, count))
        if got["bought"]:
            out.setdefault("bought", {}).update(got["bought"])
    foods, count = mind_food(session) if looking and out["outcome"] == "done" else (set(), 0)
    if count:
        _fed(session)[merchant] = loot._hours(session)
        parts.append(got := buy_food(session, foods, count, MIND_PRICE))
        if got["bought"]:
            out.setdefault("bought", {}).update(got["bought"])
    for piece in to_buy(session, out.get("better_than_yours") or ()) if out["outcome"] == "done" else ():
        parts.append(got := buy(session, piece["item"], stay=True))
        if got["outcome"] == "bought":
            out.setdefault("bought", {})[piece["item"]] = 1
            got["put_on_later"] = True
            out["your_gold"] = got["your_gold"]
            out["better_than_yours"] = [r for r in out["better_than_yours"] if r["slot"] != piece["slot"]]
    if hammers and out["outcome"] == "done":
        parts.append(got := buy(session, "Repair Hammer", hammers))
        if got["outcome"] == "not_for_sale" or got["outcome"] == "bought" and got["count"] < hammers:
            session.__dict__.setdefault("_sold_out", {})[merchant, "Repair Hammer"] = loot._hours(session)
        if got["outcome"] == "bought":
            out.setdefault("bought", {})["Repair Hammer"] = got["count"]
            out["your_gold"] = got["your_gold"]
    if souls and out["outcome"] == "done":
        from vibqa.play import recharge

        session.__dict__.setdefault("_sold_out", {})[merchant, recharge.FILLED] = loot._hours(session)
        parts.append(got := recharge.buy(session))
        if got["bought"]:
            out.setdefault("bought", {}).update(got["bought"])
            out["your_gold"] = got["your_gold"]
    if out["outcome"] == "done" and not out.get("better_than_yours"):
        leave = _option(loot._menu(session), "exit")
        if leave is not None:
            run.pick(leave)
    if any(r.get("put_on_later") for r in parts) and _leave(run):
        from vibqa.play import chores

        out["put_on"] = run.wear(chores.better_carried(session))
    out["steps"] = run.steps + sum(x["steps"] for x in parts)
    out["frames"] = run.frames + sum(x["frames"] for x in parts)
    return out


def sell(session: Any) -> dict[str, Any]:
    """In a shop's trade menu, sell everything `unused` names that this merchant buys."""
    run = loot._Search(session)
    menu = loot._menu(session)
    if menu.get("kind") != "container" or not menu.get("barter"):
        return {"outcome": "no_shop", "steps": 0, "frames": 0,
                "hint": "Open a merchant's Barter menu first: survey merchant, activate them, pick Barter."}
    if menu["barter"].get("merchant_gold") == 0:
        return {"outcome": "merchant_has_no_gold", "steps": 0, "frames": 0,
                "hint": "They cannot pay for anything today. Another merchant can."}
    rows = unused(session)
    before, gold = loot.belongings_counts(session), menu["barter"].get("your_gold")
    merchant = next(
        (t for t in reversed(menu.get("text") or ()) if not str(t).replace(",", "").isdigit()), "")
    if not set(rows) - set(refusals(session).get(str(merchant)) or ()):
        # rt_shara_04 and 05 went through all pages of Borba's with nothing to sell, 40 clicks (AI-540).
        return {"outcome": "nothing_to_sell", "steps": 0, "frames": 0, "sold": {},
                "hint": "You carry nothing you would sell to them." if not rows else
                        "They do not buy what you have to sell. Another kind of merchant may."}
    # Several stacks can share one name: eight brews of Restore Fatigue. Counting tries by name left 22
    # potions unsold and four merchants down as refusing them (nat_01_zy).
    tried: dict[tuple, int] = {}

    def still(name: str) -> int:
        """How many of them are left to sell: the last one of what she keeps stays."""
        after = loot.belongings_counts(session)
        gone = sum(n - after.get(f, 0) for f, n in before.items() if session.name_of(None, f) == name)
        return rows[name]["count"] - gone

    def stack(o: dict[str, Any]) -> tuple:
        stats = o.get("stats") or {}
        return str(o["label"]), stats.get("value"), stats.get("count"), stats.get("weight")

    tabs = list(TABS)  # one kind at a time keeps the lists short
    scrolled, outcome, picked = 99, "done", ""
    for _ in range(CLICKS):
        menu = loot._menu(session)
        kind = menu.get("kind")
        if kind == "quantity":
            shown = next((int(t) for t in menu.get("text") or () if str(t).isdigit()), 0)
            fits = True
            if picked and 0 < (most := still(picked)) < shown:
                fits = skills.set_quantity(session, most)["outcome"] == "set"
                menu = loot._menu(session)
            ok = _option(menu, "ok" if fits else "cancel")
            if ok is None or run.pick(ok) != "clicked":
                outcome = "stuck"
                break
        elif kind == "message":
            text = " ".join(menu.get("text") or ())
            ours = text.startswith("Sell ") and any(t[0] in text for t in tried)
            yes = _option(menu, "yes") if ours else None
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
                        and (not rows[o["label"]].get("second") or _worse(menu, o))
                        and tried.get(stack(o), 0) < TRIES and still(o["label"]) > 0
                        and not o.get("equipped") and (o.get("category") or o.get("stats"))), None)
            if row is not None:
                tried[stack(row)] = tried.get(stack(row), 0) + 1
                picked = row["label"]
                run.pick(row["i"])
                continue
            there = "absent" if scrolled >= 99 else run.bring_up(
                lambda name: name in rows and still(name) > 0, below=True)
            if there == "shown":
                continue
            down = _option(menu, "scroll down") if there == "unknown" else None
            if down is not None and scrolled < 12 and run.pick(down) in ("clicked", "scrolled"):
                scrolled += 1
                continue
            tab = next((t for t in iter(lambda: tabs.pop(0) if tabs else None, None)
                        if _option(menu, t) is not None), None)
            if tab is None or run.pick(_option(menu, tab)) not in ("clicked", "scrolled"):
                break
            scrolled = 0
        elif not run.past(menu):
            outcome = "menu_changed"
            break
    after = loot.belongings_counts(session)
    sold = {session.name_of(None, f) or f: n - after.get(f, 0) for f, n in before.items()
            if after.get(f, 0) < n and f != "0000000F"}
    now = (loot._menu(session).get("barter") or {}).get("your_gold")
    held = unused(session)  # what is still there. A brew's stacks share a name, so ask by name again
    left = [n for n, r in rows.items() if n not in sold and (held.get(n) or {}).get("count", 0) >= r["count"]]
    if merchant and outcome == "done":
        refusals(session)[str(merchant)] = left
    return {"outcome": outcome, "steps": run.steps, "frames": run.frames, "sold": sold,
            **({"gold_gained": now - gold} if type(now) is int and type(gold) is int else {}),
            **({"not_bought_here": left[:8]} if left else {})}


def _worse(menu: dict[str, Any], row: dict[str, Any]) -> bool:
    """Whether a better copy of it is in view too. The best one is on her."""
    state = [(o.get("stats") or {}).get("condition") for o in (row, *(
        o for o in menu["options"] if o is not row and o.get("label") == row["label"]))]
    return len(state) > 1 and None not in state and state[0] < max(state[1:]) and state[0] == min(state)


def _option(menu: dict[str, Any], *labels: str) -> int | None:
    return next((o["i"] for label in labels for o in menu.get("options") or ()
                 if str(o.get("label", "")).casefold() == label), None)


