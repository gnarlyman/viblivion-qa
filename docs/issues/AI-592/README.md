# AI-592: She swam in circles for 90 seconds

**AI Play** · fixed · seen in `rt_life_09`, turns 1218 to 1734

In the flooded part of Wellspring Cave she turned back for the same spot again and again, with the way on straight ahead.

**Cause**

A route begins at the nearest path point, and a point counts as near only within 100 units of height. She swam at the surface. The point behind her was 92 below, the one ahead 118. Every new plan began with the one behind. The chase in a fight planned from her own height as well.

**Fix**

- A swimmer indoors plans from the height of the closest path point below her, whichever it is.
- The chase uses the same start.

With the cave's own path data, all four places tried in the water now lead to the point ahead.

Tests: `tests/test_duel_chase.py` (`test_a_swimmer_does_not_turn_back_for_the_point_that_is_less_deep`).
