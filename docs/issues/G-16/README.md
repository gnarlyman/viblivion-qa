# ~~G-16 (`P2`): High-FPS Athletics/Sneak Skill-Gain Timer Drift (`PlayerCharacter.cpp:4922-4950`, `+3.1%` at `1000 Hz` vs `60 Hz`)~~

| Field | Value |
|---|---|
| **ID** | `G-16` |
| **Domain** | Game Issue |
| **Category / Title** | High-FPS Float Timer Drift (`PlayerCharacter`) |
| **Status** | ~~**MERGED ON `main` (PR #49 (`ffda6d3`))**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Replaced `= 0.0f` resets with `double` `AdvanceSecondSkillTimer()` (`-= 1.0` carry + current delta): exact `100/100` Athletics ticks in `100.05s` across `60/240/1000 Hz`

## Evidence & References

[PR #49](https://github.com/new-coke/viblivion/pull/49) (`fix/high-fps-skill-timers`) / `60/240/1000 Hz` probes

## Detailed Notes (Section B — Open Game Issues (PRs `#40..#57` Opened Upstream))

### G-16 (`P2`): High-FPS Athletics/Sneak Skill-Gain Timer Drift (`PlayerCharacter.cpp:4922-4950`, `+3.1%` at `1000 Hz` vs `60 Hz`)
- **Domain & Classification:** **Game Issue** (`viblivion`) — *Modernization / High-FPS Float Accumulator Drift (`TES4_FPS_UNLOCK`)*
- **Status:** **OPEN UPSTREAM — [PR #49](https://github.com/new-coke/viblivion/pull/49) (`fix/high-fps-skill-timers`, `b27`/`b28` Verified)**
- **Root Cause (`file:line`):**
  - In [PlayerCharacter.cpp:4922-4950](https://github.com/new-coke/viblivion/blob/main/src/Oblivion/AI/PlayerCharacter.cpp#L4922-L4950), `fsecondSneaking` (`L4922-4929`), `fsecondSwimming` (`L4933-4940`), and `fsecondRunning` (`L4943-4950`) accumulate `float` frame deltas (`fsecond* = fsecond* + appTimer.GetSeconds()`) in the `else` branch and, once `1.0f < fsecond*`, invoke `UseSkill(...)` and reset `fsecond* = 0.0f;` instead of subtracting `1.0f` (`-= 1.0f`) and continuing accumulation. Dropping the trigger frame's `dt` plus overshoot causes `62` frames (`1.033s`) per `UseSkill` tick at `60 Hz` vs `~1.002s` per tick at `1000 Hz` (`+3.1%` faster skill-XP tick rate at `1000 Hz` vs `60 Hz`, compounded by `float` summation rounding).
- **Standalone In-Game Reproduction (`Oblivion64.exe` only):**
  1. Launch `Oblivion64.exe` (`v0.0.3` / `origin/main` `a290bba`), load any save, and sprint/swim/sneak continuously for 60 seconds at `iMaxFPS=60` vs `iMaxFPS=0` (`~1000 FPS`).
  2. Compare `UseSkill` Athletics/Sneak XP increments -> `1000 Hz` ticks `+3.1%` faster than `60 Hz` due to `= 0.0f` reset discarding one full frame step + overshoot on every 1-second trigger.
- **Local Fix & Verification (`5acdd9f`, No PR Opened):** Added double-precision `AdvanceSecondSkillTimer()` (`dsecond*` accumulators on `PlayerCharacter.h:1642`, subtracting `1.0` instead of resetting `= 0.0f` and accumulating current `dt` cleanly). Verified via `100.05s` sprint probes: `b16` `60 Hz` lost 1 tick (`99`), whereas fixed builds hit exact **`100/100` Athletics ticks (`+3.0000` XP, `0.00%` drift) across `60`, `240`, and `1000 Hz`** ([07_g15_g16_highfps_input_timers.png](<artifacts_root>/artifacts/resolution_evidence/07_g15_g16_highfps_input_timers.png)).
