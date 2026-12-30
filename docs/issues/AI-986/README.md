**Class:** AI Play Issue (looting, quests). `batch1_neutral_171`, build 408.

## What happened
Veyra tried the Diligence Crux `0001904B` in Milchar, Chatterhall seven times in one session (turns 4154, 7170, 11367, 11407, 12100, 12802, 12811). Each time it said "It's frozen shut." and `loot` ended "done". The quest "The Coming Storm" went on leading there.

## Cause
What a used thing says is only remembered for doors and switches (`told.note`), and a chest left shut only when it has a lock (`locks.leave`). A chest that refuses with words was in neither, and its refusal was told as a success.

## Fix
- `loot`: such a chest gives "locked", with what it said. `locks.refused` keeps it beside the locks she gave up on, and no lockpick or skill counts it as worth another try. `locks.opened` forgets it once it opens.
- `quest_things.rows`: a chest that stays shut no longer hides the other thing a quest waits for.
- So the existing rule of the pilot (`locked_away`) stops the way back there and says why.

## Evidence
Lab `lab_frozen1` from Veyra's own save at the chest: `loot` ends "locked" with "It's frozen shut." Tests in `test_play_loot.py`, `test_play_quest_things.py`.

The puzzle itself needs a held torch: AI-985.
