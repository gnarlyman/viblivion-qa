"""A run past enemies is over when one of them keeps up with her and would kill her before she is there.

batch1_neutral_034 ran on to the next town with a mountain lion at its heels. It bit twelve times, 20 health
each, from 223 to nothing in fourteen seconds, and was never struck back. It had 160 health, less than she had
when the third bite landed (AI-801). Of 116 such runs in 170 sessions three were like that, and none of the
three got to where it was going."""

from __future__ import annotations

import math
from typing import Any

from vibqa.play import immunity, prospects
from vibqa.play import protocol as P

HEELS = 250.0  # somebody this near when it hurts has struck her
BITES, LATELY = 3, 10 * P.SHIM_FPS  # so many by the same one in this time, and it keeps up with her
AHEAD = 20 * P.SHIM_FPS  # nobody can tell what a chase costs later than this
BITE = 5.0  # health: less is no blow
KEPT = 60 * P.SHIM_FPS  # how long she remembers that running from this one did not help
SLOWEST = 1.5  # units a frame: she has to count as moving at all
HINT = ("It keeps up with you and strikes you as you run: you would be dead before you got there. Turn round "
        "and fight it: attack it.")


def beatable(session: Any, obs: dict[str, Any], row: dict[str, Any]) -> bool:
    """Turning round is only better when it can be brought down, and before she is. batch1_good_030 ran from
    one with 258 health when it had 80 itself, and got to the door."""
    seconds = prospects.takes(session, row["base"], float(row["hp"]))
    return (seconds is not None and not prospects._stood(session, obs, row["base"], float(row["hp"]))
            and not immunity.hopeless(session, row["base"])
            and prospects.pace(session)[1] * seconds <= obs["hp"] + prospects._healing(session, obs))


class Heels:
    """Who has struck her on this run: (enemy, frame, health lost, where she was)."""

    def __init__(self, hp: Any) -> None:
        self.hp, self.bites = hp, []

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
            self.bites = [b for b in self.bites if b[0] == near["ref"] and 0 <= now - b[1] <= LATELY]
            self.bites.append((near["ref"], now, before - hp, list(pos)))
            if len(self.bites) >= BITES:
                first, took = self.bites[0], max(1, now - self.bites[0][1])
                session._at_her_heels = {
                    "ref": near["ref"], "frame": now, "rate": sum(b[2] for b in self.bites[1:]) / took,
                    "speed": max(SLOWEST, math.dist(first[3][:2], pos[:2]) / took)}
        return chaser(session, far, obs)


def chaser(session: Any, far: float = math.inf, obs: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """The enemy that ran her down a moment ago, still about, when a run of `far` would be her death."""
    kept, obs = getattr(session, "_at_her_heels", None), obs or getattr(session, "cur", None) or {}
    now, hp = obs.get("world_frame"), obs.get("hp")
    if not kept or not isinstance(now, int) or not isinstance(hp, (int, float)) or not (
            0 <= now - kept["frame"] <= KEPT):
        return None
    row = prospects._foes(obs).get(kept["ref"])
    if row is None or kept["rate"] * min(far / kept["speed"], AHEAD) < hp or not beatable(session, obs, row):
        return None
    return row


def annotate(session: Any, visible: dict[str, Any]) -> None:
    if row := chaser(session):
        name = session.name_of(row["ref"], row["base"]) if hasattr(session, "name_of") else None
        visible["at_your_heels"] = (
            f"{name or 'An enemy'} {row['ref']} keeps up with you and strikes you as you run. A long run "
            f"would be your death. It has {row['hp']:.0f} health: turn round and fight it")
