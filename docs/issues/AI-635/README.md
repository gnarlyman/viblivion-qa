# AI-635: Knocked off a walkway, she walked on down into a pit that kills

**AI Play** · fixed, checked on the recording, not yet seen in the game · seen in `rt_shara_22`, turns 145 to 157

In the Test of Perception a swinging blade knocked Shara off the walkway at 242 of 297 health. She was 25 units below it and 100 beside it, and went on to the next corner of her route along the slope. Twelve steps later she touched a box that nobody sees. Its script kills whoever touches it.

**Fix, for every place with such a box:** the boxes come from the game data, by their script and the shape of their model (`pits.py`). There are 44 in six places: the Test of Patience, the Test of Perception, two levels of Arkved's Tower, Sinkhole Cave and Lost Boy Caverns. Whoever is above one and has come off the path, sideways and down, goes straight back to it, whatever the walk, the fight or the step aside wanted. Her view is not turned for it. After 60 steps without success the guard lets go.

Checked on all recordings of these places: in the Test of Patience (1,242 steps) it never fires. In the Test of Perception (362 steps) it fires on 31, all beside the walkway, among them the fatal slides of `rt_shara_22` and `onward_try_053`. On the first of them she would have run back up.

The blades themselves: AI-638. `rt_shara_28` fell from another place, a step in the path, and that is there too.

Test: `tests/test_play_pits.py`.
