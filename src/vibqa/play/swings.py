"""Blades that swing across the way (AI-638).

Over the walkway in the Test of Perception hang blades that swing from side to side, two seconds each way. One
throws whoever it hits off the path, and below lies a pit that kills. rt_shara_22, 23 and 25 ran on at their
usual pace, and each time the first blade hit her.

On its bridges other blades fall down from above, bar the way for five seconds and are drawn up again, one
after the other. rt_shara_28 ran against each of them, jumped on top and was cut for 18 health as it rose.
She waits before one until she can pass beneath it.

Most of them hang in pairs, 96 or 128 units from each other, and fall in turns. In a corridor of Fanacas Elara
waited for the second one right below the first: 28 blows in a quarter of an hour. So she waits where none
of them comes down, and between two of them she takes as short a step as that needs.

Rocks lie over the walkway too. They come down when somebody steps below them, and take a second to do it.
rt_shara_31 ran right under them: 119 health, and over the edge. The same goes for the maces and logs in caves
and the columns in ruins. When such a thing starts to move over her way, she stops until it lies still.

The game tells at every step where the middle of the blade is, so she sees it like anyone else would. This
asks: when she runs on along her way now, is she where the blade passes at the moment it passes? Then she
stands still for the fraction of a second it takes, and runs through behind it. A blade that hangs still may
start at any moment.

Nearly all of them hang in rows, 96 or 128 units apart, and each swings as it likes. So she takes them one by
one: only the next one matters, she never waits below one, and between two she takes as short a step as
that needs. In Vahtacen Veyra ran under a blade in full swing that an old look had taken for a still one, was
thrown into the next, and lost 302 of 538 health.
"""

from __future__ import annotations

import math
from typing import Any, NamedTuple

from vibqa.play import protocol as P
from vibqa.play import zones
from vibqa.play.combat.memory import combat_memory
from vibqa.play.state.memory import world_memory

SWEEP = 113.0  # frames from one side to the other, and it turns back at once or a little later
WIDEST = 0.70  # radians from straight down, at the end of a sweep, until she has seen more
TOUCH = 27.0  # units before and behind the plane of the swing in which it touches her: 5 of its own, and she
LANE = 36.0  # the same with some to spare, for where she will be
WIDE = 75.0  # units along the swing: half the blade, and she herself
FEET, HEAD = -10.0, 135.0  # what of her it can hit, from the ground up
PACES = (5.4, 7.0)  # units a frame she may run, until her own steps tell
SLOWER, FULL = 0.8, 16  # of her best pace, at least, and frames that an ordinary step may last
START = 5  # frames until she is up to speed
NEAR = 700.0  # units: farther away it does not matter yet
CLOSE = 210.0  # how near its plane she comes before she waits
AHEAD = 100  # frames of the way ahead
TICK = 3
STEP, LONGEST = 5, 30  # frames: how finely a wait is measured, and how long one lasts at most, so that the
# look after it is a fresh one
PATIENCE = 420  # frames before one blade. Then she runs, whatever it does
HANGS = 60.0  # units: how far its middle is below what it hangs from, at least
OFF = 15.0  # units its middle has to be aside before that tells which way it swings
FRESH = 45  # frames between two looks that still tell which way it moves
SIDE = 0.06  # radians from the end of its sweep: there it may hang still

# Blades that fall, by the start of their name: how far the middle of one that is down is above its own point,
# and how much higher it hangs before it falls, at the size it was made. rt_shara_28: down at once, up from
# the sixth second on.
FALLS = {"artrapbridgeblade": (219.5, 162.0)}
BENEATH, SOON = 140.0, 32.0  # so far up it lets her pass, and so far below the top it soon falls again
LEAST = 10.0  # units of its way up in which she may set out, for a small one
BROAD, FLAT = 119.0, 31.0  # half of its breadth, and how near its plane it touches her (`zones.BODY` more)
BARELY = 24.0  # the same without anything to spare: who stopped a little beside the middle of a gap may stay
BELOW, STANDS = 120.0, 60.0  # how far below its point the floor is, more or less
ASLEEP = 45  # frames at the top: one that runs is there for half of that
BESIDE = 90.0  # units: a way that passes no nearer is not barred
BEFORE, UNDER = 150.0, 45.0  # units of her way to it: she waits there, and here she is in it already
PASSING = 70  # frames it takes her to get through
FALL_PATIENCE = 900

COMING = ("ctrapcavein", "oblivionavalanch", "ruinstraphallwcolumn", "ruinstraproomcolm", "ctrapswing",
          "push logs")  # things that move once, when somebody comes, by the start of their name
MOVED = 3.0  # units between two looks
CLEAR_OF, SPREAD = 100.0, 400.0  # units beyond the rocks, and as wide as they are taken to be
ROUND, SPOTTED, TOO_NEAR = 150.0, 340.0, 100.0  # units: from her way, along it, and nearer she runs through
QUIET, COME_PATIENCE = 25, 240  # frames it lies still before she goes on, and that she waits in all


class Blade(NamedTuple):
    ref: str
    pivot: list[float]
    along: tuple[float, float]  # the way it swings
    length: float
    widest: float
    phase: float  # 0 at one side, pi at the other
    sure: bool = True  # False: it is in full swing, and nobody can say yet which way

    def angle(self, frames: float) -> float:
        return self.widest * math.cos(self.phase + math.pi * frames / SWEEP)

    def of(self, pos: list[float]) -> tuple[float, float]:
        """How far along the swing that point is, and how far before or behind its plane."""
        dx, dy = pos[0] - self.pivot[0], pos[1] - self.pivot[1]
        u, v = self.along
        return dx * u + dy * v, dy * u - dx * v

    def over(self, pos: list[float], lane: float = TOUCH) -> bool:
        """Whether somebody who stands there is where it passes."""
        s, off = self.of(pos)
        return abs(off) <= lane and abs(s) <= self.length + WIDE

    def hits(self, pos: list[float], frames: float) -> bool:
        """Whether it touches somebody who stands there, so many frames from now."""
        s, off = self.of(pos)
        if abs(off) > LANE:
            return False
        angle = self.angle(frames)
        top, low = self.pivot[2] - pos[2] - HEAD, self.length * math.cos(angle)
        if low < max(top, 0.0) or top > self.length:
            return False  # it passes over her head
        ends = max(top, 0.0) * math.tan(angle), self.length * math.sin(angle)
        return min(ends) - WIDE <= s <= max(ends) + WIDE


def _id(value: Any) -> str | None:
    return P.fmt_id(P.parse_hex_id(value)) if value else None


def look(session: Any, obs: dict[str, Any]) -> list[Blade]:
    """The blades near her, and where each is in its swing. She remembers what she saw a moment ago."""
    known, now, pos = _known(session), obs.get("world_frame"), obs.get("pos")
    out = []
    for row in (obs.get("nearby") or ()) if known and pos and isinstance(now, int) else ():
        ref, at, mid = _id(row.get("ref")), row.get("pos"), row.get("mid")
        if ref not in known or not at or not mid or math.dist(at[:2], pos[:2]) > NEAR:
            continue
        down = at[2] - mid[2]
        if down < HANGS:
            continue
        seen = combat_memory(session).swings.setdefault(ref, {"most": WIDEST})
        dx, dy = mid[0] - at[0], mid[1] - at[1]
        if "along" not in seen:
            if math.hypot(dx, dy) < OFF:
                continue
            seen["along"] = dx / math.hypot(dx, dy), dy / math.hypot(dx, dy)
        angle = math.atan2(dx * seen["along"][0] + dy * seen["along"][1], down)
        seen["most"] = max(seen["most"], abs(angle))
        then, was = seen.get("last") or (None, angle)
        fresh = then is not None and 0 < now - then <= FRESH
        if then != now:
            seen["last"] = now, angle
            seen["moves"] = angle - was if fresh else None
        moves = seen.get("moves")
        sure = moves is not None or abs(angle) >= seen["most"] - SIDE
        moves = moves or 0.0
        phase = math.acos(max(-1.0, min(1.0, angle / seen["most"])))
        if moves > 0.01:
            phase = 2 * math.pi - phase
        elif moves > -0.01:
            phase = 0.0 if angle > 0 else math.pi  # it hangs still, or it is about to turn
        out.append(Blade(ref, at, seen["along"], 2 * math.hypot(dx, dy, down), seen["most"], phase, sure))
    return out


def _known(session: Any) -> set[str]:
    world = getattr(session, "world", None)
    rows = getattr(world, "hazards", None)
    if not isinstance(rows, dict) or not rows:
        return set()
    if (kept := getattr(world, "_swinging", None)) is None:
        kept = {ref for ref, info in rows.items() if info.get("swings")}
        world._swinging = kept
    return kept


def _along(way: list[list[float]], far: float) -> list[float]:
    """The point so far along that way."""
    for a, b in zip(way, way[1:], strict=False):
        size = math.dist(a[:2], b[:2])
        if far <= size:
            return [p + (q - p) * far / size for p, q in zip(a[:3], b[:3], strict=True)] if size else a
        far -= size
    return way[-1]


def _paces(session: Any) -> tuple[float, float]:
    """The least and the most units a frame she makes at a run."""
    made = [v for v in world_memory(session).strides if v > PACES[0]]
    return (max(made) * SLOWER, max(made)) if made else PACES


def _clear(blade: Blade, way: list[list[float]], wait: float, paces: tuple[float, float]) -> bool:
    """Whether she gets past it without a touch when she sets out in so many frames."""
    for pace in paces:
        inside = False
        for n in range(0, AHEAD, TICK):
            spot = _along(way, max(0, n - (START if wait else 0)) * pace)
            within = blade.over(spot, LANE)
            if blade.hits(spot, wait + n):
                return False
            if inside and not within:
                break
            inside = within
    return True


def _to(path: list[list[float]], at: list[float], before: float = BEFORE, beside: float = BESIDE
        ) -> float | None:
    """How far along her way she comes past that point, if she does."""
    near = [(math.dist(_along(path, far)[:2], at[:2]), far) for far in range(0, int(before) + 10, 10)]
    off, far = min(near)
    return float(far) if off <= beside and far <= before else None


def _coming(session: Any, obs: dict[str, Any], path: list[list[float]]) -> int:
    """Frames to wait before something that has begun to come down, or to swing, over the way."""
    rows, now, hold = getattr(getattr(session, "world", None), "hazards", None), obs.get("world_frame"), 0
    trail = combat_memory(session).swing_trail
    if trail and math.dist(trail[-1][:3], path[0][:3]) > 2 * SPOTTED:
        trail.clear()  # through a door
    if not trail or math.dist(trail[-1][:3], path[0][:3]) >= CLEAR_OF / 4:
        trail.append(path[0])
    session._swing_back = None
    for row in (obs.get("nearby") or ()) if isinstance(rows, dict) and isinstance(now, int) else ():
        ref, at, mid = _id(row.get("ref")), row.get("pos"), row.get("mid")
        if ref not in rows or not at or not mid or not str(rows[ref].get("name") or "").casefold().startswith(
                COMING):
            continue
        seen = combat_memory(session).swings.setdefault(ref, {})
        then, was = seen.get("last") or (None, mid)
        seen["last"] = now, list(mid)
        if then is not None and 0 < now - then <= FRESH and math.dist(mid, was) >= MOVED:
            if not 0 <= now - seen.get("moved", -COME_PATIENCE) <= 2 * QUIET:
                seen["began"] = now
            seen["moved"] = now
        if not 0 <= now - seen.get("moved", -COME_PATIENCE) <= QUIET or now - seen["began"] > COME_PATIENCE:
            continue
        # Where it hangs now, not only where it was placed: the second rockfall of the Test of Perception is
        # turned round, and comes down 300 units from there. It cost rt_shara_35 51 health.
        far = [f for q in (at, mid) if (f := _to(path, q, SPOTTED, ROUND)) is not None]
        if far and min(far) > TOO_NEAR:
            hold = STEP
            # Not below them. batch1_knight_041 stopped 150 units from the middle of a heap 250 wide, and died
            # there (AI-815). Back the way she came, to where they do not reach.
            wide = min(float(row.get("rad") or 0.0), SPREAD) + CLEAR_OF
            if math.dist(path[0][:2], mid[:2]) < wide:
                session._swing_back = next((p for p in reversed(trail) if math.dist(
                    p[:2], mid[:2]) >= wide), None)
    return hold


def area(info: dict[str, Any], at: Any, flat: float = FLAT) -> zones.Zone | None:
    """Where a blade comes down again and again on whoever stands there. None for another thing."""
    if not info.get("swings") or not _kind(info):
        return None
    size = info.get("size", 1.0)
    return zones.Zone((at[0], at[1], at[2] - BELOW * size), (flat, BROAD * size, STANDS),
                      info.get("turn", 0.0))


def _kind(info: dict[str, Any]) -> str | None:
    name = str(info.get("name") or "").casefold()
    return next((kind for kind in FALLS if name.startswith(kind)), None)


def _below(session: Any, obs: dict[str, Any], pos: Any, flat: float = FLAT) -> bool:
    """Whether one that falls comes down on whoever stands there."""
    rows = getattr(getattr(session, "world", None), "hazards", None) or {}
    known = _known(session)
    return any((spot := area(rows[ref], row["pos"], flat)) and spot.crossed(pos[:3], pos[:3])
               for row in obs.get("nearby") or () if row.get("pos") and (ref := _id(row.get("ref"))) in known)


def _ahead(blades: list[Blade], path: list[list[float]]) -> list[tuple[float, Blade]]:
    """(how far along her way she comes to where it passes, the blade), the next one first. Without those
    she is under by now."""
    rows = []
    for blade in blades:
        if not blade.over(path[0]) and (far := next((
                far for far in range(0, int(CLOSE), 6) if blade.over(_along(path, far))), None)) is not None:
            rows.append((float(far), blade))
    return sorted(rows, key=lambda row: row[0])


def _gap(session: Any, blades: list[Blade], path: list[list[float]]) -> float | None:
    """How far it is to the middle between two of them, when the one behind that is not clear. None while she
    need not stop, or a step at full length does not bring her there yet."""
    paces = _paces(session)
    ahead = _ahead(blades, path)[0 if any(blade.over(path[0]) for blade in blades) else 1:]
    shut = next((far for far, blade in ahead if not blade.sure or not _clear(blade, path, 0, paces)), None)
    if shut is None:
        return None
    room = {far: min(abs(blade.of(_along(path, far))[1]) for blade in blades)
            for far in range(0, int(shut) + 1, 4)}
    most = max(room.values())
    far = max(far for far, wide in room.items() if wide >= most - 1.0)
    return float(far) if 0 < far <= FULL * paces[1] else None


def halt(session: Any, obs: dict[str, Any], way: list[list[float]]) -> tuple[float, float] | None:
    """(units to where she has to stop on her way, units a frame she makes), None if nothing speaks against
    going on. When the next step leads below one blade and on to another, she stops between the two."""
    if obs.get("mode") != 1 or not way or not obs.get("pos") or not _known(session):
        return None
    path = [list(obs["pos"][:3]), *(list(p[:3]) if len(p) > 2 else [*p[:2], obs["pos"][2]] for p in way)]
    pace = _paces(session)[1]
    if (far := _gap(session, look(session, obs), path)) is not None:
        return far, pace
    under, free = False, []
    for far in range(0, int(FULL * pace), 3):
        if _below(session, obs, [*_along(path, far)[:2], obs["pos"][2]]):
            if free:
                return sum(free) / len(free), pace
            under = True
        elif under:
            free.append(far)
    return None


def _falling(session: Any, obs: dict[str, Any], path: list[list[float]]) -> int:
    """Frames to wait before a blade that falls across the way and is drawn up again."""
    rows, known = getattr(getattr(session, "world", None), "hazards", None), _known(session)
    now, ahead = obs.get("world_frame"), []
    for row in (obs.get("nearby") or ()) if known and isinstance(now, int) else ():
        ref, at, mid = _id(row.get("ref")), row.get("pos"), row.get("mid")
        if ref not in known or not at or not mid or math.dist(at[:2], path[0][:2]) > NEAR:
            continue
        if (kind := _kind(rows[ref])) is None:
            continue
        low, high = (v * rows[ref].get("size", 1.0) for v in FALLS[kind])
        up = mid[2] - at[2] - low
        seen = combat_memory(session).swings.setdefault(ref, {})
        then, was = seen.get("last") or (None, up)
        if then is None or not 0 <= now - then <= FRESH:
            seen.update(still=now, moves=0.0)
        elif then != now:
            seen["moves"] = up - was
            if abs(up - was) >= 3.0:
                seen["still"] = now
        seen["last"] = now, up
        far = _to(path, at, BEFORE + BESIDE)
        if far is not None and BARELY + zones.BODY < far <= BEFORE:
            ahead.append((far, seen, up, high))
    # Only the next one matters, and what hangs so near behind it that she cannot wait between the two.
    first, hold = min((row[0] for row in ahead), default=0.0), 0
    for far, seen, up, high in ahead:
        if far - first >= 2 * UNDER or 0 <= now - seen.get("goes", -PASSING) < PASSING:
            continue
        if (up >= high - 8.0 and now - seen["still"] > ASLEEP
                or seen["moves"] > 1.0 and BENEATH <= up <= max(high - SOON, BENEATH + LEAST)):
            seen["goes"] = now
            continue
        if not 0 <= now - seen.get("began", now) <= 2 * FALL_PATIENCE:
            seen["began"] = now  # another visit
        if now - seen.setdefault("began", now) <= FALL_PATIENCE:
            hold = STEP
    return 0 if hold and _below(session, obs, path[0], BARELY) else hold


def pause(session: Any, obs: dict[str, Any], way: list[list[float]]) -> int:
    """Frames to stand still now, before a blade, or 0. `way`: the points she walks to from here."""
    if obs.get("mode") != 1 or not way or not obs.get("pos"):
        return 0
    path = [list(obs["pos"][:3]), *(list(p[:3]) if len(p) > 2 else [*p[:2], obs["pos"][2]] for p in way)]
    if hold := _coming(session, obs, path) or _falling(session, obs, path):
        return hold
    if not (blades := look(session, obs)):
        return 0
    if any(blade.over(path[0]) for blade in blades):
        return 0  # she is in it already, and standing still is the worst she can do
    if not (ahead := _ahead(blades, path)):
        return 0
    blade, paces = ahead[0][1], _paces(session)
    if blade.sure and _clear(blade, path, 0, paces):
        return 0
    waited, now = combat_memory(session).swing_waits, obs["world_frame"]
    began = waited.setdefault(blade.ref, now)
    if not 0 <= now - began <= PATIENCE:
        if 0 <= now - began <= 2 * PATIENCE:
            return 0
        waited[blade.ref] = now  # another visit
    if not blade.sure:
        return STEP
    return next((min(wait, LONGEST) for wait in range(STEP, int(2 * SWEEP) + STEP, STEP)
                 if _clear(blade, path, wait, paces)), 0)
