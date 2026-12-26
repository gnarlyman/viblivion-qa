# AI-721: Every answer that was looked up led to a whole new plan

**Type:** AI Play / Token use. **Status:** fixed in code and tests, not yet seen in the game.

**Seen:** in `rt_life_47` 13 of 62 plans were asked for because "what you asked to look up is there", in `rt_shara_53` 6 of 65. In the last 16 sessions it was 44 of 298 plans, about 15,000 tokens each. 31 of the 44 began with the same step as the plan before.

**Cause:** a plan may come with things to look up. The answers led to a new plan at once, also when the plan that asked had steps to go on with.

**Fix, for every character:** with steps to begin with, the answers wait and are part of the next plan. Only a plan without steps is asked for again at once. The planner is told so and may leave `steps` empty when she can begin nothing before it knows (`pilot._take_plan`, `minds.py`).

**Tests:** `tests/test_rt_play_life.py`.
