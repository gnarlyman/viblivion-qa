# AI-629: Five minutes at a door that nobody can open

**AI Play** · fixed, checked against the game data · seen in `rt_life_14`, turns 1120 to 2100

The ghosts of Sancre Tor come out of a door behind a wall of the Catacombs (`000344AF`). By the map it was the nearest way to the Entry Hall. Mazgra stood at the wall and searched for the door with the crosshair 14 times, and four plans were written about it.

**Cause:** the door asks for a key, and the record names none. The indexes took it for an ordinary door.

**Fix, for every such door** (`esm_names.sealed_doors`): a door is no way anywhere when its lock wants a key that does not exist, no script speaks of it and no add-on changes it. Two doors that lead to each other share one lock, so both are left out. That is 28 of the game's doors, most of them copies of doors in the Imperial City. Every place still has another way in. The door to the Orrery stays, as its add-on opens it.

The way out of the pool is now: Catacombs, Hall of Judgement, upper floor of the Entry Hall. Mazgra found the same one herself later.

Test: `tests/test_play_reciprocal_key.py` (`test_a_door_nobody_can_open_is_no_way`).
