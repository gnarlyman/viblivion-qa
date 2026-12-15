"""Bounded evidence for retries. A model's explanation is never a progress signal."""

from __future__ import annotations

import math
from collections import Counter, deque
from typing import Any


class Progress:
    """Observe short cycles at the same objective, allowing real dialogue and combat to progress."""

    def __init__(self) -> None:
        self.opened: deque[tuple[str, str]] = deque(maxlen=24)
        self.recent: deque[dict[str, Any]] = deque(maxlen=12)
        self._scene: deque[dict[str, Any]] = deque(maxlen=24)
        self.alert: str | None = None
        self.stalled = False

    def annotate_searches(self, view: dict[str, Any]) -> None:
        """Count actual openings, without claiming all items were seen or taken."""
        if not self.opened or not view.get("cell"):
            return
        for row in [view.get("target"), *view.get("nearby", []), *view.get("survey", [])]:
            if not row or row.get("static") or row.get("dead") is False:
                continue
            if visits := self.opened.count((view["cell"], row.get("ref"))):
                row["opened_before"] = visits

    def _repeated_instruction(self, view: dict, attempt: dict) -> bool:
        """Tiny bumps against scenery and the same line of speech are not progress."""
        actors = {a[0]: a[1:] for a in attempt["actors"]}
        pos = attempt["pos"]
        if (
            not actors
            or not pos
            or attempt["menu"]
            or view.get("mode") != "game"
            or any(o.get("hostile") and not o.get("dead") for o in view.get("nearby", []))
            or any(a[1] is None for a in actors.values())
        ):
            self._scene.clear()
            return False
        lines = view.get("heard") or []
        self._scene.append(
            dict(
                pos=pos,
                hp=attempt["hp"],
                actors=actors,
                lines=lines,
                move=attempt["action"]["type"] in ("move", "retreat", "go_to", "travel"),
            )
        )
        for n in (24, 12):
            if len(self._scene) < n:
                continue
            rows = list(self._scene)[-n:]
            if (
                sum(bool(r["lines"]) for r in rows) < n // 4
                or len({line for r in rows for line in r["lines"]}) != 1
                or not any(r["move"] for r in rows)
            ):
                continue
            if all(
                r["hp"] == attempt["hp"]
                and math.dist(r["pos"], pos) < 48
                and r["actors"].keys() == actors.keys()
                and all(
                    dead == actors[k][0] and health == actors[k][2] and abs(dist - actors[k][1]) < 48
                    for k, (dead, dist, health) in r["actors"].items()
                )
                for r in rows
            ):
                self.alert = (
                    "The same line keeps repeating and no one has moved far. "
                    "Try to sidestep any obstruction before moving again."
                )
                self.stalled = n == 24
                return True
        return False

    def observe(self, rec: dict[str, Any]) -> None:
        view = rec["model_obs_after"]
        action = rec["action"]
        menu = view.get("menu") or {}
        if action["type"] == "activate" and menu.get("kind") == "container":
            before = rec.get("model_obs") or {}
            target = before.get("target") or {}
            if before.get("cell") and target.get("ref"):
                self.opened.append((before["cell"], target["ref"]))
        step = (view.get("walkthrough") or {}).get("step")
        position = view.get("pos")
        result = (view.get("last") or {}).get("result") or {}
        route_ref = action.get("ref") if action["type"] == "go_to" else None
        if action["type"] == "travel":
            # The selected option can have a different index after moving.
            for hit in (rec.get("model_obs") or {}).get("survey", []):
                if hit["i"] == action["option"] and not hit.get("static"):
                    route_ref = hit.get("ref")
                    break
        attempt = {
            **({"route_ref": route_ref} if route_ref else {}),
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
                self._scene.clear()
        self.recent.append(attempt)

        # A long walk can oscillate between two distant points. Count only consecutive
        # timeouts to the same live destination, with repeated endpoints and unchanged HP.
        if route_ref and position and attempt["outcome"] == "timeout":
            route = []
            for row in reversed(self.recent):
                if (
                    row.get("route_ref") != route_ref
                    or row["outcome"] != "timeout"
                    or row["hp"] != attempt["hp"]
                    or not row["pos"]
                ):
                    break
                if len(route) >= 2 and math.dist(row["pos"], route[len(route) % 2]) >= 240:
                    break
                route.append(row["pos"])
            if len(route) >= 4 and math.dist(route[0], route[1]) > 240:
                self.alert = (
                    f"Repeated route to {route_ref} returns to the same two places. "
                    "Check the destination. Survey exit for onward doors or try a different approach."
                )
                self.stalled = len(route) >= 8
                return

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
        if self._repeated_instruction(view, attempt):
            return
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
                if reason in ("dead", "load_menu")
                else self.alert or "Try a different target, path or interaction and verify the result."
            ),
        }
