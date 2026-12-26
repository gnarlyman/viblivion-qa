# AI-648: Rocks and stone blocks across a mapped path

**AI Play / Navigation** · fixed, seen working in the game · found on 2026-12-26 in `rt_shara_35`, `rt_shara_36` and `rt_life_22`

The game's paths say where people walk, not how. Three places held the characters up for minutes:

| Place | What was there |
| :--- | :--- |
| Plane near Anvil, before the door `0009BDE0` | the path goes up a rock 106 units high and too steep to walk |
| Plane outside Cheydinhal, middle ledge | a stone block 88 units high lies across the path |
| The same plane, higher up | a fight ended over the edge, with the path 700 units overhead |

The ways out of a corner (jump, step aside, plan again) were tried blindly.

**Fix, for every character and place:**

- `play/nif.py` reads the collision shapes of the game's own models (5,448 models, 9 seconds, once).
- `play/solid.py` makes a map of what is around her from the land and the 704,528 placed solid objects, and searches a way in it. It uses the engine's own rules: she steps up 31 units, walks up 47 degrees, and needs 112 units of room above her feet. A jump reaches 112 units up, and a drop of 500 hurts nobody.
- `play/footing.py` walks, jumps and drops along that way. It is asked when a walk is blocked, and when the next point of the path is far above or below her.
- Right against a wall she presses on until she is over its edge (`climb.onto`). She let go too early before.

**Checked:**

- The map agrees with recorded steps: 119 of 119 in a dungeon, 239 of 241 in a cave.
- Making the map takes 0.2 to 0.5 seconds, the search 0.1 to 0.5.
- `rt_life_23` started right at the stone block, was over it on the first try, and found Farwil Indarys. No run had got to him before.
- `rt_shara_37` was up the rock on its second try and went on into the tower. The first try failed because the jump was 113 units wide and only 110 were allowed. That is fixed too.

**Open:** she sometimes walks up slopes of 60 degrees in the game, step by step. The map calls them too steep.

Tests: `tests/test_play_solid.py`, `tests/test_play_climb.py`.
