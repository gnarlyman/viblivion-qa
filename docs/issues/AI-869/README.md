# Runs at the enemy while a heal holds the hands, and does not strike

**Classification:** AI Play Issue. Not a game issue. From ticket #9 ("agent combat needs work"). Build 398.

## What was seen
Elara starts a healing spell and runs at the enemy as if to strike, and no blow comes. The same with the shield up. It looks like a missed blow.

## Measured (four sessions, 458 fights)
- Blows that are really struck nearly always land. What looks like a miss is a run-up without a blow.
- 705 run-ups ended within reach. In 146 a heal had been cast on the way and no blow followed.
- A cast holds the hands for 102 frames (1.7 s). The health comes after 35.

| Melee enemy 200 to 350 off at the cast | Casts | Health lost during it |
| :-- | --: | --: |
| Ran into its reach | 192 | 12.0 |
| Kept off | 29 | 4.2 |

A heal gives about 23.

## Cause
The game reports a cast with the same action codes as a blow (2, then 3). The rule "stay with the enemy until the blow has come down" (AI-787) took the spell for a blow and ran in.

## The shield
Shield up and moving forward is 2 to 4.5 % of the fight time. A raised shield near the enemy is meant: its blow meets the shield, it recoils, and then comes the blow. Of 1,651 blocks 836 were followed by one within 2 s. In most others the enemy went on striking (388) or its blow staggered the character (244). Whether to strike into the enemy's wind-up with a fast weapon instead needs trials in the fight lab. Those are off.

**Fix:** PR #138. The table is from six sessions (555 casts), the counts of run-ups from four.
