"""A fight with a staff: shoot from a distance and keep out of everybody's reach (AI-496).

The user, on life_01's two minotaurs in the Test of Resolve: "I usually take the mage staff on that one, and
kill them using its blast" and "gotta avoid them". So she never stands still. Between two shots she goes
where, a moment from now, the nearest of them would be farthest off, on mapped ground and out of corners. The
eyes stay on the target while there is room; with somebody at her heels she turns and runs first.
"""

from __future__ import annotations

import json
import math
import os
from typing import Any

from vibqa.play import combat_magic, duel, kinds, recharge, skills, staffs
from vibqa.play import protocol as P

ON = os.environ.get("VIBQA_RANGED", "1") != "0"
SIGHT = 1800.0  # farther off a shot is seen coming, and missed
ALL = 2500.0  # whoever is this close and hostile counts
TICK = 5
LMB = 0
ACT_SHOT = 2  # our own body while the staff is swung
START = 14  # frames for a click to begin a shot
CAST = 0.75  # seconds from the click until she can turn away. Measured, see `fight`
FLIGHT = {"shock": 2000.0}  # units per second, by the master file. The rest fly at half of that
ROOM = 70.0  # beyond their reach
AHEAD = (0.35, 0.8, 1.3)  # seconds a step is looked ahead
HEADINGS = 16
OFF = 130.0  # from the mapped ground
BLOCKED, FORGET = 80.0, 240  # a place where she got no farther, and for how many frames it is remembered
FAR_ENOUGH = 700.0  # more distance than this is worth nothing more
MOST = 120 * P.SHIM_FPS
BLIND = 6 * P.SHIM_FPS  # nobody in sight for so long: over to the blade
DRINK_AT, ENOUGH = 0.25, 0.4  # of full health: a potion, until this much is in hand or on its way
DUDS = 8  # shots that did nothing to anybody
NO_SHOT, HURT = 5 * P.SHIM_FPS, 0.15  # so long without a shot, and this share of her health gone meanwhile
TO_BLADE = ("empty", "no_effect", "lost_sight", "no_shot", "timeout")  # the sword goes on from there
FELT = 0.3  # share of a shot that must reach the enemy for the staff to be worth it
FOOT = 22.0  # units of a foot of area (fMagicUnitsPerFoot)


def _name(session: Any) -> str | None:
    """The weapon in hand."""
    gear = getattr(session, "apparel", None)
    held, _ = gear.wielded(session.cur.get("possessions") or {}) if gear else (None, None)
    return held.name if held else None


def take(session: Any, name: str) -> bool:
    """Take this weapon in hand through the inventory, which stops the game."""
    from vibqa.play import loot

    run = loot._Search(session)
    if session.cur.get("mode") != 1:
        return False
    run.finish_blow()
    run.step({"type": "press", "key": "inventory"}, "loot_wear")
    row = run.show(name, "Weapons tab")
    if row is not None and not row.get("equipped"):
        run.pick(row["i"])
    run.close()
    return row is not None and bool(row.get("equipped") or loot._equipped(session, name))


def _bystander(obs: dict[str, Any], at: list[float], area: int) -> bool:
    """Somebody who is no enemy would stand in the blast. She herself does not count: the game leaves out who
    cast it (FindExplosionLOS). For fear of her own blast she held the Staff of Storms at a Clannfear until
    she was dead, and never fired (AI-811)."""
    return area > 0 and any(
        r["type"] in ("NPC_", "CREA") and not r["dead"] and r["hostile"] != 1 and r.get("pos")
        and P.parse_hex_id(r["ref"]) != 0x14 and math.dist(r["pos"][:3], at[:3]) <= FOOT * area + ROOM
        for r in P.nearby_raw(obs))


def choose(session: Any, ref: str) -> tuple[staffs.Staff, int, bool] | None:
    """The staff for this fight: the one in her hand, or one she carries when the fight is a hard one."""
    from vibqa.play import bestiary, immunity, powers

    if not ON or getattr(session, "_practice_fight", False):
        return None
    rows = staffs.carried(session)
    if not rows or session.cur.get("mode") != 1 or skills.swims(session.cur):
        return None
    foes = duel.hostiles(session.cur, ALL)
    target = next((f for f in foes if P.parse_hex_id(f.get("ref")) == P.parse_hex_id(ref)), None)
    if target is not None:  # a staff of ice does a Ghost nothing
        feels = bestiary.kind(target.get("base")).takes
        rows = sorted((r for r in rows if feels(r[0].element or "magic") > FELT),
                      key=lambda r: -r[0].damage * feels(r[0].element or "magic") * min(r[1], 10))
    if held := next((r for r in rows if r[2]), None):
        return held
    rows = [r for r in rows if r[1] >= staffs.FEW]
    if target is None or not rows:
        return None
    hard = powers.worth_it([(duel._hp(f), 0.0) for f in foes], None)  # those far off are on their way
    return rows[0] if hard or immunity.proof(session, target.get("base")) else None


class _Ground:
    """Where she can go: near the mapped paths at her height, and not where she has just got stuck."""

    def __init__(self, grid: Any):
        self.grid, self.known, self.stuck = grid, {}, []

    def off(self, x: float, y: float, z: float) -> float:
        if self.grid is None or not hasattr(self.grid, "near"):
            return 0.0
        key = round(x / 40.0), round(y / 40.0)
        if key not in self.known:
            self.known[key] = duel._off_path(self.grid, key[0] * 40.0, key[1] * 40.0, z)
        return self.known[key]

    def jam(self, x: float, y: float, now: int, origin: tuple[float, float] | list[float] | None = None
            ) -> None:
        ox, oy = (x, y) if origin is None else (float(origin[0]), float(origin[1]))
        self.stuck = [s for s in self.stuck if now - s[2] < FORGET] + [(x, y, now, ox, oy)]

    def cost(self, x: float, y: float, z: float, here: float) -> float:
        off = self.off(x, y, z)
        if here == math.inf:  # nothing is mapped about her: no opinion
            away = 0.0
        else:
            away = 0.0 if off <= max(OFF, here) else 400.0 + min(400.0, off - OFF)
        penalty = 0.0
        for row in self.stuck:
            sx, sy, _ = row[:3]
            if math.hypot(x - sx, y - sy) < BLOCKED:
                penalty += 300.0
                continue
            if len(row) >= 5:
                ox, oy = row[3], row[4]
                d_jam = math.hypot(sx - ox, sy - oy)
                if d_jam > 1e-3:
                    ux, uy = (sx - ox) / d_jam, (sy - oy) / d_jam
                    along = (x - ox) * ux + (y - oy) * uy
                    side = abs((x - ox) * uy - (y - oy) * ux)
                    if along >= d_jam - 20.0 and side < BLOCKED:
                        penalty += 300.0
        return away + penalty


def _left(me: tuple[float, float], heading: float, speed: float, foes: list[dict[str, float]],
          t: float) -> float:
    """The smallest distance beyond somebody's reach after `t` seconds of running this way, with them after
    her in a straight line."""
    x, y = me[0] + math.sin(heading) * speed * t, me[1] + math.cos(heading) * speed * t
    best = math.inf
    for f in foes:
        gap = math.hypot(f["x"] - x, f["y"] - y) - f["reach"] - f["speed"] * t * f["comes"]
        best = min(best, gap)
    return best


def steer(me: list[float], speed: float, foes: list[dict[str, float]], ground: _Ground,
          last: float | None = None) -> tuple[float, float]:
    """(heading in radians clockwise from north, its worth): the way to run from here."""
    here, best = ground.off(me[0], me[1], me[2]), (0.0, -math.inf)
    ways = [2 * math.pi * i / HEADINGS for i in range(HEADINGS)]
    for way in ways:
        worth = 0.0
        for t in AHEAD:
            x, y = me[0] + math.sin(way) * speed * t, me[1] + math.cos(way) * speed * t
            worth += min(FAR_ENOUGH, _left((me[0], me[1]), way, speed, foes, t))
            worth -= ground.cost(x, y, me[2], here)
        # What comes after it: a corner is a bad place to arrive at.
        x, y = me[0] + math.sin(way) * speed * AHEAD[1], me[1] + math.cos(way) * speed * AHEAD[1]
        after = [{**f, "x": f["x"] + (x - f["x"]) * min(1.0, f["comes"] * f["speed"] * AHEAD[1]
                                                        / max(1.0, math.hypot(x - f["x"], y - f["y"]))),
                  "y": f["y"] + (y - f["y"]) * min(1.0, f["comes"] * f["speed"] * AHEAD[1]
                                                   / max(1.0, math.hypot(x - f["x"], y - f["y"])))}
                 for f in foes]
        onward = max(min(FAR_ENOUGH, _left((x, y), next_way, speed, after, AHEAD[1]))
                     - ground.cost(x + math.sin(next_way) * speed * AHEAD[1],
                                   y + math.cos(next_way) * speed * AHEAD[1], me[2], here)
                     for next_way in ways[::2])
        worth += onward
        if last is not None:
            worth += 60.0 * math.cos(way - last)  # no turning to and fro
        if worth > best[1]:
            best = way, worth
    return best


def _clear(obs: dict[str, Any], me: list[float], at: list[float], own: set[str]) -> bool:
    """Nobody who is no enemy stands in the line of the shot."""
    length = max(1.0, math.dist(me[:2], at[:2]))
    ux, uy = (at[0] - me[0]) / length, (at[1] - me[1]) / length
    for e in obs.get("nearby") or ():
        if e.get("ft") not in (35, 36) or e.get("dead") or e.get("ref") in own or not e.get("pos"):
            continue
        if e.get("hostile") == 1 or P.parse_hex_id(e.get("ref")) == P.PLAYER_REF:
            continue
        x, y = e["pos"][0] - me[0], e["pos"][1] - me[1]
        along = x * ux + y * uy
        if 0.0 < along < length + 200.0 and abs(x * uy - y * ux) < 80.0:
            return False
    return True


def fight(session: Any, ref: str) -> dict[str, Any] | None:
    """Shoot `ref` and whoever comes with it. None: no staff for this fight. Ends `killed`, `empty`,
    `no_effect`, `lost_sight`, `timeout`, `hp_low` (dead), `menu_opened` or `cell_changed`."""
    from vibqa.play import immunity

    if not (chosen := choose(session, ref)):
        return None
    staff, left, held = chosen
    before = _name(session)
    first = duel._raw(session.cur, ref)
    if first is None or first.get("dead") or not duel.hostiles(session.cur, SIGHT + 300.0):
        return None  # too far off: they come, or the sword's way of closing in takes her there
    if not held and not take(session, staff.name):
        return None
    out = _shoot(session, ref, staff, left)
    if not before and out["outcome"] in TO_BLADE:  # she came with the staff in hand
        before = immunity.spare(session, first.get("base"))
    if before and before != staff.name and out["outcome"] != "hp_low":
        out["put_away"] = take(session, before)
    return out


def _shoot(session: Any, ref: str, staff: staffs.Staff, left: int) -> dict[str, Any]:
    obs, cell = session.cur, session.cur.get("cell_id")
    trace, frames, steps, shots, hits = duel._trace_file(session), 0, 0, 0, 0
    try:
        ground = _Ground(skills.nav_for(session, obs))
    except Exception:
        ground = _Ground(None)
    memory, known, seen, health, speeds = duel._reach_memory(session), {}, {}, {}, {}
    pace, dealt, lost, last_hp = 250.0, 0.0, 0.0, obs.get("hp")
    click_t, shot_t, casting, misfires, pinned = -10**9, -10**9, False, 0, 0
    sight_t, way, keys_held, kills = 0, None, False, []
    max_hp = (obs.get("possessions") or {}).get("max_hp") or obs.get("hp") or 100.0
    quiet, quiet_t, quiet_lost = 0, 0, 0.0  # shots, frame and health lost when she last fired
    healing: list[tuple[float, float]] = []
    drink_full = 0  # the frame until which the game allows no more potions
    drinks: list[str] = []
    top = float(session.cur.get("hp") or 0.0)

    def done(outcome: str, **extra: Any) -> dict[str, Any]:
        now = session.cur.get("hp")
        raw = duel._raw(session.cur, ref) or {}
        result = {"outcome": outcome, "style": "staff", "with": staff.name, "steps": steps, "frames": frames,
                  "swings": shots, "shots": shots, "shots_left": left, "dealt": round(dealt, 1),
                  "kills": kills, "drank": drinks,
                  "exchange": {"player_hp": [round(top, 1), now], "opponent_hp": [None, duel._hp(raw)]},
                  **extra}
        if trace:
            trace.write(json.dumps({"end": outcome, "ref": ref, "staff": staff.form, "shots": shots,
                                    "hits": hits, "left": left, "dealt": round(dealt, 1),
                                    "lost": round(lost, 1), "frames": frames}) + "\n")
            trace.close()
        return result

    if (obs.get("body") or {}).get("weapon_out") != 1:
        dik = P.KEY_DIK["ready"]
        obs = session.step(P.TurnFile(session.seq, 20, False, [f"0 key_down 0x{dik:02X}",
                                                               f"3 key_up 0x{dik:02X}"]), "staff_ready")
        steps, frames = steps + 1, frames + int(obs.get("frames_run", 0))
    last_at = None
    while frames < MOST:
        obs = session.cur
        if duel._dead_now(obs):
            return done("hp_low", dead=True)
        if obs.get("cell_id") != cell and P.is_interior(obs):
            return done("cell_changed")
        if obs.get("mode") not in (1, None):
            return done("menu_opened")
        me, yaw, now = obs["pos"], P.yaw_deg_of(obs) or 0.0, frames
        rows = duel.hostiles(obs, ALL)
        hp, act = obs.get("hp"), duel._body_act(obs)
        if isinstance(hp, (int, float)) and isinstance(last_hp, (int, float)):
            lost += max(0.0, last_hp - hp)
        last_hp = hp
        # What the shots did. A corpse may have no health any more.
        for key, old in list(health.items()):
            e = duel._raw(obs, key)
            new = 0.0 if e is not None and e.get("dead") == 1 else duel._hp(e)
            if new is not None and new < old - 0.5:
                dealt += old - new
                hits += old - new > 3.0
            if new == 0.0:
                kills.append(key)
                health.pop(key)
        foes = []
        for e in rows:
            key = P.fmt_id(P.parse_hex_id(e["ref"]))
            if duel._hp(e) is not None:
                health[key] = duel._hp(e)
            was = seen.get(key)
            if was and now > was[1]:
                v = math.dist(e["pos"][:2], was[0][:2]) * P.SHIM_FPS / (now - was[1])
                speeds[key] = max(speeds.get(key, 0.0) * 0.995, min(v, 600.0))
            seen[key] = e["pos"], now, was[:2] if was and now > was[1] else None
            base = str(e.get("base") or "")
            if (reach := memory.get(base) or known.get(base)) is None:
                reach = known[base] = kinds.seed(session, base, 1.0, duel.Reach(), duel.STRIKE_PRIOR)
            d = math.dist(me[:3], e["pos"][:3])
            shoots = e.get("strat") in (duel.STRAT_RANGED_WEAPON, duel.STRAT_RANGED_MAGIC)
            foes.append({"ref": key, "e": e, "d": d, "x": e["pos"][0], "y": e["pos"][1],
                         "reach": reach.theirs + ROOM, "speed": max(150.0, speeds.get(key, 300.0)),
                         "comes": 0.0 if shoots else 1.0, "los": e.get("los"), "hp": duel._hp(e)})
        target = duel._raw(obs, ref)
        dead = ref in kills or target is not None and target.get("dead") == 1
        if not foes:
            return done("killed" if dead else "lost")
        sees = [f for f in foes if f["los"] != 0 and f["d"] <= SIGHT]
        if sees:
            sight_t = now
        elif now - sight_t > BLIND:
            return done("killed" if dead else "lost_sight")
        if left <= 0 and not casting:
            return done("empty")
        if shots >= DUDS and not hits:
            return done("no_effect")
        if quiet != shots:
            quiet, quiet_t, quiet_lost = shots, now, lost
        elif not casting and now - quiet_t >= NO_SHOT and lost - quiet_lost >= HURT * max_hp:
            return done("no_shot")
        # Whoever falls soonest, and of those the nearest.
        opp = min(sees or foes, key=lambda f: (math.ceil((f["hp"] or 100.0) / max(1, staff.damage)), f["d"]))
        near = min(foes, key=lambda f: f["d"] - f["reach"])
        # --- potions: the game stands still for the bag ---
        healing = [(end, rate) for end, rate in healing if end > frames]
        coming = sum((end - frames) * rate for end, rate in healing)
        if isinstance(hp, (int, float)) and len(healing) < duel.DRINK_MAX and frames >= drink_full and (
                hp < DRINK_AT * max_hp and hp + coming < ENOUGH * max_hp):
            drunk, more, spent = combat_magic.drink_health(session)
            steps, frames = steps + more, frames + spent
            if drunk:
                lasts = max(1.0, drunk["seconds"]) * P.SHIM_FPS
                healing.append((frames + lasts, drunk["total"] / lasts))
                drinks.append(drunk["name"])
                continue
            if combat_magic.full(session):
                drink_full = frames + duel.DRINK_FULL
        # --- where to go ---
        if last_at is not None and keys_held and now > last_at[1]:
            dt_f = now - last_at[1]
            v = math.dist(me[:2], last_at[0][:2]) * P.SHIM_FPS / dt_f
            if v > pace:
                pace = min(v, 600.0)
                pinned = 0
            elif v < 0.3 * pace and act not in (duel.ACT_RECOIL, duel.ACT_STAGGER) and way is not None:
                ground.jam(me[0] + math.sin(way) * 60.0, me[1] + math.cos(way) * 60.0, now,
                           origin=last_at[0][:2])
                if near["d"] - near["reach"] < 40.0:
                    pinned += dt_f
            elif v >= 0.5 * pace:
                pinned = 0
        elif near["d"] - near["reach"] >= 60.0:
            pinned = 0
        last_at = (list(me), now)
        if pinned >= 35 or (pinned >= 15 and not casting and now - quiet_t >= 90):
            return done("no_shot")
        way, worth = steer(me, pace, foes, ground, way)
        spare = near["d"] - near["reach"]  # units until somebody can strike
        # --- the shot ---
        flying = act == ACT_SHOT and casting
        if casting and not flying and now - click_t > START:
            if shot_t < click_t:  # it never began: the staff is empty, or something else held the arm
                misfires += 1
                if misfires >= 4:
                    staffs.fired(session, staff, staff.shots)
                    left = 0
            casting = False
        if flying and shot_t < click_t:
            shot_t, misfires = now, 0
            shots, left = shots + 1, left - 1
            staffs.fired(session, staff)
        at = list(opp["e"].get("mid") or opp["e"]["pos"])
        if not opp["e"].get("mid"):
            at[2] += 60.0
        spot, then, old = seen[opp["ref"]]
        late = opp["d"] / FLIGHT.get(staff.element, 1000.0) + 0.15
        if old:  # where it will be when the shot gets there
            vx, vy = ((spot[i] - old[0][i]) * P.SHIM_FPS / (then - old[1]) for i in (0, 1))
            if math.hypot(vx, vy) < 600.0:
                at[0], at[1] = at[0] + vx * late * 0.7, at[1] + vy * late * 0.7
        flat = max(1.0, math.dist(me[:2], at[:2]))
        turn = P.bearing_deg(me, yaw, at)
        tilt = math.degrees(math.atan2(me[2] + duel.EYE_HEIGHT - at[2], flat)) - (P.pitch_deg_of(obs) or 0.0)
        width = max(2.0, math.degrees(math.atan2(0.5 * float(opp["e"].get("rad") or 60.0), flat)))
        # With somebody at her heels and room to run to, she turns her back and runs until there is time.
        flee = (not casting and pinned < 15 and spare < 40.0 and worth > 0.0
                and act not in (duel.ACT_RECOIL, duel.ACT_STAGGER))
        ready = (not casting and act in (duel.ACT_NONE, None) and left > 0 and opp in sees
                 and abs(turn) < 90.0 and not _bystander(obs, at, staff.area)
                 and _clear(obs, me, at, set()))
        kind = "staff_run" if flee and not ready else "staff_aim"
        lines: list[str] = []
        if kind == "staff_run":
            dx, dy = P.look_counts(P.wrap180(math.degrees(way) - yaw), -(P.pitch_deg_of(obs) or 0.0))
        else:
            dx, dy = P.look_counts(turn, tilt)
        mouse, n = skills._mouse_lines(dx, dy)
        lines += mouse
        tick = max(TICK, n)
        hold = duel._Keys(lines, tick)
        if kind == "staff_aim" and ready and n <= TICK + 4 and abs(turn) < 45.0 + width:
            # The view arrives with the last of these frames, and the shot leaves half a second later.
            kind, click_t, casting = "staff_shoot", now, True
            tick = max(tick, n + 3)
            hold.tick = tick
            hold.button(LMB, max(0, n - 1), tick)
        facing = yaw + math.degrees(dx * P.MOUSE_SENSITIVITY)
        keys = duel._keys_toward(P.wrap180(math.degrees(way) - facing), frozenset())
        keys_held = bool(keys) and spare < FAR_ENOUGH
        if keys_held:
            for key in (*keys, "run"):
                hold(key)
        if trace:
            trace.write(json.dumps({
                "seq": session.seq, "k": kind, "opp": opp["ref"], "d": round(opp["d"]), "act": act,
                "turn": round(turn, 1), "tilt": round(tilt, 1), "w": round(width, 1), "spare": round(spare),
                "way": round(math.degrees(way)), "worth": round(worth), "pace": round(pace), "keys": keys,
                "hp": hp, "fhp": opp["hp"], "left": left, "casting": casting, "wf": obs.get("world_frame"),
                "off": round(min(9999.0, ground.off(*me[:3]))), "yaw": round(yaw), "pz": round(me[2]),
                "pxy": [round(me[0]), round(me[1])],
                "foes": [[f["ref"][-4:], round(f["d"]), f["e"].get("act"), f["los"], round(f["speed"]),
                          round(f["reach"]), f["hp"]] for f in foes][:5]}) + "\n")
        obs = session.step(P.TurnFile(session.seq, tick, False,
                                      sorted(lines, key=lambda ln: int(ln.split()[0]))), kind)
        steps, frames = steps + 1, frames + int(obs.get("frames_run", 0))
        if left > 0 and shots and recharge.empty(obs):  # the game knows better, and nothing left the staff
            staffs.fired(session, staff, staff.shots)
            shots, left = max(0, shots - 1), 0
    return done("timeout")
