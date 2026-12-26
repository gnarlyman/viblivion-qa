# AI-653: Up the gate tower: doors drawn by lot, and the door of another floor

**AI Play / Navigation** · fixed in code and tests, not yet seen in the game · found on 2026-12-26 in `rt_shara_39`

Shara had the way up the Flesh Spire and still walked out of the tower. Three causes:

- **Doors drawn by lot.** The game decides where some doors of the gate towers lead when they are first used. The search took every possible end for real, so it named a Sigil Stone in another tower, reached by the portal.
- **The door of another floor.** "Dead Halls" was the fifth row of a list, and only the first four said on which floor their door is. She pushed at a wall for 11 to 15 seconds, below a door 680 units up.
- **Two doors in a row.** Behind the first door she looked for the last one, in the wrong room, and called herself lost.

**Fix, for every character and tower:**

- The search first uses only doors with a known end. Doors drawn by lot count only for what nothing else reaches. The plane she came to by a gate is remembered.
- Of things with the same name, those without a way are left out when another one has a way. People stay in the list.
- Every row of a search says which floor its door is on. A walk to a door more than 300 units above or below ends at once, and she takes the doors to that floor first.
- She goes on door by door until she is on the right floor.

Tests: `tests/test_play_planes.py`, `tests/test_play_world.py`, `tests/test_play_onward.py`, `tests/test_play_walk_world.py`.
