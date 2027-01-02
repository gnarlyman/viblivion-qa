# {ID}: A quest item behind an average lock: two lockpicks in hand, and the closet is left again and again

**Class:** AI play (locks, walks). Raw incident #742, `vanilla_new_knight_065`, Commander's Quarters in Sundercliff (`040019AF`), 2027-01-01 23:00 to 2027-01-02 00:05 MST.

## What happened
The second Enchanted Bezoar (`04001A15`) of "Unearthing Mehrunes Razor" lies behind the Closet Door `040019EB`: lock level 31 in the running game ("average"; the 0 in the file means that the game sets it), no key. Mograsha has Security 36 and 2 lockpicks, a chance of 25 in 100. They came to that door at least five times, surveyed for keys and chests, searched the dead Commander five times, and were sent on to the forge, the village and to doors of the same name elsewhere.

## Causes
1. A chest is tried at any chance when a quest waits for what is inside. A door was not (`locks._by_picks`): less than 50 in 100 counted as no chance, even before a quest's own thing.
2. `go_to` the door itself was refused: "the door 040019EB on the only way there is locked" (`trip.run`). So nobody ever stood before the lock.
3. The refusal said "too little skill or too few lockpicks", without numbers, and not that her spell Minor Latch Crack is too weak. She tried to cast it five times.

## Fix
- `quest_things.behind`: the quest that waits for a thing which this door keeps from her here. Then any chance is worth the picks, the walk leads to the door, and a survey says "your lockpicks may open it".
- The way to a locked door is never barred by that door.
- `locks.short_of`: the lock, her skill, her picks, how many would do, and the spell that is too weak.

## Open
- A miss breaks a pick. With none left she has to fetch more: nothing knows yet where lockpicks are to be had.
- The planner asked for "Closet Door" and was offered one of the same name in another place.

Counted from `events.jsonl`: Mograsha went into the Commander's Quarters 15 times between 23:08 and 00:03 MST (steps 332 to 742).
