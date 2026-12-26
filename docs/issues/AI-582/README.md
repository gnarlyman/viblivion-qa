# AI-582: She guarded and healed for 150 seconds without one blow

**AI Play** · fixed in code and tests, not yet seen in the game · seen in `rt_life_03`

At half health she stood in reach of a Grummite Shaman Beater with full stamina. It took 10 health every 2.5 seconds, she healed 23 every 4.5, and she never struck. Three attacks ran out of time that way.

**Cause.** An enemy seen behind its guard for three ticks was taken for a "blocker" from then on, and lunges, quick blows and power attacks were ruled out for good.
The shield bash was ruled out as well: her record against this enemy put it at 1.28 health dealt for each lost, and the limit is 1.3.

**What the recordings say** (3,536 fights):

| Against | A lunge deals / costs | A power attack deals / costs |
|---|---|---|
| enemies that never guard | 10.8 / 6.2 | 9.8 / 4.0 |
| enemies that guard 10 to 20% of the time | 8.5 / 4.3 | 8.8 / 2.5 |
| enemies that guard 20 to 40% of the time | 10.9 / 5.2 | 10.4 / 2.9 |

Against the same enemies she dealt 1.19 health for each one lost before that label, and 0.56 after it.

**Fix.**

- Only a guard that is up right now keeps her from striking. What pays against this enemy is decided by her own record of blows, as for all others.
- After 6 seconds within its reach without a blow, any blow will do, also one the record rules out.

Tests: `tests/test_duel_chase.py`.
