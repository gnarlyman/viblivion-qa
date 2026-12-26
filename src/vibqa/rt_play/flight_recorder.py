"""Out-of-band Flight Recorder ("Black Box") for zero-pause 60 Hz real-time QA sessions.

Runs completely off the game's 60 Hz loop:
- Continuous `10 Hz` state telemetry (`flight_log/telemetry_10hz.jsonl`)
- Continuous System-1 / System-2 decision & probability audit (`flight_log/decisions.jsonl`)
- Exact frame-indexed virtual controller delta log (`flight_log/inputs_60hz.log`)
- Bounded 60-second compressed JPEG circular RAM buffer (~8-10 MB/game across 12 games)
  with PyAV (`av`) H.264 `.mp4` clip exporter on incident trigger
- 5-slot rotating `.ess` quicksave checkpoint ring (`flight_log/checkpoints/ring_0..4.ess`)
- Standard WebUI `#ai` & `vibqa crashes` journals (`status.jsonl`, `events.jsonl`, `frames/tNNNN.png`)
"""

from __future__ import annotations

import collections
import contextlib
import hashlib
import io
import shutil
import threading
import time
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from fractions import Fraction
from pathlib import Path
from typing import Any

from PIL import Image

from vibqa.play import journal
from vibqa.play.viewer import render_timeline
from vibqa.procinfo import own_process_identity, probe_process
from vibqa.rt_play.shm_bridge import DIK_F5_QUICKSAVE, CapturedVideoFrame, FastTelemetry, RtStreamBridge

# Host-wide cap on concurrent H.264 MP4 incident encodes when 12 games run simultaneously
_MP4_ENCODE_SEM = threading.Semaphore(2)
CHECKPOINT_RING_SLOTS = 5
DEFAULT_VIDEO_RING_SECONDS = 60.0
DEFAULT_KEYFRAME_INTERVAL_S = 5.0
DEFAULT_CHECKPOINT_INTERVAL_S = 75.0


@dataclass(slots=True)
class RollingCheckpoint:
    slot: int
    path: Path
    sha256: str
    world_frame: int
    cell_id: str
    pos: tuple[float, float, float]
    input_log_offset: int
    created_at: str

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["path"] = str(self.path)
        return d


class FlightRecorder:
    """Thread-safe black-box telemetry, rolling save ring, and 60s RAM video buffer for one session."""

    def __init__(
        self,
        session_dir: Path,
        *,
        session_id: str,
        goal_id: str,
        goal_text: str,
        decision_provider: str,
        decision_model: str,
        planner_provider: str,
        planner_model: str,
        sandbox_saves_dir: Path | None = None,
        video_ring_s: float = DEFAULT_VIDEO_RING_SECONDS,
        keyframe_interval_s: float = DEFAULT_KEYFRAME_INTERVAL_S,
        checkpoint_interval_s: float = DEFAULT_CHECKPOINT_INTERVAL_S,
    ) -> None:
        self.session_dir = Path(session_dir)
        self.session_id = session_id
        self.goal_id = goal_id
        self.goal_text = goal_text
        self.decision_provider = decision_provider
        self.decision_model = decision_model
        self.planner_provider = planner_provider
        self.planner_model = planner_model
        self.sandbox_saves_dir = sandbox_saves_dir
        self.video_ring_s = max(10.0, float(video_ring_s))
        self.keyframe_interval_s = max(1.0, float(keyframe_interval_s))
        self.checkpoint_interval_s = max(15.0, float(checkpoint_interval_s))

        self.flight_dir = self.session_dir / "flight_log"
        self.ckpt_dir = self.flight_dir / "checkpoints"
        self.frames_dir = self.session_dir / "frames"
        for d in (self.session_dir, self.flight_dir, self.ckpt_dir, self.frames_dir):
            d.mkdir(parents=True, exist_ok=True)

        self._telemetry_j = journal.Journal(self.flight_dir / "telemetry_10hz.jsonl")
        self._decisions_j = journal.Journal(self.flight_dir / "decisions.jsonl")
        self._status_j = journal.Journal(self.session_dir / "status.jsonl")
        self._events_j = journal.Journal(self.session_dir / "events.jsonl")
        self._vitals_j = journal.Journal(self.session_dir / "vitals.jsonl")
        self._input_path = self.flight_dir / "inputs_60hz.log"
        self._input_fh = self._input_path.open("a", encoding="utf-8", buffering=1)

        self._lock = threading.Lock()
        self._max_mp_seen = 0.0
        self._max_fatigue_seen = 0.0
        self._last_vitals_key: tuple[int, int, int, int, int, int] | None = None
        # (monotonic_ts, CapturedVideoFrame)
        self._video_ring: collections.deque[tuple[float, CapturedVideoFrame]] = collections.deque(maxlen=900)
        self._checkpoints: collections.deque[RollingCheckpoint] = collections.deque(
            maxlen=CHECKPOINT_RING_SLOTS
        )
        self._ckpt_slot = 0
        self._pending_quicksave_at = 0.0
        self._pending_quicksave_meta: tuple[int, str, tuple[float, float, float], int] | None = None
        self._last_quicksave_mtime_ns = 0
        self._last_ckpt_ts = 0.0
        self._last_keyframe_ts = 0.0
        self._keyframe_idx = 0
        self._latest_frame_rel: str | None = None
        self._decision_count = 0
        self._planner_calls = 0
        self._tokens_in = 0
        self._tokens_out = 0
        self._tokens_cached = 0
        self._cost_usd = 0.0
        self._incidents_count = 0
        self._timeline_turns: list[dict[str, Any]] = []
        self._pid, self._pid_started = own_process_identity()
        self.game_pid: int | None = None
        self._started_mono = time.monotonic()

    def record_input_line(self, world_frame: int, detail: str) -> None:
        with self._lock:
            if self._input_fh and not self._input_fh.closed:
                self._input_fh.write(f"{world_frame} {detail}\n")

    def input_log_offset(self) -> int:
        with self._lock:
            if self._input_fh and not self._input_fh.closed:
                self._input_fh.flush()
            try:
                return self._input_path.stat().st_size
            except OSError:
                return 0

    def extract_input_slice(self, from_offset: int, max_bytes: int = 512_000) -> str:
        """Read the exact 60 Hz virtual-controller delta log since `from_offset`."""
        with self._lock:
            if self._input_fh and not self._input_fh.closed:
                self._input_fh.flush()
        try:
            with self._input_path.open("rb") as fh:
                fh.seek(max(0, int(from_offset)))
                raw = fh.read(max_bytes)
            return raw.decode("utf-8", errors="replace")
        except OSError:
            return ""

    def push_video_frame(self, frame: CapturedVideoFrame) -> str | None:
        """Append compressed JPEG frame to the 60s RAM ring and emit a 5s PNG keyframe for WebUI."""
        now = time.monotonic()
        with self._lock:
            self._video_ring.append((now, frame))
            cutoff = now - self.video_ring_s
            while len(self._video_ring) > 2 and self._video_ring[0][0] < cutoff:
                self._video_ring.popleft()
            need_kf = (now - self._last_keyframe_ts) >= self.keyframe_interval_s or self._keyframe_idx == 0
            if need_kf:
                self._keyframe_idx += 1
                self._last_keyframe_ts = now
                kf_num = self._keyframe_idx
            else:
                kf_num = 0

        if kf_num > 0:
            name = f"t{kf_num:04d}.png"
            dst = self.frames_dir / name
            tmp = self.frames_dir / f".{name}.tmp"
            try:
                with Image.open(io.BytesIO(frame.jpeg_bytes)) as im:
                    im.save(tmp, format="PNG", optimize=False)
                tmp.replace(dst)
                rel = f"frames/{name}"
                with self._lock:
                    self._latest_frame_rel = rel
                return rel
            except OSError:
                with contextlib.suppress(OSError):
                    tmp.unlink()
        return None

    def latest_jpeg(self) -> bytes | None:
        with self._lock:
            return self._video_ring[-1][1].jpeg_bytes if self._video_ring else None

    def snapshot_video_ring(self) -> list[tuple[float, CapturedVideoFrame]]:
        with self._lock:
            return list(self._video_ring)

    def export_clip_mp4(self, out_path: Path, *, max_seconds: float = 60.0) -> bool:
        """Encode the rolling RAM JPEG ring into a playable H.264 `.mp4` clip via PyAV (`av`)."""
        frames = self.snapshot_video_ring()
        if not frames:
            return False
        end_t = frames[-1][0]
        selected = [f for t, f in frames if (end_t - t) <= max_seconds]
        if not selected:
            selected = [frames[-1][1]]

        if len(selected) >= 2:
            span = max(0.2, frames[-1][0] - max(frames[0][0], end_t - max_seconds))
            est_fps = max(2, min(30, int(round(len(selected) / span))))
        else:
            est_fps = 4

        out_path.parent.mkdir(parents=True, exist_ok=True)
        with _MP4_ENCODE_SEM:
            try:
                import av

                w = selected[-1].width & ~1
                h = selected[-1].height & ~1
                if w < 16 or h < 16:
                    return False
                container = av.open(str(out_path), mode="w")
                try:
                    stream = container.add_stream("libx264", rate=est_fps)
                    cctx = stream.codec_context
                    cctx.width = w
                    cctx.height = h
                    cctx.pix_fmt = "yuv420p"
                    cctx.options = {"preset": "ultrafast", "crf": "25"}
                    stream.time_base = Fraction(1, est_fps)
                    for idx, item in enumerate(selected):
                        with Image.open(io.BytesIO(item.jpeg_bytes)) as im:
                            rgb = im.convert("RGB")
                            if rgb.size != (w, h):
                                rgb = rgb.resize((w, h), Image.Resampling.BILINEAR)
                            vf = av.VideoFrame.from_image(rgb)
                        vf.pts = idx
                        for pkt in stream.encode(vf):
                            container.mux(pkt)
                    for pkt in stream.encode():
                        container.mux(pkt)
                finally:
                    container.close()
                return out_path.is_file() and out_path.stat().st_size > 0
            except Exception:
                return False

    def record_telemetry(self, fast: FastTelemetry, obs: dict[str, Any] | None = None) -> None:
        rss_mb = 0.0
        if self.game_pid:
            info = probe_process(self.game_pid)
            if len(info) >= 3 and isinstance(info[2], (int, float)):
                rss_mb = round(float(info[2]) / (1024 * 1024), 1)
        row: dict[str, Any] = {
            "at": datetime.now(UTC).isoformat(),
            "world_frame": fast.world_frame,
            "frame": fast.frame,
            "frame_ms": round(fast.frame_dt_us / 1000.0, 2),
            "mode": fast.mode,
            "top_menu": fast.top_menu,
            "fade_lock": fast.fade_lock,
            "cell_id": f"0x{fast.cell_id:08X}",
            "pos": [round(v, 2) for v in fast.pos],
            "rot": [round(v, 4) for v in fast.rot],
            "hp": round(fast.hp, 1),
            "max_hp": round(fast.max_hp, 1),
            "mp": round(fast.mp, 1),
            "fatigue": round(fast.fatigue, 1),
            "target_ref": f"0x{fast.target_ref:08X}" if fast.target_ref else None,
        }
        if rss_mb > 0:
            row["rss_mb"] = rss_mb
        if obs:
            nearby = obs.get("nearby")
            if isinstance(nearby, list):
                row["nearby_count"] = len(nearby)
            hud_since = obs.get("hud_since")
            if hud_since:
                row["hud_since"] = hud_since[:4]
        self._telemetry_j.append(row)

        if fast.valid and fast.max_hp > 0:
            obs_max_mp = float(obs.get("max_mp") or 0.0) if isinstance(obs, dict) else 0.0
            obs_max_fat = float(obs.get("max_fatigue") or 0.0) if isinstance(obs, dict) else 0.0
            self._max_mp_seen = max(self._max_mp_seen, fast.mp, obs_max_mp)
            self._max_fatigue_seen = max(self._max_fatigue_seen, fast.fatigue, obs_max_fat)
            vkey = (
                int(round(fast.hp)),
                int(round(fast.max_hp)),
                int(round(fast.mp)),
                int(round(self._max_mp_seen)),
                int(round(fast.fatigue)),
                int(round(self._max_fatigue_seen)),
            )
            if vkey != self._last_vitals_key:
                self._last_vitals_key = vkey
                vdoc: dict[str, Any] = {
                    "world_frame": fast.world_frame,
                    "hp": round(fast.hp, 1),
                    "max_hp": round(fast.max_hp, 1),
                    "mp": round(fast.mp, 1),
                    "fatigue": round(fast.fatigue, 1),
                }
                if self._max_mp_seen > 0:
                    vdoc["max_mp"] = round(self._max_mp_seen, 1)
                if self._max_fatigue_seen > 0:
                    vdoc["max_fatigue"] = round(self._max_fatigue_seen, 1)
                self._vitals_j.append(vdoc)

        self._poll_pending_quicksave()

    def maybe_request_rolling_checkpoint(
        self,
        bridge: RtStreamBridge,
        fast: FastTelemetry,
        *,
        pre_door: bool = False,
        in_combat: bool = False,
    ) -> bool:
        """Trigger a non-blocking `F5` quicksave during safe gameplay and archive into `ring_0..4.ess`."""
        if self.sandbox_saves_dir is None or not fast.valid or not fast.entered_world:
            return False
        if fast.mode != 1 or fast.fade_lock or fast.top_menu or in_combat or fast.hp <= 1.0:
            return False
        now = time.monotonic()
        if self._pending_quicksave_at and (now - self._pending_quicksave_at) < 8.0:
            return False
        min_gap = 15.0 if pre_door else self.checkpoint_interval_s
        if self._last_ckpt_ts and (now - self._last_ckpt_ts) < min_gap:
            return False

        qs = self.sandbox_saves_dir / "quicksave.ess"
        try:
            self._last_quicksave_mtime_ns = qs.stat().st_mtime_ns if qs.is_file() else 0
        except OSError:
            self._last_quicksave_mtime_ns = 0

        offset = self.input_log_offset()
        bridge.tap_key(DIK_F5_QUICKSAVE, hold_frames=3)
        self._pending_quicksave_at = now
        self._pending_quicksave_meta = (fast.world_frame, f"0x{fast.cell_id:08X}", fast.pos, offset)
        self._last_ckpt_ts = now
        return True

    def _poll_pending_quicksave(self) -> None:
        if not self._pending_quicksave_at or self.sandbox_saves_dir is None:
            return
        if (time.monotonic() - self._pending_quicksave_at) > 8.0:
            self._pending_quicksave_at = 0.0
            self._pending_quicksave_meta = None
            return
        qs = self.sandbox_saves_dir / "quicksave.ess"
        try:
            st = qs.stat()
        except OSError:
            return
        if st.st_size < 4096 or st.st_mtime_ns <= self._last_quicksave_mtime_ns:
            return
        # Give the engine 120 ms past first mtime bump so the save write is completely closed.
        if (time.time_ns() - st.st_mtime_ns) < 120_000_000:
            return

        meta = self._pending_quicksave_meta
        self._pending_quicksave_at = 0.0
        self._pending_quicksave_meta = None
        if meta is None:
            return
        slot = self._ckpt_slot % CHECKPOINT_RING_SLOTS
        self._ckpt_slot += 1
        dst = self.ckpt_dir / f"ring_{slot}.ess"
        tmp = self.ckpt_dir / f".ring_{slot}.ess.tmp"
        try:
            shutil.copy2(qs, tmp)
            digest = hashlib.sha256(tmp.read_bytes()).hexdigest()
            tmp.replace(dst)
        except OSError:
            return
        wf, cell_s, pos, off = meta
        ckpt = RollingCheckpoint(
            slot=slot,
            path=dst,
            sha256=digest,
            world_frame=wf,
            cell_id=cell_s,
            pos=pos,
            input_log_offset=off,
            created_at=datetime.now(UTC).isoformat(),
        )
        with self._lock:
            self._checkpoints.append(ckpt)

    def newest_checkpoint(self) -> RollingCheckpoint | None:
        self._poll_pending_quicksave()
        with self._lock:
            return self._checkpoints[-1] if self._checkpoints else None

    def record_decision(
        self,
        *,
        role: str,
        provider: str,
        model: str,
        world_frame: int,
        intent: dict[str, Any],
        why: str,
        probabilities: dict[str, float] | None = None,
        visual_qa: dict[str, float] | None = None,
        usage: dict[str, int] | None = None,
        cost_usd: float | None = None,
        latency_s: float = 0.0,
        model_obs_summary: dict[str, Any] | None = None,
        error: str | None = None,
    ) -> None:
        usage = usage or {}
        with self._lock:
            if role == "decision":
                self._decision_count += 1
            else:
                self._planner_calls += 1
            self._tokens_in += int(usage.get("input_tokens") or 0)
            self._tokens_out += int(usage.get("output_tokens") or 0)
            self._tokens_cached += int(usage.get("cache_read_input_tokens") or 0)
            if isinstance(cost_usd, (int, float)):
                self._cost_usd += float(cost_usd)
            turn_no = self._decision_count
            frame_rel = self._latest_frame_rel

        rec = {
            "at": datetime.now(UTC).isoformat(),
            "turn": turn_no,
            "role": role,
            "provider": provider,
            "model": model,
            "world_frame": world_frame,
            "intent": intent,
            "why": why,
            "probabilities": probabilities or {},
            "visual_qa": visual_qa or {},
            "usage": usage,
            "latency_ms": round(latency_s * 1000.0, 1),
        }
        if error:
            rec["error"] = error
        self._decisions_j.append(rec)

        if role == "decision":
            self._events_j.append(
                {
                    "at": rec["at"],
                    "actor": "model",
                    "model_turn": turn_no - 1,
                    "action": intent,
                    "why": why,
                    "note": "",
                    "frame": frame_rel,
                    "model_obs": model_obs_summary or {},
                }
            )
            with self._lock:
                self._timeline_turns.append(
                    {
                        "turn": turn_no - 1,
                        "actor": f"{provider}:{model}",
                        "frame": frame_rel,
                        "action": intent,
                        "decision": {"why": why},
                        "result": {"stop_reason": "rt_flow", "frames_run": world_frame},
                    }
                )
                if len(self._timeline_turns) > 250:
                    self._timeline_turns = self._timeline_turns[-250:]

    def note_incident(self) -> None:
        with self._lock:
            self._incidents_count += 1

    def write_status(
        self,
        state: str,
        *,
        world_frame: int = 0,
        stop_reason: str | None = None,
        verdict: str | None = None,
        detail: str = "",
    ) -> dict[str, Any]:
        with self._lock:
            turn_no = self._decision_count
            calls = self._decision_count + self._planner_calls
            tok = {
                "input": self._tokens_in,
                "output": self._tokens_out,
                "cache_read": self._tokens_cached,
                "cache_write": 0,
            }
            cost = round(self._cost_usd, 6) if self._cost_usd > 0 else None
            latest_frame = self._latest_frame_rel
            incidents = self._incidents_count

        doc: dict[str, Any] = {
            "at": datetime.now(UTC).isoformat(),
            "session_id": self.session_id,
            "mode": "rt-play",
            "state": state,
            "goal": self.goal_id,
            "goal_text": self.goal_text,
            "driver": self.decision_provider,
            "model": self.decision_model,
            "planner_driver": self.planner_provider,
            "planner_model": self.planner_model,
            "pid": self._pid,
            "pid_started": self._pid_started,
            "game_pid": self.game_pid,
            "attempt": 0,
            "turn": turn_no,
            "records": turn_no,
            "seq": world_frame,
            "model_calls": calls,
            "t_ms": int(round(world_frame * 1000.0 / 60.0)),
            "wall_s": round(time.monotonic() - self._started_mono, 2),
            "tokens": tok,
            "cost_usd": cost,
            "latest_frame": latest_frame,
            "incidents": incidents,
        }
        if stop_reason:
            doc["stop_reason"] = stop_reason
        if verdict:
            doc["verdict"] = verdict
        if detail:
            doc["detail"] = detail
        self._status_j.append(doc)
        return doc

    def finalize(self, final_status: dict[str, Any], result_doc: dict[str, Any]) -> None:
        with self._lock:
            if self._input_fh and not self._input_fh.closed:
                self._input_fh.flush()
                self._input_fh.close()
            turns_copy = list(self._timeline_turns)
        journal.write_once(self.session_dir / "result.json", result_doc)
        with contextlib.suppress(Exception):
            render_timeline(self.session_dir, final_status, turns_copy, refresh=False)
