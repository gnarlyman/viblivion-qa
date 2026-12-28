# Strikes at air for a whole fight: one far hit sets the reach of the weapon

**AI Play / harness** · `batch1_neutral_080`, Pale Pass, build 398, 2026-12-28. No game bug.

**Seen**
- Veyra died to a Pale Pass Ogre Caveboss. In the last fight they lost all of their 178.6 health, and the ogre lost none.
- The ogre stood about 167 units away. All five blows of the sword fell short, and the ogre's blows of about 30 health landed.
- They were in trouble before that: five Undead Akaviri Soldiers, 300 health each, on the other side of the door, and one weak healing potion left.

**Cause**
- `Reach.landed` takes the farthest hit of the session as the reach. A lunge that hit from 216 set it to 216.
- `Reach.missed` learns nothing from a miss nearer than the farthest hit. At that time the last eight misses included seven from 161 to 209, and the other hits were at 143 or less.
- The cap from AI-618 (the game's rule for the body) does not help with ogres. It says 209, but beyond 159 only 4 of 42 blows landed.

**Measured** on 9,926 blows of 1,985 recorded fights: most kinds follow the game's rule. Ogres and `0001E5EF` do not.

Related: AI-618.

**Fixed in PR #130** (2026-12-28). Three misses short of a far hit now outweigh it. On the recorded fights this leaves out 101 of 892 vain blows and 9 of 7,782 that landed.

## Correction (PR #132)
The explanation above is wrong in one point. Veyra does not fight with a longsword but with a **Daedric Dagger** (`00035E72`, reach 0.6). The game's own rule gives it 158 units at this ogre, and that rule was right.

**Real cause:** for short weapons the learned reach had no cap. One hit from 216, struck while running in, lifted the dagger's reach past the rule. Veyra then struck from 167 for a whole fight and never hit.

**Fix:** the game's rule caps the reach of every weapon other than a longsword. The weighing of hits against misses from PR #130 is taken out, since with the cap it changes nothing.

Over 1,407 recorded fights with short weapons:

| | Landed blows kept | Vain blows kept |
| :-- | --: | --: |
| Before #130 | 6,108 | 581 |
| #130 | 6,104 | 501 |
| #132 | 6,099 | 466 |
