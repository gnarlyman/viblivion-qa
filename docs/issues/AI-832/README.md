**Classification:** AI Play Issue (not a game bug). Observation from one fight, not fixed.

## What happens
`batch1_good_053`, turn 164-166, Fort Strand Great Dome, build 397. Elara fights a Marauder Battlemage (148 health), a Marauder Archer and the skeletons that the Battlemage summons.

- The duel runs into its limit after 11,481 frames (about 6 minutes of game time, 4 minutes real). The Battlemage has 58 health left. She kills it 56 frames into the next duel.
- She loses no health overall (409 at the end), and she drinks nothing.
- She deals 648 damage in all. The enemies win back 150.

## Where the time goes
| Target | Steps |
| --- | --- |
| Battlemage | 1288 |
| Skeletons (20 health each, about 12 of them) | 439 |
| Archer | 150 |

She goes for the summoner first (AI-639), but it backs off to 400-1100 units, heals and summons again. When she has run after it for 10 seconds without reaching it, `caster_off` gives it up for the rest of the duel, unless it comes within reach. From then on every new skeleton draws her away from it.

## Next
See whether it happens again. If it does: let `caster_off` lapse after a while, and test that on the recorded fights.

## Second occurrence: `batch1_neutral_056`, turns 143-149 (build 397, Fort Blueblood)
A Marauder Battlemage kept its distance and summoned two more Scamps. Three attacks on it ended in `timeout` (143, 145, 148); the fourth killed it (149). Between them two Scamps were killed (144, 146). Health stayed between 316 and 368 of 368 the whole time, so it cost time, not safety. Still not fixed: act if such a fight becomes dangerous or is not won.

## Third occurrence, and a death: `batch1_good_096`, turn 462 (build 399, Exhausted Mine, 2026-12-28)

Elara (465 health) fought three Goblin Shamans and a Goblin Warlord for 11,052 frames (3 minutes) and died. 8 health potions were drunk.

| Target | Steps | Damage dealt | Health lost meanwhile | Its health: start, lowest |
| --- | --- | --- | --- | --- |
| Shaman `595D` | 289 | 106 | 204 | 308, 145 |
| Shaman `595C` | 285 | 235 | 250 | 308, 73 |
| Shaman `595F` | 238 | 29 | 208 | 308, 244 |
| Warlord `595B` | 376 | 406 | 216 | 970, 469 |
| 21 summoned creatures | 431 | 654 | 620 | all killed |

Damage is summed from step to step, so a change of target hides a part of it.

**Cause, new:** `_who_called` takes the *nearest* summoner every time. It does not look at whom she is fighting or who is already wounded. The shamans kept changing places, so she changed between them all the time (`C -> F -> C -> F` within ten steps). All three were wounded and none died, and each went on summoning.

**Next:** stay with the summoner she has begun on, and prefer a wounded one, as long as it can be got at. Test it on this recording and on the two above.

## Rule "stay on one summoner" tested, not merged (2026-12-28)

Six fights from the save `batch1_good_096_t15860` on build 404, a minute before the three Goblin Shamans and the Warlord. Same code except `duel.py`. All six have a `duel_trace.jsonl`. (Fights `_1` to `_4` do not count: they ended before the shamans or ran in classic mode, which does not use `duel.py`.)

| Session | Rule | Shamans killed | Damage to shamans | Healed back | Potions | End |
|---|---|---|---|---|---|---|
| `lab_ai832_new_5` | new | 1 | 749 | 305 | 17 | died |
| `lab_ai832_new_6` | new | 0 | 873 | 420 | 8 | time limit |
| `lab_ai832_new_7` | new | 0 | 1128 | 472 | 16 | time limit |
| `lab_ai832_old_5` | old | 0 | 476 | 40 | 6 | time limit |
| `lab_ai832_old_6` | old | 1 | 669 | 137 | 7 | time limit |
| `lab_ai832_old_7` | old | 0 | 525 | 108 | 9 | time limit |

**Why more damage does not give more kills**
- She walks after shamans about 750 units away while a summoned zombie stands beside her. In almost every slice where she blocks, another foe is within 180 units. In the first long attack she swung 7 and 21 times in about 11,000 frames (old rule 45 to 76).
- Shamans at 5 to 80 of 308 health get out of her reach and heal.
- With the old rule most of the time goes to the zombies, which are called again.

So neither rule wins this fight; the choice of target is not what decides it. The code is kept in the local branch `claude/ai-832-one-summoner` (`ff015525`).

**Next idea:** measure whether a fight gets anywhere. Attacks here ran about 11,000 frames each without a net result. When the named foes do not lose health over a longer stretch, leave the fight (door, stairs, another way) instead of drinking on.

## How much would "leave a fight that gets nowhere" bring? (2026-12-28)

All recorded career fights (369 sessions, 4,339 fights):

| Frames | Fights | Ended in a kill | Died in this fight or the next | Potions per fight |
|---|---|---|---|---|
| 0 to 1,500 | 2,873 | 75% | 2.2% | 0.0 |
| 1,500 to 3,000 | 982 | 77% | 4.1% | 0.3 |
| 3,000 to 6,000 | 374 | 83% | 4.3% | 1.1 |
| 6,000 to 9,000 | 61 | 77% | 4.9% | 2.8 |
| over 9,000 | 49 | 47% | 14.3% (7) | 7.8 |

A plain time limit would save few lives (7 of 128) and give up many wins.

**The gap in the present check:** `hopeless` in `duel.py` measures `dealt_total - regrown` over all foes. Example `batch1_knight_096` against the King of Miscarcand: 12,151 frames, 83 swings, 22 potions, 883 net damage in total, but the King himself went from 300 to 235. Damage to zombies that regenerate or are called again passed for progress.

**If built:** count only what lasts, that is health the foes still standing have lost for good and foes killed that nobody can call again. Test it on the 49 long fights: it should end the lost ones and keep the 23 wins.
