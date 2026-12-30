**Class:** AI Play Issue (planner, quest guide). Raw incident #131, `batch1_good_173`, build 408.

## What happened
"Baiting the Trap", journal stage 12: Elara (chaotic good) stood in the first observation room of Xedilian and would use neither switch ("Both trap choices violate Elara's principles"). Then came searches for an exit, fast travel and walks to other lands, one after the other.

## Cause
- The room is sealed: the gates open only once a switch has been used (`SE03TeleporterGateSCRIPT`: "Gates don't unlock until adventurers have left the chamber"). The guide did not say so.
- One switch of each room kills, the other drives the victim mad and nobody dies. The moral compass said "Never harm the innocent" and nothing about a place where every way on does harm.

## Fix
- Guide: the rooms are sealed until one switch of each has been used; which switch spares the life.
- Moral compass, for all good and neutral characters: where a quest has shut you in and every way on does harm, take the one in which nobody dies, and go on.

## Live check
Open: Elara should use "Giant Gnarl" (`00014347`) and go on to the second room.
