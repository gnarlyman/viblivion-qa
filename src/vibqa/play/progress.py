"""Bounded evidence for retries. A model's explanation is never a progress signal."""

from __future__ import annotations

import math
from collections import Counter, deque
from typing import Any


class Progress:
    """Observe short cycles at the same objective, allowing real dialogue and combat to progress."""

    def __init__(self) -> None:
        self.recent: deque[dict[str, Any]] = deque(maxlen=12)
        self.alert: str | None = None
        self.stalled = False

    def observe(self, rec: dict[str, Any]) -> None:
        view = rec["model_obs_after"]
        action = rec["action"]
        menu = view.get("menu") or {}
        step = (view.get("walkthrough") or {}).get("step")
        position = view.get("pos")
        result = (view.get("last") or {}).get("result") or {}
        attempt = {
            "turn": rec.get("model_turn"),
            "frame": rec["frame"],
            "action": action,
            "step": step,
            "cell": view.get("cell"),
            "pos": position,
            "hp": view.get("hp"),
            "outcome": result.get("outcome") or view["stop_reason"],
            "target": view.get("target"),
            "blocked_by": result.get("blocked_by"),
            "text": (view.get("heard") or menu.get("text") or view.get("hud") or [])[-1:],
            "menu": menu.get("kind"),
        }
        self.alert = None
        self.stalled = False
        if self.recent:
            previous = self.recent[-1]
            if any(previous[k] != attempt[k] for k in ("step", "cell")):
                self.recent.clear()
        self.recent.append(attempt)

        # Look for an action repeated against the same state. Don't mistake new speech, damage
        # dealt, successive loot rows, or actual movement through an area for a failed retry.
        def key(row: dict[str, Any]) -> tuple:
            a = row["action"]
            return (
                a["type"],
                a.get("ref"),
                a.get("dir"),
                a.get("query"),
                a.get("topic"),
                a.get("page"),
                a.get("key"),
                a.get("option"),
                row["outcome"],
                row["menu"],
                tuple(row["text"]),
                row["hp"],
                (row["target"] or {}).get("ref"),
            )

        # A scene may also stall while the driver alternates among several actions or targets.
        # Require unchanged position, actor locations, health, no new speech and no active menu.
        attempt["actors"] = [
            (o["ref"], o["dead"], o.get("dist"), o.get("health_pct"))
            for o in view.get("nearby", [])
            if "dead" in o
        ]
        window = list(self.recent)[-10:]
        if (
            len(window) >= 6
            and position
            and all(
                r["pos"]
                and math.dist(position, r["pos"]) < 10
                and not r["menu"]
                and not r["text"]
                and r["hp"] == attempt["hp"]
                and r.get("actors") == attempt["actors"]
                for r in window
            )
        ):
            self.alert = "No movement, new speech or actor changes. Try a different approach."
            self.stalled = len(window) == 10
            return
        if len(self.recent) < 4:
            return
        attempts = Counter(key(row) for row in self.recent)
        repeated = attempts[key(attempt)]
        if (
            repeated < 3
            or not position
            or any(not r["pos"] or math.dist(position, r["pos"]) > 240 for r in self.recent)
        ):
            return
        if action["type"] == "attack" and attempt["outcome"] != "stuck":
            return
        if action["type"] in ("drop", "menu_select") and attempt["outcome"] == "clicked":
            return
        self.alert = f"Same action and result {repeated} times in this area. Change approach."
        self.stalled = repeated >= 5 and len(self.recent) >= 8

    def failure(self, reason: str, objective: dict[str, Any] | None) -> dict[str, Any]:
        return {
            "reason": reason,
            "objective": objective,
            "evidence": [{k: v for k, v in row.items() if k != "actors"} for row in list(self.recent)[-4:]],
            "next_attempt": (
                "Prepare and heal before this encounter. Change the approach or equipment."
                if reason == "dead"
                else "Try a different target, path or interaction and verify the result."
            ),
        }
