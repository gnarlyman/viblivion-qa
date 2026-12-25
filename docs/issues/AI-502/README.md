# AI-502: Berserk switched power attacks off for the rest of the session

**AI Play / Fighting** · fixed in `src/vibqa/play/duel.py` (`_full_fatigue`, `_power_floor`)

## What happened

- She only makes a power attack while her fatigue is above a share of its full value. "Full" was the highest fatigue seen in the
  session.
- The Orc power Berserk adds 200 fatigue, and 15 more by its other effects. After one use, "full" was 499 instead of 284. From
  then on she never reached the share again, and every blow was a light one.
- `life_01_048` struck 135 of 148 blows below the floor, `onward_try_049` 163 of 178, `onward_try_050` 13 of 45 and
  `shara_after_061` 30 of 76.

This was my own mistake: the power (AI-480) came later than the rule.

## Fix

The highest fatigue is kept apart for each set of passing fatigue effects. What Berserk lifted counts only while it lasts.

Test: `tests/test_play_duel.py` (`test_what_berserk_lifted_is_no_measure_for_the_rest_of_the_session`).
