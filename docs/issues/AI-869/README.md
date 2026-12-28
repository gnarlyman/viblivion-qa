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

## Fight lab, 2026-12-28: striking into the wind-up does not pay

72 fights on build 398 (`duel_survival_a_*`, `tools/duel_survival.py`), Elara from `batch1_good_084_t05075` in the Testing Hall. Three styles, three plain Daedric blades (dagger, shortsword, longsword), four foes, two starts each. `windup`: strike a foe in reach while it winds up, in place of the shield. `always`: strike whenever it is in reach.

The 54 fights with a Daedroth, a Xivilai or a Clannfear (all won):

| Style | Health lost per fight | per 100 dealt | Damage a second |
| --- | --- | --- | --- |
| shield first (as now) | **63** | 25 | 13.5 |
| `windup` | 75 | 29 | 12.7 |
| `always` | 81 | 32 | 12.6 |

Paired by foe, blade and start: `windup` costs 12 more (standard error 11), `always` 18 more (12). Neither is proven worse, but neither shows any gain, and they do not kill faster. **Decision: the shield stays. No change.**

The fourth foe, a Dremora Markynaz, casts and keeps away: 7 of 18 of these fights ended without a kill (6 timeouts, 1 out of reach), in all three styles.

## Live check, 2026-12-28

Same measurement on the eight sessions since the fix (`batch1_good_087` to `_089`, `batch1_knight_086`, `_087`, `batch1_neutral_091` to `_093`), 194 casts in all.

| Melee enemy 200 to 350 off at the cast | Before | Since |
| :-- | --: | --: |
| Ran into its reach | 192 of 221 | 6 of 22 |
| Health lost, ran in | 12.0 | 6.3 |
| Health lost, kept off | 4.2 | 0.4 |

Elara alone: 0 of 7. The sample since the fix is small, but the change in how often is large.
