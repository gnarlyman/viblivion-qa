# ~~I-01 (`P1`): `Quest updated~~

| Field | Value |
|---|---|
| **ID** | `I-01` |
| **Domain** | ~~Needs Triage~~ -> **Harness / QA** |
| **Category / Title** | `MQ01` Save + Unpaused Console + `GenericMenu` |
| **Status** | **RECLASSIFIED -> `H-07` (RESOLVED)** |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Persisted on `b11` (`V#310`–`V#312`); fixed via paused shim console typing + `endurance`/`ResetHealth` (`V#342`, `V#414`, `V#413`)

## Evidence & References

[Triage `9408bf55`](conversation://9408bf55-752c-4d35-8955-11d93dc79cb2) -> `H-07`

## Detailed Notes (Section C — Triage Results (`I-01`..`I-05`: All `0` Engine Bugs — Crossed Out as `viblivion` Non-Issues))

### ~~I-01 (`P1`): `Quest updated — Tutorial` Modals Blocking `qa_end.ess` (`s_coast_fort`, `s_death_load`, `s_script_actor_queries`)~~ (**NON-ISSUE IN `viblivion` -> RECLASSIFIED TO HARNESS / QA `H-07`**)
- **Domain & PR Overlap:** **Harness / QA Issue** — *Shared `weye.ess` `MQ01` Save + Unpaused `sHarnessConsole` + `QHarnessAutoAnswer` Gap*. Confirmed persistent on `build_id = 11` (`V#310`, `V#311`, `V#312`); NOT affected by open PRs `#9, #22..#25`.
- **Root Cause (`file:line`):** `sandbox_config/Saves/weye.ess` leaves `QUST 0x0001E723` (`MQ01`) active at stage `74` with stage `72` (`health < 40`, only `20 HP` margin above `MaxHealth=60`) and stage `75` (`encumbrance > base`, triggered between `DuplicateAllItems` and `setav strength 255` in `s_script_actor_queries` because `FpsUnlock::HarnessTick` [FpsUnlock.cpp:1222-1340](https://github.com/new-coke/viblivion/blob/main/src/FpsUnlock.cpp#L1222-L1340) executes 1 line per unpaused `GameMode` frame instead of paused console mode). Meanwhile [PlayerCharacter.cpp:10269-10292](https://github.com/new-coke/viblivion/blob/main/src/Oblivion/AI/PlayerCharacter.cpp#L10269-L10292) opens `GenericMenu("quest_added.xml")`, while `QHarnessAutoAnswer` ([FpsUnlock.cpp:1117-1131](https://github.com/new-coke/viblivion/blob/main/src/FpsUnlock.cpp#L1117-L1131)) only intercepts `CreateModalMessageMenu`. `s_coast_fort` (`V#261`, `V#310`) and `s_death_load` (`V#265`, `V#311`) hit stage `72` due to `LVLC`/wolf RNG + restored `#21` broadphase hits + missing post-`placeatme` console pause.
- **Visual Evidence:** `s_coast_fort` ([V#261 vib_f02687.png](<artifacts_root>/artifacts/vib_run_261/vib_f02687.png) / [V#310 vib_f02687.png](<artifacts_root>/artifacts/vib_run_310/vib_f02687.png) vs [R#56 retail_f02687.png](<artifacts_root>/golden/s_coast_fort/run_56/retail_f02687.png)), `s_death_load` ([V#265 vib_f02946.png](<artifacts_root>/artifacts/vib_run_265/vib_f02946.png) / [V#311 vib_f02946.png](<artifacts_root>/artifacts/vib_run_311/vib_f02946.png) vs [R#60 retail_f02946.png](<artifacts_root>/golden/s_death_load/run_60/retail_f02946.png)), `s_script_actor_queries` ([V#295 vib_f16258.png](<artifacts_root>/artifacts/vib_run_295/vib_f16258.png) / [V#312 vib_f16258.png](<artifacts_root>/artifacts/vib_run_312/vib_f16258.png) vs [R#85 retail_f16258.png](<artifacts_root>/golden/s_script_actor_queries/run_85/retail_f16258.png)).
