**Classification:** AI play issue (not a game bug: the door script does what it says)

`batch1_knight_217`, incident #544, turns 443 to 509 and on. Urzara went into the Arena, tried the way out before the match ("You may not exit the Arena until you have slain your opponent!"), killed the opponent at turn 458, and has been in there since. Every trip was refused: "every way out of here is locked: Door 00091B75 (needs a key)".

## Cause
The door's own script (`ArenaBlueDoorOutsideScript`) runs `Lock 100` when it is used before the match is over, and `Unlock` + `Activate` when it is used after it. So its lock only tells how the last try went. We took it for a lock that needs a key, and so never tried the door again.

## Fix
`told` owns the question "what does this door do when it is used". It now knows the doors to another place whose script both locks and unlocks them (`told.load_latches`): three Arena exits (`00091B75`, `00037A5F`, `0003D78F`), Summitmist Manor (`0002BE5C`), and both ends of the Dark Brotherhood's well (`0001E550`, `00026E69`).

`told.opens_by_use` says such a door is worth using, unless an enemy is near, a quest holds it shut, or she lacks the thing its script asks for (the well's key). `levers.observe_live` marks it in the observation, so `skills.locked_target` and every reader of it agree.

## Seen live, 2027-01-01
- `batch1_knight_218` (with #485): the exit opened when Urzara used it (turn 35), after some detours because of the crime mark.
- `batch1_good_215` (older code, incident #557): the same trap after the win at turn 549. Handed over.
- `batch1_good_216` (with #485 and #486): `travel Owyn` led to the exit at turn 4, and Elara opened it at turn 5 and was out.

- `batch1_neutral_217` (older code): won at turn 777, then never got out and ended as "stalled" at turn 880, about nine minutes later. `batch1_neutral_218` runs the fixed code and starts again from a save before that match.
