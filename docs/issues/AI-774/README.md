# AI-774: Ran against the same rock again and again

**Type:** AI Play / Navigation. **Status:** fixed in code and tests, not yet seen in a run. PR [#70](https://github.com/gnarlyman/viblivion-qa/pull/70). Found by the user on 2026-12-26 in `batch1_good_009` (steps 34 to 178).

**Seen:** Elara wanted to pick a Milk Thistle on the far side of a rock (`0x0017713B`). She walked the same stretch along the rock again and again, about 140 steps, and got nothing.

**Cause:** When she is held up she looks at the ground and takes another way, which avoids the spot she was held up at. Three things went wrong:

- She slides along a rock, or falls off a slope. The spot was taken from where she ended up, here about 40 units beside the stretch she had tried. The stretch itself still counted as free.
- The new way did lead round the spot, but was then cut short to a straight line right over it.
- All of it was forgotten when she looked again a few steps later.

In all recorded runs, 61 of 257 second looks took the same stretch again.

**Fix, for every character:**

- The part of the stretch she was pushed off counts as held up too, from where she left it to beside where she ended (`footing._slid_off`).
- A way round such a spot is not cut short over it (`solid.Surfaces._corners`).
- Such spots are remembered for 300 steps.

**Checked:** On the game's map of that place, the way after each of the six recorded tries no longer leads along the stretch that had failed.

**Tests:** `tests/test_play_solid.py`.
