# A walk pushes at a door for ten minutes on the way round a switch

**AI Play Issue**, harness code. Not a game bug.

**Seen:** `batch1_good_073` (build 398), Castle Anvil, cell `00007947`, from step 5000 on. Elara set out for the Oblivion Gate, and the trip first went to the switch `0002E6F9`. She could not see it, was sent round to its other side, and walked against the closed door `0002E6FB` at (-2886, -970, 833) for more than 2,500 steps, ten minutes. Nothing else happened, and the session could not be stopped until the step was over. It repeats every time from node `batch1_good_073_t04997` with `travel` (`lab_ai861_old`).

**Cause, two parts:**
1. `skills._go_to` has a rule for things whose own body stops her: stay here and look (`held_off`). On the way round to the other side (`looked_round`, with waypoints left) nobody looks, but the rule still fires at each block and clears the memory of being stuck. So neither the closed door nor the ladder for being stuck is ever reached.
2. The check for getting nowhere (`trip.stalled`) rests while she is on an errand to a switch, and the walk's own limit is then `LONGEST`, 600 seconds.

**Fix:** the rule does not apply on the way round, and a walk that stays within 60 units for 20 seconds ends with `timeout`, on every errand of a trip. Waiting on purpose does not count.

## Fixed 2026-12-28 (PR #125, test in #126)
Replays from `batch1_good_073_t04997`, build 398. Old code (`lab_ai861_old`): the `travel` never ends. New code (`lab_ai861_new`): three `travel` steps in a row end as `shut_gate`, naming the Movable Pillar `0002E6F9` that opens the Hidden door `0002E6FB`.

## Still open: she does not get the pillar under the crosshair
From (-2888, -960, 833) she meets only the door `0002E6FB` and the wall pillar `0002E6D9`. The Movable Pillar lies at (-2945, -1038, 912). Looking up to 60 degrees to both sides did not find it either (`lab_ai861_new2`, not kept). It has to be looked at from another spot. The answer also calls this "the only way there", although she came into the castle by its normal door.
