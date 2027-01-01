"""A run past enemies is over when one of them keeps up with her and would kill her before she is there.

batch1_neutral_034 ran on to the next town with a mountain lion at its heels. It bit twelve times, 20 health
each, from 223 to nothing in fourteen seconds, and was never struck back. It had 160 health, less than she had
when the third bite landed (AI-801). Of 116 such runs in 170 sessions three were like that, and none of the
three got to where it was going.

A slow chase kills as well. batch1_knight_048 set out for a chapel 150,000 units off with a Clannfear behind
it. Between two groups of bites it was free for 24 seconds, so each count began anew, and it ran on from 328
health to 140 (AI-824). So the whole run is weighed too. In 394 recorded runs that ends that one at 184, three
others that got nowhere, and none that got there."""

from __future__ import annotations

import math
from collections import deque
from typing import Any

from vibqa.play import immunity, prospects
from vibqa.play import protocol as P
from vibqa.play.state.memory import world_memory

PACK, AROUND = 3, 600.0  # so many this near are a pack
HEELS = 250.0  # somebody this near when it hurts has struck her
BITES, LATELY = 3, 10 * P.SHIM_FPS  # so many by the same one in this time, and it keeps up with her
AHEAD = 20 * P.SHIM_FPS  # nobody can tell what a chase costs later than this, by the last few bites
MANY, PAUSE = 4, 30 * P.SHIM_FPS  # so many with no longer rest between them tell it for the whole way
BITE = 5.0  # health: less is no blow
KEPT = 60 * P.SHIM_FPS  # how long she remembers that running from this one did not help
SLOWEST = 1.5  # units a frame: she has to count as moving at all
HELD, SLOW = 4 * P.SHIM_FPS, 1.0  # a run that covers less than so many units a frame in this time is none
COSTS = 0.1  # share of full health that this time has cost her
TELLS = 2  # times that she is stopped for the same enemy
HEMMED = ("You are not getting away: they are all around you, and running only costs health. Fight the "
          "weakest of them, drink a potion, or take a door beside you that they did not come through.")
HINT = ("It keeps up with you and strikes you as you run: you would be dead before you got there. Turn round "
        "and fight it: attack it.")


def beatable(session: Any, obs: dict[str, Any], row: dict[str, Any]) -> bool:
    """Turning round is only better when it can be brought down, and before she is. batch1_good_030 ran from
    one with 258 health when it had 80 itself, and got to the door."""
    seconds = prospects.takes(session, row["base"], float(row["hp"]))
    return (seconds is not None and not prospects._stood(session, obs, row["base"], float(row["hp"]))
            and not immunity.hopeless(session, row["base"])
            and prospects.pace(session)[1] * prospects.weight(row["base"]) * seconds
            <= obs["hp"] + prospects._healing(session, obs))


class Heels:
    """Who has struck her on this run: (enemy, frame, health lost, where she was)."""

    def __init__(self, hp: Any) -> None:
        self.hp, self.bites = hp, []  # all by the same one, with no long rest between two of them
        self.track: deque[tuple[int, list[float], float]] = deque()

    def hemmed(self, session: Any, obs: dict[str, Any]) -> dict[str, Any] | None:
        """The nearest of those who hold her where she is. batch1_knight_043 ran for Bruma with three on her:
        64 units in eleven seconds, and from 174 health to 12 (AI-819)."""
        hp, now, pos = obs.get("hp"), obs.get("world_frame"), obs.get("pos")
        full = (obs.get("possessions") or {}).get("max_hp")
        if not isinstance(now, int) or not pos or not all(isinstance(v, (int, float)) for v in (hp, full)):
            return None
        near = min((r for r in prospects._foes(obs).values() if r["dist"] <= HEELS),
                   key=lambda r: r["dist"], default=None)
        if near is None or self.track and not 0 <= now - self.track[-1][0] <= HELD:
            self.track.clear()
        if near is None:
            return None
        self.track.append((now, list(pos), hp))
        while len(self.track) > 1 and now - self.track[1][0] >= HELD:
            self.track.popleft()
        then, there, had = self.track[0]
        if now - then < HELD or math.dist(there[:2], pos[:2]) >= SLOW * (now - then) or (
                had - hp < COSTS * full):
            return None
        world_memory(session).hemmed_in = now
        return near

    def feel(self, session: Any, obs: dict[str, Any], far: float) -> dict[str, Any] | None:
        """Asked at every step, with `far` still to go. The enemy to turn round to, if it has come to that."""
        hp, now, pos, before = obs.get("hp"), obs.get("world_frame"), obs.get("pos"), self.hp
        self.hp = hp
        if not isinstance(hp, (int, float)) or not isinstance(before, (int, float)) or not pos or not (
                isinstance(now, int)):
            return None
        near = min((r for r in prospects._foes(obs).values() if r["dist"] <= HEELS),
                   key=lambda r: r["dist"], default=None)
        if before - hp >= BITE and near is not None:
            if self.bites and (self.bites[-1][0] != near["ref"] or not 0 <= now - self.bites[-1][1] <= PAUSE):
                self.bites = []
            self.bites.append((near["ref"], now, before - hp, list(pos)))
            for bites, least, ahead in (([b for b in self.bites if now - b[1] <= LATELY], BITES, AHEAD),
                                        (self.bites, MANY, math.inf)):
                if len(bites) >= least:
                    took = max(1, now - bites[0][1])
                    world_memory(session).at_her_heels[ahead] = {
                        "ref": near["ref"], "frame": now, "rate": sum(b[2] for b in bites[1:]) / took,
                        "speed": max(SLOWEST, math.dist(bites[0][3][:2], pos[:2]) / took)}
        for kept in world_memory(session).at_her_heels.values():
            kept["far"] = far
        return chaser(session, far, obs)


def chaser(session: Any, far: float | None = None,
           obs: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """The enemy that ran her down a moment ago, still about, when a run of `far` would be her death. Without
    a distance it is what was left of the run on which it did."""
    obs = obs or getattr(session, "cur", None) or {}
    now, hp = obs.get("world_frame"), obs.get("hp")
    if not isinstance(now, int) or not isinstance(hp, (int, float)):
        return None
    for ahead, kept in world_memory(session).at_her_heels.items():
        way = kept.get("far", math.inf) if far is None else far
        if not 0 <= now - kept["frame"] <= KEPT or kept["rate"] * min(way / kept["speed"], ahead) < hp:
            continue
        row = prospects._foes(obs).get(kept["ref"])
        if row is not None and beatable(session, obs, row):
            return row
    return None


def keeps_her_here(session: Any) -> dict[str, Any] | None:
    """The enemy beside her to fight before a long way, because the game refuses the map for it. Only one she
    can beat, and not again and again: a fight with one that nobody gets at ends by itself."""
    obs, told = getattr(session, "cur", None) or {}, world_memory(session).kept_off_map
    foe = min(prospects._foes(obs).values(), key=lambda r: r["dist"], default=None)
    if foe is None or told.get(foe["ref"], 0) >= TELLS or not isinstance(obs.get("hp"), (int, float)):
        return None
    if not beatable(session, obs, foe) or prospects.too_much(session):
        return None
    told[foe["ref"]] = told.get(foe["ref"], 0) + 1
    return foe


def hemmed_in(session: Any) -> bool:
    """A run past them has just failed, and somebody is still beside her."""
    then, obs = world_memory(session).hemmed_in, getattr(session, "cur", None) or {}
    now = obs.get("world_frame")
    return isinstance(then, int) and isinstance(now, int) and 0 <= now - then <= KEPT and any(
        r["dist"] <= HEELS for r in prospects._foes(obs).values())


def no_run(session: Any) -> bool:
    """Whether to run past them now would be her death, or no run at all."""
    return hemmed_in(session) or bool(chaser(session))


def runs_to(session: Any, ref: str | None) -> bool:
    """Whether the way to this door is a run, asked for or not: in a pack a walk ends at each of them.
    batch1_knight_088 set out seven times for a door 470 units off, was stopped each time after a few steps,
    and died there. Of 151 recorded walks in a pack 38% got there, of 42 runs 71% (AI-873)."""
    from vibqa.play import skills

    obs = getattr(session, "cur", None) or {}
    door = skills._find(obs, ref) if ref and obs.get("pos") else None
    return bool(door) and door["type"] == "DOOR" and not no_run(session) and sum(
        r["dist"] < AROUND for r in prospects._foes(obs).values()) >= PACK


def annotate(session: Any, visible: dict[str, Any]) -> None:
    if row := chaser(session):
        name = session.name_of(row["ref"], row["base"]) if hasattr(session, "name_of") else None
        visible["at_your_heels"] = (
            f"{name or 'An enemy'} {row['ref']} keeps up with you and strikes you as you run. A long run "
            f"would be your death. It has {row['hp']:.0f} health: turn round and fight it")
