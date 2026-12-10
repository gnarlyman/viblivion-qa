# ~~H-107: `s_wave3_persuasion_alchemy_crafting` and `s_wave2_services_progression_ui`: Denyiir Drift, Tutorial Box Timing, Weather Re-Roll, Random Wolf Fight, Stray LevelUp Click~~

| Field | Value |
|---|---|
| **ID** | `H-107` |
| **Domain** | Harness / QA Runner & Scripts |
| **Category / Title** | `s_wave3_persuasion_alchemy_crafting` and `s_wave2_services_progression_ui`: Denyiir Drift, Tutorial Box Timing, Weather Re-Roll, Random Wolf Fight, Stray LevelUp Click |
| **Status** | ~~**FIXED (scenario scripts)**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

(1) TestDenyiir drifted 5–9 u between the `SetPos` pin and `face`, at random on both engines (FACE yaw 0.115 / dist 53.25 on `R#2971` vs 0.049 / 46.7 on `V#3054`). The player's yaw followed her, so every dialogue and menu shot lost 20–70 points. (2) `TutorialScript` (`0x000C47C1`) runs `begin MenuMode 1040` → `setstage mq01 150` on every quest tick with no guard, so the Alchemy tutorial box opened 147 frames after the load on Retail and 302 on viblivion. That moved key alignment past the 15-key limit (state 25%, hard gate; H-62 family; the phase difference is probably load length or the virtual clock, inferred). (3) Map fast travel re-rolled the weather (`38EF2` vs `38EEF`, H-68 / G-43). (4) The wolf fight's damage was random (the second race under H-62). (5) A second LevelUp OK click landed in gameplay and turned the camera on both engines; the turn is identical, but the comparator's ±1-key pairing read it as 1.02 rad drift. **Fix:** global `tai`, `SetAngle z 180`, then AI back on after the moveto; `StopQuest Tutorials`, and the dismiss clicks removed; `fw 00038EEE 1` after the fast travel; the wolf frozen (the cuirass is no longer damaged); the stray click removed. `tests/test_runners.py` was updated for the new frames. **Validated (build 53, two runs each):** persuasion 81.18 → 97.08 / 97.08 (`R#3451` vs `V#3455` / `V#3460`; state 25 → 99.86, no hard gate); services 82.85 → 99.61 / 99.61 (`R#3462` vs `V#3466` / `V#3467`). Remaining persuasion losses: f4287 / f4421 (G-69), f4535 hand pose (not traced), f10203 / f10343 (G-70 and a Weye NPC's spawn spot), f8036 / f8088 (~94, not investigated).
