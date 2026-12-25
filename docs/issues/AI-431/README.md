# AI-431: She put off the main quest to save the last gains of a level

**Status: FIXED on 2026-12-24, seen live.**

## Seen

`onward_try_036` was on its way to the shrine of the Mythic Dawn with 96 of 100 points of readiness. Then it left for Canvas the Castle and
kept away from every fight for more than 350 decisions. Its reasons say why: "without risking either of the two remaining major skill gains
in combat". Shara wrote the same in `shara_after_047`.

## Cause

- The readiness card said "look for no fight" while a level is almost over. That is right before Kvatch. Later it kept her from her quests,
  and a quest comes first.
- It also said "not ready for a hard fight" for want of the tenth repair hammer.

## Fix

In her own life, after Kvatch:

- The card says to look for no fight just to train or to earn, and that a quest does not wait.
- Three repair hammers are enough to be ready. Ten stay the goal for shopping.
- `attack` no longer refuses an enemy who has not noticed her, because it may be what a quest is about.

Live: `onward_try_037` took up Legacy Lost at decision 24, went to Weatherleah and killed the ogres there by decision 37, without a potion.

`preparation._level_card`, `preparation._ends_the_level`, `readiness.report`. Tests: `tests/test_readiness.py`,
`tests/test_play_chair.py`, `tests/test_play_chores.py`.
