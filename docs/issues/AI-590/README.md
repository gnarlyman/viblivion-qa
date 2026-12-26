# AI-590: She walked at the parapet of the University bridge

**AI Play** · fixed, checked against the game data · seen in `rt_life_08`

"A Mage's Staff" sends her to Wellspring Cave, on an island in Lake Rumare. She took the map to the Arcane University, left by its gate, and got stuck twice at the same spot. She went to Cheydinhal for another way round, and there the map sent her back to the University. In the end she walked all the way from Cheydinhal, because the planner asked for that.

**Why:** the University's gate opens onto the bridge to the Arboretum, 1,300 units above the ground. The path data has 21 points up there, joined to nothing else. The way to the cave was reckoned in a straight line, over the parapet. That also made the University the nearest stop on the map.

**Fix:** a high place of the open world counts as a place of its own, which only its doors lead away from (`World.high_places`). A place is high when a door stands on a part of the paths with at most 100 points, and all other paths within 900 units are at least 800 below. There are three in Tamriel:

| Place | Doors |
|---|---|
| The University bridge | The Arcane University, the Arboretum |
| Roof of the Chapel of the Brethren | Trap door |
| Top of the Anvil Lighthouse | Trap door |

Searches, exits, door routes and the estimates for the map all go by it.

| From the University gate | Before | After |
|---|---|---|
| Way to Wellspring Cave | straight on, 19,000 units | by the Arboretum, 3 doors |
| Walk from the stop "Arcane University" | 19,000 | 49,900 |
| Best stop of those tried | the University or Fort Urasek | Fort Urasek, 16,000 |

**Not yet seen in the game.**

Tests: `tests/test_play_world.py` (`test_from_a_high_bridge_only_its_doors_lead_on` and the three after it).
