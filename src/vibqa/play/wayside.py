"""What lies beside the way: bodies, chests, loose supplies and plants are taken in passing (AI-368).

The user: "if she decides to go to another location, and there are chests, bodies, harvestable plants, will
she grab those too? or will she just mindlessly seek the destination". On six recorded runs she walked past 38
to 172 such things within a few steps of her way, nearly all of them with no enemy about.

What is worth it is decided where it always is: loot.places (can it hold something still needed, and is it
hers to take) and the ingredients that make a useful potion. Each thing gets one visit. The quest comes first:
one trip spends no more than SPEND on all of them.
"""

from __future__ import annotations

import contextlib
import math
from typing import Any

from vibqa.play import belongings, breath, errands, gather, hazards, loot, preparation, readiness, skills
from vibqa.play import protocol as P
from vibqa.play.state.memory import world_memory

ASIDE = 500.0  # units from where she walks: a second and a half each way
BESIDE, AHEAD = 200.0, 60.0  # one still ahead waits until she is beside it: near, or past this many degrees
LOOK = P.SHIM_FPS // 2  # frames between two looks around
SPEND = 45 * P.SHIM_FPS  # frames of one trip for all of them together
WALK = 5 * P.SHIM_FPS  # frames to get to one: farther than it looks means a wall or a floor between
TRAP = 300.0  # nothing is picked this near to a trap
ARM = 100.0  # units: she takes a thing from this far, so nobody has to stand on it
PATH, STEP = 64.0, 40.0  # units beside the path network that count as ground, looked at every so many units
RISE = 0.35  # up or down for each unit onward: gentle ground, where no network tells
COUNTRY = 700.0  # units without any network: open country
SPOT_SKIP_MOVE = 45.0  # units moved within the same cell before re-probing an unchanged empty wayside


def plants(session: Any, obs: dict[str, Any], *, reach: float = math.inf) -> list[dict[str, Any]]:
    """Unpicked plants whose ingredient is useful and not in the pack in plenty, while she has room for it."""
    if belongings.full(obs):
        return []
    magic = getattr(session, "magic", None)
    harvests, names = getattr(magic, "harvests", None) or {}, getattr(magic, "ingredients", None) or {}
    rows = [r for r in P.nearby_raw(obs)
            if r["type"] == "FLOR" and r["dist"] <= reach and r["base"] in harvests and not r["destroyed"]]
    if not rows:
        return []
    held = belongings._ingredient_counts(obs.get("possessions") or {})
    saturated = readiness.potions_plenty(session, obs) and not preparation.mind_short(session)
    sought = errands.things(session) if saturated else set()
    if saturated and not sought:
        return []
    useful = sought if saturated else preparation.useful_ingredients(session)
    picked = {gather._key(r) for r in getattr(session, "gathered_plants", None) or ()}
    rows = [r for r in rows if gather._key(r["ref"]) not in picked
            and (kind := harvests[r["base"]][0]) in names and names[kind][0] in useful
            and held.get(kind, 0) < preparation.GLUT
            and not belongings.full(obs, (getattr(session, "weights", None) or {}).get(kind, 0.0))]
    behind = hazards.trapped(session, obs, rows) if rows else ()
    return [r for r in rows if r["ref"] not in behind]


def _on_ground(grid: Any, point: list[float]) -> bool:
    """Beside an edge of the path network, on its level."""
    for _, i in grid.near(point[0], point[1], COUNTRY):
        a = grid.pts[i]
        for j in grid.adj[i]:
            b = grid.pts[j]
            dx, dy = b[0] - a[0], b[1] - a[1]
            size = dx * dx + dy * dy
            t = max(0.0, min(1.0, ((point[0] - a[0]) * dx + (point[1] - a[1]) * dy) / size)) if size else 0.0
            if (math.hypot(point[0] - a[0] - t * dx, point[1] - a[1] - t * dy) <= PATH
                    and abs(point[2] - a[2] - t * (b[2] - a[2])) <= loot.FLOOR):
                return True
    return False


def footing(session: Any, obs: dict[str, Any], goal: list[float]) -> bool:
    """Whether the straight way there is known to be ground.

    stop_a_s2: a chest beside her on a tower's ramp, on her level, 430 away, and an open shaft between. She
    fell 700 units. In 124 recorded falls the last footing off a path was 100 or more from the network, and of
    907 things opened indoors 93 percent were taken from within 100 of it. What she can reach from where she
    stands needs no ground: meet_b_3 went back to the path between any two things on one shelf."""
    pos, grid = obs["pos"][:3], skills.nav_for(session, obs)
    gap = math.dist(pos, goal[:3])
    if gap <= ARM:
        return True
    if not getattr(grid, "pts", None) or not hasattr(grid, "near"):
        return False
    far = max(0.0, 1.0 - ARM / gap) if gap else 0.0
    n = int(far * gap // STEP) + 1
    way = [[p + (q - p) * far * k / n for p, q in zip(pos, goal, strict=False)] for k in range(1, n + 1)]
    mapped = any(grid.near(w[0], w[1], COUNTRY) for w in (pos, way[-1]))
    if grid is getattr(session, "nav", None) and not mapped:
        return abs(goal[2] - pos[2]) <= RISE * gap  # the open landscape of the main world has no holes
    return all(_on_ground(grid, w) for w in way)


def _clear_of(trap: list[float], pos: list[float], goal: list[float]) -> bool:
    """Whether the straight way there keeps TRAP away from this one. A trap warns only once."""
    delta = [q - p for p, q in zip(pos, goal, strict=False)]
    size = sum(d * d for d in delta)
    along = sum((c - p) * d for c, p, d in zip(trap, pos, delta, strict=False))
    t = max(0.0, min(1.0, along / size)) if size else 0.0
    return math.dist(trap[:3], [p + t * d for p, d in zip(pos, delta, strict=False)]) > TRAP


def _spot_cache(session: Any) -> dict[str, Any]:
    cache = getattr(session, "_wayside_spot_cache", None)
    if isinstance(cache, dict):
        return cache
    cache = getattr(session, "wayside_spot_cache", None)
    if not isinstance(cache, dict):
        cache = {}
        with contextlib.suppress(AttributeError, TypeError):
            session.wayside_spot_cache = cache
    return cache


def spot(session: Any, obs: dict[str, Any], tried: set[str],
         goal: list[float] | None = None) -> dict[str, Any] | None:
    """The nearest thing worth a few steps aside, now that she is beside it. What lies at the goal is no stop:
    she is on her way to it."""
    pos, yaw = obs.get("pos"), P.yaw_deg_of(obs)
    if pos and (air := breath.beside(session, obs, tried, goal)):
        return air
    if not pos or yaw is None or (obs.get("body") or {}).get("swimming"):
        return None
    loot._picks_found(session)
    loot_refs: set[str] = set()
    plant_refs: set[str] = set()
    for row in P.nearby_raw(obs):
        ref = row["ref"]
        if ref in tried:
            continue
        rtype = row["type"]
        is_plant = rtype == "FLOR" and not row["destroyed"]
        is_loot = (
            rtype == "CONT"
            or (rtype in ("NPC_", "CREA") and row["dead"])
            or rtype in loot.LOOSE
            or rtype == "BOOK"
        )
        if not (is_loot or is_plant):
            continue
        rpos = row.get("pos")
        if not rpos or abs(rpos[2] - pos[2]) > loot.FLOOR:
            continue
        gap = math.dist(pos[:3], rpos[:3])
        if gap > ASIDE or (goal and math.dist(goal[:3], rpos[:3]) <= ARM):
            continue
        if gap > BESIDE and abs(P.bearing_deg(pos, yaw, rpos)) < AHEAD:
            continue
        if is_loot:
            loot_refs.add(ref)
        if is_plant:
            plant_refs.add(ref)
    if not loot_refs and not plant_refs:
        return None
    cand_refs = frozenset(loot_refs | plant_refs)
    inv_sig = loot.inventory_sig(session, obs)
    gate_sig = (
        len(getattr(session, "gate_toggles", None) or ()),
        len(getattr(session, "gathered_plants", None) or ()),
    )
    memo = _spot_cache(session)
    if (
        memo.get("empty") is True
        and memo.get("cell_id") == obs.get("cell_id")
        and memo.get("inv_sig") == inv_sig
        and memo.get("gate_sig") == gate_sig
        and math.dist(pos[:3], memo["pos"]) < SPOT_SKIP_MOVE
        and cand_refs <= memo["cand_refs"]
    ):
        return None
    if loot_refs:
        try:
            found_loot = loot.places(session, obs=obs, reach=ASIDE, only_refs=loot_refs)
        except TypeError:
            found_loot = loot.places(session, obs=obs, reach=ASIDE)
    else:
        found_loot = []
    found_plants = plants(session, obs, reach=ASIDE) if plant_refs else []
    near = []
    for row in found_loot + found_plants:
        gap = math.dist(pos[:3], row["pos"][:3])
        if (row["ref"] in tried or gap > ASIDE or abs(row["pos"][2] - pos[2]) > loot.FLOOR
                or goal and math.dist(goal[:3], row["pos"][:3]) <= ARM):
            continue
        if gap > BESIDE and abs(P.bearing_deg(pos, yaw, row["pos"])) < AHEAD:
            continue
        near.append((gap, row["ref"], row))
    if not near:
        memo.update(
            empty=True,
            cell_id=obs.get("cell_id"),
            pos=(float(pos[0]), float(pos[1]), float(pos[2])),
            inv_sig=inv_sig,
            gate_sig=gate_sig,
            cand_refs=cand_refs,
        )
        return None
    traps = [h["pos"] for h in hazards.nearby(session, obs, limit=ASIDE + TRAP)]  # Harrada and Spiddal strike
    for _, _, row in sorted(near, key=lambda n: n[:2]):
        if (all(_clear_of(t, pos[:3], row["pos"][:3]) for t in traps) and footing(session, obs, row["pos"])
                and not skills.shut_door_between(session, obs, row["pos"], reach=ASIDE)):
            memo.clear()
            return row
    memo.update(
        empty=True,
        cell_id=obs.get("cell_id"),
        pos=(float(pos[0]), float(pos[1]), float(pos[2])),
        inv_sig=inv_sig,
        gate_sig=gate_sig,
        cand_refs=cand_refs,
    )
    return None


def take(session: Any, row: dict[str, Any]) -> dict[str, Any]:
    """Walk over, take what is needed, and say what it was. One she could not get to in these few seconds
    stays open for a search that takes its time."""
    budget, missed = getattr(session, "walk_frames", None), loot.unreached(session)
    known = row["ref"] in missed
    session.walk_frames, session.in_passing = WALK, True
    try:
        if row["type"] == "FLOR":
            out = gather.pick(session, row["ref"])
            if not any(v.get("walk") in ("arrived", "at_target") for v in out.get("visited") or ()):
                world_memory(session).gathered_plants.discard(gather._key(row["ref"]))
            return {**out, "took": out.get("gained") or {}}
        out = loot.loot(session, row["ref"])
        if not known and "out of reach" in (out.get("skipped") or {}):
            missed.pop(row["ref"], None)
        return out
    finally:
        session.walk_frames, session.in_passing = budget, False
