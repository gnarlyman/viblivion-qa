# ~~G-15 (`P2`): High-FPS Analog-Stick Look Truncation Deadzone (`PlayerCharacter.cpp:4965-4971`)~~

| Field | Value |
|---|---|
| **ID** | `G-15` |
| **Domain** | Game Issue |
| **Category / Title** | High-FPS Input / Stick Deadzone (`TES4_FPS_UNLOCK`) |
| **Status** | ~~**MERGED ON `main` (PR #48 (`05db25c`))**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Preserved floating-point `fStickRateX/Y` & `fStickX/Y` through camera look, vanity orbit, and turn-in-place flags (`0` deadzone loss `60..1000 Hz`)

## Evidence & References

[PR #48](https://github.com/new-coke/viblivion/pull/48) (`fix/high-fps-stick-look`) / `240/1000 Hz` orbit probe

## Detailed Notes (Section B — Open Game Issues (PRs `#40..#57` Opened Upstream))

### G-15 (`P2`): High-FPS Analog-Stick Look Truncation Deadzone (`PlayerCharacter.cpp:4965-4971`)
- **Domain & Classification:** **Game Issue** (`viblivion`) — *Modernization / High-FPS Input (`TES4_FPS_UNLOCK` + `TES4_GAMEPAD_UI`)*
- **Status:** **OPEN UPSTREAM — [PR #48](https://github.com/new-coke/viblivion/pull/48) (`fix/high-fps-stick-look`, `b27`/`b28` Verified)**
- **Root Cause (`file:line`):**
  - In [PlayerCharacter.cpp:4963-4975](https://github.com/new-coke/viblivion/blob/main/src/Oblivion/AI/PlayerCharacter.cpp#L4963-L4975), under `TES4_GAMEPAD_UI` + `TES4_FPS_UNLOCK`, `fStickX` / `fStickY` are delta-scaled (`fStickX *= afDelta * 60.0f;` at `L4967-4968`) and immediately truncated to `(SInt32)fStickX` / `(SInt32)fStickY` when added into `imouseX` / `imouseY` (`L4970-4971`), while turn animation state (`icnt |= 0x20 / 0x10`) still gates on `if (imouseX)` (`L5051`). Above `~240 FPS` (`afDelta * 60.0f <= 0.25`), partial stick tilt produces `|fStickX| < 1.0f` -> `(SInt32)fStickX == 0`, creating an integer truncation deadzone on `imouseX` / `imouseY` (and when `TES4_GAMEPAD_UI` is off at `L4973-4974`, raw stick input is truncated directly without delta scaling).
- **Standalone In-Game Reproduction (`Oblivion64.exe` only):**
  1. Launch `Oblivion64.exe` (`v0.0.3` / `origin/main` `a290bba`) with `iMaxFPS=0` (`> 240 FPS`) and an XInput controller attached; load any save in 3rd-person view.
  2. Apply gentle right-stick yaw deflection (`|fStickX| < 1.0` after `afDelta * 60.0f`) -> `(SInt32)fStickX` truncates to `0`, suppressing `imouseX`-gated turn-in-place animation flags (`icnt & 0x30`) and integer `imouseX`/`imouseY` consumers.
- **Local Fix & Verification (`1c4622c`, No PR Opened):** Preserved floating-point `fStickRateX/Y` and `fStickX/Y` precision across look integration, vanity orbit, and turn-in-place checks (`PlayerCharacter.cpp:5036-5650`). Verified via live `0.50` right-stick vanity orbit probes at `240 Hz` and `1000 Hz`: `b16` was frozen (`match=86.75%`), while fixed `b21`/`b28` restore smooth frame-rate-independent orbit (`240 Hz` & `1000 Hz` match visually at `26.65%` / `26.80%` rotated diff from start, [07_g15_g16_highfps_input_timers.png](<artifacts_root>/artifacts/resolution_evidence/07_g15_g16_highfps_input_timers.png)).
