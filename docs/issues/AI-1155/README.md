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
