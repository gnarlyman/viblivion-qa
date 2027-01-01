# "There is no way to it" in a room whose path data ends short of the enemy

**Domain:** AI play, fights (`play/reach.py`).

## What happened
`vanilla_new_good` (Brienne) fights Mankar Camoran in Carac Agaialor. He stands before his throne at (3550, -482, 9825), 488 units from the last path point of the cell. `attack` ended "unreachable" in 055 t541, 056 t1 and t15 while they ran at him over open floor and got nearer (830 to 310 units). He used the time to heal.

Both judges were blind there: the game's own path test (`can_reach` 0) and our map of paths use the same path data. Later in 056 they stood at (3550, -455) and struck him, so there is a way.

## Fix
Where no path leads to an enemy in a room, the floor itself decides (`footing.over_floor`, the same floor map the duel already walks by). A new look only when one of the two has moved 150 units.

## Evidence
All "no way" marks of the last 42 sessions (six careers), rooms only, no path: with a way over the floor 42 of 74 enemies were within 300 units in 20 s, without one 23 of 108. Under the open sky it tells nothing (5 of 22, 10 of 43), so it is not asked there. A look takes 0.05 to 0.9 s, 0.2 on average. Tests: `tests/test_play_reach.py`, `tests/test_play_solid.py`.

## Open
Fights against a foe who heals himself still end as "hopeless" (AI-1083).
