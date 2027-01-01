"""Identify potential environmental hazards from scripted scenery and live references.

Scripts describe capability, never the current state of a trap or the source of a hit.
No quest, cell or form IDs are special. Script text never reaches the driver.
"""

from __future__ import annotations

import math
import re
from typing import Any

from vibqa.play import pits
from vibqa.play import protocol as P
from vibqa.play import zones as Z
from vibqa.play.state.memory import world_memory

UNDERFOOT = 80  # units: what goes off at that distance is trodden on


def classify(source: str, restorative_spells: dict[str, str] | None = None,
             deadly_spells: set[str] | frozenset[str] = frozenset()) -> dict:
    """Recognize damage and restorative activations. Ignore comments and disarm-only assignments."""
    code = re.sub(r";[^\r\n]*", "", source.casefold())
    risk = {}
    if pits.kills(source):
        return {"pit": True}  # AI-635
    # The broken spike trap at Kvatch sets 1, and stopped a walk six times in nine runs.
    if any(int(n) > 1 for n in re.findall(r"\bset\s+ftrapdamage\s+to\s*(\d+)\b", code)):
        risk["effect"] = "impact"
        if "playgroup forward" in code and "playgroup backward" in code:
            risk["swings"] = True  # AI-638: back and forth, for as long as it runs
    elif casts := re.findall(r"\bcast\s+(\w+)(?:[ \t,]+(\w+))?", code):
        # A script can use the trap mechanism to restore a player's health.
        # Require every cast to be understood before suppressing a warning.
        effects = {(restorative_spells or {}).get(spell) for spell, _ in casts}
        if len(effects) == 1 and None not in effects and all(who == "player" for _, who in casts):
            if re.search(r"\bbegin\s+onactivate\b", code):
                return {"restores": effects.pop()}
            return {}
        if any(spell.startswith("trap") for spell, _ in casts):
            risk["effect"] = "trap spell"
            if re.search(r"\bbegin\s+ontrigger", code) and any(spell in deadly_spells for spell, _ in casts):
                risk["deadly"] = True  # AI-788: whoever touches the area is dead
            # A player-triggered cast has no implied area of effect around
            # the placed origin. Only narrow the warning if every cast is
            # inside an explicit player trigger, never for mixed scripts.
            outside = re.sub(r"(?ms)^\s*begin\s+ontrigger\s+player\s*$.*?^\s*end\s*$", "", code)
            if not re.search(r"\bcast\b", outside) and "getdistance" not in code:
                risk["player_trigger"] = True
    elif re.search(r"\bbegin\s+ontrigger\s+player\b", code) and "getparentref" in code and "activate" in code:
        return {"trigger": True}
    elif (step := re.search(r"\bgetdistance\s+player\s*<\s*(\d+)\b", code)) and (
            "getparentref" in code and "activate" in code and int(step[1]) <= UNDERFOOT):
        return {"plate": float(step[1])}  # AI-491: it fires what it is linked to when she treads on it
    if risk:
        distances = re.findall(r"\bgetdistance\s+player\s*<=?\s*(\d+)\b", code)
        if len(distances) == 1:
            risk["proximity_check"] = int(distances[0])
    return risk


def catalog(placements, parents, forms, scripts, boxes=None, sizes=None) -> dict[str, dict]:
    """Associate trigger volumes only when they activate a known hazardous parent. `boxes`: the model, the
    scale and the turn of those whose size is known. `sizes`: the scale and the turn of any."""
    out = {}
    for ref, placed in placements.items():
        spec = forms.get(placed.base)
        if not spec:
            continue
        name, kind, script = spec
        risk = scripts.get(script)
        if not risk or risk.keys() & {"trigger", "plate", "pit"}:
            continue
        out[P.fmt_id(ref)] = row = dict(base=P.fmt_id(placed.base), name=name, type=kind, **risk)
        if risk.get("swings") and ref in (sizes or {}):
            row.update(size=round(sizes[ref][0], 3), turn=round(sizes[ref][1], 4))
        if Z.lid((boxes or {}).get(ref, ("",))[0]) and (box := _box(ref, placed, boxes)):
            row.update(zone=box, lid=True)
        if row.pop("deadly", False) and (box := _box(ref, placed, boxes)):
            row.update(cell=P.fmt_id(placed.cell), deadly=box)
    for ref, parent in parents.items():
        spec = forms.get(placements[ref].base)
        target = out.get(P.fmt_id(parent))
        if target and "effect" in target and spec and scripts.get(spec[2], {}).get("trigger"):
            out[P.fmt_id(ref)] = dict(
                name="Trigger for " + target["name"],
                type=spec[1],
                base=P.fmt_id(placements[ref].base),
                effect=target["effect"],
                linked_trap=P.fmt_id(parent),
            )
            if box := _box(ref, placements[ref], boxes):
                out[P.fmt_id(ref)]["zone"] = box
    return out


def _box(ref: int, placed, boxes) -> list | None:
    model, scale, turn = (boxes or {}).get(ref, ("", 1.0, 0.0))
    box = Z.zone(model, placed.pos, scale, turn) if model and placed.pos is not None else None
    return box and [[round(v, 3) for v in box.pos], [round(v, 1) for v in box.half], round(turn, 4),
                    box.round]


def picked(session, obs: dict) -> dict | None:
    """The live crosshair can hit moving geometry far from its placed origin."""
    target = obs.get("target")
    if obs.get("mode") != 1 or not isinstance(target, dict) or target.get("form_type") != 18:
        return None
    ref = P.fmt_id(P.parse_hex_id(target.get("ref")))
    base = P.fmt_id(P.parse_hex_id(target.get("base")))
    index = getattr(getattr(session, "world", None), "hazards", None)
    hit = index.get(ref) if ref and index else None
    if not hit or hit["type"] != "ACTI" or not base or hit["base"] != base or "linked_trap" in hit:
        return None
    if burns(hit) or "broken" in str(hit.get("name") or "").casefold():
        return None
    return dict(ref=ref, name=hit["name"], effect=hit["effect"], on_crosshair=True)


def newly_picked(session, before: dict, after: dict) -> dict | None:
    hit = picked(session, after)
    if hit and hit != picked(session, before):
        return hit
    return None


def nearby(session, obs: dict, *, limit: float = math.inf, restorative: bool = False) -> list[dict]:
    """Only live observations qualify. Use full 3D distance to separate stacked floors."""
    index = getattr(getattr(session, "world", None), "restoratives" if restorative else "hazards", None)
    if not index or not obs.get("pos"):
        return []
    found = []
    for obj in P.nearby_raw(obs):
        info = index.get(obj["ref"])
        if not info or obj["base"] != info["base"] or obj["type"] != info["type"]:
            continue
        dist = math.dist(obs["pos"], obj["pos"])
        if dist <= limit:
            found.append(dict(info, ref=obj["ref"], pos=obj["pos"], distance=round(dist)))
    return sorted(found, key=lambda x: x["distance"])


def compact(hit: dict, obs: dict) -> dict:
    row = {k: v for k, v in hit.items() if k not in ("base", "pos", "zone", "lid", "size", "turn")}
    row["bearing_deg"] = round(P.bearing_deg(obs["pos"], P.yaw_deg_of(obs) or 0, hit["pos"]))
    row["dz"] = round(hit["pos"][2] - obs["pos"][2])
    return row


def prepare(session, obs: dict, grid) -> None:
    """Keep local routes to the safe side of traps that strike whoever comes near or touches them. An
    activation volume can be mandatory, so this is a price on the ways past them, never a ban."""
    if not getattr(session, "new_game", False) or not hasattr(grid, "mark_risk"):
        return
    for hit in nearby(session, obs, limit=TRAPS):
        if hit.get("zone"):
            grid.mark_zone(Z.read(hit["zone"]), SPRUNG)
            continue
        if burns(hit):
            grid.mark_risk(hit["pos"], _FLAME)
            continue
        # A plant without a distance in its script strikes at a touch (Spiddal Stick: 37 of 91 trap stops).
        radius = hit.get("proximity_check", _CONTACT_MARGIN if hit["type"] == "FLOR" else 0)
        if 0 < radius <= 500:
            grid.mark_risk(hit["pos"], radius + 50)


def trapped(session, obs: dict, rows: list[dict]) -> set[str]:
    """Those of these things that she gets to only through a trap that waits for her. rt_life_53 went into a
    dead end of Hrota Cave for a mushroom. The rocks took 125 of 327 health there, and lay before the way out
    (AI-756). Whoever needs one of them names it, and goes."""
    from vibqa.play import skills

    zones = [Z.read(hit["zone"]) for hit in nearby(session, obs, limit=TRAPS) if hit.get("zone")]
    grid = skills.nav_for(session, obs) if zones and rows else None
    if grid is None or not hasattr(grid, "through"):
        return set()
    shut, start = set().union(*map(grid.through, zones)), _beside(grid, zones, obs["pos"])
    drops, free = getattr(grid, "drops", None) or {}, [] if start is None else [start]
    got = set(free)
    for i in free:
        for j in (*grid.adj[i], *([drops[i]] if i in drops else ())):
            if j not in got and (i, j) not in shut:
                got.add(j)
                free.append(j)
    kept, out = world_memory(session).trapped, set()
    zone_key = tuple(sorted(z.pos for z in zones))
    comp_side = ("got", min(got)) if start is not None and got else None
    pos_side = tuple(round(v / BESIDE) for v in obs["pos"][:3])
    shared_floors: list[tuple[list[float], Any]] = []
    for row in rows:
        if not row.get("pos") or math.dist(row["pos"], obs["pos"]) <= BESIDE and not any(
                z.crossed(obs["pos"], row["pos"]) for z in zones):
            continue
        at = _beside(grid, zones, row["pos"])
        if at is None and min(math.dist(z.pos, row["pos"]) for z in zones) <= DEAD_END:
            near_got = (
                [i for _, i in grid.near(row["pos"][0], row["pos"][1], DEAD_END) if i in got]
                if comp_side is not None
                else []
            )
            if comp_side is not None and near_got:
                key = row["ref"], comp_side, zone_key
                ends = [list(grid.pts[i][:3]) for i in near_got]
            else:
                key = row["ref"], pos_side, zone_key
                ends = [list(obs["pos"][:3]), *(list(grid.pts[i][:3]) for i in near_got)]
            if key not in kept:
                kept[key] = _past(session, obs, zones, row["pos"], ends, shared_floors)
            behind = kept[key]
        else:
            behind = at is not None and start is not None and at not in got
        if behind:
            out.add(row["ref"])
    return out


def _beside(grid, zones: list[Z.Zone], pos) -> int | None:
    """The nearest point of the paths on this floor that no trap parts from there."""
    near = [(math.dist(grid.pts[i], pos), i) for _, i in grid.near(pos[0], pos[1], BESIDE)
            if abs(grid.pts[i][2] - pos[2]) <= FLOOR]
    return next((i for _, i in sorted(near) if not any(z.crossed(grid.pts[i], pos) for z in zones)), None)


def _past(session, obs: dict, zones: list[Z.Zone], pos, ends: list[list[float]],
          shared_floors: list[tuple[list[float], Any]]) -> bool:
    """The same for a thing that lies off the paths, by the floors and walls themselves."""
    from vibqa.play import footing

    floors = next(
        (kept for center, kept in shared_floors
         if max(abs(pos[0] - center[0]), abs(pos[1] - center[1])) <= CLUSTER_PAD),
        None,
    )
    if floors is None:
        floors = footing._surfaces(session, {**obs, "pos": list(pos)}, DEAD_END + CLUSTER_PAD, keep=False)
        if floors is None:
            return False
        shared_floors.append((list(pos[:3]), floors))
    found = floors.ways(list(pos[:3]), ends, 2 * DEAD_END, fall=footing.BACK_UP, leaps=False)
    if not found:
        return False
    _, way = min(found.values(), key=lambda row: row[0])
    points = [p for p, _ in way]
    return any(z.crossed(a, b) for a, b in zip(points, points[1:], strict=False) for z in zones)


TRAPS = 2200.0  # units: traps this near are thought of
SPRUNG = 1200.0  # units that a way round a trap may be longer than the one through it
BESIDE, FLOOR = 260.0, 170.0  # from a point of the path grid to a thing beside it, and in height
DEAD_END = 1200.0  # units from the trap to a thing off the paths
CLUSTER_PAD = 250.0  # extra padding so clustered off-path items share one Surfaces build
_CONTACT_MARGIN = 192
_FLAME = 110.0  # how far from the origin of a flame a route keeps


def burns(hit: dict) -> bool:
    """A flame, torch or brazier: its script singes whoever stands in it, and does nothing to anyone beside
    it. 2,600 of them light the game's halls, and 590 walks stopped for one, 190 to 420 units off. Shara was
    turned back three times from the dagger she needed (AI-406). Routes keep off them, and no walk ends."""
    return hit.get("type") == "ACTI" and hit.get("player_trigger") is True and "proximity_check" not in hit


def distant_trigger(hit: dict) -> bool:
    """A distant contact-only warning can coexist with planning. Never dismiss picked geometry."""
    return burns(hit) and type(hit.get("distance")) is int and hit["distance"] > _CONTACT_MARGIN


GO_ON = ("A trap, reported once. At your health you can walk on past it: repeat the same action and it will "
         "not stop you here again. Do not stand still beside it.")


HURTS = 400.0  # units: a trap this near may be what just hurt us


def _campaign(session) -> bool:
    from vibqa.play import preparation

    return preparation.career(session)


def advice(session, risk: dict | None = None) -> dict:
    """What to do about a trap just reported, for a fit player in a preparation campaign."""
    obs = getattr(session, "cur", None) or {}
    hp, full = obs.get("hp"), (obs.get("possessions") or {}).get("max_hp")
    fit = isinstance(hp, (int, float)) and isinstance(full, (int, float)) and hp >= 0.6 * full
    return {"hint": GO_ON} if fit and _campaign(session) else {}


def approaching(session, before: dict, after: dict) -> dict | None:
    """Yield on entering a new hazard's vicinity. Continuing from inside is allowed."""
    if not before.get("pos") or after.get("mode") != 1 or not after.get("pos"):
        return None
    warned = world_memory(session).hazards_warned
    for key, where in list(warned.items()):
        if _campaign(session):
            break  # nat_01_q turned back from one flame trap again and again: a known trap is walked past
        if len(where) != len(after["pos"]) or math.dist(where, after["pos"]) >= HAZARD_REWARN_DIST:
            del warned[key]  # far from where it was reported: warn again on the next approach
    if (hit := newly_picked(session, before, after)) and ("picked", hit["ref"]) not in warned:
        # sig_p10: the rocks of avalanche trap 0008DAB4 sat under the crosshair of every walk out of the
        # pit below it, and 30 turns of rejoin_path and go_to stopped on it at full health.
        warned[("picked", hit["ref"])] = list(after["pos"])
        return hit
    for hit in nearby(session, after, limit=900):
        if burns(hit):
            continue
        radius = min(900, hit.get("proximity_check", 300) + 125)
        if hit["distance"] <= radius < round(math.dist(before["pos"], hit["pos"])):
            # AI-304: DeepSeek v15dc was stopped 9 times by one flame trap 415 units off its route
            # outside Skingrad. Unstuck moves rocked it across the warning edge, and it never moved on.
            # Warn once per trap until the player has been well away from it.
            key = hit.get("ref") or tuple(hit["pos"])
            if key in warned:
                continue
            warned[key] = list(after["pos"])
            return compact(hit, after)
    return None


HAZARD_REWARN_DIST = 1500.0
