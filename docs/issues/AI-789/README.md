# AI-789: Hopped over the edge that the guard had kept her from

**Type:** AI Play / Navigation. **Status:** fixed by [#74](https://github.com/gnarlyman/viblivion-qa/pull/74), played. Found on 2026-12-26 in `sw_r3_2_on0` and `sw_r3_2_on1`, The Blood Feast.

**Seen:** both twins wanted to go to a Runed Portal 984 units above them. No path leads up there from where they stood. Both fell off the platform, 1,400 and 1,800 units, and lost 114 and 146 health.

**Cause:** the edge guard (AI-703) did its work: it took the forward key away five times. But the walk only saw that she did not get on, and began its "unstuck" moves. The last one is a jump. In the air the guard found no floor near her feet and let every key pass, so the next steps carried her over the edge.

**Fix, for every character:** the guard now looks at each key of such a hop, too. For the next ten steps it goes by the floor she hopped from. Jumps that are meant (climbing, a looked-up way, a fight) stay as they were. When a walk gets stuck at an edge, the answer says so, and the planner takes another way.

**Found while playing it:**

- `fall_lab_3` slid off the platform in a fight and died 2,000 units below. The guard looked only 1,500 down and took a deeper chasm for "not known". It looks 10,000 down now, counts steps toward a foe as walking, and minds the width of her body beside the way.
- That deeper look then kept her from a balcony: AI-795.
- `fall_lab_7`: a Dremora was knocked off the platform and hung in a gap 120 units below the edge. She went for it 78 times and was held back each time, 36 seconds without a blow. An enemy without a way to her, where the ground ended before her, is left alone now until it moves, finds a way or a blow lands (`reach.py`). In 38 recorded sessions with stops at an edge the rule speaks up twice, both times rightly.

**Played:** `fall_lab_7`, `_8` and `_9` fought on the platform and reached the Runed Portal. Nobody fell. `_9` died later, in the column of fire of the next room ([AI-788](../AI-788/README.md)). The rule in `reach.py` is newer than these runs and has only been checked on recordings.

**Tests:** `tests/test_play_edges.py`, `tests/test_play_reach.py`.
