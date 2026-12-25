# AI-413: A lingering burn broke off the one-hour wait and left its menu open

**Status: FIXED on 2026-12-24 in code and tests. Live evidence is still to come.**

## Seen

In the Sigil Keep of Kvatch, `onward_try_027` (decision 116) and `onward_try_029` (decision 6) killed their last enemy, and the harness
opened the Wait menu to restore health. It gave up at once, with the menu open. She then pressed "Wait" herself and waited for the hour to
pass: two decisions for nothing, each time. This is 2 of 275 waits in the three careers of the day.

## Cause

The wait was given up when health was not exactly the same as before the menu. A burn from the enemy's fire took 0.03 health in the two
frames in between.

## Fix

- Up to 2 health less counts as a lingering effect, and the wait goes on.
- With more than that lost, it is given up as before, and the menu is closed.

`_Recovery.unhurt` and `cancel` in `src/vibqa/play/care.py`. Tests: `tests/test_play_bed.py`.
