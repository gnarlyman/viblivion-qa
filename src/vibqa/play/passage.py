"""Local passage evidence for the current walk. A delivered key cannot prove a door opened."""

from __future__ import annotations

import math
from typing import Any

from vibqa.play import protocol as P

Row = dict[str, Any]


def local(session: Any, ref: str) -> bool:
    """An explicit unlinked door record is required. Unknown references may teleport."""
    destination = getattr(getattr(session, "world", None), "door_destination", None)
    return bool(destination and destination(ref) == "")


def activate(before: Row, after: Row, source: str) -> Row:
    """Record only the HUD delta of this input, never remembered speech or an old prompt."""
    ref = P.fmt_id(P.parse_hex_id(before["target"]["ref"]))
    delivered = bool((after.get("delivered") or {}).get("key_down"))
    event = dict(
        ref=ref, source=source, delivered=delivered, outcome="attempted" if delivered else "no_input"
    )
    notices = [s.strip() for s in after.get("hud_since") or [] if isinstance(s, str) and s.strip()]
    if notices:
        event["notices"] = [s[:120] for s in notices[-2:]]
    if delivered and any(
        phrase in line.casefold()
        for line in notices
        for phrase in ("is sealed", "is barred", "requires a key", "needs a key")
    ):
        event["outcome"] = "refused"
    return event


def realign(before: Row, after: Row, aim: list[float]) -> list[list[float]] | None:
    """Move clear of a swinging door's free end before returning to the approach line."""
    origin, landed = before.get("pos"), after.get("pos")
    if (
        not origin or not landed or after.get("mode") != 1
        or before.get("cell_id") != after.get("cell_id")
        or abs(landed[2] - origin[2]) > 60
    ):
        return None
    length = math.dist(origin[:2], aim[:2])
    if length < 1:
        return None
    dx, dy = (aim[0] - origin[0]) / length, (aim[1] - origin[1]) / length
    x, y = landed[0] - origin[0], landed[1] - origin[1]
    if x * dx + y * dy > 10 or abs(x * dy - y * dx) < 60 or math.hypot(x, y) > 180:
        return None
    return [
        [landed[0] - 100 * dx, landed[1] - 100 * dy, landed[2]],
        [origin[0] - 145 * dx, origin[1] - 145 * dy, origin[2]],
    ]


class Navigation:
    """One chosen departure and one recent interaction, bounded independently of map size."""

    def __init__(self) -> None:
        self.destination: Row | None = None
        self.gate: Row | None = None
        self.position: list[float] = []
        self.direction: tuple[float, float] = (0, 0)
        self.seq = 0

    def select(self, session: Any, ref: str | None) -> None:
        destination = getattr(getattr(session, "world", None), "door_destination", None)
        if ref and destination and (cell := destination(ref)):
            if not self.destination or self.destination["ref"] != ref:
                self.gate = None
            name = session.world.place(cell) or cell
            self.destination = {"ref": ref, "leads_to": name}

    def record(self, event: Row, before: Row, seq: int, aim: list[float] | None = None) -> None:
        self.gate = dict(event)
        self.seq = seq
        self.position = before["pos"][:]
        yaw = P.yaw_deg_of(before) or 0.0
        if aim and math.dist(aim[:2], self.position[:2]) > 5:
            yaw = P.bearing_deg(self.position, 0, aim)
        self.direction = math.sin(math.radians(yaw)), math.cos(math.radians(yaw))

    def update(self, obs: Row, seq: int) -> None:
        """Report forward displacement from contact. Avoid claiming passage on retreat or strafing."""
        if not self.gate:
            return
        pos, hp = obs.get("pos"), obs.get("hp")
        if (
            seq - self.seq > 100
            or obs.get("mode") != 1
            or str(obs.get("stop_reason")).startswith("invalid_sample")
            or not isinstance(hp, (int, float))
            or not math.isfinite(hp)
            or hp <= 0
            or not isinstance(pos, (list, tuple))
            or len(pos) != 3
            or not all(isinstance(n, (int, float)) and math.isfinite(n) for n in pos)
        ):
            self.gate = None
            return
        dx, dy = pos[0] - self.position[0], pos[1] - self.position[1]
        forward = dx * self.direction[0] + dy * self.direction[1]
        if abs(pos[2] - self.position[2]) > 160 or forward < -150:
            self.gate = None
        elif self.gate["outcome"] == "attempted" and forward >= 160 and forward > math.hypot(dx, dy) * 0.65:
            self.gate = {**self.gate, "outcome": "advanced", "forward": round(forward)}
        elif math.hypot(dx, dy) > 350:
            self.gate = None

    def view(self, obs: Row, seq: int) -> Row:
        self.update(obs, seq)
        info = {}
        if self.destination:
            info["last_exit_selected"] = self.destination.copy()
        if self.gate:
            info["local_gate"] = self.gate.copy()
        return info
