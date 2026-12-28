**Classification:** AI Play Issue (not a game bug). Observation, not fixed: needs a measured fight comparison first.

## What happens
`batch1_neutral_052`, turn 9 (Fort Blueblood Halls, build 397). Veyra fights two Ogres with 494 health each for 150 seconds and dies.

- She deals 618 damage in all: the Ogres end at 247 and 124 health. One of them could have been dead about 20 seconds before her death, when she still had about 110 health.
- She changes her target 10 times.
- She took 13 healing potions (780 health) and healed by magic 13 times (23 health per cast).

## How common
Fights against 1.5 or more enemies on average in 71 recorded sessions of the three careers: 11 ended in her death. In 3 of these 11 (`batch1_good_032` t25276, `batch1_good_038` t1061 and this one) she killed nobody although her damage was enough for the weakest enemy she struck. In the other 8 this was not so.

## Cause
`duel._pick_opponent` keeps the target, but leaves it for one that presses her when the target is out of reach, and `SWITCH_OPEN` turns to whoever has just recoiled. `focus` (least health first) is on only in the engagement mode.

## Next
- Compare the rule with and without `focus` in fights from the same save. That needs the fight labs, which are stopped at the user's request.
- Until then no change: 3 of 11 is not enough to say that focusing would have saved her, and striking the one that recoils is worth something too.

## Not a mistake here
She died with full magicka (206). With two enemies in reach a cast gives 23 health, and one blow of an Ogre costs about 28, so `heal_pressed` holds it back.
