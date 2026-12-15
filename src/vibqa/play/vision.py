"""Developer map queries. Only live references qualify for interaction, never map guesses."""

from __future__ import annotations

import math
import re
from typing import Any

from vibqa.play import protocol as P
from vibqa.play import skills

_LIMIT = 8
_GROUPS = {
    "door": {"DOOR"},
    "person": {"NPC_"},
    "npc": {"NPC_"},
    "actor": {"NPC_", "CREA"},
    "creature": {"CREA"},
    "container": {"CONT"},
    "item": set(P.NEARBY_OTHER) - {"CONT", "FLOR", "ACTI"},
    "loot": {"CONT", "NPC_", "CREA"},
    "enemy": {"NPC_", "CREA"},
    "corpse": {"NPC_", "CREA"},
}


def _live(session: Any, query: str) -> list[dict[str, Any]]:
    matches = []
    group = _GROUPS.get(query)
    for obj in P.nearby_raw(session.cur):
        kind = obj["type"]
        if not kind:
            continue
        actor = kind in ("NPC_", "CREA")
        if actor and obj["dead"] not in (0, 1):
            continue
        name = session.name_of(obj["ref"], obj["base"]) or kind
        if group:
            if kind not in group:
                continue
            if query in ("loot", "corpse") and actor and not obj["dead"]:
                continue
            if query == "enemy" and (obj["dead"] or not obj["hostile"]):
                continue
        elif (
            query != obj["ref"].lower()
            and not re.search(r"\b" + re.escape(query), name.casefold())
            and query != kind.lower()
        ):
            continue
        hit = dict(ref=obj["ref"], type=kind, name=name, pos=obj["pos"], static=False)
        if actor:
            hit["dead"] = bool(obj["dead"])
            if obj["hostile"] is not None:
                hit["hostile"] = bool(obj["hostile"])
        matches.append(hit)
    return sorted(matches, key=lambda hit: math.dist(session.cur["pos"], hit["pos"]))


def enter(history: list[str], cell_id: str) -> None:
    cell = P.fmt_id(P.parse_hex_id(cell_id))
    if cell and (not history or history[-1] != cell):
        history.append(cell)
        del history[:-5]


def door_context(world: Any, history: list[str], ref: str) -> dict[str, Any]:
    if not world or not hasattr(world, "door_destination"):
        return {}
    dest = world.door_destination(ref)
    if not dest:
        return {"passage": "local gate"} if dest == "" else {}
    out = {"leads_to": world.place(dest) or dest}
    if len(history) > 1 and history[-2] == dest:
        out["back_to_previous"] = True
    elif dest in history:
        out["visited"] = True
    return out


def orient(session: Any, visible: dict[str, Any]) -> None:
    """A return route can be intentional. Describe it without disabling any door."""
    history = session.area_history
    if len(history) > 1:
        visible["recent_areas"] = [session.world.place(c) or c for c in history]
        if history[-1] in history[:-1]:
            visible["revisit"] = (
                "You returned to a recent area. Check whether this helps the unfinished objective."
            )
    for item in [visible.get("target"), *visible.get("nearby", [])]:
        if item and item.get("type") == "DOOR":
            item.update(door_context(session.world, history, item.get("ref")))


def preview(session: Any, point: list[float]) -> dict[str, Any]:
    grid = skills.nav_for(session, session.cur)
    if not grid:
        return {"path": "unknown"}
    origin = session.cur["pos"]
    detour = skills.detour(session, grid, session.cur, point, [])
    descent = [] if detour else skills._descent(session, grid, origin, point, [])
    path = detour or descent or skills._route(grid, origin, point, [], off_factor=skills.OFF_GRID_LAND)
    if not path:
        return {"path": "no grid route confirmed"}
    drops = [round(a[2] - b[2]) for a, b in zip(path, path[1:], strict=False) if a[2] - b[2] >= 100]
    sample = [
        path[round(i * (len(path) - 1) / max(1, min(5, len(path)) - 1))] for i in range(min(5, len(path)))
    ]
    return {
        "path": [[round(v) for v in p] for p in sample],
        **({"possible_one_way_drops": drops} if descent else {}),
        **({"possible_detour": True} if detour else {}),
    }


def survey(session: Any, query: str) -> list[dict[str, Any]]:
    """Live hits first, then master-file destinations. A path query samples nearby graph branches."""
    obs, world = session.cur, session.world
    cell = P.fmt_id(P.parse_hex_id(obs.get("cell_id")))
    pos = obs.get("pos")
    if not cell or not pos:
        return []
    term = query.strip().casefold()
    path_query = term.startswith("path to ")
    if path_query:
        term = term.removeprefix("path to ").strip()
        if not term:
            return []
    if term.endswith("s") and term[:-1] in _GROUPS:
        term = term[:-1]
    if term == "enemies":
        term = "enemy"
    hits: list[dict[str, Any]] = []
    if world and term in ("exit", "exits", "exit door", "exit doors"):
        history = getattr(session, "area_history", [])
        previous = history[-2] if len(history) > 1 else None
        live_doors = {hit["ref"]: hit for hit in _live(session, "door")}
        hits = [
            live_doors.get(door["ref"], door)
            for door in world.exits(cell, pos, previous, _LIMIT)
        ]
    elif term in ("path", "paths"):
        grid = skills.nav_for(session, obs)
        if grid:
            # Prefer junctions and endpoints beyond the immediate arrival radius.
            nodes = [(d, i) for d, i in grid.near(*pos[:2], 2000) if d > skills.ARRIVE_DIST]
            nodes.sort(key=lambda x: (len(grid.adj[x[1]]) == 2, x[0]))
            for _, i in nodes[:_LIMIT]:
                hits.append(
                    dict(
                        type="PATH",
                        pos=list(grid.pts[i]),
                        cell=cell,
                        static=True,
                        connections=len(grid.adj[i]),
                    )
                )
    else:
        hits = _live(session, term)
        if world and len(hits) < _LIMIT and term not in ("enemy", "corpse", "loot"):
            live = {obj["ref"] for obj in P.nearby_raw(obs)}
            actors = {h["name"].casefold() for h in hits if "dead" in h}
            for hit in world.search(term, cell, pos, limit=_LIMIT):
                if hit.get("ref") in live or (hit["type"] == "SPAWN" and hit["name"].casefold() in actors):
                    continue
                if (
                    term not in _GROUPS
                    and term not in ("spawn", "place")
                    and not re.search(r"\b" + re.escape(term), hit["name"].casefold())
                    and term != hit["type"].lower()
                ):
                    continue
                hits.append(hit)
    results = []
    for i, hit in enumerate(hits[:_LIMIT]):
        leg = hit.get("getting_there") or hit
        local = not hit["static"] or leg["cell"] == cell or (world and world.same_space(cell, leg["cell"]))
        point = (
            leg.get("approach")
            or (
                skills.interaction_approach(session, leg.get("ref"), leg["type"], leg.get("pos"))
                if local
                else None
            )
            or leg.get("pos")
        )
        row = {**hit, "i": i, "can_approach": bool(local and point)}
        if leg["type"] == "DOOR":
            row.update(door_context(world, getattr(session, "area_history", []), leg.get("ref")))
        if row["can_approach"]:
            if path_query and i == 0:
                row.update(preview(session, point[:3]))
            row["leg_dist"] = round(math.dist(pos[:2], point[:2]))
            row["leg_bearing"] = round(P.bearing_deg(pos, P.yaw_deg_of(obs) or 0, point))
        results.append(row)
    return results


def compact(hits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One short destination per option. Keep exact geometry and route data on the harness."""
    out = []
    for hit in hits:
        row = {
            k: hit[k]
            for k in (
                "i",
                "name",
                "type",
                "static",
                "dead",
                "hostile",
                "cell",
                "connections",
                "leads_to",
                "back_to_previous",
                "visited",
                "passage",
                "path",
                "possible_one_way_drops",
                "possible_detour",
            )
            if k in hit
        }
        if hit.get("ref") and not hit["static"]:
            row["ref"] = hit["ref"]
        if hit.get("pos"):
            row["pos"] = [round(v) for v in hit["pos"]]
        if hit.get("getting_there"):
            row["via"] = hit["getting_there"]["name"]
        if hit["can_approach"]:
            row.update(dist=hit["leg_dist"], bearing_deg=hit["leg_bearing"])
        else:
            row["no_route"] = True
        out.append(row)
    return out


def approach(session: Any, hit: dict[str, Any]) -> dict[str, Any]:
    """Only the first leg is actionable. Load doors require a separate activate turn."""
    if not hit["can_approach"]:
        return {"outcome": "no_route", "frames": 0, "steps": 0}
    leg = hit.get("getting_there") or hit
    ref = leg.get("ref")
    if ref and (not hit["static"] or leg["type"] == "DOOR"):
        if any(r["ref"] == ref for r in P.nearby_raw(session.cur)):
            return skills.go_to(session, ref, open_gates=bool(getattr(session, "navigation", None)))
    door = ref if leg["type"] == "DOOR" else None
    point = leg.get("approach") or leg["pos"]
    return skills.travel(session, point[:3], door=door)
