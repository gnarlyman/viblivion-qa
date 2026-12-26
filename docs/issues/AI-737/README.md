# AI-737: They were sent to buy the tenth repair hammer

**Type:** AI Play / Goals. **Status:** fixed in code and tests, not yet seen in a run. Found on 2026-12-26 in `rt_life_43` to `rt_shara_58`.

**Seen:** The list of goals said "Repair hammers, 9/10: Buy 1 hammers, about 18 gold each", life after life. A few hammers are enough for one cave ([AI-431](../AI-431/README.md)), and a trip to a smith for one hammer is not worth it.

**Cause:** Once health and skills are as they should be, nothing put the goal off until all ten are there. Every repair uses some up, so it never stayed done.

**Fix, for every character and both drivers:** With five or more hammers the goal waits. The ones found on the way are still taken.

**Tests:** `tests/test_play_tracker.py`.
