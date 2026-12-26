# AI-638: Blades across the way: she ran into them, and fell from a step

**AI Play** · fixed, seen in the game in `rt_shara_35` · seen in `rt_shara_22`, `rt_shara_28` to `rt_shara_33`

The walkways of the Test of Perception have four dangers. Shara lost five lives to them.

**1. Blades that swing across.** She ran through at her usual pace and was hit. Now the harness works out from two looks how the blade swings, and she passes behind it (`swings.py`).

**2. Blades that fall from above onto the bridges.** They fall in under a second, bar the way for five seconds, and are drawn up again. A cycle takes ten seconds. She ran against each of them, jumped on top, and was cut for 18 health as it rose. Now she waits until it is high enough to pass beneath. One that is not running yet does not stop her. There are 70 of them in the game.

**3. A step of 72 units in the path.** On the way in she hops down it. On the way back it is a wall. The walk counted the point on top as reached from below, turned for the next one, and she slid along the edge into the pit. Now a point well above her is not reached until she stands on it, and she jumps up such a step at once (`climb.step_ahead`, `climb.onto`).

**4. Rocks that come down when somebody steps below them.** They hang 600 to 1,000 units above the walkway, start to fall when she is about 220 units away, and are down in one second. They cost up to 119 health and threw her into the pit three lives in a row. Now she stops as soon as something above her way begins to move, and goes on when it lies still. The place they hang at counts, not the one in the game's data: the second heap is turned round and falls 300 units from there. That one still cost `rt_shara_35` 51 health. The game has 39 such heaps, and the rule also holds for avalanches, falling columns and swinging logs.

All four hold for every place and both drivers.

**In the game:** `rt_shara_35` stopped before the first rocks, waited for each blade, took the Element of Perception, and finished "Through a Nightmare, Darkly".

Tests: `tests/test_play_swings.py`, `tests/test_play_climb.py`.
