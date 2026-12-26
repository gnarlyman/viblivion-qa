# AI-574: A ruin counted as a house in town and was searched only once

**AI Play** · fixed in code and tests

In a town, a room is done for three days once a search has left nothing. Any place in a region with a name counted as a town. In the Shivering Isles and on the planes of
Oblivion every place has such a name. So `rt_life_01` was told in the ruin of Xedilian that the building had nothing more for her, while most of it was still ahead.

Now only the towns themselves count.

Tests: `tests/test_play_loot.py`.
