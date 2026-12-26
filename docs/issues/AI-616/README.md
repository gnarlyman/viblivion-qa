# AI-616: She walked into lava and died

**AI Play** · fixed · seen in `rt_shara_16`, `rt_shara_17` and `rt_shara_18`, all behind the gate at Cheydinhal

In 120 recordings somebody got into lava three times, and died each time.

- `rt_shara_17` ran after a Dremora off a rock, 58 seconds after the start, and went on fencing down in the lava. 297 health were gone in 9 seconds.
- `rt_shara_18` walked to Farwil's body and got stuck at the foot of a wall. The body lay above her, so she looked up. Then she stepped back "for a second", and whoever looks up while swimming back dives.
- `rt_shara_16` slid down a slope on the way to a portal and never got out.

**Cause:** to the harness lava was water.

**What the game does:** lava takes 41 health a second, but only from who has the head under (`Actor::IsPointDeepUnderwater`, seven eighths of her height). On the surface `rt_shara_16` swam for a minute without a scratch. Which water burns is in the game data (`WATR`, first bit of `FNAM`): 14 planes and 47 rooms.

**Fix** (`play/lava.py`)

1. No key that leads into lava is pressed, whoever wants it: a walk, a fight, a step aside.
2. In a fight she takes the paths round it. She does not follow an enemy who stands in it.
3. Whoever is under comes up before anything else, and swims to the nearest shore that she can climb. A fight ends for that.
4. Beside the paths a walk goes round it, as it already did with cliffs.

**Where the lava is** follows from the height of the land. Rocks and bridges are not in there, so a step near a path counts as safe. Of 48,000 places in five planes where somebody once stood dry, this is wrong for 17.

**Check on the recordings:** in all three deaths the rule holds her at the edge (`rt_shara_17` 10 steps before, `rt_shara_18` 4, `rt_shara_16` 3), and at no other of 4,140 steps. From every place where they swam it finds a way out.

**Open:** in rooms the land has no height. There only the third rule holds.

Tests: `tests/test_play_lava.py`.
