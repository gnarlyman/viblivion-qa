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

## Fixed in #575 (not seen live yet)
- `quest_things.read` reads the `else` of "exactly one" (the second bezoar, stage 50). Of 99 quests only this one changes.
- `quest_things.behind` + `locks._by_picks`: a door with something behind it that a quest waits for is worth any chance, as a chest already was.
- `trip.run`: a locked door no longer bars the way to itself, so `go_to` arrives at it.
- `locks.short_of` tells lock, skill, picks carried and how many would do.
- `locks.pick` said `opened: true` when the last pick broke, because the game closes the menu then. Now: still shut, last pick gone.

Lab `lab_clo2` (from `vanilla_new_knight_065_t20430`): survey names the door, she walks there, the menu opens, two tries, both picks broke (chance one in four). The door was not seen open.

## Open
- Nothing knows where lockpicks are to be had.
- `loot` by ref on a plant answers "did not open" although it was harvested.

**Verified live, 2027-01-02 01:35 MST:** `vanilla_new_knight_067` (new code, handed over) went straight to the closet (step 1), tried the last lockpick (step 3, opened at the first try, no pick lost) and took the second Enchanted Bezoar (step 7). "I've found both bezoars mentioned in Drothan's Journal." The session before, on the older code, had gone around that door for 25 minutes.
