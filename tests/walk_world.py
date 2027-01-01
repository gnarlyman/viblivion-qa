"""A flat little world with walls, doors, a path network and people, for the real walkers of skills.py.

Her size and speed are the game's (22 wide, 5.7 units a frame). Collision and the crosshair are roughly right:
use it for what a walk decides, not for exact distances. Built for the third review of AI-368."""

import math
from types import SimpleNamespace

from vibqa.play import navgrid, passage, reach, skills
from vibqa.play import protocol as P

WIDE, SPEED = 22.0, 5.7
OFF = (90.0, 40.0)  # nothing stands at 0, 0: the walkers take that for a missing position
KEYS = {code: name for name, code in P.KEY_DIK.items()}


def at(x, y, z=0.0):
    return [x + OFF[0], y + OFF[1], z]


def _side(u, v, w):
    return (v[0] - u[0]) * (w[1] - u[1]) - (v[1] - u[1]) * (w[0] - u[0])


def cross(p, q, a, b):
    return _side(p, q, a) * _side(p, q, b) < 0 and _side(a, b, p) * _side(a, b, q) < 0


def _pushed(p, a, b):
    """Where a wall leaves her when she walks into it, or None."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy)))
    x, y = a[0] + t * dx, a[1] + t * dy
    gap = math.hypot(p[0] - x, p[1] - y)
    return [x + (p[0] - x) / gap * WIDE, y + (p[1] - y) / gap * WIDE] if 1e-6 < gap < WIDE else None


def network(*lines):
    """Path network from lines of points, joined where they share one."""
    pts, adj, index = [], [], {}
    for line in lines:
        before = None
        for spot in line:
            i = index.setdefault(tuple(spot), len(pts))
            if i == len(pts):
                pts.append(tuple(at(*spot)))
                adj.append([])
            if before is not None:
                adj[i].append(before)
                adj[before].append(i)
            before = i
    return navgrid.NavGrid(pts=pts, adj=adj, z_tol=100.0)


def door(ref, a, b, **more):
    return dict(ref=ref, a=at(*a), b=at(*b), state=3, **more)


class World:
    walks = SPEED  # without the Run key. Whoever needs the true pace sets it

    def __init__(self, *, walls=(), doors=(), refs=(), grid=None, interior=True, traps=None):
        self.new_game, self.seq, self.frame, self.hp = True, 0, 1000, 200.0
        self.walls = [(at(*a), at(*b)) for a, b in walls]
        self.doors, self.refs = {d["ref"]: d for d in doors}, list(refs)
        self.nav = SimpleNamespace(for_cell=lambda cell: grid) if interior and grid else grid
        self.interior, self.pos, self.yaw, self.pitch = interior, at(0, 0), 0.0, 0.0
        self.names_index = SimpleNamespace(load_doors=set(), door_approach={}, lock_keys={}, door_rot={})
        self.world = SimpleNamespace(
            door_destination=lambda ref: "" if ref in self.doors else None, place=lambda cell: cell,
            hazards=traps, restoratives=None, worldspace=lambda cell: "0000003C")
        self.navigation = passage.Navigation()
        self.gate_known, self.gate_toggles, self.stuck_targets, self.stuck_where = {}, {}, {}, {}
        self.goal = self.failed_walk = None
        self.body = dict(in_water=0, swimming=0, underwater=0, weapon_out=0)
        self.each = lambda world: None  # called after every frame
        self.load = {}  # carry_weight and carry_capacity
        self.cur = self.obs(0)

    def solid(self):
        return self.walls + [(d["a"], d["b"]) for d in self.doors.values() if d["state"] == 3]

    def target(self):
        """What the crosshair rests on within reach: (distance, ref, form type)."""
        far = (self.pos[0] + math.sin(self.yaw) * 150, self.pos[1] + math.cos(self.yaw) * 150)
        hits = [(math.dist(self.pos[:2], [(p + q) / 2 for p, q in zip(d["a"][:2], d["b"][:2], strict=True)]),
                 d["ref"], 24) for d in self.doors.values()
                if d["state"] == 3 and cross(self.pos, far, d["a"], d["b"])]
        for r in self.refs:
            gap = math.dist(self.pos[:2], r["pos"][:2])
            aside = abs(P.bearing_deg(self.pos, math.degrees(self.yaw), r["pos"]))
            if (gap <= 180 and aside < 12 + math.degrees(math.atan2(30, max(gap, 1)))
                    and abs(r["pos"][2] - self.pos[2]) < 150
                    and not any(cross(self.pos, r["pos"], a, b) for a, b in self.solid())):
                hits.append((gap, r["ref"], r["ft"]))
        return min(hits, default=None)

    def obs(self, frames):
        hit = self.target()
        nearby = [{"base": "0x000000B1", **r, "ref": "0x" + r["ref"], "pos": list(r["pos"])}
                  for r in self.refs]
        for d in self.doors.values():
            a, b = d["a"], d["b"]
            nearby.append(dict(
                ref="0x" + d["ref"], base="0x000000D1", ft=24, open_state=d["state"],
                pos=list(d.get("pos", a)),
                mid=[(a[0] + b[0]) / 2, (a[1] + b[1]) / 2, 60.0], rad=max(60.0, math.dist(a, b) * 0.75)))
        locked = hit and hit[2] == 24 and self.doors.get(hit[1], {}).get("locked")
        obs = dict(
            mode=1, fade_lock=0, cell_id="0x1", cflags=int(self.interior), pos=list(self.pos), hp=self.hp,
            rot=[self.pitch, self.yaw % (2 * math.pi)], world_frame=self.frame, frames_run=frames,
            stop_reason="completed", nearby=nearby, nearby_ok=True, body=dict(self.body), hud_since=[],
            possessions={"max_hp": 200.0, "items": [], "items_complete": True, **self.load},
            delivered={"key_down": 1},
            hud=["Very Hard"] if locked else [],
            target=dict(ref="0x" + hit[1], form_type=hit[2]) if hit else None)
        reach.observe(self, obs)
        return obs

    def step(self, tf, kind):
        self.seq += 1
        before, events, keys, ran = self.cur, {}, set(), 0
        for line in tf.lines or ():
            frame, what, *rest = line.split()
            events.setdefault(int(frame), []).append((what, rest))
        aimed = (self.target() or (0, None))[1]
        for frame in range(tf.frames):
            for what, rest in events.get(frame, ()):
                if what == "mouse_move":
                    self.yaw += int(rest[0]) / P.COUNTS_PER_RAD
                    self.pitch += int(rest[1]) / P.COUNTS_PER_RAD
                elif what == "key_up":
                    keys.discard(KEYS.get(int(rest[0], 16)))
                elif what == "key_down":
                    keys.add(key := KEYS.get(int(rest[0], 16)))
                    if key == "jump":
                        self.jump()
                    if key == "activate" and (hit := self.target()) and hit[2] == 24:
                        self.use(self.doors[hit[1]])
            on, side = ("forward" in keys) - ("back" in keys), ("right" in keys) - ("left" in keys)
            if on or side:
                n = math.hypot(on, side) / (SPEED if "run" in keys else self.walks)
                self.move((math.sin(self.yaw) * on + math.cos(self.yaw) * side) / n,
                          (math.cos(self.yaw) * on - math.sin(self.yaw) * side) / n)
            self.frame, ran = self.frame + 1, ran + 1
            for d in self.doors.values():
                if self.frame >= d.get("opens", math.inf):
                    d.update(state=1, opens=math.inf)
                if self.frame >= d.get("shuts", math.inf):
                    d.update(state=3, shuts=math.inf)
            self.fall()
            self.each(self)
            if tf.stop_on_target and (self.target() or (0, None))[1] != aimed:
                break
        self.cur = self.obs(ran)
        skills.note_gate_toggle(self, before, self.cur, "\n".join(tf.lines or ()))
        return self.cur

    def jump(self):
        pass

    def fall(self):
        pass

    def use(self, d):
        if d.get("locked"):
            return
        d["uses"] = d.get("uses", 0) + 1
        if d["state"] != 3:
            d["state"] = 3
            return
        d.update(state=2, opens=self.frame + 60)
        if d["uses"] == 1 and d.get("falls_shut"):
            d["shuts"] = self.frame + d["falls_shut"]

    def move(self, dx, dy):
        p = [self.pos[0] + dx, self.pos[1] + dy]
        for _ in range(3):
            for a, b in self.solid():
                p = _pushed(p, a, b) or p
        if not any(cross(self.pos, p, a, b) for a, b in self.solid()):
            self.pos[:2] = p


class Rocks(World):
    """The same with ups and downs: `surfaces` (`solid.Surfaces`) are the ground. She steps up 31, walks up 47
    degrees, jumps 90 high and 255 wide, and falls."""

    def __init__(self, surfaces, pos, **more):
        super().__init__(**more)
        self.surfaces, self.pos, self.rising = surfaces, [float(v) for v in pos], None
        self.cur = self.obs(0)

    def _under(self, x, y):
        """What carries her there, and whether she can stand on it. None when something is in the way."""
        s, spot = self.surfaces, self.surfaces.column(x, y)
        if spot is None:
            return None
        c = spot[0] * s.n + spot[1]
        there = [float(h) for h in s.all[s.first[c]:s.first[c + 1]]]
        z = self.pos[2]
        if any(z + 31.0 < h < z + 104.0 for h in there):
            return None
        low = max((h for h in there if h <= z + 31.0), default=-math.inf)
        return low, any(abs(h - low) < 0.5 for h in s.floors.get(c, ()))

    def move(self, dx, dy):
        for step in ((dx, dy), (dx, 0.0), (0.0, dy)):
            x, y = self.pos[0] + step[0], self.pos[1] + step[1]
            to = self._under(x, y)
            if to is None or not to[1] and to[0] > self.pos[2]:
                continue
            self.pos[:2] = x, y
            if to[0] > self.pos[2] or self.rising is None and self.pos[2] - to[0] <= 31.0:
                self.pos[2], self.rising = to[0], None
            return

    def jump(self):
        if self.rising is None:
            self.rising = 8.0

    def fall(self):
        under = self._under(*self.pos[:2])
        low = under[0] if under else self.pos[2]
        if self.rising is None:
            if self.pos[2] - low <= 31.0:
                self.pos[2] = low
                return
            self.rising = 0.0
        self.pos[2] += self.rising
        self.rising -= 0.356
        if self.rising < 0 and self.pos[2] <= low:
            self.pos[2], self.rising = low, None
