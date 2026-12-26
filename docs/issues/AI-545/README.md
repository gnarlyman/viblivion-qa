# AI-545: She left the cave without the man she had come for

**AI Play / `rt-play`** · fixed in code and tests

`rt_shara_06`, Bleak Flats Cave (Skingrad Recommendation): Shara had killed the zombies around Erthor, and he would not come before all of them were
gone. Sonnet's next step was right: "ask 0002D743", kill the rest, ask again. She set out for Skingrad without him.

- The step named Erthor by reference. Two rooms away he was not near, so the step could not be done and was not on the list. Now the way to
  the person takes its place, and the step stays open until she has talked to him (`RtPilot._elsewhere`).
- "Travel to Adrienne", from a look-up for the plan before, was still on the list and won with 30 percent. Look-ups for an older plan
  are dropped.
- 30 percent is doubt, and in doubt she waits for a new plan. In the six seconds of rest between two plans she did not. Now she does.
- An enemy ended the walk to Erthor, a rule of `onward` then waited to see whether somebody comes, and "danger" passed for the end of
  the walk: a failed step. Such waits no longer count, and "danger" breaks a step off instead of failing it.

Tests: `test_a_step_with_a_person_who_is_not_near_begins_with_the_way_to_them`, `test_what_was_looked_up_for_an_older_plan_is_off_the_list`,
`test_in_doubt_she_stays_until_the_plan_is_there`, `test_a_short_wait_afterwards_is_not_how_the_walk_ended`.
