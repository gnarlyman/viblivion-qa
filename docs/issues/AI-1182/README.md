**Classification:** AI play issue (`rt_play/pilot.py`, `_go_on`)

## What happened
Veyrala died in Fallen Rock Cave in `vanilla_new_evil_069` and again in `070`. Session `071` began from an earlier save, in an inn in Skingrad. The note said: "That makes 2 times. Leave this place for later: do something else".

| turn | clock | what |
|---|---|---|
| 0-9 | 11:01:29 to 11:02:06 | the old plan's step "travel Unfinished Business": out of the inn, fast travel, into Fallen Rock Cave, up to an enemy |
| 10 | 11:02:08 | the new plan takes over: "Leave Fallen Rock Cave for later; its wraith has killed us twice" |

The planner needed 13 seconds. The old plan had put the character back at the place of both deaths by then. (`situation/plans.jsonl`, first row: `taken_over` 10. `situation/plan_state.jsonl`, first row: old steps under the note to leave.)

## Cause
`_go_on` takes up the steps that stood when the save was made, and puts the note of the death in front of their strategy. It drops them only when the first step is an `attack`. It does not ask whether the steps lead to the place that the note says to leave.

## Idea
When the loss says to leave a place for later, take up the strategy, focus and expedition, but not the open steps of the quest that led there. Wait for the new plan, or do harmless things until it comes. After a first death the old steps may stay as they are.
