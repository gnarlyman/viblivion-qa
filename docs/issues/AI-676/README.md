# AI-676: Went back out for plants near where the plan was written

**AI Play / Planning** · fixed in code and tests · found on 2026-12-26 in `rt_shara_45`

A plan is written in the background while the character goes on. Shara had closed the gate at Bravil and asked for a new plan out there. It took 13 seconds, and in that time she set out for the Fighters Guild and arrived. The new plan began with "gather the plants near here before leaving", then brew, then go to the guild. So she left the guild and the town again.

A plan that comes in already skipped what she had done meanwhile, but only its first step or a flight by map ([AI-566](../AI-566/README.md)).

**Fix**, for every character that `rt-play` plays: when she has walked to a place meanwhile that the new plan names further on, the steps before it that only make sense where she was are dropped: loot, gather, listen, go to a thing, attack, activate. What she can do anywhere stays, like brewing. The planner is told what was left out. A step with a person before it is still worth the way back, as before.

Tests: `tests/test_rt_play_life.py`.
