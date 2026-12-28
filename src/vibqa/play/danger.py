"""Advisory for injuries observed while the game is still advancing."""

from __future__ import annotations

import math
from typing import Any

from vibqa.play import breath
from vibqa.play.protocol import SHIM_FPS, is_interior, nearby_raw
from vibqa.play.v3 import quest_notice, quest_popup

_HISTORY_ROWS = 64
_DAMAGE_WINDOW = 8 * SHIM_FPS
_QUIET_INTERVAL = 4 * SHIM_FPS
_FALL_INTO_LIQUID_DEPTH = 48.0
FALL_SPEED = 500.0  # units per second downward: airborne (running downhill stays well under this)


class EncounterMemory:
    """Retain recent sightings when opponents disappear across a door or leave the loaded area."""

    def __init__(self) -> None:
        self._contacts: dict[str, dict] = {}
        self._age = 0

    def remember(self, turn: dict) -> None:
        self._age += 1
        if self._age > 48:
            self._contacts.clear()
        before = turn.get("model_obs") or {}
        after = turn.get("model_obs_after") or {}
        # A new objective can supersede an old encounter. Live hostiles still
        # appear normally and can begin another record on the next observation.
        if quest_popup(turn.get("after") or {}) or any(
            quest_notice(line) for line in after.get("heard") or [] if isinstance(line, str)
        ):
            self._contacts.clear()
            return
        door = before.get("target") or {}
        departure = (
            (turn.get("action") or {}).get("type") == "activate" and door.get("type") == "DOOR"
            and before.get("cell") and after.get("cell") and before["cell"] != after["cell"]
        )
        for view, raw in ((before, turn.get("before")), (after, turn.get("after"))):
            if view.get("mode") != "game" or not raw:
                continue
            shown = {r.get("ref"): r for r in view.get("nearby", [])}
            for actor in nearby_raw(raw):
                ref = actor["ref"]
                if actor["type"] not in ("NPC_", "CREA") or actor["dead"] not in (0, 1):
                    continue
                prior = self._contacts.get(ref)
                if actor["dead"]:
                    if prior:
                        self._contacts[ref] = {**prior, "dead": True}
                    continue
                if actor["hostile"] == 0:
                    self._contacts.pop(ref, None)
                    continue
                if (
                    actor["hostile"] != 1 or not within_reach(raw, actor, 1500)
                    or not (shown.get(ref) or prior)
                ):
                    continue
                name = (shown.get(ref) or prior).get("name")
                if not name:
                    continue
                self._age = 0
                if not prior and all(r["dead"] for r in self._contacts.values()):
                    self._contacts.clear()
                sighting = dict(name=name, dead=False, place=view.get("place") or view.get("current_area"))
                if departure and view is before:
                    sighting["near_exit"] = door.get("name")
                self._contacts[ref] = sighting
                if len(self._contacts) > 8:
                    self._contacts.pop(next(iter(self._contacts)))

    def missing(self, obs: dict) -> dict | None:
        """No actionable references. A missing actor may have moved or died off screen."""
        if not self._contacts:
            return None
        live = {actor["ref"]: actor for actor in nearby_raw(obs)}
        if any(
            a["hostile"] == 1 and a["dead"] == 0 and within_reach(obs, a, 1500) for a in live.values()
        ):
            return None
        missing = [row for ref, row in self._contacts.items() if not row["dead"] and ref not in live]
        if missing:
            return {
                "last_seen_hostile": missing[:3],
                "seen_dead": sum(1 for row in self._contacts.values() if row["dead"]),
                "check": "Earlier sightings only. Current location and life state unknown. Survey again.",
            }
        return None


def _space(obs: dict) -> str:
    """The room, or the open land as one place."""
    return str(obs.get("cell_id")) if is_interior(obs) else "outside"


class Pursuit:
    """A pursuer can load several seconds after we pass through an interior door."""

    def __init__(self) -> None:
        self.refs: set[str] = set()
        self.behind: list[dict[str, Any]] = []  # the same ones as they stood when she went through
        self.start = 0
        self.left: dict[str, str] = {}  # enemy -> the place she left it in
        self.followers: set[str] = set()  # those seen in another place than that

    def crossed(self, before: dict, after: dict, radius: float) -> None:
        frame = after.get("world_frame")
        if (
            type(frame) is not int
            or before.get("cell_id") == after.get("cell_id")
            or not (is_interior(before) or is_interior(after))
            or before.get("mode") != 1
            or not before.get("pos")
        ):
            self.refs.clear()
            return
        self.behind = sorted((
            actor for actor in nearby_raw(before)
            if actor.get("hostile") == 1
            and actor.get("dead") == 0
            and math.dist(before["pos"], actor["pos"]) <= radius
        ), key=lambda actor: actor["dist"])
        self.refs = {actor["ref"] for actor in self.behind}
        self.left.update(dict.fromkeys(self.refs, _space(before)))
        self.start = frame

    def followed(self, obs: dict, ref: str | None) -> bool:
        """Whether this one has come through a door after her. In the recorded careers a door shook off 62% of
        those who had not, and 14% of the others: batch1_knight_087 went through the same two doors eleven
        times with the same two Spider Daedra behind (AI-873)."""
        if ref and self.left.get(ref, here := _space(obs)) != here:
            self.followers.add(ref)
        return ref in self.followers

    def pending(self, obs: dict) -> bool:
        if not self.refs:
            return False
        frame = obs.get("world_frame")
        if type(frame) is not int or not 0 <= frame - self.start < _QUIET_INTERVAL:
            self.refs.clear()
            return False
        # Confirmed deaths end this uncertainty. A live hostile remains
        # subject to the normal proximity check even after the grace period.
        self.refs.difference_update(a["ref"] for a in nearby_raw(obs) if a.get("dead") == 1)
        return bool(self.refs)

    def to_come(self, obs: dict) -> list[dict[str, Any]]:
        """Those who were behind her at the door and are not here yet."""
        here = {a["ref"] for a in nearby_raw(obs)}
        return [a for a in self.behind if a["ref"] in self.refs - here] if self.pending(obs) else []


def _number(value: Any) -> float | None:
    if type(value) in (int, float) and math.isfinite(value):
        return float(value)
    return None


def _hp(sample: dict[str, Any]) -> float | None:
    value = _number(sample.get("hp"))
    return value if value is not None and value >= 0 else None


def _height(sample: dict[str, Any]) -> float | None:
    pos = sample.get("pos")
    return _number(pos[2]) if isinstance(pos, (list, tuple)) and len(pos) >= 3 else None


def travel_hazard(start: dict, obs: dict) -> str | None:
    """Check observations immediately before and after one physical travel step."""
    if start.get("mode") != 1 or obs.get("mode") != 1:
        return None
    cell = start.get("cell_id")
    if not cell or cell != obs.get("cell_id"):
        return None

    hp_before, hp_after = _hp(start), _number(obs.get("hp"))
    if hp_before is not None and hp_before > 0 and hp_after is not None and not breath.drowning(obs):
        loss = hp_before - hp_after
        if loss >= 5 or loss >= max(1, hp_before * 0.25):
            return "hp_drop"

    # Falling: dropping faster than anyone can run down a slope. Haiku v17bj (AI-287) walked off two
    # drops during one travel, 440 then 1,600 units (up to 223 units in a 10-frame step), and lost
    # 131 of 144 HP. Walking steps on that hillside dropped at most 19 units.
    # A drop into water is left to the liquid checks below.
    before, after = start.get("body"), obs.get("body")
    if not isinstance(before, dict) or not isinstance(after, dict):
        return None
    first, last = start.get("world_frame"), obs.get("world_frame")
    height_before, height_after = _height(start), _height(obs)
    if (
        after.get("in_water") == 0 and after.get("swimming") == 0
        and type(first) is int and type(last) is int and 0 < last - first <= SHIM_FPS
        and height_before is not None and height_after is not None
        and (height_before - height_after) / ((last - first) / SHIM_FPS) >= FALL_SPEED
    ):
        return "fell"
    # Contact with the liquid can precede the first swimming sample by a step.
    if not (
        before.get("swimming") == 0
        and before.get("in_water") in (0, 1)
        and after.get("in_water") == after.get("swimming") == 1
    ):
        return None
    first, last = start.get("world_frame"), obs.get("world_frame")
    if type(first) is not int or type(last) is not int or not 0 < last - first <= SHIM_FPS:
        return None
    height_before, height_after = _height(start), _height(obs)
    if height_before is not None and height_after is not None:
        if height_before - height_after >= _FALL_INTO_LIQUID_DEPTH:
            return "entered_liquid"
    return None


def within_reach(obs: dict, actor: dict, radius: float) -> bool:
    """Interior floors can overlap in XY. Keep the outdoor proximity check unchanged."""
    if is_interior(obs):
        return math.dist(obs["pos"], actor["pos"]) <= radius
    return actor["dist"] <= radius


def assess(obs: dict, turns: list[dict]) -> dict:
    """Describe nearby danger and recent observed HP losses without restricting actions."""
    from vibqa.play.skills import HOSTILE_NEAR

    # The inventory pauses the same fight. The shim still samples actors there.
    sampled = obs.get("mode") == 1 or (obs.get("mode") == 2 and obs.get("nearby_ok"))
    actors = nearby_raw(obs) if sampled else []
    live_hostiles = [actor for actor in actors if actor.get("hostile") == 1 and not actor.get("dead")]
    nearby_hostile = any(within_reach(obs, actor, HOSTILE_NEAR) for actor in live_hostiles)
    # Raw refs use a consistent representation across physical samples from one attempt.
    dead_refs = (
        {actor["ref"] for actor in obs.get("nearby", []) if actor.get("dead") and actor.get("ref")}
        if actors and not live_hostiles
        else set()
    )
    current_hp = _hp(obs)
    cell = obs.get("cell_id")
    frame = obs.get("world_frame")
    elapsed = 0
    losses = 0
    damage = 0.0
    latest_loss = None
    if sampled and type(frame) is int and cell and current_hp is not None:
        for row in reversed(turns[-_HISTORY_ROWS:]):
            if type(row.get("seq")) is not int:
                continue  # model wrappers include intervals already covered by their physical steps
            before, after = row.get("before"), row.get("after")
            if not isinstance(before, dict) or not isinstance(after, dict):
                break
            start = before.get("world_frame")
            finish = after.get("world_frame")
            if (
                type(start) is not int
                or finish != frame
                or start >= frame
                or before.get("cell_id") != cell
                or after.get("cell_id") != cell
                or before.get("mode") not in (1, 2)
                or after.get("mode") not in (1, 2)
            ):
                break
            hp_before, hp_after = _hp(before), _hp(after)
            if hp_before is None or hp_after is None or hp_after != current_hp:
                break
            if dead_refs:
                then_hostile = {
                    actor.get("ref")
                    for actor in before.get("nearby", [])
                    if actor.get("hostile") == 1 and not actor.get("dead")
                }
                if then_hostile and then_hostile <= dead_refs:
                    break  # the observed attackers are now dead
            loss = hp_before - hp_after
            if loss >= 0.5:
                if latest_loss is None:
                    latest_loss = elapsed
                damage += loss
                losses += 1
            if before.get("mode") == after.get("mode") == 1:
                elapsed += frame - start
            if elapsed >= _DAMAGE_WINDOW:
                break
            frame, current_hp = start, hp_before

    taking_damage = (
        latest_loss is not None
        and latest_loss < _QUIET_INTERVAL
        and (damage >= 5.0 or (losses >= 2 and damage >= 4.0))
    )
    in_danger = nearby_hostile or taking_damage
    return {
        "in_danger": in_danger,
        "priority": "get safe and heal if needed" if in_danger else "heal before advancing",
        "recent_damage_hp": round(damage, 1),
    }


ENGAGE_RANGE = 2000.0
RANGED_DIST = 600.0  # a foe this far that still hurts you is shooting (AI-306)


def engagement(visible: dict) -> dict | None:
    """Advise fighting a lone foe instead of backing away inside its range (AI-251 v8 died that way)."""
    foes = [
        a for a in visible.get("nearby") or ()
        if a.get("hostile") and not a.get("dead") and isinstance(a.get("dist"), (int, float))
        and a["dist"] <= ENGAGE_RANGE
    ]
    hp, top = visible.get("hp"), visible.get("max_hp") or visible.get("observed_hp_peak")
    if not foes or not isinstance(hp, (int, float)) or not isinstance(top, (int, float)) or top <= 0:
        return None
    foes.sort(key=lambda a: a["dist"])
    first = foes[0]
    out = {"hostiles": len(foes), "nearest": {k: first.get(k) for k in ("ref", "name", "dist", "health_pct")}}
    if hp / top < 0.5 and first["dist"] >= RANGED_DIST:
        # AI-306: Haiku v17ce healed in the open 10+ times at 11-22 HP while a Bandit Bowman ~1000
        # units away hit it for about as much as each heal returned.
        out["advice"] = (
            f"Low HP, and the nearest hostile is {first['dist']:.0f} units away: if you still lose HP, it is "
            "shooting. Healing in its sight loses as fast as it gains. First break its line of sight: go "
            "indoors, or behind a building, rock or hill (evade lists cover), or get well out of range. "
            "Then heal."
        )
    elif hp / top < 0.5:
        out["advice"] = (
            "Low HP with a hostile near. Heal if a cast can land, otherwise leave along the way you "
            "came, toward safety, not deeper into unknown ground."
        )
    elif len(foes) == 1:
        out["advice"] = (
            "One hostile. Backing away from a caster or archer keeps you in its range while it hits "
            "you, and a long retreat can pull in its allies. If your class fights, attack it with its "
            "ref (guarded style if it hits hard) and heal after the kill."
        )
    else:
        out["advice"] = (
            "Several hostiles. Do not fight them together: back away along the way you came so the "
            "nearest follows alone, then attack it. Leave if more keep coming."
        )
    return out
