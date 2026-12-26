# AI-612: She set out for the reward after the hunt had failed

**AI Play** · fixed · seen in `rt_life_12`, 839 s

The step "travel Necromancer" had failed and a new plan was on its way. The next step of the old plan, "travel Shrine of Meridia: once all are dead", began at once. That cost 35 seconds.

**Fix:** when a journey, a talk or a fight of the plan has failed and a new plan is being written, the steps behind it are not offered. She does what is useful at hand or stands by, for at most the usual time. A failed chore, such as a search for loot, holds nothing up.

Test: `tests/test_rt_play_life.py` (`test_what_rests_on_a_failed_step_waits_for_the_next_plan`).
