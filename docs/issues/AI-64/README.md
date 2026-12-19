# AI-64 · Pauses after a door crossing ran past a pursuer's arrival

_Formerly H-254._

**Harness / QA Runner. Fixed locally.**

On build 135, turn 2406 of `MQ03_guild_01` left the Rending Halls with three live hostiles nearby. The first sample in The Blood Feast had an empty actor list and a pursuit warning. At turn 2408 Terra requested a five-second pause for an active healing effect. At the end, [the scamp had followed](arrival.png). The same reference `FF0009E4` had gone from 334 units on the original side of the door to 187 units on the new side. The next attack left the player with 18 HP. The same actor appeared again after the return to Rending Halls.

The [session](../../../src/vibqa/play/session.py) now runs a requested gameplay pause in [short intervals](../../../src/vibqa/play/skills.py) while pursuit is possible. Stop on a returning hostile, another close hostile, lost observations, injury or a transition. Normal non-pursuit pauses and menu countdowns are unchanged. [One-hour recovery](../AI-63/README.md) refuses to start during pursuit.

[Tests](../../../tests/test_play_danger.py) place a living follower outside the usual close range on the second sample and stop after half a second. Dead and friendly controls complete the full five seconds. This verifies interruption logic. The original log cannot tell exactly when the follower first arrived, or whether the character would have survived.
