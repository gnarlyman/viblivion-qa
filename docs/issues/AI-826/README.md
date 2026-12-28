**Classification:** AI Play Issue (not a game bug)

## What happens
`batch1_good_049`, turns 24 and 27 (Fangs of the Serpent, build 397). Elara runs for cover (`evade`) from Undead Akaviri Soldiers. Twice the walk ends with `hostile_near` after one step, 0 units moved. She was in view of all of them when she chose it. She then fights four soldiers of 352 health each and dies.

Between the two failures the same move ran for 14 steps, and she gained about 200 units on all of them.

In 63 sessions of the three careers: 29 such moves, 5 ended this way, always by an enemy that was known before. Three of them after one step.

## Cause
`skills._travel` calls an enemy new when it is within 450 units now and was not at the start. A pursuer 505 units away passes that line with the first step.

## Fix
`evade` and `rejoin_path` remember who was after her when she set out. Only another enemy, or lost health, ends the walk.
