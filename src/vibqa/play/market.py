"""What this character will never use, and selling all of it in one action (AI-364).

The user's rule: loot by need, and sell what will never be used. Shara carried 41 arrows without a bow,
22 rat meat, clothes and spare light armor from the first day."""

from __future__ import annotations

import math
import re
from collections import Counter
from typing import Any

from vibqa.play import (
    belongings,
    commerce,
    errands,
    kit,
    leveling,
    loot,
    preparation,
    quest_things,
    readiness,
)
from vibqa.play import protocol as P
from vibqa.play.ui import holdings, menus
from vibqa.play.ui.memory import ledger, ui_memory

CLICKS = 160
TRIES = 2  # a row at the edge of the list may not take the first click
TABS = ("weapons tab", "armor and clothing tab", "alchemy tab", "miscellaneous tab")
ARMOR_TAB, TOOLS_TAB = TABS[1], TABS[3]
WORTH_A_TRIP = 40.0  # gold
WEIGHT_A_TRIP = 30.0
RICH_TRIP = 300.0  # with gold to spare. nat_01_zzz had 929 and spent 22 decisions on five Wolf Pelts
WORTH_STORING = 10.0  # weight of spare gear that makes a visit to the storage worth it


def kept(session: Any) -> set[str]:
    """IDs of the gear that has a use, and so is never sold or stored."""
    return {r.form_id for r in holdings.Pack(session).rows
            if r.record and r.record.form_type in holdings.GEAR and not r.to_store
            and r.leaving < r.stack.count}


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


def spare(session: Any) -> list[tuple[float, str]]:
    """(weight, name) of gear carried for nothing, heaviest first."""
    pack = holdings.Pack(session)
    return sorted(((round(r.record.weight * (r.leaving or r.stack.count), 1), pack.name(r))
                   for r in pack.rows if r.record and r.record.form_type in holdings.GEAR
                   and (r.leaving or r.to_store)), reverse=True)


def to_store(session: Any) -> list[tuple[float, str, str, int]]:
    """(weight, name, ID, count) of the spare gear that is not for sale, heaviest first. In storage, things to
    sell would need another trip."""
    pack = holdings.Pack(session)
    return sorted(((round(r.record.weight * r.stack.count, 1), pack.name(r), r.form_id, r.stack.count)
                   for r in pack.rows if r.to_store and r.record.weight), reverse=True)


PACK_ROOM = 104  # spare weight to stop at: Kvatch asks for 100, and she picks things up on the way out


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
    pack, rows, fixed = holdings.Pack(session), [], holdings.bound(session)
    brews = Counter(pack.name(r) for r in pack.rows if r.record and r.record.kind == "potion")
    for r in pack.rows:
        name, item = pack.name(r), r.record
        if not name or not item or r.stack.worn or r.form_id in fixed:
            continue
        if item.kind in ("apparatus", "ingredient"):
            tier = 2
        elif item.kind == "potion" and r.leaving and brews[name] == 1:  # two brews of one name are one row
            tier = 0  # to the eye
        elif item.form_type in holdings.GEAR:
            tier = 1
        else:
            continue
        rows.append((tier, r.stack.count * item.weight, name, r.form_id, r.stack.count))
    worn = _worn(session)
    out, short = {}, PACK_ROOM - (cap - load)
    for _, weight, name, fid, count in sorted((r for r in rows if r[2] not in worn), reverse=True):
        if short <= 0:
            break
        out[name] = fid, count
        short -= weight
    return out


def unused(session: Any) -> dict[str, dict[str, Any]]:
    """Name to {why, count, value, weight} for carried things this build never uses."""
    if getattr(session, "apparel", None) is None:
        return {}
    out: dict[str, dict[str, Any]] = {}
    stolen = commerce.stolen_items(session)
    for row, name, second in holdings.leaving(holdings.Pack(session)):
        item, held = row.record, out.get(name, {})
        kind = {"AMMO": "WEAP"}.get(item.form_type, item.form_type)
        is_stolen = row.form_id in stolen
        buyer = "thieves guild fence" if is_stolen else commerce._BUYERS.get(kind, "general merchant")
        out[name] = {"why": row.why or "one of them is enough", "count": held.get("count", 0) + row.leaving,
                     "buyer": buyer,
                     "weight": item.weight, "value": item.gold_value,
                     **({"stolen": True} if is_stolen else {}),
                     # The list of a shop shows the condition, and so which one is hers.
                     **({"second": True} if second or held.get("second") else {})}
    return out


def rich(session: Any) -> bool:
    """Gold for all that is still to buy: then neither pelts nor a search for hammers is worth the time."""
    return (preparation.belongings.gold_count(session.cur.get("possessions") or {}) or 0) >= RICH


def refusals(session: Any) -> dict[str, list[str]]:
    """Merchant to the goods they would not buy. Saved with the storage state."""
    return ledger(session).setdefault("declined", {})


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
        fence = commerce.is_fence(session, row["ref"], name, row.get("base"))
        if any((g["buyer"] == "thieves guild fence" and fence or g["buyer"] in offers)
               and thing not in (refusals(session).get(name) or ())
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
        takes = {buyer} if buyer == "thieves guild fence" else {buyer} | (also(buyer) if also else set())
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
    if heap["buyer"] == "thieves guild fence":
        fences = commerce.active_fences(session)
        if fences:
            target = fences[0]
            note = " for Independent Thievery" if commerce.tg_fence_open(session) else ""
            return (f"Stolen goods to fence{note}: {', '.join(heap['things'])}. "
                    f"Worth about {heap['base_value']} gold, weighs {heap['weight']}. "
                    f"Ordinary merchants will not buy stolen items: travel with query \"{target['name']}\" "
                    f"({target['town']}), open Barter, then use sell.")
        return (f"Stolen goods cannot be sold to ordinary merchants: {', '.join(heap['things'])}. "
                "Join the Thieves Guild to reach a fence.")
    return (f"To sell: {', '.join(heap['things'])}. Worth about {heap['base_value']} gold, weighs "
            f"{heap['weight']}. Survey \"{heap['buyer']}\", open Barter, then use sell."
            + (f" Do not go back to {', '.join(heap['refused_by'])}: refused already."
               if heap.get("refused_by") else ""))


def _side(run: Any, showing: str) -> bool:
    """Turn a shop to her goods ("inventory") or theirs ("container")."""
    menu = loot._menu(run.s)
    if menu.get("kind") != "container" or not menu.get("barter"):
        return False
    if (menu.get("showing") == "inventory") is not (showing == "inventory"):
        label = "show your inventory" if showing == "inventory" else "show container contents"
        if (at := menus.option(menu, label)) is not None:
            return run.pick(at) in menus.MOVED
        return showing != "inventory"
    return True


def _pages(run: Any, tab: str) -> Any:
    """Each page of a tab of the merchant's goods in turn, to the end of the list."""
    if not _side(run, "container"):
        return
    if (at := menus.option(loot._menu(run.s), tab)) is not None:
        run.pick(at)
    menus.to_top(run, "container")
    yield from menus.pages(run, "container")


def _upgrades(session: Any, goods: dict[str, float]) -> list[dict[str, Any]]:
    """Armor of her kind among `goods` that beats what she has, the largest gain first."""
    pack, out = holdings.Pack(session), []
    for name, price in goods.items():
        row = pack.judge(name)
        if row is None or not row.is_best or row.record.skill != kit.armor(session):
            continue
        have = pack.best(row.record)
        out.append({"item": name, "price": price, "slot": row.record.slot.replace("_", " ").replace("+", "/"),
                    "armor": row.record.rating, "now": pack.name(have) if have else "nothing",
                    "armor_now": have.record.rating if have else 0.0})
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
    for _ in range(TRIES):
        row = next((o for o in loot._menu(session).get("options") or ()
                    if o.get("label") == label and _in_view(o) and (price is None or _costs(o, price))), None)
        if row is None:
            return "gone"
        if menus.obtain(run, "buy", row, count).effect.items:
            return "bought"
        if loot._menu(session).get("kind") in ("quantity", "message"):
            return "stuck"
    return "gone"


def _like(want: str, names: set[str]) -> list[str]:
    """Goods that go by nearly this name: one has all the words of the other, and at least two. The deed of
    Battlehorn Castle speaks of the castle's barracks, and its merchant sells "Battlehorn Barracks"."""
    meant = set(re.findall(r"\w+", want.casefold()))
    found = ((name, set(re.findall(r"\w+", name.casefold()))) for name in names)
    return sorted(name for name, words in found
                  if min(len(words), len(meant)) > 1 and (words <= meant or meant <= words))


def _meant(session: Any, want: str, like: list[str]) -> str | None:
    """The one ware here that this name can stand for: nothing in the game is called exactly that. Veyra asked
    five times for the "Deepscorn Bedroom", was asked back each time whether she meant the "Deepscorn Bedroom
    Area", and the run stalled. A "Steel Bow" is a thing of its own, and no "Fine Steel Bow"."""
    names = getattr(getattr(session, "names_index", None), "names", None)
    if not names or len(like) != 1 or any(name.casefold() == want for name in (*names.values(), *like)):
        return None
    return like[0]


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
    seen: set[str] = set()

    def meant(name: str) -> bool:
        seen.add(name)
        return name.casefold() == want

    for tab in TABS if _side(run, "container") else ():
        for row in menus.rows(run, "container", meant, tab=tab)[:1]:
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
                short = None not in (price, purse) and price > purse
                return end("not_bought", item=row["label"], your_gold=gold, hint=(
                    f"It costs {price:.0f} gold, and you have {purse:.0f}." if short else
                    "They have it and you can pay for it, but the click did not take. Ask for it once more."))
            worn = []
            if not stay and row["stats"].get("armor") is not None and _leave(run):
                from vibqa.play import chores

                worn = run.wear([n for n in chores.better_carried(session) if n.casefold() == want])
            return end("bought", item=row["label"], count=got, your_gold=gold,
                       **({"put_on": worn} if worn else {}))
    like = _like(want, seen)
    if name := _meant(session, want, like):
        out = buy(session, name, count, stay=stay, share=share)
        return {**out, "steps": run.steps + out["steps"], "frames": run.frames + out["frames"],
                "asked_for": item}
    wants = sorted(name for name in seen if quest_things.named(session, name.casefold()))
    return end("not_for_sale", item=item, **({"they_have": like} if like else {}),
               **({"for_your_quests_they_have": wants} if wants else {}),
               hint=f"Nothing here has that name. Did you mean {', '.join(like)}?" if like else
               "They do not have it. You saw the whole stock.")


def _leave(run: Any) -> bool:
    from vibqa.play import chores  # it imports loot, as this module does

    return chores._leave_smith(run)


def _fed(session: Any) -> dict[str, float]:
    """Merchant to the hour their food was last bought or looked for."""
    return ledger(session).setdefault("fed", {})


def _refilled(session: Any, seen: dict[str, float], merchant: str) -> bool:
    return loot._hours(session) - seen.get(merchant, -math.inf) >= loot.REFILL_HOURS


def _looked(session: Any) -> dict[str, float]:
    """Merchant to the hour their armor was looked through. Saved with the storage state."""
    return ledger(session).setdefault("looked", {})


def _prices(session: Any) -> dict[str, float]:
    """Slot to the least a shop has asked for something better there. Saved with the storage state."""
    return ledger(session).setdefault("prices", {})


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
    return ledger(session).setdefault("off_duty", {})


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
    seen = ui_memory(session).sold_out.get((merchant, name))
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
                answer = menus.option(asked, "yes") if ours else menus.option(asked, "no", "ok")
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
    if (at := menus.option(loot._menu(session), SPELLS.casefold())) is not None and run.pick(at) == "clicked":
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
    if out["outcome"] == "done" and (leave := menus.option(loot._menu(session), "exit")) is not None:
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
            ui_memory(session).sold_out[merchant, name] = loot._hours(session)
        out.setdefault("errand", {})[name] = (
            f"bought {got['count']}" if got["outcome"] == "bought" else
            f"they have it for {got['price']} gold, more than half of yours. To buy it: Barter, then "
            f"{{\"type\": \"buy\", \"item\": \"{name}\"}}" if got["outcome"] == "dear" else
            "not on their shelves" + (f". They have {', '.join(got['they_have'])}" if got.get("they_have")
                                      else "") if got["outcome"] == "not_for_sale" else "not bought")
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
            ui_memory(session).sold_out[merchant, "Repair Hammer"] = loot._hours(session)
        if got["outcome"] == "bought":
            out.setdefault("bought", {})["Repair Hammer"] = got["count"]
            out["your_gold"] = got["your_gold"]
    if souls and out["outcome"] == "done":
        from vibqa.play import recharge

        ui_memory(session).sold_out[merchant, recharge.FILLED] = loot._hours(session)
        parts.append(got := recharge.buy(session))
        if got["bought"]:
            out.setdefault("bought", {}).update(got["bought"])
            out["your_gold"] = got["your_gold"]
    if out["outcome"] == "done" and not out.get("better_than_yours"):
        leave = menus.option(loot._menu(session), "exit")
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
    fence = commerce.is_fence(session, name=str(merchant))
    needs_fence = sorted(name for name, r in rows.items() if r.get("stolen") and not fence)
    sellable = {name: r for name, r in rows.items() if fence or not r.get("stolen")}
    if not set(sellable) - set(refusals(session).get(str(merchant)) or ()):
        # rt_shara_04 and 05 went through all pages of Borba's with nothing to sell, 40 clicks (AI-540).
        return {"outcome": "nothing_to_sell", "steps": 0, "frames": 0, "sold": {},
                **({"needs_fence": needs_fence[:8]} if needs_fence else {}),
                "hint": ("Ordinary merchants will not buy stolen items; take those to a Thieves Guild fence."
                         if needs_fence else
                         "You carry nothing you would sell to them." if not sellable else
                         "They do not buy what you have to sell. Another kind of merchant may.")}
    outcome = "done" if _side(run, "inventory") else "stuck"
    tried: set[tuple] = set()
    for _ in range(CLICKS if outcome == "done" else 0):
        # One stack after another, in the order of the tabs, for each sale can change what the rest is for.
        found = [(TABS.index(holdings.tab(r).casefold()), name, r) for r, name, _ in holdings.leaving(
            holdings.Pack(session)) if name in sellable and (r.form_id, repr(r.stack.health), r.stack.charge,
                                                             r.stack.count) not in tried]
        if not found:
            break
        tab, name, row = min(found, key=lambda f: f[:2])
        tried.add((row.form_id, repr(row.stack.health), row.stack.charge, row.stack.count))
        done = menus.transact(run, "sell", row.stack, name, row.leaving, record=row.record, tab=TABS[tab])
        if loot._menu(session).get("kind") != "container":
            outcome = "menu_changed" if done.cause.value == "menu" else "stuck"
            break
    after = loot.belongings_counts(session)
    sold = {session.name_of(None, f) or f: n - after.get(f, 0) for f, n in before.items()
            if after.get(f, 0) < n and f != "0000000F"}
    now = (loot._menu(session).get("barter") or {}).get("your_gold")
    held = unused(session)  # what is still there. A brew's stacks share a name, so ask by name again
    left = [n for n, r in sellable.items()
            if n not in sold and (held.get(n) or {}).get("count", 0) >= r["count"]]
    if merchant and outcome == "done":
        refusals(session)[str(merchant)] = left
    return {"outcome": outcome, "steps": run.steps, "frames": run.frames, "sold": sold,
            **({"gold_gained": now - gold} if type(now) is int and type(gold) is int else {}),
            **({"not_bought_here": left[:8]} if left else {}),
            **({"needs_fence": needs_fence[:8]} if needs_fence else {})}
