# AI-618: She swung at a skeleton that was out of reach

**AI Play** · fixed · seen by the user in `rt_life_12`, turns 15440 to 16568

Mazgra fought a Skeleton Guardian at Sancre Tor for 68 seconds and swung 35 times. About 20 of the swings missed, all from 205 to 213 units. The hits came from 189 or less.

**Cause:** she learns her reach from the blows that land. The distance is taken just before the blow. Once she hit while running in, from 225, and took that for her reach. Misses closer than the best hit were ignored, so she never unlearned it.

The game's own rule is 128 times the reach of the weapon and half of both bodies: 163 for a longsword and a person. In 1,100 blows of 14 runs, 97 of 100 landed below that, 72 of 100 up to 10 beyond, 35 of 100 up to 20, and one in five or fewer after that.

**Fix:** no hit teaches more than the rule for this weapon and this body, and 8 units. Broad creatures keep their longer reach, because the rule counts their body.

Test: `tests/test_play_duel.py` (`test_one_lucky_lunge_teaches_no_longer_reach_than_the_game_has`).
