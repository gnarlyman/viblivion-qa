# AI-643: She walked in circles above the lava, between a dead end and the way out of it

**AI Play** · fixed · seen in `rt_life_16`

Mazgra ran back and forth for two minutes in the Oblivion plane outside Cheydinhal, on the way to Farwil Indarys.

**Cause:** where the mapped paths end, the walk goes on over open land. It always left the paths at their last point, the one nearest to the goal. Here that is a ledge 3,400 units above him. From there the way over land led all the way back and round the other side. On the way back she got stuck once, planned again, and the new plan began with the ledge.

**Fix, for every place out of doors:** the search over land may begin at any point of the path, with what it costs to get there. She leaves the paths where that is best, so the ledge is not visited at all, and a new plan leads the same way as the old one (`ground.round_cliffs`).

**What came of it:** in `rt_life_17` she took that one way over the rocks, and got wedged between two of them. Land without mapped paths may be impassable, as the search knows its height only, not what stands on it. The way meant for the player leads through two caves (AI-644), and doors come first where they lead there.

Tests: `tests/test_play_ground.py`.
