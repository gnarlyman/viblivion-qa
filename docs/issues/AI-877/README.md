# Walks stop again and again for an enemy that paces behind a shut wall

**Classification:** AI Play Issue / enemies out of reach (`play/reach.py`). Not a game issue. Seen on build 399.

## What happened
`batch1_neutral_097` (Veyra), Morimath, decisions 48-61: a Dread Zombie (`FF00507E`) in the closed room behind the pressure plate. Walks ended with "an enemy is coming", attacks with "unreachable" or "there is no way between you", in turns, for 14 decisions. The same in `batch1_neutral_094` and `_095` with `FF00507F`, three stops each.

## Cause
The game's own flag said "cannot reach" at every step. Two rules overruled it:

1. **Pacing.** An enemy that comes nearer by its own steps counts as on its way. The zombie walks up and down its room, so every second turn counted.
2. **The map.** The path map led to it, through walls that only the plate opens. Nobody had seen them open.

## Measured
- 269 `batch1_*` sessions: 43 walks stopped by an enemy that had been judged out of reach at most 15 decisions before.
- 157 sessions, enemies that "come" while the game sees no way, further than 300 units: on new ground 191 of 463 were beside the character within 20 seconds, on ground they had walked before 40 of 398.

## Fix (PR #150)
- Such an enemy is on its way only if it gets nearer than it would have been at any place where it was in the last minute.
- A way whose only gate nobody has seen open is no way, as long as the game says so too.

Replay of `_097` with the real map: counted as an enemy in 24 of 612 steps, 133 before. It counts again at once when the plate opens the wall.

Tests: `tests/test_play_reach.py`. Live check pending. What remains: about two seconds at each first meeting, in which a walk can still be stopped once.
