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
