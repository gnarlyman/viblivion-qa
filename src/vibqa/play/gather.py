"""Sweep nearby wild plants in one action (AI-274).

The user's rule is to stock at least 10 of each ingredient before brewing, by scouring the landscape
(5 while practicing below Alchemy 25: `preparation.batch_size`).
With one model turn to walk to a plant and another to activate it, DeepSeek v15bj
(`20261218_203916_060b`) gained 6 ingredients in 84 turns. This skill walks to each loaded, unpicked,
unowned plant nearest first, harvests it, and stops on danger or a menu.
"""

from __future__ import annotations

import dataclasses
import math
from collections.abc import Iterable
from typing import Any

from vibqa.play import afoot, belongings, errands, hazards, preparation, readiness, skills, trip, world_map
from vibqa.play import protocol as P
from vibqa.play.state import world_memory
from vibqa.play.ui.memory import ui_memory

GATHER_RADIUS = 2500.0  # loaded plants within this distance are visited
OPP_RADIUS = 1200.0  # opportunistic nearby sweep radius when potions are already stocked or in own_life
HINTS = {
    **dict.fromkeys(("no_plants", "none_left"), "No unpicked wild plants are loaded nearby."),
    "no_room": "You can carry nothing more: one more thing and you cannot walk. First sell, store or drop "
               "what you do not use.",
}
SATURATED_HINT = ("You already carry plenty of healing potions and need no gathering trip. "
                  "Leave foraging alone and go on with your quests.")
BUDGET_HINT = ("You have already made several gathering trips without brewing a new batch. "
               "Brew what pairs in your pack, buy cheap food from an innkeeper, or go on with a quest.")
PICK_CLEAR = 900.0  # no hostile this near while a plant is picked
GATHER_MAX = 12  # plants per action, so the model regains control regularly
OPP_MAX = 5  # plants per opportunistic sweep
GATHER_TRIP_CAP = 3  # consecutive overland gathering-ground walks before pausing further trips
# Frames walked in a row for things never reached before a sweep ends. In Leyawiin the plants behind a garden
# wall cost life_01_007 about 370 each, six times.
LOST_WALK = 600
BESIDE_IT = 300.0  # another plant this near to one she could not get to is behind the same thing
PICK_FRAMES = 30  # the game hands it over at once. The usual 180 had her stand there for three seconds
PICK_LOOK = 8  # so look after these, and give the rest only to a plant that has given nothing yet (AI-847)


def _key(ref: Any) -> str:
    return str(ref or "").upper().replace("0X", "")


GROUND_REACHED = 1500.0  # within this of a ground's centre, sweep it
GROUND_WALK_MAX = 30000.0  # a ground farther than this, from where the map sets her down, is not worth it
GROUND_PROGRESS = 200.0  # a gather walk that closes less than this is stuck


def _forage_budget(session: Any, only: str | None) -> str:
    """Classify gathering scope so stocked / questing characters never leave dungeons for herbs (AI-1087)."""
    if (only or "").strip():
        return "quest_or_named"
    obs = getattr(session, "cur", None) or {}
    if readiness.potions_plenty(session, obs) and not preparation.mind_short(session):
        return "saturated"
    if (readiness.own_life(session)
            or (preparation.potions_met(session) and not preparation.mind_short(session))
            or afoot.quest(session, obs) is not None):
        return "opportunistic"
    return "campaign_stock"


def _for_the_quest(session: Any, wanted: Iterable[str]) -> str | None:
    """Where the next plant grows that a quest asks for. batch1_knight_216 needed 25 more Nirnroots, asked to
    gather, and was told to leave foraging alone."""
    ingredients = getattr(getattr(session, "magic", None), "ingredients", None) or {}
    grows = {name for name, _, plants in ingredients.values() if plants}
    for name in sorted(grows & set(wanted)):
        if ground := _next_ground(session, name):
            place = ground.get("near") or "the wilderness"
            return (f"No {name} within reach here. The next grows near {place}, {ground['dist']} units off: "
                    f'gather with the query "{name}" walks there and picks it.')
    return None


def _in_dungeon(session: Any) -> bool:
    """Inside a non-city interior (cave, mine, ruin, gate tower): never walk outside just to pick herbs."""
    obs = getattr(session, "cur", None) or {}
    return P.is_interior(obs) and afoot.in_city(session, obs) is False


def gather(session: Any, only: str | None = None) -> dict[str, Any]:
    """Sweep loaded plants; when none are left, walk on to the next healing-plant ground if genuinely needed.

    DeepSeek v15bn (`20261218_213003_ee58`) was told to "travel to Near Gottshaw Inn" while
    standing at Gottshaw Inn, and called gather nine more times on the swept ground. The place
    name does not lead anywhere, so gather now walks to the ground's position itself. A far one it goes to
    by the map. From a room or a walled city she has to leave first, and onward.py does that.

    A ground belongs to what was asked for. The Mandrake that batch1_knight_136 had asked for by name was in
    her pack already, and "gather" beside Camp Ales took her back across the province to where it grows
    (AI-954). In own_life or once healing potions are stocked, gather stays strictly local and never ejects
    from dungeons or travels to far grounds (AI-1087).
    """
    if (wish := (only or "").strip().casefold()) != getattr(session, "gather_wish", ""):
        session.gather_wish, session.gather_ground = wish, None
    mode = _forage_budget(session, only)
    obs = getattr(session, "cur", None) or {}
    pot_now = readiness.healing_stock(session, obs)[0] if readiness.items_read(obs) else None
    if only or (pot_now is not None and pot_now > getattr(session, "gather_last_potions", pot_now)):
        session.gather_trips = 0
    if pot_now is not None:
        session.gather_last_potions = pot_now

    if mode == "saturated":
        session.gather_ground = None
        quest_flora = errands.things(session)
        if not quest_flora:
            return {"outcome": "no_plants", "steps": 0, "frames": 0, "plants_visited": 0,
                    "harvested": 0, "gained": {}, "visited": [], "hint": SATURATED_HINT}
        res = _sweep(session, only, radius=OPP_RADIUS, limit=OPP_MAX, allowed_names=quest_flora,
                     skip_next_ground=True)
        if not res.get("plants_visited") and res.get("outcome") == "no_plants":
            res["hint"] = _for_the_quest(session, quest_flora) or SATURATED_HINT
        return res

    if mode == "opportunistic":
        session.gather_ground = None
        return _sweep(session, only, radius=OPP_RADIUS, limit=OPP_MAX, skip_next_ground=True)

    dungeon_bound = mode == "campaign_stock" and _in_dungeon(session)
    res = _sweep(session, only, skip_next_ground=True) if dungeon_bound else _sweep(session, only)
    if dungeon_bound:
        session.gather_ground = None
        res.pop("next_ground", None)
        return res
    ground = _still_ahead(session, res, only) or res.get("next_ground")
    # life_01 and onward_try called it seven times on slopes where every plant was out of reach. life_01 also
    # asked for two mushrooms beside the road to Cloud Top, and the next ground was a map journey to Kvatch.
    # So the first time it says where the next one is, and it goes there when asked again.
    if beyond := _beyond_reach(res):
        told = bool(getattr(session, "gather_ground", None))
        ground = ground or res.get("next_ground") or _next_ground(session, only)
        if ground and not told:
            session.gather_ground = ground
            res.pop("next_ground", None)
            return {**res, "outcome": "out_of_reach", "hint": (
                "None of the plants here can be reached. " + str(ground.get("hint") or "").replace(
                    "Nothing left to pick here. ", "")).strip()}
    if not ground or res["outcome"] != "no_plants" and not beyond:
        return res
    if mode == "campaign_stock" and getattr(session, "gather_trips", 0) >= GATHER_TRIP_CAP:
        session.gather_ground = None
        res.pop("next_ground", None)
        return {**res, "outcome": "no_plants", "hint": BUDGET_HINT}
    if went := _by_map(session, ground):
        res["steps"] += went.get("steps", 0)
        res["frames"] += went.get("frames", 0)
        if went["outcome"] == "travelled":
            # From here another may be nearer. `_next_ground` leaves out what lies around her, for that is
            # mostly the ground she has just picked. Here it is the one she came for: the map took
            # shara_after_060 to the lettuce at Water's Edge, and she was sent on to Applewatch, 274,347
            # units off. Four of seven such trips ended like that (AI-477).
            res["took_the_map_to"], at = went["place"], session.cur["pos"][:2]
            ground = min(filter(None, (ground, _next_ground(session, only))),
                         key=lambda g: math.dist(at, g["pos"][:2]))
        elif int(session.cur.get("mode", 1) or 0) != 1:
            return {**res, "outcome": "menu_opened"}
    if _outside(session, ground):
        session.gather_ground = ground
        res["outcome"] = OUTSIDE
        res["hint"] = (f"The next plants grow near {ground.get('near') or 'here'}, outside. Go out through "
                       "the door or the gate, then gather again: it walks there.")
        res.pop("next_ground", None)
        return res
    start = math.dist(session.cur["pos"][:2], ground["pos"][:2])
    # Haiku v17bc (`20261219_003437_ac51` t130-t168) was sent from inside Skingrad to a ground near
    # Gottshaw Inn, 106,646 units away. Eight gather calls each ended "stuck" with the same distance
    # left. Far grounds are a trip, not a walk, and a walk that gains nothing is given up.
    if start > GROUND_WALK_MAX:
        session.gather_ground = None
        res["outcome"] = "ground_too_far"
        res["hint"] = (f"The next plant ground is near {ground.get('near') or 'a far place'}, {round(start)} "
                       "units away: too far to walk for plants. Travel or fast travel to that place "
                       "first, then gather there, or gather what grows where you are going anyway.")
        res.pop("next_ground", None)
        return res
    session.gather_ground = ground
    walk = trip.errand(session, lambda: skills.travel(session, [float(v) for v in ground["pos"]]))
    res["steps"] += walk.get("steps", 0)
    res["frames"] += walk.get("frames", 0)
    left = math.dist(session.cur["pos"][:2], ground["pos"][:2])
    res["walked_to_ground"] = {
        "near": ground.get("near"), "outcome": walk.get("outcome"), "left": round(left),
    }
    # life_01 was spoken to on the way to Dasek Moor, and the ground was written off as out of reach.
    if left > max(GROUND_REACHED, start - GROUND_PROGRESS) and walk.get("outcome") not in trip.CAME_UP:
        session.gather_ground = None
        ui_memory(session).swept_grounds.append(list(ground["pos"]))
        res["outcome"] = "ground_unreachable"
        res["hint"] = (f"The walk to the plant ground near {ground.get('near') or 'here'} got no closer "
                       f"({walk.get('outcome')}, {round(left)} units left). It cannot be walked to from "
                       "here: if you are inside a city or building, leave through its gate or door "
                       "first. That ground is dropped; gather again for another, or do something else.")
        res.pop("next_ground", None)
        return res
    if left > GROUND_REACHED:
        res["outcome"] = "walking_to_ground"
        res["hint"] = (f"Walking to the next plant ground near {ground.get('near') or 'here'}; "
                       f"{round(left)} units left. Call gather again to keep going, or deal with "
                       f"what stopped the walk ({walk.get('outcome')}).")
        res.pop("next_ground", None)
        return res
    session.gather_ground = None
    if mode == "campaign_stock":
        session.gather_trips = getattr(session, "gather_trips", 0) + 1
    ui_memory(session).swept_grounds.append(list(ground["pos"]))
    again = _sweep(session, only)
    again.update({k: res[k] for k in ("walked_to_ground", "took_the_map_to") if k in res})
    again["steps"] += res["steps"]
    again["frames"] += res["frames"]
    return again


def _still_ahead(session: Any, res: dict[str, Any], only: str | None) -> dict | None:
    """The ground she was on her way to, unless this sweep has just picked it.

    onward_try_045 was stopped on the way to one, picked it from its edge and was told of the next, 6,853
    units off. Asked again it walked to the first, where nothing was left (AI-483)."""
    ground = getattr(session, "gather_ground", None)
    if not ground or only and not belongings._named(only.strip().casefold(), list(ground["plants"])):
        return None
    if res["outcome"] != "none_left" or _outside(session, ground):
        return ground
    left = round(math.dist(session.cur["pos"][:2], ground["pos"][:2]))
    if left > MOVE_ON_DIST:
        res["next_ground"] = {**ground, "dist": left, "hint": _way({**ground, "by_map_from": None}, left)}
        return ground
    session.gather_ground = None
    ui_memory(session).swept_grounds.append(list(ground["pos"]))
    res.pop("next_ground", None)
    if after := _next_ground(session, only):
        res["next_ground"] = after
    return None


def _way(ground: dict, dist: float) -> str:
    way = f"the map to {ground['by_map_from']}, then " if ground.get("by_map_from") else ""
    return (f"Nothing left to pick here. The way to the next ground ({ground.get('near') or 'wilderness'}): "
            f"{way}{dist} units on foot. Gather again and it goes there.")


def _beyond_reach(res: dict[str, Any]) -> bool:
    """Whether this sweep tried plants and got to none of them."""
    return bool(res.get("visited")) and res["outcome"] in ("done", "none_left") and not any(
        row["walk"] in ("arrived", "at_target") for row in res["visited"])


def _outside(session: Any, ground: dict) -> bool:
    """Whether a load door lies between her and this ground."""
    world, here = getattr(session, "world", None), session.cur.get("cell_id")
    return bool(ground.get("cell") and here and hasattr(world, "same_space")
                and not world.same_space(here, ground["cell"]))


def _by_map(session: Any, ground: dict) -> dict[str, Any]:
    """The map, if a place she has been to spares her much of the way."""
    hit = {"name": ground.get("near"), "cell": ground.get("cell"), "pos": ground["pos"]}
    if not hit["cell"] or not preparation.by_map(session, hit):
        return {}
    return world_map.travel(session, str(hit["name"]), to=hit, saves=preparation.FAR)


def pick(session: Any, ref: str) -> dict[str, Any]:
    """This one plant."""
    return _sweep(session, ref=ref)


def _walled(session: Any, plants: list[tuple]) -> list[tuple]:
    """Without those behind what stopped her on the way to another. Haskill's room has walls, and stands in
    the same open land as the plants around it. Urzara ran and jumped at one of them for a minute, and then
    at the next plant behind it (AI-893). With no paths on the map everything beyond counts as behind it."""
    cell, nav = session.cur.get("cell_id"), getattr(session, "nav", None)
    stops = [s for s in ui_memory(session).plant_stops if s[0] == cell]
    if not stops:
        return plants
    known = P.parse_hex_id(str(cell or ""))
    blind = hasattr(nav, "for_cell") and nav.for_cell(known) is None

    def behind(at: list[float]) -> bool:
        for _, spot, plant in stops:
            if math.dist(at[:2], plant[:2]) < BESIDE_IT:
                return True
            a, b = ([p[i] - spot[i] for i in (0, 1)] for p in (plant, at))
            if blind and math.hypot(*b) >= math.hypot(*a) and (
                    a[0] * b[0] + a[1] * b[1] > math.sqrt(0.5) * math.hypot(*a) * math.hypot(*b)):
                return True
        return False

    return [plant for plant in plants if not behind(plant[3]["pos"])]


def _sweep(session: Any, only: str | None = None, ref: str | None = None, *,
           radius: float = GATHER_RADIUS, limit: int = GATHER_MAX,
           allowed_names: set[str] | frozenset[str] | None = None,
           skip_next_ground: bool = False) -> dict[str, Any]:
    one = _key(ref) if ref else None
    obs = session.cur
    if int(obs.get("mode", 1) or 0) != 1:
        return {"outcome": "menu_opened", "steps": 0, "frames": 0}
    harvests = getattr(getattr(session, "magic", None), "harvests", {}) or {}
    names = getattr(getattr(session, "magic", None), "ingredients", {}) or {}
    picked = world_memory(session).gathered_plants
    wanted = only.strip().casefold() if only else None
    allowed_cf = {n.casefold() for n in allowed_names} if allowed_names is not None else None
    weights = getattr(session, "weights", None) or {}
    held_counts = belongings._ingredient_counts(obs.get("possessions") or {})
    glut_ids = {fid for fid, n in held_counts.items() if fid in names and n >= preparation.GLUT}
    enough = (preparation.glut(session) | glut_ids | {
        k for k in names if weights.get(k, 0.0) > preparation.TOO_HEAVY}) if not only else set()
    start_hp = obs.get("hp")
    before = dict(held_counts)
    visited, harvested, steps, frames, lost, outcome = [], 0, 0, 0, 0, "done"
    while len(visited) < limit and lost < LOST_WALK:
        obs = session.cur
        if skills._hostiles(obs, skills.HOSTILE_NEAR):
            outcome = "hostile_near"
            break
        if belongings.full(obs):
            outcome = "no_room"
            break
        plants = []
        for row in P.nearby_raw(obs):
            if row.get("type") != "FLOR" or _key(row.get("ref")) in picked or row.get("base") not in harvests:
                continue
            if row.get("destroyed"):  # picked in an earlier session: onward_try_007 went to twelve of them
                continue
            if one and _key(row["ref"]) != one:
                continue
            kind, name = harvests[row["base"]]
            ingr_name = (names.get(kind) or ("",))[0]
            if allowed_cf is not None and not {name.casefold(), ingr_name.casefold()} & allowed_cf:
                continue
            if kind in enough or belongings.full(obs, weights.get(kind, 0.0)):
                continue
            if wanted and not belongings._named(wanted, [name, ingr_name]):
                continue
            dist = math.dist(obs["pos"][:3], row["pos"][:3])
            if dist <= radius:
                plants.append((dist, row["ref"], name, row))
        if plants and not one:
            behind = hazards.trapped(session, obs, [row for *_, row in plants])
            plants = _walled(session, [plant for plant in plants if plant[1] not in behind])
        if not plants:
            outcome = "none_left" if visited else "no_plants"
            break
        plants.sort(key=lambda plant: plant[:2])
        first = skills.next_at_hand(obs, [plant[3] for plant in plants])[0]
        _, ref, name, _ = next(plant for plant in plants if plant[3] is first)
        picked.add(_key(ref))
        ui_memory(session).light_walk = True
        try:
            walk = skills.go_to(session, P.fmt_id(P.parse_hex_id(ref)) or ref)
        finally:
            ui_memory(session).light_walk = False
        steps += walk.get("steps", 0)
        frames += walk.get("frames", 0)
        obs = session.cur
        row = {"ref": ref, "plant": name, "walk": walk.get("outcome")}
        visited.append(row)
        if walk.get("outcome") not in ("arrived", "at_target") or _key(skills._target_ref(obs)) != _key(ref):
            if walk.get("outcome") in ("hostile_near", "hp_drop", "menu_opened", "hazard_near", "fell"):
                outcome = walk["outcome"]
                if outcome == "hostile_near":
                    picked.discard(_key(ref))  # return to this plant after the fight
                break
            if walk.get("outcome") == "stuck":
                ui_memory(session).plant_stops.append(
                    (obs.get("cell_id"), list(obs["pos"]), list(first["pos"])))
            lost += walk.get("frames", 0)
            continue
        lost = 0
        if obs.get("crime_warning"):
            row["skipped"] = "owned"
            continue
        if skills._hostiles(obs, PICK_CLEAR):
            picked.discard(_key(ref))
            outcome = "hostile_near"  # picking holds still for three seconds: nat_01_s lost 17 health to it
            break
        have = belongings._ingredient_counts(obs.get("possessions") or {})
        press = dataclasses.replace(P.compile_action({"type": "activate"}, session.seq), frames=PICK_LOOK)
        obs = session.step(press, "gather_activate")
        steps += 1
        frames += int(obs.get("frames_run", 0))
        if int(obs.get("mode", 1) or 0) == 1 and have == belongings._ingredient_counts(
                obs.get("possessions") or {}):
            obs = session.step(P.TurnFile(session.seq, PICK_FRAMES - PICK_LOOK, False), "gather_wait")
            steps += 1
            frames += int(obs.get("frames_run", 0))
        if int(obs.get("mode", 1) or 0) != 1:
            outcome = "menu_opened"
            break
        got = sum(belongings._ingredient_counts(obs.get("possessions") or {}).values()) - sum(have.values())
        row["got"] = max(0, got)
        harvested += row["got"]
        hp = obs.get("hp")
        if isinstance(start_hp, (int, float)) and isinstance(hp, (int, float)) and hp < start_hp * 0.75:
            outcome = "hp_drop"
            break
    after = belongings._ingredient_counts(session.cur.get("possessions") or {})
    gained = {
        (names.get(fid) or (fid,))[0]: after[fid] - before.get(fid, 0)
        for fid in after if after[fid] > before.get(fid, 0)
    }
    extra = {}
    if not one and not skip_next_ground and outcome in ("no_plants", "none_left") and (
            ground := _next_ground(session, only)):
        # DeepSeek v15bk (`20261218_205320_faeb`) called gather 12 more times in the same spot
        # after it came back empty; name the next place to go instead.
        extra["next_ground"] = ground
    return {
        **extra,
        "outcome": outcome, "steps": steps, "frames": frames, "plants_visited": len(visited),
        "harvested": harvested, "gained": gained, "visited": visited[-6:],
        **({"hint": HINTS[outcome]} if outcome in HINTS else {}),
    }


OUTSIDE = "ground_outside"
MOVE_ON_DIST = 3000.0  # a gathering ground closer than this is the one just swept


def _next_ground(session: Any, only: str | None = None) -> dict | None:
    """The nearest healing-plant ground away from here, from the master file's placements, or the nearest
    where the plant she asked for grows."""
    ingredients = getattr(getattr(session, "magic", None), "ingredients", None) or {}
    rank = (((getattr(session, "saved_stats", None) or {}).get("skills") or {}).get("Alchemy")) or 0
    # In preparation, once Aloe is usable, walk to plants we can brew now. At 25 the next
    # rank would send us to Fly Amanita and Lavender, whose healing effect needs Alchemy 50.
    slots = min(4, 2 + int(rank) // 25)
    preparing = preparation.active(getattr(session, "goal", None))
    if preparing:
        slots = max(2, min(4, 1 + int(rank) // 25))
    # With her healing potions brewed she gathers for practice: what goes with the piles in her pack.
    mates = preparation.mates(session) if preparing and not only and preparation.potions_met(session) else {}
    for among in ([set(mates)] if mates else []) + [set()]:
        grounds = belongings._gathering_grounds(
            session, ingredients, "restore health", slots, only=(only or "").strip().casefold() or None,
            skip=ui_memory(session).swept_grounds, among=among)
        away = [g for g in grounds if g.get("dist", 0) > MOVE_ON_DIST or _outside(session, g)]
        if away:
            break
    if not away:
        return None
    best = min(away, key=lambda g: g["dist"])
    return {**best, "hint": _way(best, best["dist"])}
