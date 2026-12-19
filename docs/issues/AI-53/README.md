# AI-53 · Unnecessary sidesteps when following a moving actor

_Formerly H-243._

**Harness / QA Runner. Fixed locally on build 135.**

In `FG_mine_02` turns 914–917 the player moved from (604, −190) to (542, −333) in Desolate Mine while Rienna ran ahead. The pathgrid included a connected corridor through (507, −416), (511, −555) and (500, −667). The remaining distance to a moving target can grow even as the player follows the path. The walker interpreted the longer route as a blockage and tried to escape at turns 918, 922 and 926. It [wedged against a rock](rock.png). The model eventually recovered with a different path point.

The walker now compares the distance to the same steering point immediately before and after each forward step. Turning in place clears the sample window. Three attempts without sufficient progress still trigger obstruction handling. This applies to any actor and route. There is no mine-specific path.

![Measured movement in the two trials](walk.svg)

## Matched controls

All started from `FG_mine_02_t00877` (SHA-256 prefix `39b270e2b0`). The first replay `FG_grid_before_01` was inconclusive. On loading this save, the group started moving later and the selected actor was still standing nearby. A 2.5 s wait before following reproduced the separation. The same six inputs were then used for both revisions. At turn 20 the player was at (606, −188) and the target at (566, −898) in each trial.

| Fixed input session | Escape attempts | Outcome of the follow action |
| --- | ---: | --- |
| `FG_grid_before_02` | 3 | [Blocked](before.png) at (574, −565) |
| `FG_grid_after_01` | 0 | [Through the door](after.png), reached (2038, −999) |
| `FG_grid_after_02` | 0 | Same endpoint and no sidestep |

Both revised walks ran to their action time limit. The fix establishes passage through this section, without claiming to have caught up with the actor. The short fixed-input sessions ended at their decision limits and do not count as quest attempts. The [test](../../../tests/test_play_navgrid_interior.py) failed on the original code for a faster actor in an open corridor and still requires a stuck result for a physically blocked player.
