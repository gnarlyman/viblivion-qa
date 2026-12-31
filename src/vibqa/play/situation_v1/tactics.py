"""Tactical Spatial Field: named doorway, cover, exit, and high-ground spots.

Upgrades `navguide.py` cover candidates + nearby doors into 2–4 named tactical affordances
(`P1`, `P2`, ...) with testable traversability and LOS hypotheses that update when observed
motion or damage contradicts them.
"""

from __future__ import annotations

import math
from typing import Any

from vibqa.play.situation_v1.belief import (
    DEAD_END,
    FOE_FIRST,
    OUTSIDE,
    Belief,
    SituationState,
    TacticalSpot,
)

PLAYER_RUN_UPS = 220.0


class TacticalField:
    """Maintains named tactical spots and revises edge/cover hypotheses from observed outcomes."""

    def __init__(self) -> None:
        # Persist failed edge / cover evidence within the current cell & save lineage
        self._edge_penalties: dict[str, float] = {}
        self._los_failures: set[str] = set()
        self._cell_id: str = ""

    def reset_for_cell(self, cell_id: str) -> None:
        if cell_id != self._cell_id:
            self._edge_penalties.clear()
            self._los_failures.clear()
            self._cell_id = cell_id

    def record_failed_motion(self, spot_key: str) -> None:
        """Downgrade traversability confidence after observed blocked motion toward a spot."""
        self._edge_penalties[spot_key] = min(0.85, self._edge_penalties.get(spot_key, 0.0) + 0.4)

    def record_los_violation(self, spot_key: str) -> None:
        """Record that ranged damage landed at a spot previously thought to break LOS."""
        self._los_failures.add(spot_key)

    def build_spots(
        self,
        state: SituationState,
        model_obs: dict[str, Any],
        *,
        limit: int = 4,
    ) -> list[TacticalSpot]:
        self.reset_for_cell(state.cell_id)
        if state.player.mode != "game":
            return []

        spots: list[TacticalSpot] = []
        hostiles = state.live_hostiles()
        now = state.sim_frame

        # 1. Cover candidates already computed by navguide.annotate()
        for idx, cand in enumerate(model_obs.get("cover_candidates") or []):
            key = f"cover:{idx}"
            dist = float(cand.get("route_distance") or cand.get("dist") or 200.0)
            bearing = float(cand.get("bearing_deg") or 0.0)
            dz = float(cand.get("dz") or 0.0)
            pos = tuple(float(v) for v in (cand.get("point") or state.player.pos)[:3])
            penalty = self._edge_penalties.get(key, 0.0)
            trav_conf = max(0.1, 0.85 - penalty)
            los_ok = key not in self._los_failures
            outside_heal = bool(cand.get("outside_heal_danger_range"))
            score = (1.2 if outside_heal else 0.7) * trav_conf + (0.4 if los_ok else -0.3) - dist / 2500.0
            spots.append(
                TacticalSpot(
                    spot_id="",
                    kind="cover",
                    label=f"cover route ({round(dist)}u, bearing {round(bearing)}°)",
                    pos=pos,
                    cover_index=idx,
                    dist=dist,
                    bearing_deg=bearing,
                    dz=dz,
                    travel_s=dist / PLAYER_RUN_UPS,
                    max_simultaneous_attackers=1 if los_ok else max(1, len(hostiles)),
                    traversable=Belief(trav_conf >= 0.4, trav_conf, "inferred", now, 900),
                    los_broken=Belief(los_ok, 0.7 if los_ok else 0.2, "inferred", now, 900),
                    outside_heal_range=outside_heal,
                    ledge_risk=0.1 if abs(dz) < 100 else 0.4,
                    score=score,
                )
            )

        # 2. Nearby doors / exits (chokepoints + escape routes)
        for row in model_obs.get("nearby") or []:
            # No refuge (AI-800), and none that she cannot open (AI-873).
            if row.get("type") != "DOOR" or row.get("into_oblivion") or row.get("locked"):
                continue
            ref = str(row.get("ref") or "")
            if not ref:
                continue
            dist = float(row.get("dist") or 0.0)
            bearing = float(row.get("bearing_deg") or 0.0)
            dz = float(row.get("dz") or 0.0)
            if dist > 1600.0 or abs(dz) > 260.0:
                continue
            key = f"door:{ref}"
            penalty = self._edge_penalties.get(key, 0.0)
            trav_conf = max(0.1, 0.85 - penalty)
            name = str(row.get("name") or "Door")
            is_exit = "door to" in name.casefold()
            back_prev = bool(row.get("back_to_previous"))
            # Of three doors the list told only the names. With one she could not kill behind her, emma_lab_6
            # took the ladder to the captain's cabin and not the hole in the hull, and died there (AI-785).
            leads = ""
            if model_obs.get("current_area") == "interior":
                outside = row.get("destination_area") in ("open world", "separate exterior")
                leads = OUTSIDE if outside else DEAD_END if row.get("dead_end") else ""
            # Of 97 walks to a door that an enemy was nearer to, 41 did not get there, and all that cost much
            # were among them. Of 126 others 20 did not. To go back where she came from went best of all.
            foe_first = any(h.dist < 2 * dist * math.cos(math.radians(h.bearing_deg - bearing))
                            for h in hostiles)
            score = (
                (1.35 if is_exit else 0.95) * trav_conf
                + {OUTSIDE: 0.6, DEAD_END: -0.6}.get(leads, 0.0)
                - (0.5 if foe_first else 0.0)
                - dist / 2000.0
            )
            ang = math.radians(state.player.yaw_deg + bearing)
            approx_pos = (
                state.player.pos[0] + dist * math.sin(ang),
                state.player.pos[1] + dist * math.cos(ang),
                state.player.pos[2] + dz,
            )
            suffix = (" [back to previous]" if back_prev else "") + (f" [{leads}]" if leads else "") + (
                f" [{FOE_FIRST}]" if foe_first else "")
            spots.append(
                TacticalSpot(
                    spot_id="",
                    kind="exit" if (is_exit and not back_prev) else "doorway",
                    label=f"{name}{suffix} ({round(dist)}u, {round(bearing)}°)",
                    pos=approx_pos,
                    ref_id=ref,
                    dist=dist,
                    bearing_deg=bearing,
                    dz=dz,
                    travel_s=dist / PLAYER_RUN_UPS,
                    max_simultaneous_attackers=1,  # doorway funnel hypothesis
                    traversable=Belief(trav_conf >= 0.4, trav_conf, "inferred", now, 900),
                    los_broken=Belief(not foe_first, 0.65, "inferred", now, 900),
                    outside_heal_range=is_exit and not back_prev,
                    ledge_risk=0.05,
                    score=score,
                    leads=leads,
                    foe_first=foe_first,
                )
            )

        spots.sort(key=lambda s: s.score, reverse=True)
        selected = spots[:limit]
        for i, spot in enumerate(selected, 1):
            spot.spot_id = f"P{i}"
        return selected
