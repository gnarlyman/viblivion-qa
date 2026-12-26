"""Pick a place to isolate an alerted foe before committing to a melee (AI-352)."""

from __future__ import annotations

import math
import os
from typing import Any

from vibqa.play import bestiary, floorroute
from vibqa.play import protocol as P

# From the first alert in sig_c01 the verified exit was 653 walking units away.
# At the old 450-unit proximity interrupt it was already 1510 away.
CONTACT = 1500.0
CONTACT_HINT = "A foe is closing. Use tactical attack now to draw it away before advancing."
RETURN_LIMIT = 2000.0
LEVEL = 150.0
QUIET_RADIUS = 2000.0


def enabled(session: Any) -> bool:
    return bool((getattr(session, "goal", None) or {}).get("finish_targets")) and (
        os.environ.get("VIBQA_DUEL_ENGAGEMENT", "0") == "1"
    )


def _id(value: Any) -> str | None:
    return P.fmt_id(P.parse_hex_id(value))


def _impact_trigger(session: Any, obs: dict, radius: float) -> dict | None:
    from vibqa.play import hazards

    if P.is_interior(obs) or not obs.get("pos"):
        return None
    return next((
        h for h in hazards.nearby(session, obs, limit=radius)
        if h.get("effect") == "impact" and h.get("linked_trap")
    ), None)


def ramp_anchor(session: Any, obs: dict) -> list[float] | None:
    """Find the walked approach after a rockfall trigger, before the exposed ramp."""
    from vibqa.play import navguide, skills

    hit = _impact_trigger(session, obs, 1500)
    if not hit:
        return None
    grid = skills.nav_for(session, obs)
    pos = last = obs["pos"]
    candidates = []
    for cell, point in reversed(getattr(session, "_trail", ())):
        if cell != str(obs["cell_id"]) or math.dist(point, last) > 180 or abs(point[2] - last[2]) >= LEVEL:
            break
        last = point
        distance = math.dist(point[:2], hit["pos"][:2])
        if distance <= 150 and abs(point[2] - hit["pos"][2]) < LEVEL:
            # Do not cross an old trigger or take a shortcut through a bend.
            if candidates:
                return list(min(candidates, key=lambda item: item[0])[1])
            break
        if (210 <= distance <= 450 and abs(point[2] - pos[2]) < LEVEL
                and navguide._on_grid_near(grid, point)):
            candidates.append((abs(350 - distance), point))
    return None


def ramp_pause(session: Any, obs: dict) -> int:
    """Let falling rocks pass once, rechecking danger every quarter second."""
    if not enabled(session) or P.is_interior(obs) or obs.get("mode") != 1:
        return 0
    hit = _impact_trigger(session, obs, 210)
    if not hit or math.dist(obs["pos"][:2], hit["pos"][:2]) > 110:
        return 0
    frame = obs.get("world_frame")
    if not isinstance(frame, int):
        return 0
    pauses = session.__dict__.setdefault("_impact_pauses", {})
    until = pauses.setdefault(hit["ref"], frame + 5 * P.SHIM_FPS)
    if any(
        a.get("hostile") and not a.get("dead") and a.get("pos")
        and math.dist(obs["pos"], a["pos"]) < (1600 if a.get("los") else 650)
        for a in obs.get("nearby") or ()
    ):
        pauses[hit["ref"]] = frame
        return 0
    return min(P.SHIM_FPS // 4, max(0, until - frame))


def contacts(obs: dict) -> set[str]:
    """Stop for first contact on this floor while there is still room to withdraw."""
    pos = obs.get("pos")
    if not pos:
        return set()
    return {
        ref for a in obs.get("nearby") or ()
        if a.get("ft") in (35, 36) and a.get("dead") == 0 and a.get("hostile") == 1
        and a.get("pos") and abs(pos[2] - a["pos"][2]) < LEVEL
        and math.dist(pos, a["pos"]) <= (CONTACT if a.get("los") == 1 else 700)
        and (ref := _id(a.get("ref"))) and ref != "00000014"
    }


def _ring_arrival(session: Any, obs: dict, *, max_frames: int = 0) -> bool:
    """Limit the probe to the outward trip from the Blood Feast upper portal."""
    if (os.environ.get("VIBQA_DUEL_RING_ENTRY") != "1" or not enabled(session)
            or session.opt.goal != "kvatch_sigil" or _id(obs.get("cell_id")) != "0001D0C8"
            or obs.get("mode") != 1 or not obs.get("nearby_ok") or not obs.get("pos")):
        return False
    hops = getattr(session, "_door_hops", None)
    if not hops or hops[-1]["door"] != "000C6C2F":
        return False
    hop = hops[-1]
    start, now = hop.get("world_frame"), obs.get("world_frame")
    return (isinstance(start, int) and isinstance(now, int) and 0 <= now - start <= max_frames
            and abs(obs["pos"][2] - hop["landing"][2]) < LEVEL)


def ring_entry(session: Any, obs: dict) -> dict | None:
    """AI-363. Survey costs no frames. A short wait gives idle guards a chance to notice us."""
    if not _ring_arrival(session, obs):
        return None
    pos = obs["pos"]
    guards = []
    above = False
    scamp = None
    for actor in obs.get("nearby") or ():
        p = actor.get("pos")
        ref = _id(actor.get("ref"))
        if (actor.get("ft") not in (35, 36) or actor.get("dead") != 0 or not p
                or not ref or ref == "00000014"):
            continue
        gap = math.dist(pos, p)
        if p[2] - pos[2] >= LEVEL and gap <= 1800:
            above = True
        if abs(p[2] - pos[2]) < LEVEL and gap <= CONTACT:
            if actor.get("hostile") == 1:
                guards.append((gap, ref))
            elif _id(actor.get("base")) == "0002D802":
                scamp = ref
    if guards:
        return {"ref": min(guards)[1], "hint": "Engage from the portal with tactical attack. "
                "Let the guard come to you. Avoid advancing toward the upper ramp."}
    if above and scamp and not any(a.get("hostile") and not a.get("dead") for a in obs["nearby"]):
        return {"watch": scamp, "hint": "A Scamp is on this floor and another actor is above. "
                "Wait 500 ms once at the portal before travelling. Draw the first alert here."}
    return None


def first_contact(session: Any, obs: dict, initial: set[str], previous: dict) -> str | None:
    """Catch the first alert around a corner or uphill while we can lead it away alone."""
    if seen := contacts(obs) - initial:
        if P.is_interior(obs) or ramp_anchor(session, obs) is not None:
            return min(seen)
    pos = obs.get("pos")
    if not pos or not P.is_interior(obs) or previous.get("cell_id") != obs.get("cell_id"):
        return None
    shot = getattr(session, "_flare_tried", None)
    if shot and any(
        _id(a.get("ref")) == shot and a.get("hostile") == 1 and a.get("dead") == 0
        for a in obs.get("nearby") or ()
    ) and not any(_id(a.get("ref")) == shot and a.get("hostile") for a in previous.get("nearby") or ()):
        return shot
    for actor in obs.get("nearby") or ():
        p = actor.get("pos")
        if (actor.get("ft") not in (35, 36) or actor.get("hostile") != 1 or actor.get("dead") != 0
                or not p or p[2] - pos[2] <= -LEVEL or math.dist(pos, p) > CONTACT):
            continue
        ref = _id(actor.get("ref"))
        if not ref or ref == "00000014" or any(
            a.get("hostile") == 1 and _id(a.get("ref")) == ref for a in previous.get("nearby") or ()
        ):
            continue
        # The first guard in Rending Halls woke 886 away, out of sight (c13 t3364).
        gap = math.dist(pos, p)
        # c67. The first same-floor alert preceded line of sight by four travel steps.
        if (ref not in initial and abs(p[2] - pos[2]) < LEVEL
                and _ring_arrival(session, obs, max_frames=10 * P.SHIM_FPS)):
            return ref
        # c35 t7028: the first Scamp saw us 248 above the ramp. Five
        # more steps alerted its partner. A return door can be too far
        # below us for plan() even though we can retrace our steps.
        # c42 t4964: turn back while the alerted Caitiff still has no
        # sight line. Its first summon appeared as we rounded the corner.
        early = (
            os.environ.get("VIBQA_DUEL_EARLY_SUMMONER") == "1"
            and bestiary.summons(actor.get("base")) and actor.get("los") == 0
            and abs(p[2] - pos[2]) < LEVEL and not _unsafe_pull(obs, ref)
            and _entry(session, _id(obs["cell_id"])) and _walked_from_entry(session, obs)
        )
        if early or (actor.get("los") == 1 and LEVEL <= p[2] - pos[2] < 2 * LEVEL):
            if any(r["ref"] == ref and r["connected"] and r["path"] is not None
                   and r["path"] <= QUIET_RADIUS for r in census(session, obs)):
                return ref
        if gap <= 1000 and lure_path(session, obs, ref):
            return ref
        # The caster can alert a step before it has a clear shot (c16 t3299).
        if plan(session, obs, ref):
            return ref
    return None


def _walked_from_entry(session: Any, obs: dict) -> bool:
    """Require an unbroken trail to the actual landing on this visit."""
    for turn in reversed(getattr(session, "turns", ())):
        before, after = turn.get("before") or {}, turn.get("after") or {}
        if (before.get("cell_id") != obs["cell_id"] and after.get("cell_id") == obs["cell_id"]
                and after.get("pos") and not (turn.get("result") or {}).get("skill_turns")):
            return _walked_distance(session, obs, after["pos"], limit=3000) is not None
    return False


def _corridor_lane(obs: dict) -> list[dict]:
    """c34 t6471: the pillars leave a shot down the middle of the lower hall."""
    p = obs.get("pos")
    if (os.environ.get("VIBQA_DUEL_FLARE_CORRIDOR") != "1" or not p or obs.get("mode") != 1
            or not (210 <= p[0] <= 290 and -820 <= p[1] <= -720 and 2200 <= p[2] <= 2275)):
        return []
    guards = []
    for actor in obs.get("nearby") or ():
        if actor.get("ft") not in (35, 36) or actor.get("dead") or _id(actor.get("ref")) == "00000014":
            continue
        q = actor.get("pos")
        if not q or actor.get("hostile"):
            return []
        if abs(q[2] - p[2]) > LEVEL or math.dist(p, q) > QUIET_RADIUS:
            continue
        if (_id(actor.get("base")) != "0002D802" or actor.get("dead") != 0
                or not _id(actor.get("ref")) or q[1] < 0 or math.dist(p, q) < 850):
            return []
        guards.append(actor)
    # A nearer guard beside the pillar can be hidden. Never switch to
    # that one when the intended target moves out of the central gap.
    if len(guards) != 2:
        return []
    center = [a for a in guards if abs(a["pos"][0] - 240) <= 80 and math.dist(p, a["pos"]) <= 1600]
    return center if len(center) == 1 else []


def _flare_lane(session: Any, obs: dict) -> list[dict]:
    """The tested line of fire from the Blood Feast passage, before detection."""
    pos = obs.get("pos")
    if _id(obs.get("cell_id")) == "00085E4F":
        return _corridor_lane(obs)
    if (_id(obs.get("cell_id")) != "0001D0C8" or obs.get("mode") != 1 or not pos
            or abs(pos[0]) > 85 or not -1175 <= pos[1] <= -1060 or abs(pos[2] + 235) > 30):
        return []
    guards = []
    for a in obs.get("nearby") or ():
        if a.get("ft") not in (35, 36) or a.get("dead") or _id(a.get("ref")) == "00000014":
            continue
        point = a.get("pos")
        if not point or a.get("hostile"):
            return []
        if abs(point[2] - pos[2]) > LEVEL or math.dist(pos, point) > QUIET_RADIUS:
            continue
        # Do not fire past a companion or at anything except this aggressive Scamp pair.
        if (_id(a.get("base")) != "0002D802" or a.get("dead") != 0 or not _id(a.get("ref"))
                or point[1] < -300 or math.dist(pos, point) < 1250):
            return []
        guards.append(a)
    # bait8b: the far guard wandered from 1794 to 1810, but its partner
    # was stationary 1504 away. Only the intended target needs to be in range.
    if not any(math.dist(pos, a["pos"]) <= 1800 for a in guards):
        return []
    if len(guards) == 1:
        # c25: the other Scamp later attacked through the shaft from
        # 1,000 below. Lead it out separately on the return trip.
        pair = getattr(session, "_flare_pair", ())
        remaining = _id(guards[0]["ref"])
        if remaining in pair and len(pair) == 2:
            partner = next(r for r in pair if r != remaining)
            record = getattr(session, "_attackers", {}).get(partner) or {}
            if record.get("dead") and _id(record.get("death_cell")) == "00021072":
                return guards
        return []
    if len(guards) != 2 or guards[0]["pos"][0] * guards[1]["pos"][0] >= 0:
        return []
    return guards


def flare_target(session: Any, obs: dict, previous: dict) -> str | None:
    """Offer one shot only while walking in from a verified, quiet exit."""
    if (os.environ.get("VIBQA_DUEL_FLARE_PULL") != "1" or not enabled(session)
            or not (guards := _flare_lane(session, obs))):
        return None
    tried = getattr(session, "_flare_tried", None)
    if tried and (len(guards) != 1 or tried == _id(guards[0]["ref"])):
        return None
    if (previous.get("cell_id") != obs["cell_id"] or not previous.get("pos")
            or previous["pos"][1] >= obs["pos"][1]):
        return None
    spells = (obs.get("possessions") or {}).get("spells") or ()
    if not any(_id(spell.get("id")) == "000A97DF" for spell in spells):
        return None
    if _id(obs["cell_id"]) == "00085E4F":
        if (getattr(session, "_corridor_shot", False) or (obs.get("hp") or 0) < 140
                or (obs.get("mp") or 0) < 35 or _entry(session, "00085E4F") not in ("0001D580", "0001D581")):
            return None
        # The ramp is over 2000 long. Require a continuous trail to the
        # actual landing. The door itself is checked again after the pull.
        return _id(guards[0]["ref"]) if _walked_from_entry(session, obs) else None
    if (_fallback(session, obs) or {}).get("door") != "0001D0E3":
        return None
    if len(guards) == 2:
        # In bait9b the wounded knight drew the first guard by proximity
        # and killed it outside without ever needing a shot.
        session._flare_pair = {_id(a["ref"]) for a in guards}
    if not isinstance(obs.get("mp"), (int, float)) or (obs.get("hp") or 0) < 140:
        return None
    # A stationary target is less likely to wander out of the projectile's path.
    last = {a.get("ref"): a.get("pos") for a in previous.get("nearby") or ()}
    targets = [a for a in guards if math.dist(obs["pos"], a["pos"]) <= 1800]
    target = min(targets, key=lambda a: (
        math.dist(last.get(a["ref"]) or a["pos"], a["pos"]), math.dist(obs["pos"], a["pos"]),
    ))
    return _id(target["ref"])


def flare_pull(session: Any, ref: str) -> tuple[int, int]:
    """Yield on first alert. If the shot missed, retry from the same cleared ground."""
    if _id(session.cur.get("cell_id")) == "00085E4F":
        session._corridor_shot = True
        return _flare_shot(session, ref)
    guards = _flare_lane(session, session.cur)
    if len(guards) == 1 and getattr(session, "_flare_tried", None) != ref:
        session._flare_retry = False
    steps, frames = _flare_shot(session, ref)
    if (session._flare_tried is None and _flare_lane(session, session.cur)
            and (_fallback(session, session.cur) or {}).get("door") == "0001D0E3"):
        extra, elapsed = _flare_shot(session, ref, missed=getattr(session, "_flare_miss", None))
        steps += extra
        frames += elapsed
    return steps, frames


def _flare_shot(session: Any, ref: str, *, missed: tuple[str, list] | None = None) -> tuple[int, int]:
    from vibqa.play import combat_magic

    session._flare_tried = ref
    steps = frames = 0

    def send(tf: P.TurnFile, kind: str) -> None:
        nonlocal steps, frames
        sample = session.step(tf, kind)
        steps += 1
        frames += sample.get("frames_run", 0)

    # After healing at the door sig_bait3b had 9 MP here. Keep two heals
    # in reserve for the follower. Stop on contact, damage or a stalled refill.
    while session.cur["mp"] < 35:
        hp, mp = session.cur["hp"], session.cur["mp"]
        send(P.TurnFile(session.seq, 30, False), "flare_regen")
        if (not _flare_lane(session, session.cur) or (session.cur.get("hp") or 0) < hp
                or (session.cur.get("mp") or 0) <= mp or steps >= 50):
            return steps, frames
    ok, taps, elapsed = combat_magic.select(session, "Flare")
    steps += taps
    frames += elapsed
    if not ok:
        return steps, frames

    # A patrolling Scamp can pause for one sample to turn around, then
    # resume walking during the cast (c25 and c26). Require a longer stop
    # and check it again after turning to aim.
    stationary = {}
    patrol_wait = 0
    aim_steps = 0
    while aim_steps < 50:
        obs = session.cur
        guards = {_id(a["ref"]): a for a in _flare_lane(session, obs)}
        if _id(obs.get("cell_id")) == "00085E4F" and ref not in guards:
            break
        yaw, pitch = P.yaw_deg_of(obs), P.pitch_deg_of(obs)
        if not guards or yaw is None or pitch is None or (obs.get("hp") or 0) < 140:
            break
        for key, guard in guards.items():
            if key not in stationary or math.dist(guard["pos"], stationary[key][0]) > 2:
                stationary[key] = (list(guard["pos"]), frames)
        # c29 fired after 15 seconds with the guard still 1087 away.
        # It joined the pursuit. Never treat elapsed time as clearance.
        if any(
            a.get("ft") in (35, 36) and not a.get("dead") and a.get("pos")
            and a["pos"][2] - obs["pos"][2] >= LEVEL and math.dist(obs["pos"], a["pos"]) < 1150
            for a in obs.get("nearby") or ()
        ):
            if patrol_wait >= 60 * P.SHIM_FPS:
                break
            send(P.TurnFile(session.seq, 30, False), "flare_patrol")
            patrol_wait += 30
            continue
        aim_steps += 1
        still = [key for key, a in guards.items() if frames - stationary[key][1] >= 45
                 and math.dist(obs["pos"], a["pos"]) <= 1800]
        if not still:
            send(P.TurnFile(session.seq, 15, False), "flare_watch")
            continue
        # bait10b fired twice through the same gap at an unmoving target.
        # Prefer a different angle when the other Scamp is also stationary.
        if missed and missed[0] in still and math.dist(missed[1], guards[missed[0]]["pos"]) < 30:
            still = [key for key in still if key != missed[0]] or still
        ref = ref if ref in still else still[0]
        target = guards[ref]
        session._flare_tried = ref
        p, q = obs["pos"], target["pos"]
        turn = P.bearing_deg(p, yaw, q)
        tilt = math.degrees(math.atan2(p[2] + 55 - q[2], math.dist(p[:2], q[:2]))) - pitch
        if max(abs(turn), abs(tilt)) > 0.45:
            look = dict(type="look", yaw_deg=turn, pitch_deg=tilt, stop_on_target=False)
            send(P.compile_action(look, session.seq), "flare_aim")
            continue
        launch_mp, launch_hp, target_hp = obs["mp"], obs["hp"], target.get("hp")
        send(P.compile_action(dict(type="press", key="cast"), session.seq), "flare_cast")
        # Full retreat before impact (bait6b/c) left the Scamp too
        # far away to follow. Back partway down this straight passage,
        # as in bait2. Stop on contact even before the bolt lands.
        early = os.environ.get("VIBQA_DUEL_FLARE_RETURN") == "1"
        for tick in range(14):
            now = session.cur
            point = now.get("pos")
            if (now.get("mode") != 1 or now.get("cell_id") != obs["cell_id"]
                    or (now.get("hp") or 0) < launch_hp or not point
                    or any(a.get("hostile") for a in now.get("nearby") or ())):
                break
            if (early and 3 <= tick < 8 and launch_mp - (now.get("mp") or launch_mp) > 3
                    and point[1] > -1270 and abs(point[0]) < 110):
                send(P.compile_move(dict(dir="back", stop_on_target=False), session.seq, frames=10),
                     "flare_back")
            else:
                send(P.TurnFile(session.seq, 10, False), "flare_flight")
        else:
            # A clean miss after a 35 MP start can leave only 29 MP
            # (bait7b). Recheck the lane and regenerate before another shot.
            now = session.cur
            guard = next((a for a in now.get("nearby") or () if _id(a.get("ref")) == ref), None)
            if (not getattr(session, "_flare_retry", False) and (now.get("mp") or 0) >= 24
                    and now.get("mode") == 1 and now.get("cell_id") == obs["cell_id"]
                    and (now.get("hp") or 0) >= launch_hp
                    and not any(a.get("hostile") for a in now.get("nearby") or ())
                    and guard and not guard.get("dead") and guard.get("hp") == target_hp
                    and guard.get("hp") is not None and launch_mp - now["mp"] > 3):
                session._flare_retry = True
                session._flare_miss = (ref, list(q))
                session._flare_tried = None
        break
    return steps, frames


def approach_pause(session: Any, obs: dict) -> int:
    """Give the nearest of two quiet guards time to detect us before walking deeper."""
    pos, frame = obs.get("pos"), obs.get("world_frame")
    if not pos or obs.get("mode") != 1 or not P.is_interior(obs) or not isinstance(frame, int):
        return 0
    # The first Scamp woke at 1,198 in c15. In the next 29 frames the Dremora
    # upstairs woke too. Stop outside the group and check after each short wait.
    close = []
    for actor in obs.get("nearby") or ():
        point = actor.get("pos")
        if actor.get("ft") not in (35, 36) or actor.get("dead") != 0 or not point:
            continue
        distance = math.dist(pos, point)
        if distance > QUIET_RADIUS:
            continue
        if actor.get("hostile") == 1:
            return 0
        if abs(pos[2] - point[2]) < LEVEL and _id(actor.get("ref")) != "00000014":
            close.append(distance)
    if len(close) < 2 or min(close) > 1375:
        return 0
    actors = census(session, obs)
    guards = [r for r in actors if r["gap"] <= QUIET_RADIUS
              and abs(r["dz"]) < LEVEL and r["connected"] is not False]
    if len(guards) < 2 or guards[0]["gap"] > 1375:
        return 0
    band = next(d for d in (950, 1100, 1250, 1375) if guards[0]["gap"] <= d)
    pauses = session.__dict__.setdefault("_approach_pauses", {})
    # At the Blood Feast entrance an upstairs patrol directly overhead joined
    # both losing pulls (c15 and c16). Give it time to pass before stepping
    # into detection range. One bounded wait per area, even if it stands still.
    if guards[0]["gap"] > 1200 and any(
        r["dz"] > LEVEL and r["connected"] is False and r["gap"] < 1120 for r in actors
    ):
        until = pauses.setdefault((obs["cell_id"], "patrol"), frame + 10 * P.SHIM_FPS)
        if until > frame:
            return min(P.SHIM_FPS // 4, until - frame)
    key = (obs["cell_id"], guards[0]["ref"], band)
    until = pauses.setdefault(key, frame + 3 * P.SHIM_FPS // 4)
    return min(P.SHIM_FPS // 4, max(0, until - frame))


def _path(grid: Any, start: list, end: list) -> float | None:
    if not hasattr(grid, "anchored_route"):
        return None
    route = grid.anchored_route(start, end)
    if not route:
        return None
    return sum(math.dist(a, b) for a, b in zip([start, *route[:-1]], route, strict=True))


def _daedra(name: str) -> bool:
    low = name.casefold()
    return any(k in low for k in (
        "scamp", "clannfear", "dremora", "sigil keeper", "daedroth", "atronach", "spider daedra",
    ))


def census(session: Any, obs: dict) -> list[dict]:
    """A possible reinforcement can affect positioning but never authorizes an attack."""
    from vibqa.play import skills

    pos = obs["pos"]
    grid = skills.nav_for(session, obs)
    here = floorroute.part_at(grid, pos)
    rows = []
    for actor in obs.get("nearby") or ():
        ref = _id(actor.get("ref"))
        point = actor.get("pos")
        if (not ref or ref == "00000014" or actor.get("ft") not in (35, 36)
                or actor.get("dead") != 0 or not point):
            continue
        name = (session.name_of(ref, _id(actor.get("base"))) or "") if hasattr(session, "name_of") else ""
        alert = actor.get("hostile") == 1
        # Idle NPCs include companions and prisoners. Only recognize known Daedra as
        # potential reinforcements. The game supplies a combat strategy once alerted.
        if not alert and not _daedra(name):
            continue
        kind = {0: "melee", 1: "melee", 2: "archer", 4: "caster"}.get(actor.get("strat"))
        if not kind:
            kind = "caster" if "scamp" in name.casefold() else "unknown"
        there = floorroute.part_at(grid, point)
        same = here == there if here is not None and there is not None else None
        path = None if same is False else _path(grid, pos, point)
        rows.append({
            "ref": ref, "name": name, "kind": kind, "hp": actor.get("hp"), "alert": alert,
            "los": actor.get("los"), "gap": round(math.dist(pos, point)),
            "dz": round(point[2] - pos[2]), "connected": same,
            "path": round(path) if path is not None else None,
        })
    return sorted(rows, key=lambda r: r["gap"])


def _delayed_activation(session: Any, index: int, crossing: dict) -> dict | None:
    """A key notice can defer the cell change until the first fade wait (sig_c06 t7055)."""
    before = crossing.get("before") or {}
    ref = _id((before.get("target") or {}).get("ref"))
    if not (
        ref and before.get("fade_lock") and crossing.get("actor") == "harness"
        and (crossing.get("action") or {}).get("type") == "wait"
        and (crossing.get("after") or {}).get("stop_reason") == "cell_changed"
    ):
        return None
    for prev in reversed(session.turns[max(0, index - 6):index]):
        start = prev.get("before") or {}
        if (prev.get("attempt", 0) != crossing.get("attempt", 0)
                or start.get("cell_id") != before.get("cell_id")):
            return None
        action = prev.get("action") or {}
        if action.get("type") == "activate":
            return start if _id((start.get("target") or {}).get("ref")) == ref else None
        if not (action.get("type") == "menu_select" or action.get("kind") == "click"
                or (prev.get("actor") == "harness" and action.get("type") == "wait")):
            return None
    return None


def _clear_landing(session: Any, before: dict) -> bool:
    """Verify the ground we are returning to, including threats lost from view."""
    from vibqa.play import attackers

    pos = before["pos"]
    cell = _id(before.get("cell_id"))
    if not cell:
        return False
    # An attacker may have been omitted from nearby, or lost its hostile flag.
    for foe in attackers.outstanding(session).values():
        if _id(foe.get("cell")) == cell and (
            not foe.get("pos") or math.dist(pos, foe["pos"]) <= QUIET_RADIUS
        ):
            return False
    for a in before.get("nearby") or ():
        if a.get("dead") or not a.get("pos") or math.dist(pos, a["pos"]) > QUIET_RADIUS:
            continue
        if a.get("hostile") == 1:
            return False
        if (a.get("ft") in (35, 36) and abs(pos[2] - a["pos"][2]) < LEVEL
                and _id(a.get("ref")) != "00000014" and hasattr(session, "name_of")):
            name = session.name_of(_id(a.get("ref")), _id(a.get("base"))) or ""
            if _daedra(name):
                return False
    return True


def _arrival(session: Any, cell: str) -> dict | None:
    """Observation just before the actual activation on the current visit."""
    turns = getattr(session, "turns", ())
    for index in reversed(range(len(turns))):
        turn = turns[index]
        if turn.get("attempt", 0) != getattr(session, "attempt", 0):
            break
        if (turn.get("result") or {}).get("skill_turns"):
            continue
        before, after = turn.get("before") or {}, turn.get("after") or {}
        if _id(before.get("cell_id")) == cell or _id(after.get("cell_id")) != cell:
            continue
        if (turn.get("action") or {}).get("type") != "activate":
            before = _delayed_activation(session, index, turn)
            if not before:
                return None
        if not before.get("pos") or before.get("mode") != 1:
            return None
        return before
    return None


def _entry(session: Any, cell: str) -> str | None:
    before = _arrival(session, cell)
    if not before or not _clear_landing(session, before):
        return None
    return _id((before.get("target") or {}).get("ref"))


def _pressured_return(session: Any, before: dict, obs: dict) -> bool:
    """AI-363 c79. Keep the doorway available for a hold under pressure from this floor."""
    from vibqa.play import attackers

    if (os.environ.get("VIBQA_DUEL_PRESSURED_RETURN") != "1"
            or getattr(getattr(session, "opt", None), "goal", None) != "kvatch_sigil"
            or P.is_interior(before) is not False or obs.get("mode") != 1
            or not before.get("nearby_ok") or not obs.get("nearby_ok")):
        return False
    # The outside sample cannot tell us where a guard has since walked. Limit its age.
    then, now = before.get("world_frame"), obs.get("world_frame")
    if not isinstance(then, int) or not isinstance(now, int) or not 0 <= now - then <= 20 * P.SHIM_FPS:
        return False
    pos = obs["pos"]
    threats = {
        ref for a in obs.get("nearby") or ()
        if a.get("ft") in (35, 36) and a.get("hostile") == 1 and a.get("dead") == 0
        and a.get("pos") and abs(a["pos"][2] - pos[2]) < LEVEL and math.dist(pos, a["pos"]) <= QUIET_RADIUS
        and (ref := _id(a.get("ref"))) and ref != "00000014"
    }
    if len(threats) < 2:
        return False
    # Ignore at most one distant, nonhostile gate Scamp. Retain all other landing
    # checks, including the current attacker ledger. Never infer safety from act=-1.
    pending = attackers.outstanding(session)
    for guard in before.get("nearby") or ():
        ref = _id(guard.get("ref"))
        if (not ref or guard.get("ft") != 36 or _id(guard.get("base")) != "0002D802"
                or guard.get("hostile") != 0 or guard.get("dead") != 0 or not guard.get("pos")
                or abs(guard["pos"][2] - before["pos"][2]) >= LEVEL
                or not CONTACT < math.dist(before["pos"], guard["pos"]) <= QUIET_RADIUS
                or ref in pending
                or any(_id(a.get("ref")) == ref for a in obs.get("nearby") or ())):
            continue
        others = [a for a in before["nearby"] if a is not guard]
        return _clear_landing(session, dict(before, nearby=others))
    return False


def _walked_distance(session: Any, obs: dict, front: list, *, limit: float = RETURN_LIMIT) -> float | None:
    """A door landing may lack a pathgrid anchor. Require a continuous walk from it."""
    last, walked = obs["pos"], 0.0
    for cell, point in reversed(getattr(session, "_trail", ())):
        step = math.dist(last, point)
        if cell != str(obs["cell_id"]) or step > 180 or abs(last[2] - point[2]) >= LEVEL:
            break
        walked += step
        if walked > limit:
            break
        if math.dist(point, front) <= 110:
            return walked + math.dist(point, front)
        last = point
    return None


def _missing_pursuer(session: Any, obs: dict, exits: list[dict]) -> bool:
    """A pursuer can take a different door and join us after a crossing (c22)."""
    frame = obs.get("world_frame")
    if not isinstance(frame, int):
        return False
    fronts = [d["approach"][:3] for d in exits if d.get("approach")]
    if not fronts:
        return False
    seen = {_id(a.get("ref")) for a in obs.get("nearby") or ()}
    # Look back at most one follower window on this visit. Use the last
    # observation of each actor, including a death or a retreat from a door.
    for record in reversed(getattr(session, "turns", ())):
        previous = record.get("after") or {}
        if previous.get("cell_id") != obs.get("cell_id"):
            break
        then = previous.get("world_frame")
        if not isinstance(then, int) or not 0 <= frame - then <= 8 * P.SHIM_FPS:
            break
        for a in previous.get("nearby") or ():
            if a.get("ft") not in (35, 36) or not (ref := _id(a.get("ref"))) or ref in seen:
                continue
            seen.add(ref)
            if (a.get("hostile") == 1 and a.get("dead") == 0 and a.get("pos")
                    and any(math.dist(a["pos"], p) <= 150 for p in fronts)):
                return True
    return False


def _fallback(session: Any, obs: dict) -> dict | None:
    """Find the reciprocal door. Permission to cross is checked separately."""
    from vibqa.play import skills

    world = getattr(session, "world", None)
    cell, pos = _id(obs.get("cell_id")), obs.get("pos")
    if not cell or not pos or not P.is_interior(obs) or not hasattr(world, "exits"):
        return None
    before = _arrival(session, cell)
    if not before:
        return None
    entrance = _id((before.get("target") or {}).get("ref"))
    if not entrance:
        return None
    quiet = _clear_landing(session, before)
    if not quiet and not _pressured_return(session, before, obs):
        return None
    live = {r["ref"] for r in P.nearby_raw(obs) if r["type"] == "DOOR" and not r.get("destroyed")}
    exits = list(world.exits(cell, pos, None, 64))
    if _missing_pursuer(session, obs, exits):
        return None
    for door in exits:
        if _id(door.get("destination")) == cell:
            continue  # a portal to another level of this room can carry the entire pack with us
        if door.get("destination_ref") != entrance or not door.get("approach"):
            continue
        ref, front = door["ref"], list(door["approach"][:3])
        if ref not in live or abs(front[2] - pos[2]) >= LEVEL or skills.shut_to_her(session, obs, ref):
            continue
        key = skills.lock_key(session, obs, ref)
        if key and not key["carried"]:
            continue
        grid = skills.nav_for(session, obs)
        distance = math.dist(pos, front)
        if distance > RETURN_LIMIT or (not quiet and distance > skills.ARRIVE_DIST):
            continue
        if distance > skills.ARRIVE_DIST:
            here = floorroute.part_at(grid, pos)
            if here is None or here != floorroute.part_at(grid, front):
                continue
            path = _path(grid, pos, front)
            if path is None and distance > 300:
                path = _walked_distance(session, obs, front)
                if path is None:
                    continue
            distance = path if path is not None else distance
        if distance <= RETURN_LIMIT:
            return {"door": ref, "entry": entrance, "walk": round(distance)}
    return None


def committed(session: Any, obs: dict) -> list[str]:
    """Live threats to the player. A separate floor never cancels a clear shot."""
    pos = obs.get("pos")
    if not pos:
        return []
    threats = []
    for actor in obs.get("nearby") or ():
        if actor.get("hostile") != 1 or actor.get("dead") != 0 or actor.get("ft") not in (35, 36):
            continue
        ref, point = _id(actor.get("ref")), actor.get("pos")
        if not point or not ref or ref == "00000014":
            continue
        gap = math.dist(pos, point)
        dz = abs(point[2] - pos[2])
        if gap <= 300 or (actor.get("los") == 1 and gap <= CONTACT and (
            dz < LEVEL or actor.get("strat") in (2, 4) or actor.get("act") in (2, 3, 5)
        )):
            threats.append((gap, ref))
        elif gap <= 900 and dz < LEVEL:
            # A melee pursuer may be just around a corner. Do not count a room across a wall.
            from vibqa.play import skills

            grid = skills.nav_for(session, obs) if P.is_interior(obs) else None
            here, there = floorroute.part_at(grid, pos), floorroute.part_at(grid, point)
            if here is not None and there is not None and here != there:
                continue
            path = _path(grid, pos, point)
            if path is None or path <= 900:
                threats.append((gap, ref))
    return [ref for _, ref in sorted(threats)]


def _segment_distance(q: list, a: list, b: list) -> float:
    delta = [b[k] - a[k] for k in range(3)]
    length2 = sum(v * v for v in delta)
    if length2 < 1:
        return math.dist(q, a)
    t = sum((q[k] - a[k]) * delta[k] for k in range(3)) / length2
    return math.dist(q, [a[k] + min(1.0, max(0.0, t)) * delta[k] for k in range(3)])


def retreat_path(session: Any, obs: dict) -> list[list[float]] | None:
    """Retrace the approach, stopping at a break in the trail or another enemy."""
    from vibqa.play import navguide, skills

    pos, cell = obs.get("pos"), obs.get("cell_id")
    trail = getattr(session, "_trail", None)
    # Not interiors only (sig_p57 t2280): the Oblivion plane reports cflags 16 (no interior bit) with one cell
    # id across thousands of units, and Runts 204E/204F closed on us there while the Scout shot. A walked
    # trail is walked ground in any cell; the cell check below still stops at a real cell boundary.
    if not pos or not cell or not trail:
        return None
    grid = skills.nav_for(session, obs)
    foes = sorted(
        (a["pos"] for a in obs.get("nearby") or ()
         if a.get("pos") and a.get("hostile") == 1 and a.get("dead") == 0
         and a.get("ft") in (35, 36) and _id(a.get("ref")) != "00000014"),
        key=lambda p: math.dist(pos, p),
    )
    # If two pursuers have already reached us, the first point of every
    # segment is inside the exclusion radius. Allow only a way out that
    # never gets closer to either foe until the gap reaches 300.
    crowded = len(foes) > 1 and math.dist(pos, foes[1]) < 300
    blockers = foes if crowded else foes[1:]

    def cut_off(a: list, b: list) -> bool:
        for foe in blockers:
            gap = math.dist(foe, a)
            if _segment_distance(foe, a, b) < min(gap, 300):
                return True
            if gap < 300 and math.dist(foe, b) <= gap:
                return True
        return False

    points = [pos]
    walked = 0.0
    for where, point in reversed(trail):
        if where != str(cell):
            break
        prev = points[-1]
        step = math.dist(prev, point)
        if step < 1:
            continue
        walked += step
        # Trail samples are normally 40-90 apart. Never reverse a fall or teleport.
        if walked > 1200 or step > 180 or abs(prev[2] - point[2]) >= LEVEL:
            break
        if not navguide._on_grid_near(grid, point):
            break
        if cut_off(prev, point):
            break
        if foes and math.dist(point, foes[0]) + 50 < math.dist(pos, foes[0]):
            break
        points.append(point)

    # Combine straight sections so three legs can cover a corridor. Keep turns
    # on the recorded line and never cut across the open centre of a spiral ramp.
    route = []
    start = 0
    while start < len(points) - 1 and len(route) < 3:
        a = points[start]
        end = start + 1
        for j in range(start + 2, len(points)):
            b = points[j]
            if abs(a[2] - b[2]) >= LEVEL or math.dist(a, b) > 400:
                break
            if any(_segment_distance(q, a, b) > 30 for q in points[start + 1:j]):
                break
            if cut_off(a, b):
                break
            end = j
        route.append(list(points[end]))
        start = end
    return route if route and math.dist(pos, route[-1]) >= 100 else None


def lure_path(session: Any, obs: dict, ref: str) -> list[list[float]] | None:
    """Lead the first guard around a corner or down the approach before its partner joins."""
    pos, want = obs.get("pos"), _id(ref)
    if not pos or not want or not P.is_interior(obs) or _unsafe_pull(obs, want):
        return None
    guards = [r for r in census(session, obs) if r["gap"] <= QUIET_RADIUS and r["connected"] is not False]
    first = next((r for r in guards if r["ref"] == want and r["alert"]), None)
    if not first or not 300 < first["gap"] <= CONTACT:
        return None
    # On the staircase at c17 t5574, the guards shared a landing 192 and
    # 202 above us. Check the route up, then compare the two guards' heights.
    if abs(first["dz"]) >= LEVEL and not (
        LEVEL <= first["dz"] < 2 * LEVEL and first["path"] is not None
        and first["path"] <= 1.5 * first["gap"]
    ):
        return None
    quiet = {r["ref"] for r in guards if not r["alert"] and abs(r["dz"] - first["dz"]) < LEVEL}
    if not quiet:
        return None
    if first["los"] == 1 and first["kind"] in ("caster", "archer"):
        return None
    route = retreat_path(session, obs)
    if not route or math.dist(route[-1], pos) < 350:
        return None
    # Do not turn toward a quiet guard on the retreat. Such actors are absent
    # from the hostile-only checks used for emergency movement in retreat_path.
    quiet.update(r["ref"] for r in guards if not r["alert"] and abs(r["dz"]) < LEVEL)
    for actor in obs.get("nearby") or ():
        if _id(actor.get("ref")) in quiet:
            point = actor["pos"]
            if any(math.dist(point, p) + 50 < math.dist(point, pos) for p in route):
                return None
    return route


def anchor(session: Any, obs: dict) -> list[float] | None:
    """Hold a door landing or narrow passage on the last few steps of the player's actual route."""
    from vibqa.play import skills

    pos = obs.get("pos")
    if not pos or not P.is_interior(obs):
        return None
    grid = skills.nav_for(session, obs)
    # Use the approach, not the pivot high over the opening. Never move to an unvisited door.
    doors = [
        front for row in P.nearby_raw(obs)
        if row["type"] == "DOOR" and not row.get("destroyed")
        and (front := skills.door_approach(session, row["ref"])) and math.dist(front[:3], pos) <= 450
    ]
    enemies = [r["pos"] for r in obs.get("nearby") or () if r.get("pos") and r.get("hostile")
               and not r.get("dead")]
    best = None
    last, walked = pos, 0.0
    samples = [obs]
    for turn in reversed(getattr(session, "turns", ())[-80:]):
        if turn.get("attempt", 0) != getattr(session, "attempt", 0):
            break
        if not (turn.get("result") or {}).get("skill_turns"):
            samples.append(turn.get("before") or {})
    for sample in samples:
        p = sample.get("pos")
        if not p or sample.get("cell_id") != obs.get("cell_id") or abs(p[2] - pos[2]) > 90:
            break
        walked += math.dist(last, p)
        last = p
        if walked > 320:
            break
        if any(math.dist(p, foe) + 30 < math.dist(pos, foe) for foe in enemies):
            continue  # never advance into the pack to get to a constriction
        frame = min((math.dist(front[:3], p) for front in doors), default=math.inf)
        if frame <= 150:
            score = frame + walked * 0.25
        elif hasattr(grid, "near") and any(
            len(grid.adj[i]) == 2 and abs(grid.pts[i][2] - p[2]) < 85
            for _, i in grid.near(p[0], p[1], 140)
        ):
            score = 200 + abs(120 - walked)
        else:
            continue
        if best is None or score < best[0]:
            best = score, list(p[:3])
    return best[1] if best else None


def _unsafe_pull(obs: dict, want: str | None) -> bool:
    # Even an upstairs foe with no sight can follow through a door (c10 t1598, c12 t2419).
    return any(
        a.get("hostile") == 1 and not a.get("dead") and a.get("pos")
        and _id(a.get("ref")) not in ("00000014", want)
        and math.dist(obs["pos"], a["pos"]) <= QUIET_RADIUS
        for a in obs.get("nearby") or ()
    )


def _appeared_during_cast(session: Any, obs: dict, caster: str, other: str) -> bool:
    """Follow a new summon back to its appearance next to the casting actor on this visit."""
    first = None
    for record in reversed(getattr(session, "turns", ())):
        prior = record.get("after") or {}
        if prior.get("cell_id") != obs.get("cell_id"):
            break
        actors = {_id(a.get("ref")): a for a in prior.get("nearby") or ()}
        if other not in actors:
            return bool(first and caster in actors and actors[caster].get("act") in (2, 3))
        source, creature = actors.get(caster), actors[other]
        first = bool(
            source and source.get("act") == 3 and source.get("pos") and creature.get("pos")
            and math.dist(source["pos"], creature["pos"]) <= 200
        )
    return False


def _lone_summoner(session: Any, obs: dict, want: str) -> bool:
    """c30 t3837 and c31 t4385. Only the summoner and what it summoned, not yet engaged, are in pursuit."""
    from vibqa.play import attackers

    if os.environ.get("VIBQA_DUEL_PULL_SUMMONER") != "1":
        return False
    active = [a for a in obs.get("nearby") or () if a.get("hostile") and not a.get("dead")]
    if len(active) != 2 or any(not a.get("pos") or a.get("dead") != 0 for a in active):
        return False
    caster, summon = active if _id(active[0].get("ref")) == want else reversed(active)
    pending = attackers.outstanding(session)
    other = _id(summon.get("ref"))
    if (_id(caster.get("ref")) != want or want not in pending
            or _id(summon.get("base")) not in bestiary.summons(caster.get("base"))
            or not other or other in pending or summon.get("act") not in (-1, 0)
            or math.dist(caster["pos"], summon["pos"]) > 300):
        return False
    gap = math.dist(obs["pos"], summon["pos"])
    if bestiary.kind(summon.get("base")).far:  # a Scamp throws fire as soon as it sees us
        return summon.get("los") == 0 and gap >= 1000
    # What only strikes, a Clannfear, is a threat near by, even when it can see us.
    # Require evidence of the summoning and a lead of at least 600.
    return gap >= 600 and _appeared_during_cast(session, obs, want, other)


SHORT_STAY, LONG_STAY = 20.0, 45.0  # seconds a summoned creature stays: always waited for, and at most


def wait_out_summon(session: Any, ref: str) -> tuple[int, int, bool]:
    """Wait in cover at the exit for a distant summon to expire.

    The last value permits the ordinary crossing check. Once we start waiting,
    losing sight of a reference is insufficient. We need to observe its death.
    """
    if os.environ.get("VIBQA_DUEL_WAIT_SUMMON") != "1":
        return 0, 0, True
    from vibqa.play import navguide

    obs = session.cur
    want = _id(ref)
    door = _id((obs.get("target") or {}).get("ref"))
    cell, hp = obs.get("cell_id"), obs.get("hp")
    if not want or not door or not cell or not hp or hp <= 0:
        return 0, 0, True
    steps = frames = 0
    other = None
    # AI-361. Keep the original Scamp-only control unless the duel clock is enabled.
    extended = os.environ.get("VIBQA_DUEL_SUMMON_WAIT") == "1"
    budget = 0
    interval = P.SHIM_FPS // 4
    # c32 and c33: Scamps expired after 1157-1235 world frames. Check
    # frequently enough to see the short-lived corpse before it despawns.
    while obs.get("mode") == 1 and obs.get("cell_id") == cell and obs.get("pos"):
        if (obs.get("hp") or 0) < hp or _id((obs.get("target") or {}).get("ref")) != door:
            break
        actors = {_id(a.get("ref")): a for a in obs.get("nearby") or ()}
        caster = actors.get(want) or {}
        if (not bestiary.summons(caster.get("base")) or caster.get("dead") != 0
                or caster.get("hostile") != 1 or not caster.get("pos")):
            break
        if other and (actors.get(other) or {}).get("dead") == 1:
            return steps, frames, True
        active = [key for key, a in actors.items() if a.get("hostile") and not a.get("dead") and key != want]
        if len(active) != 1 or not active[0] or (other and other != active[0]):
            break
        other = active[0]
        summon = actors[other]
        stays = bestiary.lasts(summon.get("base"))
        if (stays is None or (stays > SHORT_STAY and not extended)
                or summon.get("dead") != 0 or not summon.get("pos")
                or any(a.get("los") != 0 or a.get("act") not in (-1, 0)
                       or math.dist(a["pos"], obs["pos"]) < 1000 for a in (caster, summon))):
            break
        if not steps:
            if (_fallback(session, obs) or {}).get("door") != door:
                break
            # Set one deadline on arrival. Allow two seconds to observe expiry.
            left = navguide.summon_left(session, obs, summon) if extended else stays
            if left is None:
                break
            budget = round((min(left, stays, LONG_STAY) + 2) * P.SHIM_FPS)
        if steps * interval >= budget or frames >= budget:
            break
        obs = session.step(P.TurnFile(session.seq, min(interval, budget - frames), False), "summon_wait")
        steps += 1
        ran = int(obs.get("frames_run") or 0)
        frames += ran
        if not ran:
            break
    return steps, frames, not steps


def safe_to_cross(session: Any, obs: dict, ref: str | None = None) -> bool:
    """Recheck immediately before activating. A second foe can wake during the retreat."""
    if not obs.get("pos") or obs.get("mode") != 1:
        return False
    want = _id(ref)
    if not want:
        live = committed(session, obs)
        want = live[0] if live else None
    if _unsafe_pull(obs, want) and not (
        os.environ.get("VIBQA_DUEL_WAIT_SUMMON") != "1"
        and ref and want and _lone_summoner(session, obs, want)
    ):
        return False
    door = _id((obs.get("target") or {}).get("ref"))
    return bool(door and door == (_fallback(session, obs) or {}).get("door"))


def exit_door(session: Any, obs: dict) -> str | None:
    live = committed(session, obs)
    if not obs.get("pos") or len(live) > 1 or _unsafe_pull(obs, live[0] if live else None):
        return None
    return (_fallback(session, obs) or {}).get("door")


def plan(session: Any, obs: dict, ref: str) -> dict | None:
    """Draw the model's chosen hostile out alone when fighting here risks waking a pack."""
    want = _id(ref)
    if not P.is_interior(obs) or not obs.get("pos") or want in getattr(session, "_duel_pulled", set()):
        return None
    if _unsafe_pull(obs, want):
        return None
    actors = census(session, obs)
    target = next((r for r in actors if r["ref"] == want and r["alert"]), None)
    if not target or target["gap"] > QUIET_RADIUS:
        return None
    nearby = [r for r in actors if r is not target and r["gap"] <= QUIET_RADIUS]
    # A winding ramp can put both enemies several thousand walking units above
    # a quiet entrance. Take the first alert before the second enemy wakes.
    uphill = target["dz"] >= LEVEL and target["gap"] <= 1000
    if uphill and (not target["connected"] or target["path"] is None):
        return None
    if not any(
        (r["connected"] is not False and abs(r["dz"]) < LEVEL)
        or (r["path"] is not None and (r["path"] < QUIET_RADIUS or (uphill and r["connected"])))
        for r in nearby
    ):
        return None
    back = _fallback(session, obs)
    if not back:
        return None
    return {
        **back, "target_dist": target["gap"], "census": actors,
        "crowd": [r["ref"] for r in nearby if r["alert"]],
        "quiet": [r["ref"] for r in nearby if not r["alert"]],
    }
