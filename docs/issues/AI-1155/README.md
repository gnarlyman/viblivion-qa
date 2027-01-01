**AI Play Issue.** `vanilla_new_evil_060` (Veyrala, level-scaled Mountain Lion and Clannfear north-west of Talwinque) died at turn 536. Bad reason: ran twice from enemies that are faster.

## What happened
| Turn | Decision | Health after |
| :-- | :-- | :-- |
| 533 | `heal`, refused as unsafe | 222 / 289 |
| 534 | `retreat` from the Mountain Lion: "It kept up with you: running on does not shake it off. Fight it here while you have health" | 157 |
| 535 | `travel` with `past_enemies`: "Break contact along surveyed pathgrid route to Lady's Mantle" | 46 |
| 536 | `survey` Chorrol, a plan step | 26, dead right after |

No blow was struck at either enemy.

## Cause
After a run that did not help, `moves.listed` (#446) drops only rows with the action `retreat`. `situation_v1/options.py:591-610` offers the same run as `travel` with `past_enemies: True`, and that row stays. Its forecast (a quarter of the losses, 0.3 of the risk) does not look at how fast they are.

## Proposed fix (owner of `rt_play/moves.py`: Team 1)
Where `retreat_pointless(seen)` holds, also drop rows that are not from the plan and have `past_enemies`, unless they lead through a door. One rule for both names of the same run.

## Resolution
Fixed in PR #457 (`5043c1a5`) in `src/vibqa/rt_play/moves.py` and `src/vibqa/rt_play/pilot.py`:
- Added `_through_door(row, seen)` matching `way_back`, `withdraw_via_*`, `go_to` targeting a `DOOR` / `leads_to` ref in `nearby`, or `travel` `option` matching a `DOOR` / `leads_to` row in `survey`.
- When `retreat_pointless(seen)` holds in `moves.listed()`, suppress non-plan `past_enemies` rows unless `_through_door(r, seen)` is true (before `_no_lost_cause`).
- In `pilot._getaway_spent`, preserve `_no_getaway` across exterior grid-cell seams when `P.is_interior(obs) is False` and `world.same_space(bad_cell, here)` while `bad_foes <= now_foes`.
- Tests: `test_ai1155_pointless_retreat_drops_overland_past_enemies_but_keeps_doors_and_plan`, `test_ai1155_no_getaway_persists_across_outdoor_grid_seams_only`.
