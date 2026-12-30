**Harness issue (AI play).** `batch1_good_143`, 2026-12-30, Priory Undercroft (Knights of the Nine, stage before 50).

## What happened
The ghosts of the knights challenge the player one after another, and each has to be beaten (`NDSirCasimirScript`: `OnDeath` sets `SirCasimirDefeated`). Elara beat Sir Gregory at t7966. Sir Casimir attacked by script at t7985. The harness took this for a friend whom a stray blow of Elara's had hit: three times `yield` (`refused_peace`), then only running away, for 400 turns and about 80 health. The planner said so itself (incident 76).

## Cause
`companions._notice_turned` asks for a target of Elara's own blow (`strikes_at`), a friend who lost health and is hostile now. `strikes_at` is set by each attack and never cleared, so it still named Sir Gregory 1,600 frames after the fight. Casimir had lost 3 health to the shield before the next look at him.

## Plan
A blow meant for somebody else needs somebody else: count it only if the one Elara was striking at was still a living foe in the look before.

## Fixed in #248 (`2c97930b`)
A stray blow counts only if the one Elara struck at was still a living foe at the look before. Replay of the recorded fight: old rule marks Sir Casimir as a friend, new rule nobody. Incidents 76 and 77.

## Seen live
`batch1_good_144` on the new code: Sir Gregory beaten, Sir Casimir attacked and beaten at t850. No yield, no flight.
