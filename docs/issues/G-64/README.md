# ~~G-64: Player Yaw After `player.PushActorAway player 10` Ends at 10.08° on Retail vs 3.02° on viblivion (`s_script_actor_queries`)~~

| Field | Value |
|---|---|
| **ID** | `G-64` |
| **Domain** | Game Issue (candidate) / Havok / AI |
| **Category / Title** | Player Yaw After `player.PushActorAway player 10` Ends at 10.08° on Retail vs 3.02° on viblivion (`s_script_actor_queries`) |
| **Status** | ~~**NOT REPRODUCED in the current script**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

Worker aea4: the yaw snaps 8 frames after the console closes; Retail ends at 10.08° (`R#3328`, `R#3340`), viblivion at 3.02° (`V#3337`, `V#3351`), the same on two runs each. End shot f17559 scores 19.5, pc_pos is 12.8 off, and the state track drops to 50. Probe `s_push_self_heading` (interior, unconfirmed; `R#3374` / `V#3378`): both engines end at `GetAngle Z` 45.00 (X −2.68 vs −2.76), so it depends on context (outdoor slope or nearby actors). Code: `PushActorAwayFunction` (`TESScriptFunctions.cpp:7801`, Retail `0x0050EC00`), `KnockExplosion` (`MiddleHighProcess.cpp:1749`, Retail `0x00653F50`); not compared. **Addendum (2026-12-08):** after H-100, `s_push_self_heading` `V#3445` vs `R#3374` scores 95.4. `GetAngle Z` is 45.00 on both engines, and `GetPos` differs by about 0.08 u (a 1 px camera offset). The end-save `pc_pos` differs by 1.51 u, and the yaw after the end save is 24.88 vs 23.35 (one run). The yaw difference still reproduces only in `s_script_actor_queries` (its `end` shot, SSIM 0.29). **Re-test 2026-12-08 (build 63, clean harness `f4d2d7c`, Retail clock, two passes):** Both engines snap 45° → 9.91° and end at 22.52° at the same position (`s_script_actor_queries` R#4769 vs V#4949/V#5053). Whether the H-97/H-136 actor pinning is what fixed it is not established.
