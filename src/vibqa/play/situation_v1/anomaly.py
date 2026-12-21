"""Prediction-Residual QA Bug Oracle for Situation Model v1.

Because `viblivion-qa` tests a 64-bit engine port, a smarter agent that silently routes around
engine defects would hide bugs. Before adapting, `AnomalyOracle` compares each observed transition
against physical & combat bounds and logs high-confidence violations to `anomalies.jsonl`.
Anomalous samples are also quarantined from updating learned enemy priors.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any

from vibqa.play import protocol as P
from vibqa.play.situation_v1.belief import SituationState

MAX_PLAUSIBLE_WALK_UPS = 900.0  # generous upper bound including sprints/knockback
MAX_SINGLE_STEP_FALL_Z = 350.0  # sudden vertical drop without swimming
MIN_FALL_SPEED_UPS = 480.0  # downhill walking stays well below ~200 u/s; airborne drop >= 480 u/s


@dataclass(slots=True)
class AnomalyRecord:
    """One flagged prediction violation for QA triage."""

    revision: int
    sim_frame: int
    cell_id: str
    kind: str  # teleport_or_clip | impossible_damage | fall_through | unreachable_hit
    severity: str  # high | medium
    detail: str
    evidence: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class AnomalyOracle:
    """Detects high-confidence physical/combat prediction violations between consecutive states."""

    def check(
        self,
        prev_state: SituationState | None,
        curr_state: SituationState,
        last_action: dict[str, Any] | None = None,
    ) -> list[AnomalyRecord]:
        if prev_state is None or curr_state.discontinuity is not None or curr_state.dt_frames <= 0:
            return []
        if prev_state.player.mode != "game" or curr_state.player.mode != "game":
            return []

        dt_s = curr_state.dt_frames / float(P.SHIM_FPS)
        anomalies: list[AnomalyRecord] = []

        # 1. Implausible horizontal teleport / collision clip within the same cell
        dx = curr_state.player.pos[0] - prev_state.player.pos[0]
        dy = curr_state.player.pos[1] - prev_state.player.pos[1]
        dz = curr_state.player.pos[2] - prev_state.player.pos[2]
        horiz_speed = math.hypot(dx, dy) / dt_s
        if horiz_speed > MAX_PLAUSIBLE_WALK_UPS and (last_action or {}).get("type") != "snap_pathgrid":
            anomalies.append(
                AnomalyRecord(
                    revision=curr_state.revision,
                    sim_frame=curr_state.sim_frame,
                    cell_id=curr_state.cell_id,
                    kind="teleport_or_clip",
                    severity="high",
                    detail=f"Horizontal displacement speed {horiz_speed:.0f} u/s exceeds plausible bound",
                    evidence={
                        "dt_frames": curr_state.dt_frames,
                        "prev_pos": list(prev_state.player.pos),
                        "curr_pos": list(curr_state.player.pos),
                        "action": last_action,
                    },
                )
            )

        # 2. Sudden high-speed vertical drop (possible floor fall-through or extreme knockback)
        fall_speed = (-dz) / dt_s
        if (
            dz < -MAX_SINGLE_STEP_FALL_Z
            and fall_speed >= MIN_FALL_SPEED_UPS
            and not curr_state.player.swimming
        ):
            anomalies.append(
                AnomalyRecord(
                    revision=curr_state.revision,
                    sim_frame=curr_state.sim_frame,
                    cell_id=curr_state.cell_id,
                    kind="fall_through",
                    severity="high",
                    detail=(f"Sudden vertical drop of {abs(dz):.1f}u in {dt_s:.2f}s ({fall_speed:.0f} u/s)"),
                    evidence={
                        "dz": round(dz, 1),
                        "dt_s": round(dt_s, 2),
                        "fall_speed_ups": round(fall_speed, 1),
                        "hp_before": prev_state.player.hp,
                        "hp_after": curr_state.player.hp,
                    },
                )
            )

        # 3. Massive unattributed damage when no hostile or hazard is plausibly in range
        hp_loss = prev_state.player.hp - curr_state.player.hp
        if hp_loss >= 25.0 and not curr_state.live_hostiles() and abs(dz) < 120.0:
            anomalies.append(
                AnomalyRecord(
                    revision=curr_state.revision,
                    sim_frame=curr_state.sim_frame,
                    cell_id=curr_state.cell_id,
                    kind="impossible_damage",
                    severity="medium",
                    detail=f"Lost {hp_loss:.1f} HP in {dt_s:.2f}s with no live hostiles and no fall",
                    evidence={
                        "hp_before": prev_state.player.hp,
                        "hp_after": curr_state.player.hp,
                        "dt_s": round(dt_s, 2),
                    },
                )
            )

        return anomalies
