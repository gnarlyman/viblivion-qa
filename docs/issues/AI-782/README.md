# AI-782: Started again in the middle of a lost fight

**Type:** AI Play / Careers. **Status:** fixed in code and tests. Found on 2026-12-26 in `batch1_neutral_012`.

**Seen:** Veyra died in Fort Blueblood. The career went on from her newest save. That was made during the flight, on going through a door, with 38 of 111 health and the pack behind her. She lived 51 seconds.

**Cause:** a save on entering a new area is made even with enemies on her heels, so that a long way is not lost. After a death the newest save is always the first choice.

**Fix, for every character:** a save now notes whether she was being hunted, and with how much of her health. After a death, one with less than 60% is taken only when there is no other (`career._after_loss`). Older saves have no such note and count as before.

**Tests:** `tests/test_play_career.py`.

## Seen again on 2026-12-27: the save had no mark

`batch1_neutral_041`, build 393. An Ogre (`FF0030EE`) had chased Veyra through Fort Blueblood Halls. The save `batch1_neutral_041_t38521` was made at 23:32:03 on a skill notice:

- 127 of 338 health (38 percent)
- the Ogre is in `nearby` as hostile and alive, at this step and at the 16 before it
- the trigger is `{"deferred_by": "hostile near", "event": "skill_notice"}`, **without `hunted`**

She died 43 seconds later. The career took this save as the first choice, because without the mark it counts as a good one. `batch1_neutral_042` began with the Ogre about 440 units away, could not heal ("unsafe"), and lived 103 seconds.

**Gap:** `session.py` writes `hunted` only when `pursuit.pending` holds, and that was not the case here, though the enemy was in view. `checkpoints.why_not_quiet` lets a save through as soon as no enemy is within `QUIET_HOSTILE_RANGE`.

**Possible fix (not tried):** write the mark also when a living hostile is in `nearby`, whatever its distance. Add this case to `tests/test_play_career.py`.

The next save (`batch1_neutral_042_t00057`, 72 percent, marked) was used for `batch1_neutral_043`. Nobody was behind her there, and she healed to full.
