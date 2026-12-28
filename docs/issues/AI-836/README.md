**Class:** AI Play Issue. **Status:** fix written, tests under way, not yet live.

## Seen
`batch1_neutral_057` (Veyra, build 397), Fort Blueblood Halls, 2026-12-27 22:03. Death by two ogres (520 health each), the same two as in `batch1_neutral_052`. It was close: the ogres had 74 and 196 left. 19 potions drunk (1,110 health).

1. **The plan did not know.** Turn 1: "travel Leyawiin Recommendation. Reach Manduin's Coffin in Fort Blueblood Halls". The note "You died here ... with 2 Ogre near you" exists (`career.told`), but it speaks only in the first moves after a death and in the place itself. She read it at turn 8, with both ogres coming.
   The next session, `batch1_neutral_058`, started right after the death and so was told. Its plan: "Leave Fort Blueblood after two fatal encounters with ogres ... Do not enter Fort Blueblood Halls."
2. **The move gave the cost of 3.5 seconds as that of the fight.** "Guarded on Ogre ... (costs about 19 health)", while the same request said "FIGHT OUTLOOK: To kill all 2 would take about 290 s and cost you about 751 health. You have 311, and potions for 555 more". It took 1,421.

## How often
161 `batch1_*` sessions:
- 330 attacks were chosen with a "costs about N health". Said 5 to 10: 261 attacks, median 0, mean 38, one in ten over 129, the worst 640. Said 15 to 20: 11 attacks, mean 337. Ten of the 330 ended in death.
- 60 fights with an outlook (more than 80% of what she has). First move an attack: 7 fights, 1 death. First move away: 50 fights, 9 deaths; within the same range of estimates (up to 1.5 times what she has) 1 of 7 against 3 of 30. Too few to say which is better, and nothing against telling the true cost.

## Fix
- `career.deadly`: every place that killed her and that she has not outgrown by two levels goes to the planner with each plan (`places_that_killed_you`), for all characters and drivers.
- `moves._card`: an attack carries the outlook for the whole fight when there is one. Otherwise its figure says for how long it holds ("in the first 4 s").

Not touched: at turn 12 the "stalled" note said "Running is costing HP for nothing. Fight now". By then three escapes had failed.

Tests: `test_the_planner_knows_every_place_that_killed_her`, `test_a_move_says_what_the_whole_fight_costs_and_not_its_first_seconds`.
