# AI-664: Stood still at the end of a plan until the next one came

**AI Play / Planning** · fixed in code and tests · found on 2026-12-26 in `rt_shara_41`

`rt-play` orders the next plan while the last step of the old one is under way. That worked only when the last step was a long one, such as a walk. Many plans end with a look on the map or a heal, which take no time. In `rt_shara_41` she waited 20 times for more than two seconds, 206 of 3,143 seconds in all.

**Fix:** the next plan is ordered as soon as the last step that takes time begins, if only quick ones (`survey`, `heal`, `protect`) come after it. Brewing, searching, practice, repairs, selling and waiting count as steps that take time too.

Test: `tests/test_rt_play_life.py` (`test_a_plan_is_asked_for_while_the_last_long_step_goes_on`).
