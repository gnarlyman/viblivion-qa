**Classification:** AI Play Issue (not a game bug)

## What happens
`batch1_knight_039` (turn 477) died to a Clannfear with a staff that never fired: 0 swings, 0 shots (AI-811, fixed since). Its fight memory kept "Clannfear: took 308 HP from you while losing only 0% of its health".

- From then on every Clannfear carried "Keep your distance and leave the area; fight only if cornered".
- In `batch1_knight_048` the plan was therefore "evade the Clannfear rather than fight it". She ran for Chorrol with it behind her and died without one blow (AI-824).
- In the last 20 or so sessions of each of the three careers Clannfears fell in 11 of 12 fights (Clannfear Runts included). The one loss is the fight above.

## Cause
`PlaySession._watch_fight` stores a lost fight without asking whether she struck at all.

## Fix
- A fight without a swing, shot or cast is not stored, and not taken over when a session's history is replayed.
- New entries say how many blows there were. Old entries with 0% and no such number are not read any more, except for enemies that heal back.
