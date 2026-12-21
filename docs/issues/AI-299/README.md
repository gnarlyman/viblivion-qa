# AI-299: a schedule in another town still told the model to wait where it was

- **Domain:** AI Play / schedules (`src/vibqa/play/vision.py::schedule_hint`)
- **Status:** Harness fix in place; live check pending.
- **Seen in:** Haiku v17bx `20261219_084334_4717`, build 135, goal `kvatch_gear`. The run ended `stalled` at turn 17.

## What happened

- After AI-298, `survey "living Modryn"` listed every Modryn Oreyn place with `town: Chorrol`. Haiku even wrote "Schedule puts him at Chorrol Guild" into its plan.
- The same reply still carried `if_not_seen_now`: "This survey is where they should be now... wait about 6 hours". Haiku stayed in the Skingrad Fighters Guild making short waits until the stall detector ended the run.

## Fix

- When every listed place names the same town and the player's current region is a different town, the survey drops `if_not_seen_now` / `not_scheduled_now` and adds `elsewhere`: `{town, you_are_in, hint}`. The hint says to travel to that town first.

## Verification

- `tests/test_play_schedules.py::test_a_schedule_in_another_town_says_travel_instead_of_wait`. Full suite: 2652 passed; ruff clean.
