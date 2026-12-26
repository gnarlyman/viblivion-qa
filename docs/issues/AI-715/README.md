# AI-715: A new plan in the middle of a fight, only to say whom to strike

**AI Play / Token use** · fixed in code and tests · found on 2026-12-26 in `rt_shara_53`

The planner wrote 48 plans in 40 minutes, at about 12,000 tokens each. For 19 of them the decision model had said that the plan no longer fits. Nine of those 19 came with enemies about. Most of the nine put "attack this one" in front of the old steps. The decision model picks whom to fight by itself.

**Fix**, for every character: with enemies near and steps still open, the decision model has to say so twice in a row before a new plan is asked for.

**Measured on recorded choices:** `rt_shara_53` would have needed 6 plans fewer of 48, `rt_life_45` 2 of 32, `rt_life_44` 2 of 13.

Test: `tests/test_rt_play_life.py`.

Open: not yet seen in a new game run.
