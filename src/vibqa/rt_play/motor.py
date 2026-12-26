"""60 Hz local real-time Motor & Reflex Controller (`< 0.5 ms` CPU, 0 model tokens).

Translates the active high-level `IntentCandidate` into smooth, frame-rate-locked virtual keyboard
and mouse states in `Local\\vibqa_rt_<pid>`:
- Proportional 3D camera tracking (`COUNTS_PER_RAD = 500.0`, clamped for smooth human-like motion)
- Menu pixel cursor tracking with 3-px tile-pick wiggle (`skills.py` compatibility) and click dispatch
- Obstacle / wall-stuck detection with automatic lateral strafe + jump bypass
- Book activation crosshair flick (`AI-400` double-toggle prevention)
- Reactive 60 Hz melee block / counter-strike duel timing
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import Any

from vibqa.play import v3 as V3
from vibqa.rt_play.intents import CuriosityMemory, IntentCandidate
from vibqa.rt_play.shm_bridge import (
    DIK_A,
    DIK_C_CAST,
    DIK_D,
    DIK_E_JUMP,
    DIK_ENTER,
    DIK_ESCAPE,
    DIK_F_READY,
    DIK_LSHIFT_RUN,
    DIK_S,
    DIK_SPACE_ACTIVATE,
    DIK_TAB,
    DIK_W,
    MOUSE_LEFT,
    MOUSE_RIGHT,
    FastTelemetry,
    RtStreamBridge,
)

COUNTS_PER_RAD = 500.0  # fMouseSensitivity = 0.0020 pinned in sandbox INI
MAX_LOOK_COUNTS_PER_TICK = 60
MAX_MENU_CURSOR_STEP_PX = 42
BOOK_FORM_TYPE = 21

# Minimal ASCII -> DIK table for Character Creation name entry
_CHAR_DIK: dict[str, int] = {
    "a": 0x1E,
    "b": 0x30,
    "c": 0x2E,
    "d": 0x20,
    "e": 0x12,
    "f": 0x21,
    "g": 0x22,
    "h": 0x23,
    "i": 0x17,
    "j": 0x24,
    "k": 0x25,
    "l": 0x26,
    "m": 0x32,
    "n": 0x31,
    "o": 0x18,
    "p": 0x19,
    "q": 0x10,
    "r": 0x13,
    "s": 0x1F,
    "t": 0x14,
    "u": 0x16,
    "v": 0x2F,
    "w": 0x11,
    "x": 0x2D,
    "y": 0x15,
    "z": 0x2C,
}


def _wrap_pi(rad: float) -> float:
    return (rad + math.pi) % (2.0 * math.pi) - math.pi


def _bearing_rad(from_xy: tuple[float, float], to_xy: tuple[float, float]) -> float:
    """Oblivion yaw rad: 0 = North (+Y), +pi/2 = East (+X)."""
    dx = to_xy[0] - from_xy[0]
    dy = to_xy[1] - from_xy[1]
    return math.atan2(dx, dy)


@dataclass(slots=True)
class MotorController:
    curiosity: CuriosityMemory
    screen_width: int = 640
    screen_height: int = 480

    active_intent: IntentCandidate | None = None
    intent_started_ts: float = 0.0
    intent_done: bool = True

    _target_yaw_rad: float | None = None
    _last_pos_check_ts: float = 0.0
    _last_pos_xy: tuple[float, float] = (0.0, 0.0)
    _stuck_strikes: int = 0
    _strafe_until_ts: float = 0.0
    _strafe_dik: int = DIK_D
    _last_click_ts: float = 0.0
    _last_attack_ts: float = 0.0
    _last_activate_ts: float = 0.0
    _book_flick_stage: int = 0
    _type_queue: list[int] = field(default_factory=list)
    _last_type_ts: float = 0.0

    def set_intent(self, intent: IntentCandidate, fast: FastTelemetry) -> None:
        now = time.monotonic()
        if self.active_intent and self.active_intent.intent_id == intent.intent_id and not self.intent_done:
            self.active_intent = intent
            return
        self.active_intent = intent
        self.intent_started_ts = now
        self.intent_done = False
        self._stuck_strikes = 0
        self._book_flick_stage = 0
        if intent.kind == "roam_heading":
            rel_deg = float(intent.params.get("rel_yaw_deg") or 0.0)
            self._target_yaw_rad = _wrap_pi(fast.rot[1] + math.radians(rel_deg))
            self.curiosity.roam_heading_idx += 1
        elif intent.kind == "type_text":
            txt = str(intent.params.get("text") or "VibQA").lower()
            self._type_queue = [_CHAR_DIK[c] for c in txt if c in _CHAR_DIK] + [DIK_ENTER]

    def needs_decision(self, fast: FastTelemetry) -> bool:
        if self.active_intent is None or self.intent_done:
            return True
        elapsed = time.monotonic() - self.intent_started_ts
        max_dur = float(self.active_intent.params.get("duration_s") or 3.0)
        return elapsed >= max_dur

    def tick(
        self,
        fast: FastTelemetry,
        obs: dict[str, Any] | None,
        bridge: RtStreamBridge,
    ) -> str | None:
        """Run one 60 Hz motor control update; returns a brief event string on completion/stall."""
        now = time.monotonic()
        obs = obs or {}

        if fast.top_menu == 1007 or fast.fade_lock:
            bridge.release_all()
            return None

        intent = self.active_intent
        if intent is None:
            bridge.release_all()
            return None

        # Mode mismatch immediately marks the previous intent complete so Decision re-evaluates
        is_menu_intent = intent.kind in ("menu_click", "close_menu", "dialogue_advance", "type_text")
        if (fast.mode != 1 and not is_menu_intent and intent.kind != "idle_wait") or (
            fast.mode == 1 and is_menu_intent
        ):
            bridge.release_all()
            self.intent_done = True
            return "mode_changed"

        if intent.kind == "idle_wait":
            bridge.release_all()
            if (now - self.intent_started_ts) >= float(intent.params.get("duration_s") or 0.4):
                self.intent_done = True
            return None

        if intent.kind == "tap_hotkey":
            bridge.release_all()
            dik = int(intent.params.get("dik") or 0)
            if dik:
                bridge.tap_key(dik, hold_frames=3)
                self.curiosity.note_menu_opened(str(intent.params.get("menu_tag") or ""))
            self.intent_done = True
            return "hotkey_tapped"

        if intent.kind == "cast_heal":
            bridge.release_all()
            bridge.tap_key(DIK_C_CAST, hold_frames=4)
            self.intent_done = True
            return "cast_heal"

        # ---- Menu Mode Controllers ----
        if fast.mode != 1:
            return self._tick_menu(fast, obs, bridge, intent, now)

        # ---- 3D Gameplay Mode Controllers ----
        if intent.kind == "activate_now":
            return self._activate_target(fast, bridge, str(intent.params.get("ref") or ""), now)

        if intent.kind == "roam_heading":
            return self._tick_roam(fast, bridge, intent, now)

        if intent.kind == "approach_interact":
            return self._tick_approach(fast, obs, bridge, intent, now)

        if intent.kind in ("combat_engage", "combat_kite"):
            return self._tick_combat(fast, obs, bridge, intent, now)

        bridge.release_all()
        self.intent_done = True
        return None

    def _tick_menu(
        self,
        fast: FastTelemetry,
        obs: dict[str, Any],
        bridge: RtStreamBridge,
        intent: IntentCandidate,
        now: float,
    ) -> str | None:
        if intent.kind == "close_menu":
            dik = DIK_ESCAPE if fast.top_menu == 1013 else DIK_TAB
            bridge.tap_key(dik, hold_frames=3)
            self.intent_done = True
            return "menu_close_sent"

        if intent.kind == "type_text":
            if self._type_queue and (now - self._last_type_ts) >= 0.08:
                dik = self._type_queue.pop(0)
                bridge.tap_key(dik, hold_frames=2)
                self._last_type_ts = now
            elif not self._type_queue:
                self.intent_done = True
                return "typed_text"
            return None

        if intent.kind == "dialogue_advance":
            target_px = [self.screen_width * 0.5, self.screen_height * 0.28]
        else:
            target_px = intent.params.get("px")
            if not (isinstance(target_px, list) and len(target_px) == 2):
                menu = V3.menu_of(obs, width=self.screen_width, height=self.screen_height, clean=True) or {}
                want_i = intent.params.get("option")
                hit = next((o for o in (menu.get("options") or []) if o.get("i") == want_i), None)
                target_px = hit.get("px") if hit else None
            if not (isinstance(target_px, list) and len(target_px) == 2):
                bridge.tap_key(DIK_ENTER, hold_frames=3)
                self.intent_done = True
                return "menu_enter_fallback"

        cursor = obs.get("cursor")
        if not (isinstance(cursor, list) and len(cursor) == 2):
            if (now - self._last_click_ts) >= 0.35:
                bridge.set_controls(mouse_dx=3, mouse_dy=0)
                bridge.click_mouse(MOUSE_LEFT, hold_frames=3)
                self._last_click_ts = now
                self.intent_done = True
            return None

        err_x = float(target_px[0]) - float(cursor[0])
        err_y = float(target_px[1]) - float(cursor[1])
        if math.hypot(err_x, err_y) <= 5.0:
            if (now - self._last_click_ts) >= 0.25:
                # 2-px wiggle so InterfaceManager refreshes hovered tile before LMB down
                bridge.set_controls(mouse_dx=2 if err_x >= 0 else -2, mouse_dy=0)
                bridge.click_mouse(MOUSE_LEFT, hold_frames=3)
                self._last_click_ts = now
                self.intent_done = True
                return "menu_clicked"
            return None

        step_x = int(round(max(-MAX_MENU_CURSOR_STEP_PX, min(MAX_MENU_CURSOR_STEP_PX, err_x * 0.65))))
        step_y = int(round(max(-MAX_MENU_CURSOR_STEP_PX, min(MAX_MENU_CURSOR_STEP_PX, err_y * 0.65))))
        if step_x == 0 and abs(err_x) > 1.0:
            step_x = 1 if err_x > 0 else -1
        if step_y == 0 and abs(err_y) > 1.0:
            step_y = 1 if err_y > 0 else -1
        bridge.set_controls(mouse_dx=step_x, mouse_dy=step_y)
        return None

    def _aim_counts(
        self,
        fast: FastTelemetry,
        want_yaw_rad: float,
        want_pitch_rad: float = 0.05,
        *,
        gain: float = 0.35,
    ) -> tuple[int, int, float]:
        yaw_err = _wrap_pi(want_yaw_rad - fast.rot[1])
        pitch_err = max(-0.95, min(0.95, want_pitch_rad)) - fast.rot[0]
        dx = int(round(yaw_err * COUNTS_PER_RAD * gain))
        dy = int(round(pitch_err * COUNTS_PER_RAD * gain))
        dx = max(-MAX_LOOK_COUNTS_PER_TICK, min(MAX_LOOK_COUNTS_PER_TICK, dx))
        dy = max(-MAX_LOOK_COUNTS_PER_TICK, min(MAX_LOOK_COUNTS_PER_TICK, dy))
        return dx, dy, yaw_err

    def _check_stuck_and_bypass(self, fast: FastTelemetry, now: float, held: set[int]) -> bool:
        """Detect forward wall collision and inject a brief lateral strafe + jump."""
        if now < self._strafe_until_ts:
            held.add(self._strafe_dik)
            return True
        if (now - self._last_pos_check_ts) < 0.55:
            return False
        moved = math.dist(self._last_pos_xy, (fast.pos[0], fast.pos[1]))
        self._last_pos_xy = (fast.pos[0], fast.pos[1])
        self._last_pos_check_ts = now
        if moved < 16.0 and (now - self.intent_started_ts) > 0.65:
            self._stuck_strikes += 1
            self._strafe_dik = DIK_D if (self._stuck_strikes % 2 == 1) else DIK_A
            self._strafe_until_ts = now + 0.45
            held.add(self._strafe_dik)
            return True
        return False

    def _activate_target(
        self,
        fast: FastTelemetry,
        bridge: RtStreamBridge,
        ref_hex: str,
        now: float,
    ) -> str | None:
        # AI-400: books require a quick crosshair flick aside and back so Activate doesn't double-toggle
        if fast.target_form_type == BOOK_FORM_TYPE:
            if self._book_flick_stage == 0:
                bridge.set_controls(mouse_dx=180, mouse_dy=0)
                self._book_flick_stage = 1
                return None
            if self._book_flick_stage == 1:
                bridge.set_controls(mouse_dx=-180, mouse_dy=0)
                self._book_flick_stage = 2
                return None
        bridge.release_all()
        if (now - self._last_activate_ts) < 0.30:
            return None
        bridge.tap_key(DIK_SPACE_ACTIVATE, hold_frames=3)
        self._last_activate_ts = now
        if ref_hex:
            self.curiosity.note_activated(ref_hex)
        self.intent_done = True
        return "activated"

    def _tick_roam(
        self,
        fast: FastTelemetry,
        bridge: RtStreamBridge,
        intent: IntentCandidate,
        now: float,
    ) -> str | None:
        want_yaw = self._target_yaw_rad if self._target_yaw_rad is not None else fast.rot[1]
        dx, dy, yaw_err = self._aim_counts(fast, want_yaw, want_pitch_rad=0.04)
        held = {DIK_LSHIFT_RUN}
        if abs(yaw_err) < 0.85:
            held.add(DIK_W)
        if self._check_stuck_and_bypass(fast, now, held) and self._stuck_strikes == 2:
            bridge.tap_key(DIK_E_JUMP, hold_frames=3)
        if self._stuck_strikes >= 4:
            bridge.release_all()
            self.intent_done = True
            return "roam_blocked"
        bridge.set_controls(held_diks=held, mouse_dx=dx, mouse_dy=dy)
        if (now - self.intent_started_ts) >= float(intent.params.get("duration_s") or 2.4):
            self.intent_done = True
            return "roam_slice_done"
        return None

    def _lookup_live_pos(self, obs: dict[str, Any], ref_hex: str, fallback: Any) -> list[float] | None:
        want = ref_hex.upper()
        for row in obs.get("nearby") or ():
            if isinstance(row, dict):
                r = str(row.get("ref") or "").upper()
                if r == want or (want.startswith("0X") and r.endswith(want[2:])):
                    if isinstance(row.get("pos"), list) and len(row["pos"]) >= 3:
                        return [float(row["pos"][0]), float(row["pos"][1]), float(row["pos"][2])]
        if isinstance(fallback, list) and len(fallback) >= 3:
            return [float(fallback[0]), float(fallback[1]), float(fallback[2])]
        return None

    def _tick_approach(
        self,
        fast: FastTelemetry,
        obs: dict[str, Any],
        bridge: RtStreamBridge,
        intent: IntentCandidate,
        now: float,
    ) -> str | None:
        ref_hex = str(intent.params.get("ref") or "")
        tpos = self._lookup_live_pos(obs, ref_hex, intent.params.get("pos"))
        if tpos is None:
            bridge.release_all()
            self.intent_done = True
            return "target_lost"

        # If target is already under the crosshair, activate right away!
        if fast.target_ref and f"0x{fast.target_ref:08X}" == ref_hex.upper():
            return self._activate_target(fast, bridge, ref_hex, now)

        dist_xy = math.dist((fast.pos[0], fast.pos[1]), (tpos[0], tpos[1]))
        aim_z_offset = 55.0 if intent.params.get("form_type") in (35, 36) else 15.0
        dz = (tpos[2] + aim_z_offset) - (fast.pos[2] + 64.0)
        want_yaw = _bearing_rad((fast.pos[0], fast.pos[1]), (tpos[0], tpos[1]))
        want_pitch = -math.atan2(dz, max(40.0, dist_xy))
        dx, dy, yaw_err = self._aim_counts(fast, want_yaw, want_pitch, gain=0.42)

        if dist_xy <= 115.0 and abs(yaw_err) <= 0.16:
            return self._activate_target(fast, bridge, ref_hex, now)

        held: set[int] = set()
        if dist_xy > 85.0 and abs(yaw_err) < 1.0:
            held.add(DIK_W)
            if dist_xy > 220.0:
                held.add(DIK_LSHIFT_RUN)
        elif dist_xy <= 75.0:
            held.add(DIK_S)

        if self._check_stuck_and_bypass(fast, now, held) and self._stuck_strikes == 2:
            bridge.tap_key(DIK_E_JUMP, hold_frames=3)
        if self._stuck_strikes >= 5 or (now - self.intent_started_ts) > 7.5:
            if ref_hex:
                self.curiosity.note_failed(ref_hex)
            bridge.release_all()
            self.intent_done = True
            return "approach_timeout"

        bridge.set_controls(held_diks=held, mouse_dx=dx, mouse_dy=dy)
        return None

    def _tick_combat(
        self,
        fast: FastTelemetry,
        obs: dict[str, Any],
        bridge: RtStreamBridge,
        intent: IntentCandidate,
        now: float,
    ) -> str | None:
        # Ensure weapon is drawn if body telemetry indicates weapon is sheathed
        body = obs.get("body")
        if isinstance(body, dict) and body.get("weapon_out") == 0 and (now - self._last_attack_ts) > 0.8:
            bridge.tap_key(DIK_F_READY, hold_frames=3)
            self._last_attack_ts = now

        ref_hex = str(intent.params.get("ref") or "")
        tpos = self._lookup_live_pos(obs, ref_hex, intent.params.get("pos"))
        if tpos is None:
            bridge.release_all()
            self.intent_done = True
            return "hostile_cleared"

        dist_xy = math.dist((fast.pos[0], fast.pos[1]), (tpos[0], tpos[1]))
        dz = (tpos[2] + 55.0) - (fast.pos[2] + 64.0)
        want_yaw = _bearing_rad((fast.pos[0], fast.pos[1]), (tpos[0], tpos[1]))
        want_pitch = -math.atan2(dz, max(45.0, dist_xy))
        dx, dy, yaw_err = self._aim_counts(fast, want_yaw, want_pitch, gain=0.48)

        held_keys: set[int] = {DIK_LSHIFT_RUN}
        held_mouse: set[int] = set()

        if intent.kind == "combat_kite":
            held_keys.add(DIK_S)
            if (int(now * 2) % 2) == 0:
                held_keys.add(DIK_A)
            else:
                held_keys.add(DIK_D)
            if dist_xy < 240.0:
                held_mouse.add(MOUSE_RIGHT)  # Hold shield block while retreating
        else:
            # Tactical block-and-counter weave
            if dist_xy > 165.0:
                held_keys.add(DIK_W)
            elif dist_xy < 85.0:
                held_keys.add(DIK_S)
            phase = (now - self.intent_started_ts) % 1.35
            if dist_xy <= 190.0 and abs(yaw_err) < 0.35 and phase < 0.45:
                if (now - self._last_attack_ts) >= 0.55:
                    bridge.click_mouse(MOUSE_LEFT, hold_frames=4)
                    self._last_attack_ts = now
            elif dist_xy <= 250.0:
                held_mouse.add(MOUSE_RIGHT)  # Guard between swings

        bridge.set_controls(
            held_diks=held_keys,
            held_mouse_buttons=held_mouse,
            mouse_dx=dx,
            mouse_dy=dy,
        )
        if (now - self.intent_started_ts) >= 2.2:
            self.intent_done = True
            return "combat_slice_done"
        return None
