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

### Seen again: `vanilla_new_evil_061`, t48–50 (23:39 MST)

- t48: full health (289), one Mountain Lion 1,077 units ahead, nobody else near.
- t49: `retreat` "Get away from Mountain Lion: out by a door or a run along the paths". 490 frames later the lion was 100 units behind and had taken 95 health. Not one blow was struck.
- t50: `attack` with 194 health left: dead after 7 blows taken.

Third death of this kind in two sessions. At full health against one faster enemy, running costs the health that the fight needs.

### Follow-up (`vanilla_new_evil_061` t49)
Fixed in PR #459 (`c4d599b6`) in `src/vibqa/rt_play/moves.py`: added `_unhurt_open_duel(cards, flees, seen)` in `_one_leave` (passed `seen` from `_world`) to avoid injecting unpriced `leave_*` when `cards` already prices an `attack` on the sole unflagged hostile in an open field at full health with no door nearby and no `retreat` card.
- Test: `test_ai1155_full_health_open_field_1v1_does_not_inject_unpriced_leave`.

**2027-01-01, `vanilla_new_evil_065` t13-19 (on #459), died.** One Clannfear (180 health) against 289 health. The one before it was killed in the same place (margin +115).
- t13 `evade` 289 -> 228, t14 `retreat` at 228 (79 %) -> 95: a run of 5,000 units with the Clannfear striking from behind ("It kept up with you"), t15 `go_to` door -> 35, t17 `evade`, t19 `go_to` door, dead. Not one blow struck.
- #459 drops `leave_*` only when an `attack` card is priced. Here `evade` and `retreat` were chosen.
Rule: from a single enemy that is as fast, running costs more than fighting; above about half health `evade`/`retreat`/door runs should not be offered (or be priced with its speed).

### Follow-up Resolution (`vanilla_new_evil_065` t13-19)
Fixed in PR #464 (`b70499a0`) in `src/vibqa/rt_play/pilot.py` and `src/vibqa/rt_play/moves.py`:
- Exposed live `ThreatPosterior.move_speed` per hostile ref in `extra_seen["foe_speeds"]`.
- Under `retreat_pointless(seen)`, also suppressed non-plan `evade` and `survey_road_escape`.
- Above half health (`>= 50%`) against a sole killable melee foe at least as fast as the player (`220 u/s`, excluding ranged foes, slow `Mudcrab`, and `behind_the_door`), suppressed non-plan `evade`, `retreat`, `survey_road_escape`, `past_enemies`, and non-crosshair door runs; aligned `_unhurt_open_duel` to the same rule.
- With fast melee pursuers present, dropped non-plan door runs whose speed-adjusted chase cost (`1.25 * exposed * dps`) is `>= hp` (when `plan`/`attack`/`heal`/`drink` remains) and annotated survivable ones (`>= 5` HP) with `(costs about N health on the run)`.
- Tests: updated `test_ai1155_full_health_open_field_1v1_does_not_inject_unpriced_leave` and added `test_ai1155_evil065_clannfear_sequence_blocks_evade_retreat_and_lethal_door_runs`.
