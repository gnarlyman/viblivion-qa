# A lock that the quest wants her caught at is never offered to a lawful character

**AI play issue.** Raw incidents #485 and #486, `batch1_knight_213` t102â€“127, Urzara (lawful good), "Two Sides of the Coin", stage 30: to become Jorundr's fellow prisoner she must be arrested.

## What happened

- Three times `go_to 000517D2` (the locked gate of Castle Bruma Dungeon), each time "arrived". The lock was never tried.
- The note at the crosshair: "To pick this lock is a crime. Look for its key, or for another way." Trying the lock *is* the step.
- The planner's own words: travel stops for a key, and its actions have no `activate`.

## Fix

- `quest_guide.to_be_caught`: a guide step can name the doors at whose lock she is to be seen (`caught`).
- `alignment.in_sight`: the one place that says why she may open a door against the law while somebody looks on. Two reasons: she is told to leave, or her quest wants her caught.
- The note then begins with `locks.IN_SIGHT`.

**Open, `rt_play/moves.py:426` (agy):** `_lock` offers a crime-marked lock only when the note begins with `locks.UNSEEN`. It needs `note.startswith((locks.UNSEEN, locks.IN_SIGHT))`. Without that line the move is still missing.

## Checked in a game lab (`lab_arr1`)

- The gate `000517D2` picked: nobody saw it, no arrest.
- Jorundr's cell `000937E8` picked: the jailor came at once. He said: "Since we are friends, don't worry. I'll look the other way and take care of that fine for you."

That is the game's own rule (INFO `000281B9`): an Imperial guard who likes the player more than 90 pays a fine below 1,000. All guards of Bruma are Imperials. So Urzara cannot be jailed for a lock. The guide now says to leave the quest then.

## Resolution (`rt_play/moves.py`)
Fixed in PR #459 (`c4d599b6`): updated `moves._lock` to accept `note.startswith((locks.UNSEEN, locks.IN_SIGHT))` alongside #458 (`a2771197`).
- Test: `test_ai1157_lock_with_in_sight_note_is_offered_to_lawful_character`.
