# ~~H-72: QA Runner & Scripts — End Save Races the 5 s Quest-Script Tick after `SetLevel` (`s_actor_script_cmds`)~~

| Field | Value |
|---|---|
| **ID** | `H-72` |
| **Domain** | Harness / QA |
| **Category / Title** | QA Runner & Scripts — End Save Races the 5 s Quest-Script Tick after `SetLevel` (`s_actor_script_cmds`) |
| **Status** | ~~**FIXED in `8a07495` — validated twice**~~ |
| **Backlog** | [`docs/ISSUE_TRACKER.md`](../../ISSUE_TRACKER.md) |

## Summary & Triage Log

End save: `FGConversations` (`0x2AE32`) FGRewards/FGRewardMod 300/240 on viblivion vs 100/80 on Retail, `SE46` (`0x81DD5`) rewardVAR 600 vs 200 (`V#2874`, `V#2648` vs `R#2108`, `R#2367`, `R#741`). Both quest scripts set leveled rewards from `player.GetLevel` (SCPT `0x2C7E2`, `0x81F5B`); `player.SetLevel 5 1 1 5` (script 8880) leaves level 10 in both saves; the console stays open to 9172 and the save is at ~9322, under the 5 s quest delay. viblivion's scripts ran after the level change, Retail's did not. Whether viblivion advances quest timers in menu mode is unproven. **Fix:** close the console after SetLevel and play ≥400 frames before the end. Idea: `s_quest_timer_menu_pause`. **Fixed (`8a07495`, worker w27):** +400 frames after the console closes before the last turn; also pins the spawned Bandit (`FF0008FF`, the only created ACHR near the player, same spot in all 3 Retail goldens, on the walk path on viblivion) with explicit-ref `SetRestrained`/`SetPos`/`SetAngle` (`prid` would be un-restrained by the script's later ref-less `SetRestrained 0`). **Validated (build 53, new golden `R#3141`):** 90.61 → 97.61 / 97.61 (state 99.9).
