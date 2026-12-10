# ~~G-19 (`P2`): Unlocked High-FPS Jump Arc Divergence (`240 Hz` vs `60 Hz`, `TES4_FPS_UNLOCK`)~~

| Field | Value |
|---|---|
| **ID** | `G-19` |
| **Domain** | Game Issue |
| **Category / Title** | High-FPS Physics / Jump Arc (`TES4_FPS_UNLOCK`) |
| **Status** | ~~**MERGED ON `main` (PR #47 (`284b74c`))**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Exponential `powf` drag scaling, half-step Euler jump impulse shift, and `bsupported` settle guard cut `240 vs 60 Hz` X drift **`+41.6u -> +0.5051u` (`98.8%` reduction) & Z drift `+6.94u -> 0.0000u`** (`V#942`/`V#943` on `b27`)

## Evidence & References

[PR #47](https://github.com/new-coke/viblivion/pull/47) (`fix/high-fps-jump-arc`) / `b27` `V#942`/`V#943`

## Detailed Notes (Section B — Open Game Issues (PRs `#40..#57` Opened Upstream))

### G-19 (`P2`): Unlocked High-FPS Jump Arc Divergence (`240 Hz` vs `60 Hz`, `TES4_FPS_UNLOCK`)
- **Domain & Classification:** **Game Issue** (`viblivion`) — *Modernization / Unlocked High-FPS Physics & Jump Arc (`TES4_FPS_UNLOCK`)*
- **Status:** **OPEN UPSTREAM — [PR #47](https://github.com/new-coke/viblivion/pull/47) (`fix/high-fps-jump-arc`, `b27`/`b28` Verified)**
- **Root Cause & Findings:**
  - In `s_unlocked_fps_240hz_simulation_parity` (`V#540` `240 Hz` vs `V#539` `60 Hz`), executing an identical running jump across Talos Bridge shifts the `240 Hz` landing position by **`+41.6u` along X (`3351.1 -> 3392.7`)** and **`+6.94u` along Z (`1023.9 -> 1030.836`)** relative to `60 Hz`.
  - Meanwhile `skill_usage_diffs=[]`, and both `av_math` and `skill_advancement` `60 vs 240 Hz` `vibqa micro-fuzz` gates pass `2/2` with `0.0` stat delta, isolating the divergence specifically to high-FPS movement / jump integration rather than attribute or skill-XP progression.
- **Standalone In-Game Reproduction (`Oblivion64.exe` only):**
  1. Launch `Oblivion64.exe` (`release-v0.0.3` `eb4310b`) once capped at `iMaxFPS=60` and once at `iMaxFPS=240`.
  2. Load any save on flat level ground (e.g. Talos Bridge facing West at identical position and yaw), sprint forward (`LShift+W`), and trigger a jump (`Space`/`E`) at identical elapsed duration -> `240 Hz` lands `+41.6u` further along X and `+6.94u` higher in Z than `60 Hz`.
- **Differential QA Evidence (`build_id = 13`):**
  - `V#540` (`240 Hz`, `frames_run = 18891`, `player at 3393 63424 1025`) vs `V#539` (`60 Hz`, `frames_run = 4717`, `player at 3351 63424 1024`): [V#540 Harness.log](<artifacts_root>/artifacts/vib_run_540/Harness.log) vs [V#539 Harness.log](<artifacts_root>/artifacts/vib_run_539/Harness.log); midair/landing frames [V#540 vib_f04637.png](<artifacts_root>/artifacts/vib_run_540/vib_f04637.png) / [V#540 vib_f04705.png](<artifacts_root>/artifacts/vib_run_540/vib_f04705.png) vs [V#539 vib_f04637.png](<artifacts_root>/artifacts/vib_run_539/vib_f04637.png) / [V#539 vib_f04705.png](<artifacts_root>/artifacts/vib_run_539/vib_f04705.png).
  - `vibqa micro-fuzz` (`60 vs 240 Hz`, `b13`): `av_math` (`2/2`, `0.0` stat delta, `99.9%/99.92%` ESS) and `skill_advancement` (`2/2`, `0.0` stat delta, `100.0%/99.9%` ESS) both passed.
- **Local Fix & Verification (`387c347` + `ab71998`, No PR Opened):** Calibrated exponential air drag (`powf`), half-step Euler jump velocity midpoint, `SUPPORT2` slope-settle damping (`bhkCharacterController.cpp`, `bhkCharacterStateInAir.cpp`, `bhkCharacterStateOnGround.cpp`), and `bsupported` settle guard. Re-verified on integrated `b27` `V#942` (`60 Hz`, `4717f`, end `pos=[3351.1155, 63423.9961, 1023.9003]`) vs `V#943` (`240 Hz`, `18889f`, end `pos=[3351.6206, 63423.9961, 1023.9003]`): **X drift cut `+41.6u -> +0.5051u` (`98.8%` reduction) and Z drift `+6.94u -> 0.0000u`** ([06_g19_240hz_jump_arc.png](<artifacts_root>/artifacts/resolution_evidence/06_g19_240hz_jump_arc.png)), plus `b28` `s_unlocked_fps_240hz_simulation_parity` rose `+2.75 pp` Head / `+5.53 pp` Vis (`90.02%`) vs `b18`.
