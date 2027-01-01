**Class:** AI Play Issue (harness). Raw incident 619.

## Seen
`batch1_knight_223` t178-277, Bleak Mine, quest "Malacath": Urzara (lawful good) has to free the ogres. The cage `0009DB42` is locked (Hard). The note at the lock said "To pick this lock is a crime. Look for its key, or for another way", no option to pick it was offered, and about 100 steps went into walking to and fro, asking guards and waiting before the door.

## Cause
`alignment._behind` lets a lawful character break a lock only when a quest goes on in another room behind that door. Here the quest points at the door itself (`quest_targets` of `000146A6`: `0009DB42`, `0009DB41`).

## Change
A door that an open quest points at as it stands now counts like one that the quest goes on behind, with the same test of whether the quest is worth a crime to her.

## Open
With Security 41 and 2 lockpicks a Hard lock will hardly open. The note says how many picks to come back with. The key is with a Bleak Mine Guard.
