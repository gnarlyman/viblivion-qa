"""Things that are carried in front of her, held by the grab key, to where a mechanism waits for them.

The game's scripts name the thing a trigger waits for, and the box of that trigger says where it has to pass.
A grabbed thing stays as far from her eyes as it was when she took it, in the middle of her view, for as long
as the key stays down. It hangs on a spring: the game moves it slower than she runs, and lets go of it once it
is 96 units behind its place. So she looks every few frames, runs only while it keeps up, and turns only when
it has caught up. She stops at arm's length from a box, and the thing swings forward into it.

All of it needs real time: in a stop between two steps every key goes up."""

from __future__ import annotations

import itertools
import math
import re
import struct
from collections.abc import Callable, Iterable
from dataclasses import dataclass, fields
from functools import lru_cache
from pathlib import Path
from typing import Any

from vibqa.play import bodies, footing, zones
from vibqa.play import esm_names as E
from vibqa.play import protocol as P
from vibqa.play.nav.motor import dist_xy, edge_aim, mouse_lines, walk_step

GRAB = 0x2C  # Z, as the game sets it up
REACH = 150.0  # so far from her eyes the game still grabs a thing, as for any other use of it
ARM = 141.0  # she takes it from here: a long thing held nearer swings against her legs when she runs
PACE = 2.0  # units a frame at a walk
# The game takes what a thin line along her view meets, and beside a thing that lies flat that is the floor.
# So she lifts it a little, and when it does not come along she takes it so many degrees beside its middle.
AIMS = ((0.0, 0.0), (0.0, 1.5), (0.0, -1.5), (3.0, 0.0), (-3.0, 0.0), (0.0, 3.0), (0.0, -3.0), (3.0, 1.5),
        (-3.0, 1.5), (3.0, -1.5), (-3.0, -1.5), (6.0, 0.0), (-6.0, 0.0))
LIFT, COMES = 10.0, 4.0
DROPS = 96.0  # the game lets go of a thing that is so far from the place where she holds it
# The game moves a held thing by at most about 6 units a frame, and she runs 8: she lets it catch up.
RUNS, WALKS = 45.0, 80.0  # she runs, or walks, while it is no further from its place. Else she stands
GRACE = 5  # frames between two steps in which the shim keeps the key down
TRIES = 5
ROUNDS = 4  # what she touched first may go out before the last
PASSED = 70.0  # a point of the way counts as passed so near to it
LOW = 22.0  # degrees down on the way: about as much as a box asks for, so little changes in front of it
TICK = 6  # frames of a step on the way: in one of twelve the thing fell 40 units behind
TURN, TILT = 5.0, 5.0  # degrees in one of those
SPIN = 2.5  # degrees a frame on the spot, in one step: a held thing still follows
PACES = 12  # frames of one step
STANDS = 40.0  # she turns so far on the spot, before she runs on
STEADY = 12.0  # degrees off: near enough to swing it through the box
SWINGS = 40.0  # and only with the thing so near to its place: the turn takes that away from it
SLOWS = 100.0  # so far before she stops she walks
STOPS = 30.0  # as near as this to the right distance
SWING = (0.0, 0.0, 8.0, 15.0, 8.0, 0.0, -8.0, -15.0, -8.0)  # her view at a box, until it goes through
BOXES_UP = 130.0  # so high above the floor a box still is in reach
STEPS = 500
BLOCKED = 16  # steps on one spot
TRIGGERS = "ACTI"
_TOUCH = re.compile(r"^[ \t]*begin[ \t]+ontrigger\b(.*?)^[ \t]*end\b", re.S | re.M | re.I)
_ASKS = re.compile(r"\bisactionref[ \t]+(\w+)[ \t]*==[ \t]*1", re.I)
_LOOSE = {b"MISC", b"WEAP", b"LIGH", b"INGR", b"BOOK", b"CLOT", b"ARMO", b"ALCH", b"KEYM", b"APPA",
          b"SGST", b"SLGM", b"AMMO"}

Boxes = dict[str, dict[str, zones.Zone]]


@dataclass(slots=True)
class Holding(P.TurnFile):
    """A turn that keeps the grab key down past its end."""

    def text(self) -> str:
        *body, end = super().text().splitlines()
        return "\n".join([*body, *(() if self.hold else (f"carry 0x{GRAB:02X}",)),
                          f"0 key_down 0x{GRAB:02X}", end]) + "\n"


def load(master: Path, plugins: Iterable[str | Path] | None = None) -> Boxes:
    """For every loose thing that a trigger waits for: the triggers and their boxes."""
    files = E.load_order(master, plugins)
    return _load(files, E.signature(files))


@lru_cache(maxsize=2)
def _load(files: tuple[Path, ...], signature: str) -> Boxes:
    return _read(files)


def asked(script: str) -> set[str]:
    """The names of the things that this script waits for in its box."""
    code = re.sub(r";[^\n]*", "", script)
    return {name.lower() for block in _TOUCH.findall(code) for name in _ASKS.findall(block)}


def _read(files: tuple[Path, ...]) -> Boxes:
    waits: dict[int, set[str]] = {}
    spots: dict[int, tuple[int, str]] = {}
    loose: set[int] = set()
    for tag, form, data in E.records(files, {b"SCPT", b"ACTI", *_LOOSE}):
        row = dict(E._subrecords(data))
        if tag == b"SCPT":
            if names := asked(E._zstr(row.get(b"SCTX", b""))):
                waits[form] = names
        elif tag == b"ACTI":
            if len(row.get(b"SCRI", b"")) == 4:
                spots[form] = struct.unpack("<I", row[b"SCRI"])[0], E._zstr(row.get(b"MODL", b""))
        else:
            loose.add(form)
    spots = {form: spot for form, spot in spots.items() if spot[0] in waits and zones.known(spot[1])}
    boxes: Boxes = {}
    for base, ref, _, data in E.standing(files, spots):
        row = dict(E._subrecords(data))
        script, model = spots[base]
        x, y, z, _, _, turn = struct.unpack("<6f", row[b"DATA"][:24])
        scale = struct.unpack("<f", row[b"XSCL"])[0] if b"XSCL" in row else 1.0
        box = zones.zone(model, (x, y, z), scale, turn)
        for name in waits[script]:
            boxes.setdefault(name, {})[P.fmt_id(ref)] = box
    out = {}
    for _, ref, _, data in E.standing(files, loose) if boxes else ():
        if got := boxes.get(E._zstr(dict(E._subrecords(data)).get(b"EDID", b"")).lower()):
            out[P.fmt_id(ref)] = got
    return out


def waiting(session: Any, ref: str | None) -> dict[str, zones.Zone]:
    """The boxes around her that still wait for this thing. One that has been touched is gone from the game
    until its time is up."""
    rows = (getattr(session, "carried", None) or {}).get(ref) or {}
    here = {row["ref"] for row in P.nearby_raw(session.cur) if row["type"] == TRIGGERS} if rows else ()
    return {trigger: box for trigger, box in rows.items() if trigger in here}


def mark(session: Any, view: dict[str, Any]) -> None:
    """Say of a thing nearby that places around here wait for it to be held into them."""
    for row in view.get("nearby") or ():
        if n := len(waiting(session, row.get("ref"))):
            row["carry_it"] = (f"{n} place{'s wait' if n > 1 else ' waits'} for it around here: carry with "
                               "its ref holds it there")


def _eye(obs: dict[str, Any]) -> list[float]:
    return [*obs["pos"][:2], obs["pos"][2] + float(obs.get("eye") or bodies.CAMERA)]


def _thing(obs: dict[str, Any], ref: str) -> list[float] | None:
    return next((row["mid"] or row["pos"] for row in P.nearby_raw(obs) if row["ref"] == ref), None)


def order(route: Callable[[Any, Any], list], start: Any, spots: dict[str, list[float]]) -> list[str]:
    """The shortest way round: some of them wait only so long for the others."""
    def length(stops: tuple[str, ...]) -> float:
        points = [start, *(spots[ref] for ref in stops)]
        return sum(math.dist(a, b) for one, two in itertools.pairwise(points)
                   for a, b in itertools.pairwise([one, *route(one, two)]))

    return list(min(itertools.permutations(spots), key=length))


def pitch_to(eye: list[float], box: zones.Zone, held: float) -> float:
    """The view, in degrees down, that holds a thing so far from her eyes at the height of the box."""
    return math.degrees(math.asin(max(-0.8, min(0.8, (eye[2] - box.pos[2]) / held))))


def carry(session: Any, ref: str, reach: Callable[[Any, str], dict[str, Any]]) -> dict[str, Any]:
    """Take hold of the thing and pass it through every box that waits for it. `reach` walks up to it."""
    steps = frames = 0
    boxes = waiting(session, ref)

    def done(outcome: str, **more: Any) -> dict[str, Any]:
        return {"outcome": outcome, "steps": steps, "frames": frames, **more}

    if not boxes:
        return done("nothing_here", hint="Nothing around here waits for it.")
    for _ in range(TRIES):
        out = reach(session, ref)
        steps, frames = steps + out["steps"], frames + out["frames"]
        if (why := out["outcome"]) == "arrived_no_target":
            continue  # it lies in a corner, and she looks for it once more from where she is
        if why != "arrived":
            return {**out, "steps": steps, "frames": frames}
        run = _Run(session, ref, boxes)
        why = run.go()
        steps, frames = steps + run.steps, frames + run.frames
        if why == "carried":
            return done(why, hint="It has touched everything that waited for it.")
        if why not in ("slipped", "too_late", "blocked", "not_held"):
            return done(why)
    return done(why, hint="She could not bring it to everything that waits for it.")


class _Run:
    """One go, from the grab until it has touched all of them or is lost."""

    def __init__(self, session: Any, ref: str, boxes: dict[str, zones.Zone]):
        self.session, self.ref, self.boxes = session, ref, boxes
        self.grid = session.nav.for_cell(P.parse_hex_id(session.cur.get("cell_id")))
        self.steps = self.frames = self.away = 0
        self.last = self.held = 0.0

    def step(self, turn: P.TurnFile, kind: str = "carry") -> dict[str, Any]:
        obs = self.session.step(Holding(**{f.name: getattr(turn, f.name) for f in fields(turn)}), kind)
        if self.held and (obs.get("settle_frames") or (obs.get("gap_frames") or 0) > GRACE):
            # The key went up in between, and with the next step she took it where it was by then.
            self.held = min(REACH, math.dist(_eye(obs), _thing(obs, self.ref) or obs["pos"]))
        self.steps, self.frames = self.steps + 1, self.frames + int(obs.get("frames_run", 0))
        return obs

    def beside(self, box: zones.Zone) -> list[float]:
        """The point of the paths from where she reaches the box."""
        points = [p for p in getattr(self.grid, "pts", ()) if p[2] < box.pos[2] < p[2] + BOXES_UP]
        return list(min(points, key=lambda p: dist_xy(p, box.pos), default=box.pos)[:3])

    def route(self, a: Any, b: Any) -> list[list[float]]:
        return self.grid.route(list(a), list(b)) if self.grid else [list(b)]

    def go(self) -> str:
        session = self.session
        if not self._in_hand():
            return "not_held"
        stops = {ref: self.beside(box) for ref, box in self.boxes.items()}
        at = session.cur["pos"]
        # All of this before she takes it: in a pause between two steps the key goes up.
        legs = {(a, b): self.route(stops[a], stops[b]) for a in stops for b in stops if a != b}
        turns = order(lambda a, b: self.route(a, b), at, stops)
        near = footing.around(session, session.cur, stops[turns[0]])
        first = [*near, stops[turns[0]]] if near else self.route(at, stops[turns[0]])
        if not self._takes():
            return "not_held"
        self.held = min(REACH, math.dist(_eye(session.cur), _thing(session.cur, self.ref) or at))
        was = None
        for _ in range(ROUNDS):
            for trigger in turns:
                left = waiting(session, self.ref)
                if not left:
                    return "carried"
                if trigger not in left:
                    was = trigger
                    continue
                way = legs[was, trigger] if was and was != trigger else first if not was else []
                if why := self._to(left[trigger], trigger, [session.cur["pos"], *way, [*left[trigger].pos]]):
                    return why
                was = trigger
            self.step(P.TurnFile(session.seq, 10, False, []))
        return "too_late"

    def _in_hand(self) -> bool:
        """At arm's length from it, with its middle under the crosshair."""
        for _ in range(12):
            obs = self.session.cur
            spot, eye = _thing(obs, self.ref), _eye(obs)
            if not spot or obs.get("mode") != 1:
                return False
            flat = dist_xy(eye, spot)
            most = math.sqrt(max(0.0, ARM ** 2 - (eye[2] - spot[2]) ** 2))
            off = P.bearing_deg(obs["pos"], P.yaw_deg_of(obs) or 0.0, spot)
            down = math.degrees(math.atan2(eye[2] - spot[2], max(flat, 1.0))) - (P.pitch_deg_of(obs) or 0.0)
            far = most - flat
            if abs(far) < 8.0 and abs(off) < 1.0 and abs(down) < 1.0:
                return P.fmt_id(P.parse_hex_id((obs.get("target") or {}).get("ref"))) == self.ref
            lines, n = mouse_lines(*P.look_counts(off, down))
            walk = min(20, round(abs(far) / PACE)) if abs(off) < 20.0 and abs(far) >= 8.0 else 0
            key = P.KEY_DIK["back" if far > 0 else "forward"]
            if walk:
                lines += [f"{n} key_down 0x{key:02X}", f"{n + walk} key_up 0x{key:02X}"]
            self.steps += 1
            self.session.step(P.TurnFile(self.session.seq, n + walk + 6, False, lines), "carry")
        return False

    def _takes(self) -> bool:
        """Whether it comes along when she lifts it, wherever on it her hand has to go for that."""
        for yaw, pitch in AIMS:
            obs, spot = self.session.cur, _thing(self.session.cur, self.ref)
            if not spot or obs.get("mode") != 1:
                return False
            eye = _eye(obs)
            down = math.degrees(math.atan2(eye[2] - spot[2], max(dist_xy(eye, spot), 1.0)))
            lines, n = mouse_lines(*P.look_counts(
                P.bearing_deg(obs["pos"], P.yaw_deg_of(obs) or 0.0, spot) + yaw,
                down + pitch - (P.pitch_deg_of(obs) or 0.0)))
            self.steps += 1
            obs = self.session.step(P.TurnFile(self.session.seq, n + 4, False, lines), "carry")
            if P.fmt_id(P.parse_hex_id((obs.get("target") or {}).get("ref"))) != self.ref:
                continue
            self.step(P.TurnFile(self.session.seq, 4, False, []), "grab")
            lines, n = mouse_lines(*P.look_counts(0.0, -LIFT))
            obs = self.step(P.TurnFile(self.session.seq, n + 10, False, lines))
            if (now := _thing(obs, self.ref)) and math.dist(now, spot) > COMES:
                return True
        return False

    def _gap(self, obs: dict[str, Any]) -> float:
        """How far the thing is from the place where she holds it."""
        eye, spot = _eye(obs), _thing(obs, self.ref)
        if not spot:
            return math.inf
        yaw, pitch = math.radians(P.yaw_deg_of(obs) or 0.0), math.radians(P.pitch_deg_of(obs) or 0.0)
        flat = self.held * math.cos(pitch)
        return math.dist(spot, (eye[0] + flat * math.sin(yaw), eye[1] + flat * math.cos(yaw),
                                eye[2] - self.held * math.sin(pitch)))

    def _to(self, box: zones.Zone, trigger: str, way: list[list[float]]) -> str | None:
        """Run there with it, until its trigger has gone."""
        i, still, there, last, waited = 1, 0, 0, None, False
        for _ in range(STEPS):
            obs = self.session.cur
            if obs.get("mode") != 1:
                return "menu_opened"
            if trigger not in waiting(self.session, self.ref):
                return None
            pos, eye, gap = obs["pos"], _eye(obs), self._gap(obs)
            # A thing still in her hold comes nearer to its place while she stands.
            rests = gap > self.last - 2.0
            self.away = self.away + 1 if gap > WALKS and rests else 0
            self.last = gap
            if self.away >= 6:
                return "slipped"
            while i < len(way) - 1 and dist_xy(pos, way[i]) < PASSED:
                i += 1
            last_leg = i == len(way) - 1
            off = P.bearing_deg(pos, P.yaw_deg_of(obs) or 0.0,
                                box.pos if last_leg else edge_aim(pos, way[i - 1], way[i]))
            want = pitch_to(eye, box, self.held) if last_leg else LOW
            ahead = self.held * math.cos(math.radians(want))
            beyond = dist_xy(pos, box.pos) - ahead if last_leg else math.inf
            tilt = want - (P.pitch_deg_of(obs) or 0.0)
            if beyond < STOPS and abs(off) < STEADY:
                tilt += SWING[there % len(SWING)]
                there += 1
            stands = beyond < STOPS or abs(off) > STANDS or gap > WALKS
            if stands:
                turns = abs(off) <= STANDS or gap < SWINGS
                # What did not come nearer while she waited lies against something, and only a turn takes it
                # off that. batch1_knight_180 waited 500 steps for it before a brazier, twice.
                free = max(-STANDS, min(STANDS, off)) if waited and rests and gap <= WALKS else 0.0
                turn = off if turns else free
                step, waited = self._spin(turn, tilt, back=beyond < -STOPS), not turn
            else:
                waited = False
                step = walk_step(self.session.seq, max(-TURN, min(TURN, off)), max(-TILT, min(TILT, tilt)),
                                 run=beyond > SLOWS and gap < RUNS, frames=TICK)
            still = still + 1 if last and dist_xy(last, pos) < 8.0 and not stands else 0
            if still >= BLOCKED or there > 3 * len(SWING):
                return "blocked"
            last = pos
            self.step(step)
        return "blocked"

    def _spin(self, turn: float, tilt: float, back: bool) -> P.TurnFile:
        """A turn on the spot in one go, so slow that the thing comes along."""
        n = max(PACES, math.ceil(max(abs(turn), abs(tilt)) / SPIN))
        dx, dy = P.look_counts(turn, tilt)
        key = P.KEY_DIK["back"]
        lines = [f"{i} mouse_move {round(dx * (i + 1) / n) - round(dx * i / n)} "
                 f"{round(dy * (i + 1) / n) - round(dy * i / n)}" for i in range(n)]
        lines += [f"0 key_down 0x{key:02X}", f"{PACES - 2} key_up 0x{key:02X}"] if back else []
        return P.TurnFile(self.session.seq, n + 2, False, lines)
