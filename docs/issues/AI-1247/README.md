**AI Play Issue.** Two stone blocks open to a carved stone in the pack, and our map did not know them: walks ran into them, and a quest was put aside in the minute its block opened.

## Seen
- `vanilla_new_knight_057`: three attacks of 46 s at the block `00090AA4` in the High Fane of Malada.
- `vanilla_new_knight_058`, step 38: the walk to the cask with the Crown of Lindai ended "stuck" at the block `000A787C`, with the carved stone in the pack. The planner opened it in step 42. Step 38 had already counted as a failure: in step 43 "Secrets of the Ayleids" was put aside for 24 hours ("you have worked at it for 160 decisions, and it did not move"), and they left without the crown.

## Cause
Gates are found by what their script says of the paths (`EnableLinkedPathPoints`). The scripts of these two blocks (`MS22MaladaInnerDoorScript`, `MS27LindaiInnerDoorScript`) say nothing of them. They take the stone, move aside and set `done` to 1.

Counted over all scripts that ask for an item when used: only these two are blocks on a path that moves aside and were missing.

## Fix
`levers._takes`: such a block is a gate like the others. It names what it asks for, it is its own switch, and `done` in the save tells whether it is open.

## Open
The brake for quests that do not move (AI-1119) should take a gate that opens for the first time as progress.

## Second part (#558)
The brake now takes a gate that stands open for the first time as progress for the quest she is on, like a new room. Each gate counts once. Counted before building: six careers, three days, 114 quests put aside, 4 of them within 25 steps after a gate had opened.
