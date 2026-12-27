"""Packages self-contained QA Incident Bundles (`incidents/inc_<NNN>_<kind>/`) and standalone repros.

Every captured crash, freeze, infinite loading hang, physics OOB glitch, console script error,
or sustained visual anomaly produces:
  - `incident.json`: structured metadata, build git SHA, faulting RVA, cell/pos/door FormIDs
  - `clip_60s.mp4`: last 60 seconds of 480p/360p H.264 gameplay right up to the failure
  - `incident_frame.jpg`: last rendered frame at detection time
  - `pre_incident.ess`: nearest clean `.ess` save from the rolling 5-slot ring
  - `repro_inputs.txt`: exact 60 Hz virtual controller delta slice since `pre_incident.ess`
  - `standalone_repro.md`: copy-paste standalone `Oblivion64.exe` reproduction steps (no harness required)
"""

from __future__ import annotations

import json
import os
import shutil
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from vibqa.rt_play.flight_recorder import FlightRecorder, RollingCheckpoint
from vibqa.rt_play.shm_bridge import FastTelemetry


@dataclass(slots=True)
class IncidentRecord:
    incident_id: str
    kind: str
    severity: str
    fatal: bool
    folder: Path
    summary: str
    metadata: dict[str, Any]


class IncidentPackager:
    """Thread-safe builder for `<session_dir>/incidents/inc_<NNN>_<kind>/` bundles."""

    def __init__(
        self,
        recorder: FlightRecorder,
        *,
        build_info: dict[str, Any],
        cell_name_fn: Any = None,
    ) -> None:
        self.recorder = recorder
        self.build_info = dict(build_info)
        self.cell_name_fn = cell_name_fn
        self.incidents_root = recorder.session_dir / "incidents"
        self.incidents_root.mkdir(parents=True, exist_ok=True)
        self._seq = 0
        self.records: list[IncidentRecord] = []

    def package(
        self,
        *,
        kind: str,
        severity: str,
        summary: str,
        fast: FastTelemetry | None,
        fatal: bool = False,
        dump_path: Path | None = None,
        crash_at: str = "",
        exit_code: int | None = None,
        extra: dict[str, Any] | None = None,
    ) -> IncidentRecord:
        self._seq += 1
        safe_kind = "".join(c if c.isalnum() or c == "_" else "_" for c in kind.lower()).strip("_")
        inc_id = f"inc_{self._seq:03d}_{safe_kind}"
        folder = self.incidents_root / inc_id
        folder.mkdir(parents=True, exist_ok=True)

        # 1. Flush last 60s MP4 video clip + latest JPEG still
        clip_path = folder / "clip_60s.mp4"
        has_clip = self.recorder.export_clip_mp4(clip_path, max_seconds=60.0)
        still_path = folder / "incident_frame.jpg"
        has_still = False
        if jpg := self.recorder.latest_jpeg():
            try:
                still_path.write_bytes(jpg)
                has_still = True
            except OSError:
                pass

        # 2. Pin nearest rolling .ess checkpoint + 60 Hz input delta slice
        ckpt = self.recorder.newest_checkpoint()
        pinned_ess: Path | None = None
        input_slice_path: Path | None = None
        if ckpt is not None and ckpt.path.is_file():
            pinned_ess = folder / "pre_incident.ess"
            try:
                shutil.copy2(ckpt.path, pinned_ess)
            except OSError:
                pinned_ess = None
            slice_txt = self.recorder.extract_input_slice(ckpt.input_log_offset)
            if slice_txt:
                input_slice_path = folder / "repro_inputs.txt"
                try:
                    input_slice_path.write_text(slice_txt, encoding="utf-8")
                except OSError:
                    input_slice_path = None

        # 3. Link or record crash/freeze dump so `vibqa crashes` discovers fatal dumps too
        recorded_dump = ""
        if dump_path is not None and dump_path.is_file():
            recorded_dump = str(dump_path)
            (folder / "dump_where.txt").write_text(f"{dump_path}\n", encoding="utf-8")
            crash_dir = self.recorder.session_dir / "crash"
            crash_dir.mkdir(parents=True, exist_ok=True)
            (crash_dir / "where.txt").write_text(f"{dump_path}\n", encoding="utf-8")

        cell_hex = f"0x{fast.cell_id:08X}" if fast and fast.cell_id else "0x00000000"
        cell_label = ""
        if self.cell_name_fn is not None and fast and fast.cell_id:
            try:
                cell_label = str(self.cell_name_fn(cell_hex) or "")
            except Exception:
                cell_label = ""

        pos = [round(v, 2) for v in fast.pos] if fast else [0.0, 0.0, 0.0]
        rot = [round(v, 4) for v in fast.rot] if fast else [0.0, 0.0]
        wf = int(fast.world_frame) if fast else 0

        meta: dict[str, Any] = {
            "incident_id": inc_id,
            "at": datetime.now(UTC).isoformat(),
            "session_id": self.recorder.session_id,
            "domain_classification": "Game Issue (Automated Soak Candidate)",
            "kind": kind,
            "severity": severity,
            "fatal": fatal,
            "summary": summary,
            "build": {
                "id": self.build_info.get("id"),
                "label": self.build_info.get("label"),
                "git_sha": self.build_info.get("git_sha"),
                "exe_path": str(self.build_info.get("exe_path") or ""),
            },
            "world_frame": wf,
            "cell_id": cell_hex,
            "cell_name": cell_label,
            "pos": pos,
            "rot_rad": rot,
            "mode": fast.mode if fast else None,
            "top_menu": fast.top_menu if fast else None,
            "fade_lock": fast.fade_lock if fast else None,
            "target_ref": f"0x{fast.target_ref:08X}" if (fast and fast.target_ref) else None,
            "exit_code": f"0x{exit_code & 0xFFFFFFFF:08X}" if exit_code is not None else None,
            "crash_at": crash_at,
            "dump_path": recorded_dump or None,
            "artifacts": {
                "clip_60s_mp4": str(clip_path) if has_clip else None,
                "incident_frame_jpg": str(still_path) if has_still else None,
                "pre_incident_ess": str(pinned_ess) if pinned_ess else None,
                "repro_inputs_txt": str(input_slice_path) if input_slice_path else None,
            },
            "checkpoint": ckpt.to_dict() if ckpt else None,
            "details": extra or {},
        }
        (folder / "incident.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")

        repro_md = self._build_standalone_repro_md(
            inc_id=inc_id,
            kind=kind,
            summary=summary,
            meta=meta,
            pinned_ess=pinned_ess,
            ckpt=ckpt,
        )
        (folder / "standalone_repro.md").write_text(repro_md, encoding="utf-8")

        self.recorder.note_incident()
        rec = IncidentRecord(
            incident_id=inc_id,
            kind=kind,
            severity=severity,
            fatal=fatal,
            folder=folder,
            summary=summary,
            metadata=meta,
        )
        self.records.append(rec)
        self._publish_to_ops_store(rec)
        return rec

    def _publish_to_ops_store(self, rec: IncidentRecord) -> None:
        """Forward packaged incidents into the `ops.sqlite` noise gate when running inside a QA workspace."""
        try:
            ops_env = os.environ.get("VIBQA_OPS_DB")
            default_ops = self.recorder.session_dir.parents[1] / "db" / "ops.sqlite"
            ops_path = Path(ops_env) if ops_env else default_ops
            if not ops_env and not ops_path.is_file():
                return
            from vibqa.ops.store import OpsStore

            meta = rec.metadata
            dk_tail = meta.get("crash_at") or f"{rec.kind}:{meta.get('cell_id') or ''}"
            build_id = (meta.get("build") or {}).get("id")
            OpsStore(ops_path).record_raw_incident(
                source="watchdog",
                kind=rec.kind,
                summary=rec.summary,
                dedupe_key=f"watchdog:{dk_tail}",
                session_id=str(meta.get("session_id") or ""),
                build_id=int(build_id) if isinstance(build_id, int) else None,
                severity=rec.severity,
                evidence_path=str(rec.folder),
                meta={"incident_id": rec.incident_id, "fatal": rec.fatal, "crash_at": meta.get("crash_at")},
            )
        except Exception:
            pass

    def _build_standalone_repro_md(
        self,
        *,
        inc_id: str,
        kind: str,
        summary: str,
        meta: dict[str, Any],
        pinned_ess: Path | None,
        ckpt: RollingCheckpoint | None,
    ) -> str:
        exe = meta["build"].get("exe_path") or "Oblivion64.exe"
        cell_hex = meta["cell_id"]
        cell_name = meta["cell_name"]
        pos = meta["pos"]
        rot = meta["rot_rad"]
        import math

        pitch_deg = round(math.degrees(rot[0]), 1)
        yaw_deg = round(math.degrees(rot[1]) % 360.0, 1)
        target_ref = meta.get("target_ref")
        place_desc = f"{cell_name} (`{cell_hex}`)" if cell_name else f"cell `{cell_hex}`"

        lines = [
            f"# Incident `{inc_id}` — `{kind}`",
            "",
            f"- **Summary:** {summary}",
            f"- **Classification:** {meta['domain_classification']}",
            f"- **Build:** `#{meta['build'].get('id')}` (`{meta['build'].get('git_sha') or 'unknown'}`)",
            f"- **Location:** {place_desc} at `({pos[0]}, {pos[1]}, {pos[2]})`",
        ]
        if meta.get("crash_at"):
            lines.append(f"- **Faulting Offset:** `{meta['crash_at']}` (exit `{meta.get('exit_code')}`)")
        if meta.get("dump_path"):
            lines.append(f'- **Dump:** `{meta["dump_path"]}` (`cdb -z "{meta["dump_path"]}" -c "~*k;q"`)')

        lines.extend(
            [
                "",
                "## Standalone `Oblivion64.exe` Reproduction (No QA Harness Required)",
                "",
            ]
        )
        if pinned_ess is not None and ckpt is not None:
            dt_s = round(max(0, meta["world_frame"] - ckpt.world_frame) / 60.0, 1)
            lines.extend(
                [
                    "### Option A — From Captured Rolling Save (Exact World State)",
                    f"1. Copy `{pinned_ess}` into your `Saves` folder.",
                    f"2. Launch `{exe}` directly and load `pre_incident.ess` "
                    f"(saved `{dt_s}s` before the incident in `{ckpt.cell_id}`).",
                ]
            )
            if target_ref:
                lines.append(
                    f"3. Approach `{pos}` (yaw `{yaw_deg}°`) and interact with reference `{target_ref}`."
                )
            else:
                lines.append(
                    f"3. Move to `({pos[0]}, {pos[1]}, {pos[2]})` facing yaw `{yaw_deg}°` "
                    "(see `clip_60s.mp4` for exact motion)."
                )
            lines.append("")

        lines.extend(
            [
                "### Option B — From Any Save / New Game via In-Game Console",
                f"Launch `{exe}`, start or load any game, open the console (`` ` ``), and paste:",
                "",
                "```text",
                f"player.setpos x {pos[0]:.1f}",
                f"player.setpos y {pos[1]:.1f}",
                f"player.setpos z {pos[2]:.1f}",
                f"player.setangle z {yaw_deg:.1f}",
                f"player.setangle x {pitch_deg:.1f}",
                *(
                    [f"prid {target_ref.removeprefix('0x')}", "activate player 1"]
                    if target_ref and kind in ("loading_hang", "crash")
                    else []
                ),
                "```",
                "",
            ]
        )
        return "\n".join(lines)
