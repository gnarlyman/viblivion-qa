# PR #115 local clock fixes

Source review of local QA snapshot `dde3bf07e73f1a0ab14d153a6dd173d4500f8089` against PR head `971ad24775ba5aec0ea50b803b9e0c61d0278d68` and main `66e2ce459e4acf46d136787665b2cb8a36159833`. The line references are from the local snapshot. See [runtime results](LOCAL-REVIEW.md) for the separate game tests.

## Calendar

**The continuous slow clock fix is present in source.** `Calendar::Update` carries a double-precision hour between updates and publishes the float script global. This restores the central behavior from main that PR head removed. The generation check additionally detects same-value writes via `TESGlobal::SetValue`, including save restore, and via plugin reload/copy and the OBSE assignment path. This preserves sub-ULP progress between ticks while allowing an explicit write to reset it. Source validation covers the implementation. Wait, fast travel, save/load and midnight in the executable remain unverified here. `src/Oblivion/Misc/calendar.cpp:113` · `src/TESShared/TESGlobal.h:53` · `src/TESShared/TESSaveLoadGame.cpp:8478`

**~~New precision loss after ordinary menus.~~ FIXED & VERIFIED (`V325`/`V326`).** Removed `appCalendar.ResetHourSync()` from `VisualClock_Reset()` (`src/Oblivion/Misc/Main.cpp`), calling `ResetHourSync()` only on `ConsumeWorldReplaced()` and `bResetGame` (while `TESGlobal::QTrackedWriteGen()` still catches explicit `GameHour` writes), and restricted physics time-remainder recentering on menu exit to `bClampArmed || bExitedLoadingMenu`. Verified across `6/6` pause-cadence runs (`V13356`–`V13361`, [V13393](refit/V13393.txt)): `0.5974` s across 7/11/15/31-frame gaps (`main` `0.5974` s), `179.9973` s at scale 30 (`main` `179.9973` s), and `0.3983` s across 14 pauses in `resume2` ([V13361](refit/V13361.txt), `main` `0.3983` s).

**~~Inherited presentation discontinuity.~~ FIXED (`V325`/`V326`).** `VisualClock_RecordCalendarStep()` (`src/Oblivion/Misc/Main.cpp`) now measures `fTickCalendarSecDelta` and snapshots `TESGlobal::QTrackedWriteGen()` immediately after `appCalendar.Update(appTimer.fDelta)` (before `tes->RunScripts()`), and `VisualClock_EndSingleTick` zeroes `fLastGameSecDelta` if `QTrackedWriteGen()` changed later in the tick so scripted `< 1h` `GameHour` jumps never back-interpolate shader wind.

## Frame and simulation clocks

**~~New loading loop can starve fixed-tick work.~~ FIXED (`V325`/`V326`).** `Main::OnIdle` (`src/Oblivion/Misc/Main.cpp`) now consumes `g_bClampNextFrameStep` once via `exchange(false)` and no longer re-arms it every frame while `LoadingMenu` remains visible, clamping/recentering once on world replace and once on `LoadingMenu` exit without starving 60 Hz ticks at 240 FPS.

**~~Pause timestamp improved, active fraction still conditional.~~ FIXED (`V325`/`V326`).** `BSTimer::UpdateHiRes()` (`src/TESShared/BSTimer.cpp`) no longer overwrites `iHiResLast` or `iHiResDisableStart` while `!QEnabled()`, preserving any active pre-`Disable()` sub-frame fraction even when idle updates run while disabled.
