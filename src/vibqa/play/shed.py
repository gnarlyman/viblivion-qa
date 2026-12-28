"""Putting spare weight down when a Burden pins her in a fight, and taking it back afterwards (AI-504).

Over the carry limit the game lets her neither walk nor make a power attack: of 69 ordered so in recorded
fights none came, and she stood still on 77 of 100 looks (30 otherwise). Gable the Traitor's blade adds 37 for
half a minute with every hit and drains 3 health a second meanwhile. Six replays against him were lost so, 27
units of spare weapons on her back. The inventory stops time, so putting a thing down costs no blow.
"""

from __future__ import annotations

import math
from typing import Any

from vibqa.play import protocol as P

MOST = 3  # things put down at once
NEAR = 1500.0  # she goes back for them this far
WAIT_S = 45.0  # for the Burden to wear off before she takes them back: it lasts half a minute
LIGHTEST = 1.0  # not worth a click in a fight
IN_VAIN = 2  # clicks on one thing that let nothing fall: the first may only move the list
BALLAST, WORTH = 30.0, 2.0  # of one thing, and the gold each unit must bring to go to a shop
_TABS = {**dict.fromkeys(("WEAP", "AMMO"), "Weapons tab"),
         **dict.fromkeys(("ARMO", "CLOT"), "Armor and clothing tab"),
         **dict.fromkeys(("ALCH", "INGR", "APPA"), "Alchemy tab")}


def over(obs: dict[str, Any]) -> float:
    """By how much she is over the limit; 0 when she can move."""
    from vibqa.play import care

    return float((care.encumbrance(obs) or {}).get("over_by") or 0.0)


def spare(session: Any, obs: dict[str, Any]) -> list[tuple[bool, float, str, str, str]]:
    """What she could do without for a while: (is it her best weapon, weight, name, tab, form). Nothing worn,
    nothing of a quest, no staff with a shot left, no stacks (they ask how many)."""
    from vibqa.play import errands, loot, staffs

    catalog, weights = getattr(session, "apparel", None), getattr(session, "weights", None) or {}
    items = (obs.get("possessions") or {}).get("items") or ()
    names = [(P.fmt_id(P.parse_hex_id(i.get("id"))) or "", i) for i in items]
    worn = {session.name_of(None, fid) for fid, i in names if i.get("equipped")}
    keep, wanted = {staff.form for staff, _, _ in staffs.carried(session)}, errands.at_stake(session)
    weapons = catalog.weapons if catalog else {}
    best = max((weapons[fid].rating for fid, _ in names if fid in weapons), default=0.0)
    out = []
    for fid, item in names:
        name, weight = session.name_of(None, fid) or "", float(weights.get(fid) or 0.0)
        if (item.get("equipped") or item.get("count") != 1 or not name or name in worn or weight < LIGHTEST
                or fid in keep or name in wanted
                or name.casefold() in (getattr(session, "quest_names", None) or ())):
            continue
        if fid in weapons:
            out.append((weapons[fid].rating >= best, weight, name, "Weapons tab", fid))
        elif catalog and fid in catalog.by_id:
            out.append((False, weight, name, "Armor and clothing tab", fid))
        elif loot._apparatus(name):
            out.append((False, weight, name, "Alchemy tab", fid))
    return out


def choose(session: Any, obs: dict[str, Any], need: float) -> list[tuple[bool, float, str, str, str]]:
    """The one lightest thing that is enough. Else a few, the heaviest first. Her best weapon only when the
    rest is not enough. [] if nothing frees her."""
    rows = spare(session, obs)
    for pool in ([r for r in rows if not r[0]], rows):
        if enough := [r for r in pool if r[1] >= need]:
            return [min(enough)]
        some, total = [], 0.0
        for row in sorted(pool, key=lambda r: (r[0], -r[1]))[:MOST]:
            some.append(row)
            total += row[1]
            if total >= need:
                return some
    return []


def ballast(session: Any, obs: dict[str, Any]) -> list[tuple[int, str, str, str]]:
    """Heavy things that nothing asks for and nobody pays for: (1, name, tab, form). "Oh, just drop it
    anywhere", said Deetsan of the Ring of Burden, and rt_shara_05 carried its 150 on with no room for
    anything else (AI-539)."""
    from vibqa.play import market

    prices, goods = getattr(session, "commerce", None) or {}, market.unused(session)
    return [(1, name, tab, fid) for best, weight, name, tab, fid in spare(session, obs)
            if weight >= BALLAST and not best and name not in goods
            and float((prices.get(fid) or {}).get("base_value") or 0.0) < WORTH * weight]


def least(session: Any, obs: dict[str, Any], need: float) -> list[tuple[int, str, str, str]]:
    """What to leave for good to walk again: (how many, name, tab, form). First what she would only sell, then
    spare gear, hammers beyond the few for the field, a worse tool for brewing beside a better one, plants and
    the other tools. Within each the least gold for its weight goes first. What is under 1 in all costs as
    many clicks as a cuirass, so it comes late, and the mortar last of all. [] if all of it is not enough.

    rt_shara_04 stood in the well with the Ring of Burden, 81 over. Her spare gear and goods were one short of
    that, so nothing was dropped, ten hammers and a bag of plants stayed in the pack, and the run ended. Then
    rt_shara_05 took two minutes to throw away 25 kinds of plants, one by one (AI-536)."""
    from vibqa.play import chores, errands, loot, market

    prices, weights = getattr(session, "commerce", None) or {}, getattr(session, "weights", None) or {}
    goods, rows = market.unused(session), []
    held = errands.at_stake(session)

    def heft(fid: str) -> float:  # of her own brews no table tells it
        return float(weights.get(fid) or (market.BREW_WEIGHT if fid.startswith("FF") else 0.0))

    for item in (obs.get("possessions") or {}).get("items") or ():
        fid = P.fmt_id(P.parse_hex_id(item.get("id"))) or ""
        name, weight = session.name_of(None, fid) or "", heft(fid)
        count, kind = int(item.get("count") or 0), P.FORM_TYPES.get(item.get("ft"))
        if not name or weight <= 0 or item.get("equipped"):
            continue
        if name in goods:
            rows.append((0, fid, name, _TABS.get(kind, "Miscellaneous tab"), weight,
                         min(count, goods[name]["count"])))
        elif P.parse_hex_id(fid) == chores.HAMMER:
            rows.append((2, fid, name, "Miscellaneous tab", weight, count - chores.KEEP_HAMMERS))
        elif kind == "INGR" and name not in held and fid not in market.bound(session):
            rows.append((4, fid, name, "Alchemy tab", weight, count))
    rows = [(6, *row[1:]) if row[0] in (0, 4) and row[4] * row[5] < LIGHTEST else row for row in rows]
    more = [row for row in spare(session, obs) if not row[0] and row[2] not in goods]
    useless = {fid for *_, fid in ballast(session, obs)}
    tools = [tool for row in more if (tool := loot._apparatus(row[2]))]
    for _, weight, name, tab, fid in more:
        tier = -1 if fid in useless else 1
        if tool := loot._apparatus(name):
            worse = any(kind == tool[0] and grade > tool[1] for kind, grade in tools)
            tier = 3 if worse else 7 if tool[0] == "mortar" else 5
        rows.append((tier, fid, name, tab, weight, 1))

    def price(fid: str) -> float:
        return float((prices.get(fid) or {}).get("base_value") or 0.0)

    chosen, left = [], need
    for tier, fid, name, tab, weight, count in sorted(rows, key=lambda r: (r[0], price(r[1]) / r[4])):
        if left > 0 and count > 0:
            some = min(count, math.ceil(left / weight))
            chosen.append((tier, some, name, tab, fid))
            left -= some * weight
    if left > 0:
        return []
    for row in sorted(chosen, key=lambda r: (-r[0], -price(r[4]) * r[1])):  # what turned out not to be needed
        if left + row[1] * heft(row[4]) <= 0:
            chosen.remove(row)
            left += row[1] * heft(row[4])
    return [row[1:] for row in chosen]


def lighten(session: Any) -> dict[str, Any]:
    """The `drop` action without an option. With the Ring of Burden in her pack an `rt-play` character turned
    pages for 75 decisions and let go of the best she had (AI-529)."""
    from vibqa.play import loot

    run = loot._Search(session)

    def end(outcome: str, **more: Any) -> dict[str, Any]:
        return {"outcome": outcome, "steps": run.steps, "frames": run.frames, **more}

    need = over(session.cur)
    todo = least(session, session.cur, need) if need else ballast(session, session.cur)
    if not need and not todo:
        return end("not_over_encumbered")
    if not todo:
        return end("not_enough", hint="All spare things together are too light. Open the inventory and "
                                      "choose what to give up, the heaviest first.")
    if session.cur.get("mode") == 1:
        run.step({"type": "press", "key": "inventory"}, "shed_open")
    down: dict[str, int] = {}
    _let_fall(session, run, todo, down)
    # What her own brews weigh is a guess, so look again once.
    if (need := over(session.cur)) and (todo := least(session, session.cur, need)):
        _let_fall(session, run, todo, down)
    run.close()
    left = over(session.cur)
    return end("still_over_encumbered" if left else "lightened", dropped=down,
               **({"over_by": left} if left else {}))


def named(session: Any, what: str) -> list[tuple[int, bool, str, str, str]]:
    """The things in her pack that this name can mean: (words the name has more, in use, name, tab, form)."""
    from vibqa.play import belongings

    want, held = belongings._name_words(what), []
    for item in (session.cur.get("possessions") or {}).get("items") or ():
        fid = P.fmt_id(P.parse_hex_id(item.get("id"))) or ""
        name = session.name_of(None, fid) or ""
        words = belongings._name_words(name)
        if want and want <= words and item.get("count"):
            tab = _TABS.get(P.FORM_TYPES.get(item.get("ft")), "Miscellaneous tab")
            held.append((len(words - want), bool(item.get("equipped")), name, tab, fid))
    return held


def to_wear(session: Any, what: str) -> tuple[str, bool] | None:
    """(name, whether it is on) of what she can put on or take in hand by this name, or None."""
    held = [(more, not on, name) for more, on, name, tab, _ in named(session, what)
            if tab in ("Weapons tab", "Armor and clothing tab")]
    return (min(held)[2], not min(held)[1]) if held else None


def put_on(session: Any, what: str) -> dict[str, Any]:
    """The `wear` action: she puts on one thing she carries, by its name, whatever it is worth as gear.

    A quest can want that. Kud-Ei's Dreamworld Amulet works only on somebody who sleeps with it on. Five plans
    of batch1_good_054 said to equip it, no step did, and she slept twice for nothing (AI-843)."""
    from vibqa.play import loot

    run = loot._Search(session)
    got = to_wear(session, what)
    if got is None:
        return {"outcome": "not_carried", "steps": 0, "frames": 0,
                "hint": f"She carries nothing to wear or wield that is called {what}."}
    name, on = got
    if on:
        return {"outcome": "not_needed", "steps": 0, "frames": 0, "hint": f"{name} is on already."}
    worn = run.wear([name], blunt=True)
    return {"outcome": "done" if name in worn else "not_put_on", "steps": run.steps, "frames": run.frames,
            **({"put_on": worn} if worn else {"hint": f"The game did not put {name} on."})}


def lay_down(session: Any, what: str) -> dict[str, Any]:
    """The `drop` action with the name of a thing: one of it goes on the ground where she stands.

    A quest can want that. Four Everscamps follow whoever carries their staff, until it lies at the shrine in
    Darkfathom Cave. The planner of batch1_knight wrote "drop the staff at the altar" for hours and had no
    step for it, so she stood there, looked for the altar six times and left again (AI-796)."""
    from vibqa.play import loot

    run, held = loot._Search(session), named(session, what)

    def end(outcome: str, **more: Any) -> dict[str, Any]:
        return {"outcome": outcome, "steps": run.steps, "frames": run.frames, **more}

    if not held:
        return end("not_carried", hint=f"She carries nothing called {what}.")
    _, worn, name, tab, fid = min(held)
    if worn and name not in run.take_off([name]):
        return end("worn", hint=f"{name} is in use and could not be taken off.")
    if session.cur.get("mode") == 1:
        run.step({"type": "press", "key": "inventory"}, "shed_open")
    down: dict[str, int] = {}
    _let_fall(session, run, [(1, name, tab, fid)], down)
    run.close()
    if not down.get(name):
        return end("kept", hint=f"The game does not let her put {name} down here: a quest still wants it in "
                                "her pack. Go to the exact place first.")
    loot.laid_down(session)[fid] = session.cur.get("cell_id")
    return end("done", dropped=down)


def _let_fall(session: Any, run: Any, todo: list[tuple[int, str, str, str]], down: dict[str, int]) -> None:
    """Two brews can have one name, so the row is found by the size of its stack too. batch1_knight_090 wanted
    to let go of some of 87 potions of Restore Fatigue in a fight, clicked the other 7 of that name, could not
    set the number, cancelled and began again, once for each potion (AI-875)."""
    from vibqa.play import loot, market, skills

    for count, name, tab, fid in sorted(todo, key=lambda row: (row[2], row[1])):  # as the pack lists them
        before, had = loot.belongings_counts(session).get(fid, 0), down.get(name, 0)
        gone = vain = 0
        for _ in range(count):  # a click drops one, or asks how many
            row = run.show(name, tab, onward=True, stack=before - gone)
            if row is None or row.get("equipped"):
                break
            out = skills.menu_select(session, row["i"], drop=True)
            run.steps, run.frames = run.steps + out["steps"], run.frames + out["frames"]
            asked = loot._menu(session)
            if asked.get("kind") == "quantity":
                most = next((int(t) for t in asked.get("text") or () if str(t).isdigit()), count)
                out = skills.set_quantity(session, min(count - gone, most))
                run.steps, run.frames = run.steps + out["steps"], run.frames + out["frames"]
                answer = market._option(loot._menu(session), "ok" if out["outcome"] == "set" else "cancel")
                if answer is not None:
                    run.pick(answer)
            already, gone = gone, before - loot.belongings_counts(session).get(fid, 0)
            if gone > 0:
                down[name] = had + gone
            vain = 0 if gone > already else vain + 1
            if (gone >= count or vain >= IN_VAIN
                    or out["outcome"] in ("no_option", "no_cursor", "menu_closed")):
                break


def let_go(session: Any, names: list[str]) -> list[str]:
    """Leave the armor that better armor has replaced, when both together are too much to walk with."""
    rows = [r for r in spare(session, session.cur) if r[2] in names] if over(session.cur) else []
    return _drop(session, rows, keep=False)[0]


def put_down(session: Any) -> tuple[list[str], int, int]:
    """Drop what `choose` names, or else what `least` would leave for good: a blow she cannot step away from
    costs more. Returns the names, steps and frames.

    rt_shara_46 had her Strength drained in a fight with a Necromancer, 36 over. Her one heavy spare thing was
    a second Dwarven Cuirass, which has the name of the one she wore, so she stood still for 200 seconds. The
    ordinary `drop` freed her with it in four steps right after the fight (AI-690)."""
    from vibqa.play import loot

    need = over(session.cur)
    if some := choose(session, session.cur, need):
        return _drop(session, some)
    todo = least(session, session.cur, need) if need and session.cur.get("mode") == 1 else []
    if not todo:
        return [], 0, 0
    run, down = loot._Search(session), {}
    run.step({"type": "press", "key": "inventory"}, "shed_open")
    _let_fall(session, run, todo, down)
    run.close()
    session.__dict__.setdefault("_put_down", []).extend(
        {"form": fid, "name": name, "cell": session.cur.get("cell_id")}
        for _, name, _, fid in todo if down.get(name))
    return list(down), run.steps, run.frames


def _drop(session: Any, todo: list[tuple[bool, float, str, str, str]], keep: bool = True,
          ) -> tuple[list[str], int, int]:
    """`keep`: she means to come back for it."""
    from vibqa.play import loot, skills

    if not todo or session.cur.get("mode") != 1:
        return [], 0, 0
    run, down = loot._Search(session), []
    run.step({"type": "press", "key": "inventory"}, "shed_open")
    for _, _, name, tab, fid in todo:
        row = run.show(name, tab)
        if row is None or row.get("equipped"):
            continue
        before = loot.belongings_counts(session).get(fid, 0)
        out = skills.menu_select(session, row["i"], drop=True)
        run.steps, run.frames = run.steps + out["steps"], run.frames + out["frames"]
        if loot.belongings_counts(session).get(fid, 0) < before:
            down.append(name)
            if keep:
                session.__dict__.setdefault("_put_down", []).append(
                    {"form": fid, "name": name, "cell": session.cur.get("cell_id")})
    run.close()
    return down, run.steps, run.frames


def _room(session: Any, form: str) -> bool:
    has = session.cur.get("possessions") or {}
    carried, most = has.get("carry_weight"), has.get("carry_capacity")
    if not all(isinstance(v, (int, float)) for v in (carried, most)):
        return True
    return carried + float((getattr(session, "weights", None) or {}).get(form) or 0.0) <= most


def take_back(session: Any) -> list[str]:
    """After the fight: wait for the Burden to end, and pick up what she put down here."""
    from vibqa.play import care, loot, skills

    here = [r for r in getattr(session, "_put_down", None) or () if r["cell"] == session.cur.get("cell_id")]
    if not here or session.cur.get("mode") != 1:
        return []
    run, got = loot._Search(session), []

    def safe() -> bool:
        return session.cur.get("mode") == 1 and not skills._hostiles(session.cur, skills.HOSTILE_NEAR)

    waited = 0
    while waited < WAIT_S * P.SHIM_FPS and safe() and any(
            isinstance(e, dict) and e.get("code") == "BRDN" and e.get("active") and e.get("remaining_s")
            for e in (session.cur.get("possessions") or {}).get("effects") or ()):
        run.step(None, "shed_wait", P.SHIM_FPS)
        waited += P.SHIM_FPS
    for row in here:
        if not safe() or care.encumbrance(session.cur):
            break
        if not _room(session, row["form"]):
            continue  # her Strength is still drained: it would pin her again
        lying = [e for e in P.nearby_raw(session.cur) if e["base"] == row["form"] and e["dist"] < NEAR]
        for ref in [e["ref"] for e in sorted(lying, key=lambda e: e["dist"])][:2]:
            loot._walk_to(session, ref, False)
            if skills._target_ref(session.cur) == ref and session.cur.get("crime_warning") is not True \
                    and run.pick_up():
                got.append(row["name"])
                session._put_down.remove(row)
                break
    return got
