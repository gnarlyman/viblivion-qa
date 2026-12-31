"""4-Layer Split-Clock QA Watchdog for zero-pause 60 Hz real-time soak sessions.

Detects and isolates issues that ordinarily take human QA testers hours of play to hit:
1. Process crashes / access violations / Vulkan device loss (WER dump collection + RVA resolution)
2. Split-clock hangs:
   - Main-thread deadlock (`main_beat` stalled > 12s while not writing a WER dump)
   - Render/RHI present hang (`live_video.published` stalled > 12s while `main_beat` advances)
   - Infinite loading screen (`top_menu == 1007` > 35s) or stuck screen fade (`fade_lock == 1` > 35s)
   Captures an all-threads stack minidump (`freeze_dump.write`) BEFORE terminating hung games.
3. Engine & telemetry sanity:
   - Physics NaN/Inf or floor fall-through (`z < -25000` or sudden `-5000u` void drop)
   - Live `Harness.log` console/OBScript reference & compiler error tailing (`console_errors.py`)
   - Severe frame-time hitching (`> 400 ms` outside loads/menus)
4. Sustained multimodal Visual QA alerts (`qa_missing_asset`, `qa_render_corruption`, `qa_ui_corruption`)
   requiring 3 consecutive confirmations (`P >= 0.75`, `fade_lock == 0`) with per-cell deduplication.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from vibqa.console_errors import scan_console_text
from vibqa.crash_dumps import (
    DumpWatch,
    crash_dump_path,
    crash_place,
    dump_written_since,
    find_crash_dump,
    is_crash_exit_code,
    is_tool_kill_exit_code,
    keep_dump,
)
from vibqa.rt_play.repro_packager import IncidentPackager, IncidentRecord
from vibqa.rt_play.shm_bridge import FastTelemetry
from vibqa.runners import freeze_dump

LOADING_MENU_ID = 1007
VISUAL_QA_KEYS = ("qa_missing_asset", "qa_render_corruption", "qa_ui_corruption")


@dataclass(slots=True)
class WatchdogThresholds:
    main_freeze_s: float = 12.0
    render_hang_s: float = 12.0
    loading_hang_s: float = 35.0
    fade_hang_s: float = 35.0
    hitch_warn_ms: float = 400.0
    void_z_floor: float = -25000.0
    freefall_drop_units: float = 5000.0
    visual_prob_threshold: float = 0.75
    visual_confirm_streak: int = 3
    per_cell_cooldown_s: float = 120.0


@dataclass(slots=True)
class QaWatchdog:
    packager: IncidentPackager
    sandbox_dir: Path
    exe_name: str = "Oblivion64.exe"
    game_pid: int | None = None
    started_epoch: float = field(default_factory=time.time)
    thresholds: WatchdogThresholds = field(default_factory=WatchdogThresholds)

    _dump_watch: DumpWatch | None = field(default=None, init=False)
    _last_beat: int = field(default=-1, init=False)
    _last_beat_ts: float = field(default_factory=time.monotonic, init=False)
    _last_presents: int = field(default=-1, init=False)
    _last_present_ts: float = field(default_factory=time.monotonic, init=False)
    _load_started_ts: float = field(default=0.0, init=False)
    _fade_started_ts: float = field(default=0.0, init=False)
    _last_safe_cell: int = field(default=0, init=False)
    _last_door_target: int = field(default=0, init=False)
    _prev_z: float | None = field(default=None, init=False)
    _prev_z_cell: int = field(default=0, init=False)
    _harness_log_offset: int = field(default=0, init=False)
    _seen_console_sigs: set[str] = field(default_factory=set, init=False)
    _visual_streaks: dict[str, int] = field(default_factory=dict, init=False)
    _cell_cooldowns: dict[tuple[str, int], float] = field(default_factory=dict, init=False)

    def attach_process(self, pid: int) -> None:
        self.game_pid = int(pid)
        now = time.monotonic()
        self._last_beat_ts = now
        self._last_present_ts = now
        self._dump_watch = DumpWatch(crash_dump_path(self.exe_name, self.game_pid))

    def writing_crash_dump(self) -> bool:
        return bool(self._dump_watch and self._dump_watch.writing())

    def _cooled_down(self, key: str, cell_id: int, now: float) -> bool:
        ck = (key, int(cell_id))
        prev = self._cell_cooldowns.get(ck, -1e9)
        if (now - prev) < self.thresholds.per_cell_cooldown_s:
            return False
        self._cell_cooldowns[ck] = now
        return True

    def check_live(
        self,
        fast: FastTelemetry | None,
        *,
        published_presents: int = -1,
        now_mono: float | None = None,
    ) -> IncidentRecord | None:
        """Inspect live heartbeats, loading duration, physics coordinates, and `Harness.log`.

        Returns a fatal `IncidentRecord` ONLY when the game is confirmed frozen/hung and a pre-kill
        all-threads minidump has been written so the caller can terminate the process cleanly.
        Non-fatal glitches are packaged in place and return None so the soak continues.
        """
        now = time.monotonic() if now_mono is None else now_mono
        if self.writing_crash_dump():
            # Reset timers while Windows WER writes a multi-GB crash dump.
            self._last_beat_ts = now
            self._last_present_ts = now
            return None

        if fast is not None:
            if fast.main_beat != self._last_beat:
                self._last_beat = fast.main_beat
                self._last_beat_ts = now
            elif (now - self._last_beat_ts) >= self.thresholds.main_freeze_s:
                return self._capture_hang(
                    kind="main_freeze",
                    summary=(
                        f"Main thread stopped advancing QPC heartbeat for "
                        f"{now - self._last_beat_ts:.1f}s at frame {fast.frame}"
                    ),
                    fast=fast,
                )

            if published_presents >= 0:
                if published_presents != self._last_presents:
                    self._last_presents = published_presents
                    self._last_present_ts = now
                elif (
                    fast.main_beat > 0
                    and self._last_presents > 0
                    and (now - self._last_present_ts) >= self.thresholds.render_hang_s
                ):
                    return self._capture_hang(
                        kind="render_hang",
                        summary=(
                            f"Vulkan RHI swapchain stopped presenting for "
                            f"{now - self._last_present_ts:.1f}s while main thread beat continued"
                        ),
                        fast=fast,
                    )

            # Track last door target before a loading screen
            if fast.mode == 1 and not fast.fade_lock and fast.top_menu != LOADING_MENU_ID:
                self._load_started_ts = 0.0
                self._fade_started_ts = 0.0
                if fast.cell_id:
                    self._last_safe_cell = fast.cell_id
                if fast.target_form_type == 24 and fast.target_ref:  # DOOR
                    self._last_door_target = fast.target_ref
            else:
                if fast.top_menu == LOADING_MENU_ID:
                    if self._load_started_ts == 0.0:
                        self._load_started_ts = now
                    elif (now - self._load_started_ts) >= self.thresholds.loading_hang_s:
                        return self._capture_hang(
                            kind="loading_hang",
                            summary=(
                                f"Infinite loading screen (menu 1007) stuck for "
                                f"{now - self._load_started_ts:.1f}s from cell 0x{self._last_safe_cell:08X} "
                                f"(last door 0x{self._last_door_target:08X})"
                            ),
                            fast=fast,
                            extra={
                                "from_cell_id": f"0x{self._last_safe_cell:08X}",
                                "door_ref": f"0x{self._last_door_target:08X}"
                                if self._last_door_target
                                else None,
                            },
                        )
                else:
                    self._load_started_ts = 0.0

                if fast.fade_lock and fast.top_menu != LOADING_MENU_ID:
                    if self._fade_started_ts == 0.0:
                        self._fade_started_ts = now
                    elif (now - self._fade_started_ts) >= self.thresholds.fade_hang_s:
                        return self._capture_hang(
                            kind="fade_hang",
                            summary=(
                                f"InterfaceManager fade_lock stuck for {now - self._fade_started_ts:.1f}s"
                            ),
                            fast=fast,
                        )
                else:
                    self._fade_started_ts = 0.0

            # Physics NaN / out-of-bounds floor fall-through checks
            if fast.valid and fast.entered_world and fast.mode == 1:
                x, y, z = fast.pos
                p_r, y_r = fast.rot
                if not all(math.isfinite(v) for v in (x, y, z, p_r, y_r)):
                    if self._cooled_down("physics_nan", fast.cell_id, now):
                        self.packager.package(
                            kind="physics_oob",
                            severity="high",
                            summary=f"Non-finite player transform pos={fast.pos} rot={fast.rot}",
                            fast=fast,
                        )
                elif z < self.thresholds.void_z_floor:
                    if self._cooled_down("physics_void", fast.cell_id, now):
                        self.packager.package(
                            kind="physics_oob",
                            severity="high",
                            summary=(
                                f"Player fell through world geometry to z={z:.1f} "
                                f"in 0x{fast.cell_id:08X}"
                            ),
                            fast=fast,
                        )
                elif (
                    self._prev_z is not None
                    and self._prev_z_cell == fast.cell_id
                    and (self._prev_z - z) >= self.thresholds.freefall_drop_units
                ):
                    if self._cooled_down("physics_drop", fast.cell_id, now):
                        self.packager.package(
                            kind="physics_oob",
                            severity="medium",
                            summary=(
                                f"Abrupt downward Z drop ({self._prev_z:.0f} -> {z:.0f}) "
                                f"in 0x{fast.cell_id:08X}"
                            ),
                            fast=fast,
                        )
                self._prev_z = z
                self._prev_z_cell = fast.cell_id

                # Severe frame-time hitch tracking outside loading transitions
                frame_ms = fast.frame_dt_us / 1000.0
                if not fast.fade_lock and frame_ms >= self.thresholds.hitch_warn_ms:
                    if self._cooled_down("frame_hitch", fast.cell_id, now):
                        self.packager.package(
                            kind="frame_hitch_spike",
                            severity="low",
                            summary=(
                                f"Severe gameplay frame hitch ({frame_ms:.0f} ms) "
                                f"in 0x{fast.cell_id:08X}"
                            ),
                            fast=fast,
                            extra={"frame_ms": round(frame_ms, 1)},
                        )

        self._poll_harness_console_log(fast, now)
        return None

    def observe_visual_qa(
        self,
        scores: dict[str, float],
        fast: FastTelemetry | None,
        *,
        now_mono: float | None = None,
    ) -> IncidentRecord | None:
        """Filter parallel visual QA `noul` probabilities across 3 consecutive non-fade frames."""
        if not scores or fast is None:
            return None
        if fast.fade_lock or fast.top_menu == LOADING_MENU_ID or not fast.valid:
            self._visual_streaks.clear()
            return None
        now = time.monotonic() if now_mono is None else now_mono
        created: IncidentRecord | None = None
        for key in VISUAL_QA_KEYS:
            prob = float(scores.get(key) or 0.0)
            if prob >= self.thresholds.visual_prob_threshold:
                streak = self._visual_streaks.get(key, 0) + 1
                self._visual_streaks[key] = streak
                if streak >= self.thresholds.visual_confirm_streak:
                    self._visual_streaks[key] = 0
                    if self._cooled_down(key, fast.cell_id, now):
                        created = self.packager.package(
                            kind=f"visual_{key.removeprefix('qa_')}",
                            severity="medium",
                            summary=(
                                f"Sustained visual QA alert `{key}` (p={prob:.2f}) "
                                f"in cell 0x{fast.cell_id:08X}"
                            ),
                            fast=fast,
                            extra={"visual_qa": scores},
                        )
            else:
                self._visual_streaks[key] = 0
        return created

    def handle_process_exit(
        self,
        exit_code: int | None,
        fast: FastTelemetry | None,
        *,
        expected_quit: bool = False,
    ) -> IncidentRecord | None:
        """Collect WER `.dmp`, resolve `Oblivion64.exe+<RVA>`, and package crash incidents."""
        if is_tool_kill_exit_code(exit_code):
            cand = find_crash_dump(self.exe_name, self.game_pid, wait_s=0.0) if self.game_pid else None
            if cand is None or not dump_written_since(cand, self.started_epoch):
                return None
        crashed = is_crash_exit_code(exit_code) or (not expected_quit and exit_code not in (0, None))
        if not crashed:
            return None

        dump_file: Path | None = None
        at_symbol = ""
        if self.game_pid:
            cand = find_crash_dump(self.exe_name, self.game_pid, wait_s=15.0)
            if cand is not None and dump_written_since(cand, self.started_epoch):
                crash_dir = self.packager.recorder.session_dir / "crash"
                owner = self.packager.recorder.session_id
                dump_file = keep_dump(cand, self.exe_name, self.game_pid, crash_dir, owner)
                at_symbol = str(crash_place(dump_file).get("at") or "")

        code_hex = f"0x{(exit_code or 0) & 0xFFFFFFFF:08X}"
        summary = f"Process crashed with exit code {code_hex}"
        if at_symbol:
            summary += f" at {at_symbol}"
        rec = self.packager.package(
            kind="crash",
            severity="critical",
            fatal=True,
            summary=summary,
            fast=fast,
            dump_path=dump_file,
            crash_at=at_symbol,
            exit_code=exit_code,
        )
        try:
            import os

            ops_env = os.environ.get("VIBQA_OPS_DB")
            default_ops = self.packager.recorder.session_dir.parents[1] / "db" / "ops.sqlite"
            if ops_env or default_ops.is_file():
                from vibqa.config import load_config
                from vibqa.ops.crash_dispatch import notify_and_enqueue_crash

                cfg = load_config()
                bid = (rec.metadata.get("build") or {}).get("id")
                notify_and_enqueue_crash(
                    cfg,
                    who=self.packager.recorder.session_id,
                    build_id=int(bid) if isinstance(bid, int) else None,
                    exit_code=exit_code,
                    crash_at=at_symbol,
                    dump_path=str(dump_file or ""),
                    phase="in play",
                    source="watchdog",
                    evidence_path=str(rec.folder),
                    auto_message_agy=True,
                )
        except Exception:
            pass
        return rec

    def _capture_hang(
        self,
        *,
        kind: str,
        summary: str,
        fast: FastTelemetry | None,
        extra: dict[str, Any] | None = None,
    ) -> IncidentRecord:
        dump_path: Path | None = None
        if self.game_pid:
            crash_dir = self.packager.recorder.session_dir / "crash"
            crash_dir.mkdir(parents=True, exist_ok=True)
            cand = crash_dir / f"{kind}_{self.game_pid}.dmp"
            if freeze_dump.write(self.game_pid, cand):
                dump_path = cand
        return self.packager.package(
            kind=kind,
            severity="critical",
            fatal=True,
            summary=summary,
            fast=fast,
            dump_path=dump_path,
            extra=extra,
        )

    def _poll_harness_console_log(self, fast: FastTelemetry | None, now: float) -> None:
        log_path = self.sandbox_dir / "Harness.log"
        if not log_path.is_file():
            return
        try:
            sz = log_path.stat().st_size
            if sz <= self._harness_log_offset:
                return
            with log_path.open("rb") as fh:
                fh.seek(self._harness_log_offset)
                chunk = fh.read(min(262_144, sz - self._harness_log_offset))
                self._harness_log_offset = fh.tell()
        except OSError:
            return

        scanned = scan_console_text(chunk.decode("utf-8", errors="replace"))
        total_errs = int(scanned.get("ref_error_count") or 0) + int(scanned.get("script_error_count") or 0)
        if total_errs <= 0:
            return
        samples = list(scanned.get("ref_errors") or []) + list(scanned.get("script_errors") or [])
        sig = " | ".join(samples[:2])
        if sig in self._seen_console_sigs:
            return
        self._seen_console_sigs.add(sig)
        cell_id = fast.cell_id if fast else 0
        if self._cooled_down("console_error", cell_id, now):
            self.packager.package(
                kind="console_script_error",
                severity="medium",
                summary=f"OBScript / reference error in Harness.log: {(samples[0] if samples else '')[:140]}",
                fast=fast,
                extra=scanned,
            )
