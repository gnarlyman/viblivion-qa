# AI-547: She chose, waited a second and chose again, six times in a row

**AI Play / `rt-play`** · fixed in code and tests, not yet seen in the game

`rt_shara_06` at the gate of Skingrad, and again in the guild there. The user, watching: "choosing move, waiting a moment, chooseing move, waiting a
moment".

Why she had nothing to do, though her plan was right:

- **A step that was used up hid the ones behind it.** The plan said repair, brew, travel to Adrienne. "Repair" had ended with "everything is fine"
  before, so it was not on the list, and the steps after it are offered only when it cannot be done. Now such a step is closed, and the next one
  takes its place. After a fight there may be something to repair again.
- **"Ask", and not whom.** Sonnet cannot know the reference of somebody who is not near. Such a step now means the person it names, or the one
  the step before went to. The planner may give a name.
- **"Door opened with Mages Guild Key."** She read that, was not through the door yet, and the walk to Adrienne was given up. Now it waits
  half a second for the door.

And the waiting itself: standing by for a plan is now one wait, which ends when the plan is there, a menu opens, an enemy comes or she is hit.

Tests: `test_a_step_that_is_used_up_does_not_hide_the_ones_behind_it`, `test_a_step_that_asks_nobody_by_name_means_the_one_she_went_to`,
`test_whom_she_asked_on_arrival_she_does_not_ask_again`, `test_in_doubt_she_stays_until_the_plan_is_there`, and the key in `test_play_onward.py`.
