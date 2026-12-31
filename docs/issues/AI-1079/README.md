**AI Play Issue** (rule on breaking the law for a quest). Not a game bug.

## What happened
`batch1_knight_193` (Urzara, lawful good, Security 35, 57 lockpicks), "Unfriendly Competition" at stage 50, 2026-12-31. The quest goes on in the cellar of Agarmir's house. At its door `0001CE2F` (Average lock) the note said "To pick this lock is a crime. Look for its key, or for another way." `travel` said "arrived" nine times, the door stayed shut, and the session ended as stalled. 192 had left the same door before.

## Cause
A lawful character breaks the law for a quest only when there is no other way. `alignment._behind` asked `quest_things.steals`, which asks whether the quest goes on **without the thing it waits for**. This quest waits for a thing (the shovel) only from stage 90 on. At stage 50 it waits for none, and then everything that takes the quest on counted as "another way", even the very step behind the door. So every lawful character stayed outside, in each quest that asks for a thing at some other stage.

Elara (chaotic good) was let in: the question is only asked of the lawful, and of the good for a quest of no side (see AI-1057).

## Fix
"Another way" is only asked while the quest waits for a thing now (`quest_things.waiting`). Who may break the law for which quest is unchanged.
