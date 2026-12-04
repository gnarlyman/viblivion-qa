"""Game state telemetry parsing and cross-engine semantic diffing."""

from __future__ import annotations

import json
import math
import re
import struct
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(slots=True)
class StateSample:
    frame: int
    world_frame: int | None
    mode: int
    cell_id: str
    cflags: int
    pos: tuple[float, float, float]
    rot: tuple[float, float]
    menus: list[str] = field(default_factory=list)
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class FaceCheck:
    frame: int
    form_id: int
    ok: int
    dist: float
    yaw: float


def _hex_dword_to_float(hex_str: str) -> float:
    raw = int(hex_str, 16) & 0xFFFFFFFF
    val = struct.unpack("<f", struct.pack("<I", raw))[0]
    return float(val) if math.isfinite(val) else 0.0


def parse_retail_state_log(path: Path) -> list[StateSample]:
    """Parse oblivion-host style ST lines from retail stand-in state.log."""
    samples: list[StateSample] = []
    if not path.is_file():
        return samples

    world_start: int | None = None
    kv_re = re.compile(r"(\w+)=([^\s]+)")
    for line in path.read_text(encoding="latin-1", errors="replace").splitlines():
        if not line.startswith("ST "):
            continue
        fields = dict(kv_re.findall(line))
        if "frame" not in fields:
            continue
        frame = int(fields["frame"])
        mode = int(fields.get("mode", "0"))
        cell_id = fields.get("cellid", "00000000").upper().zfill(8)
        cflags = int(fields.get("cflags", "0"), 16)
        pitch = _hex_dword_to_float(fields.get("f24", "0"))
        yaw = _hex_dword_to_float(fields.get("f28", "0"))
        px = _hex_dword_to_float(fields.get("f2c", "0"))
        py = _hex_dword_to_float(fields.get("f30", "0"))
        pz = _hex_dword_to_float(fields.get("f34", "0"))

        in_world = mode == 1 and int(cell_id, 16) != 0
        if in_world and world_start is None:
            world_start = frame
        world_frame = (frame - world_start) if world_start is not None else None

        samples.append(
            StateSample(
                frame=frame,
                world_frame=world_frame,
                mode=mode,
                cell_id=cell_id,
                cflags=cflags,
                pos=(px, py, pz),
                rot=(pitch, yaw),
            )
        )
    return samples


def parse_retail_input_log(path: Path) -> list[FaceCheck]:
    """Parse FACE lines from stand-in dinput8 input.log."""
    if not path.is_file():
        return []
    checks: dict[int, dict[str, int]] = {}
    for line in path.read_text(encoding="latin-1", errors="replace").splitlines():
        if not line.startswith("FACE "):
            continue
        kv = dict(re.findall(r"(\w+)=([^\s]+)", line))
        if "frame" not in kv:
            continue
        fr = int(kv["frame"])
        entry = checks.setdefault(fr, {"frame": fr, "ok": 0, "id": 0, "dist_milli": 0, "yaw_milli": 0})
        for key in ("ok", "id", "dist_milli", "yaw_milli"):
            if key in kv:
                entry[key] = int(kv[key])
    return [
        FaceCheck(
            frame=v["frame"],
            form_id=v["id"],
            ok=v["ok"],
            dist=v["dist_milli"] / 1000.0,
            yaw=v["yaw_milli"] / 1000.0,
        )
        for v in sorted(checks.values(), key=lambda x: x["frame"])
    ]


def parse_viblivion_state_jsonl(path: Path) -> list[StateSample]:
    """Parse structured state.jsonl emitted by viblivion QA telemetry (Phase 2)."""
    samples: list[StateSample] = []
    if not path.is_file():
        return samples
    world_start: int | None = None
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        s = line.strip()
        if not s:
            continue
        obj = json.loads(s)
        frame = int(obj["frame"])
        mode = int(obj.get("mode", 0))
        cell_id = str(obj.get("cell_id", "00000000")).upper().removeprefix("0X").zfill(8)
        if mode == 1 and int(cell_id, 16) != 0 and world_start is None:
            world_start = frame
        wf = obj.get("world_frame")
        if wf is None and world_start is not None:
            wf = frame - world_start
        pos = tuple(float(v) for v in obj.get("pos", (0.0, 0.0, 0.0)))
        rot = tuple(float(v) for v in obj.get("rot", (0.0, 0.0)))
        samples.append(
            StateSample(
                frame=frame,
                world_frame=int(wf) if wf is not None else None,
                mode=mode,
                cell_id=cell_id,
                cflags=int(obj.get("cflags", 0)),
                pos=(pos[0], pos[1], pos[2]),
                rot=(rot[0], rot[1]),
                menus=[str(m) for m in obj.get("menus", [])],
                extra=dict(obj.get("extra", {})),
            )
        )
    return samples


def _angle_diff(a: float, b: float) -> float:
    d = (a - b + math.pi) % (2.0 * math.pi) - math.pi
    return abs(d)


def compare_state_tracks(
    ref_samples: list[StateSample],
    cand_samples: list[StateSample],
    *,
    pos_eps: float = 1.0,
    angle_eps: float = 0.02,
) -> dict[str, Any]:
    """Compare two StateSample tracks aligned by world_frame (falling back to frame)."""
    if not ref_samples or not cand_samples:
        return {
            "comparable": False,
            "reason": "missing_samples",
            "ref_count": len(ref_samples),
            "cand_count": len(cand_samples),
            "metrics": {},
            "findings": [],
        }

    use_world = any(s.world_frame is not None for s in ref_samples) and any(
        s.world_frame is not None for s in cand_samples
    )
    key_fn = (lambda s: s.world_frame) if use_world else (lambda s: s.frame)

    ref_map = {key_fn(s): s for s in ref_samples if key_fn(s) is not None}
    cand_map = {key_fn(s): s for s in cand_samples if key_fn(s) is not None}
    shared_keys = sorted(set(ref_map) & set(cand_map))

    ref_world_entry = next((s.frame for s in ref_samples if s.world_frame == 0), None)
    cand_world_entry = next((s.frame for s in cand_samples if s.world_frame == 0), None)

    cell_mismatches = 0
    mode_mismatches = 0
    max_pos_drift = 0.0
    max_yaw_drift = 0.0
    max_pitch_drift = 0.0
    first_cell_mismatch: int | None = None
    first_pos_drift_frame: int | None = None

    for k in shared_keys:
        r = ref_map[k]
        c = cand_map[k]
        if r.cell_id != c.cell_id:
            cell_mismatches += 1
            if first_cell_mismatch is None:
                first_cell_mismatch = int(k)
        if r.mode != c.mode:
            mode_mismatches += 1
        dx = r.pos[0] - c.pos[0]
        dy = r.pos[1] - c.pos[1]
        dz = r.pos[2] - c.pos[2]
        dist = math.sqrt(dx * dx + dy * dy + dz * dz)
        if dist > max_pos_drift:
            max_pos_drift = dist
        if dist > pos_eps and first_pos_drift_frame is None:
            first_pos_drift_frame = int(k)
        max_pitch_drift = max(max_pitch_drift, _angle_diff(r.rot[0], c.rot[0]))
        max_yaw_drift = max(max_yaw_drift, _angle_diff(r.rot[1], c.rot[1]))

    findings: list[dict[str, Any]] = []
    if cell_mismatches > 0:
        findings.append(
            {
                "layer": "state",
                "metric": "cell_mismatch_count",
                "region_key": f"first_{first_cell_mismatch}",
                "value": float(cell_mismatches),
                "threshold": 0.0,
            }
        )
    if mode_mismatches > 0:
        findings.append(
            {
                "layer": "state",
                "metric": "mode_mismatch_count",
                "region_key": "global",
                "value": float(mode_mismatches),
                "threshold": 0.0,
            }
        )
    if max_pos_drift > pos_eps:
        findings.append(
            {
                "layer": "state",
                "metric": "max_pos_drift",
                "region_key": "global",
                "value": round(max_pos_drift, 4),
                "threshold": pos_eps,
            }
        )
    if max_yaw_drift > angle_eps:
        findings.append(
            {
                "layer": "state",
                "metric": "max_yaw_drift",
                "region_key": "global",
                "value": round(max_yaw_drift, 5),
                "threshold": angle_eps,
            }
        )

    return {
        "comparable": len(shared_keys) > 0,
        "aligned_by": "world_frame" if use_world else "frame",
        "shared_samples": len(shared_keys),
        "ref_world_entry": ref_world_entry,
        "cand_world_entry": cand_world_entry,
        "metrics": {
            "cell_mismatches": cell_mismatches,
            "mode_mismatches": mode_mismatches,
            "max_pos_drift": round(max_pos_drift, 4),
            "max_yaw_drift": round(max_yaw_drift, 5),
            "max_pitch_drift": round(max_pitch_drift, 5),
            "first_cell_mismatch": first_cell_mismatch,
            "first_pos_drift_frame": first_pos_drift_frame,
        },
        "findings": findings,
    }
