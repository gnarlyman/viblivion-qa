# AI-755: An open wall counted as shut, and Mazgra could not leave the cave

**Type:** AI Play / Navigation. **Status:** fixed in code and tests, not yet seen in a run. Found on 2026-12-26 in `rt_life_53`.

**Seen:** In Hrota Cave a rock wall opens by itself when somebody comes near it from one side. Mazgra had walked through it twice. Later the harness said the way out was "shut off by the Rock Wall, and no switch for it is known", and there was no route to the exit.

**Cause:** Three gaps.

- The wall opens when somebody steps into a box that nobody sees. The harness knew only the middle of that box, and asked for a step within 60 units of it. This one is a sheet about 290 units wide and 50 thick across the passage. Mazgra went through it 60.6 units from its middle.
- Whoever walks from one end of a gate straight to its other end has seen it open. That counted only for gates that the game's path data names, and not for this one.
- The session began from a save behind the wall, with no memory of it being open.

**Fix, for every character:**

- The harness knows these boxes in their real size, turn and place (`zones.py`). A step through one opens what it works. Of 136 plates and boxes that open walls, 62 have a known box. The others keep the 60 units.
- Walking through counts for every gate with two ends.
- When she is where no door leads except through such a wall, it counts as open. If she then finds it shut, that counts.

**Tests:** `tests/test_play_zones.py`. On the recorded steps of `rt_life_53`, the box is crossed exactly at the two walks through the wall.
