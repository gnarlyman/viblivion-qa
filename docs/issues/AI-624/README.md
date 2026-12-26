# AI-624: She ran into the same corner seven times

**AI Play** · fixed, not yet seen in the game · seen in `rt_shara_21`, turns 4447 to 4741

In the Sigillum Sanguis a fight took Shara over the edge of the ramp, down to the floor. From there every walk ended after 3 seconds in the same corner beside the ramp: seven walks, 45 seconds with the pauses between them. A step to the right, chosen by the decision model, got her out.

**Cause:** the plan was right. After each failure it left out the point she could not reach and took the next one on the floor. But all of these lie in nearly the same direction, and the steps aside of a walk took her only 15 units along. The way was free 45 units to the right.

**Fix:** when the usual steps have failed, she goes aside until the way ahead is free: 110 units to the right, then to the left, then 260 units (`play/aside.py`). She is past the corner when she is 70 units beyond it. Not with an enemy near, not over an edge, and twice at one place at most.

Test: `tests/test_play_aside.py`.
