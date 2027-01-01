**Harness issue (AI play).** Asked about by the user: "Why didn't Mograsha fast travel to the location they just went? It was previously discovered."

**Seen** in `vanilla_new_knight_055`, step 382 (turns 17831-18925): from the mouth of Sandstone Cavern to Whitmond Farm, 66,479 units on foot, 13,908 frames (almost four minutes). The farm was on the map as a place for fast travel (`map_icon_row 2`) in every look at the map of sessions 054 and 055.

**What happened**
1. Turns 17831-17833: `preparation.ride` opened the map and clicked the farm. The game refused: `FF009D6B` (base `00009D6E`, 287 health) had come out of the cave behind them and stood 62 units away. The game allows no fast travel with enemies near.
2. The step said `past_enemies`, so they set out on foot with the enemy behind them. `trip.heed` looks at the map again only 4,000 units from there and with no enemy about. Other enemies (wolves and worse) came up one after another, so that hardly ever held.
3. The map was opened again at turn 18873, 3,100 units before the farm.

**Wanted:** who is refused the map for an enemy beside them, and has a long way to go, deals with that enemy first (if it can be beaten) and then takes the map. Walking past enemies is right for a short way, not for one the map would spare.
