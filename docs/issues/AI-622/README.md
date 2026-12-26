# AI-622: She tried to get past a gate for 29 seconds, with its lever in reach

**AI Play** · fixed · seen in `rt_life_13`, turns 456 to 572

In Sancre Tor Mazgra ran against a closed gate (`00096A0B`). The lever that opens it (`00096A12`) was 380 units behind her. She jumped, stepped aside and planned new ways for 29 seconds before she pulled it.

**Cause:** the walk looks for a lever only after it has ended. Before that it uses up all its ways to get past an obstacle.

**Fix:** when she is blocked, looks at a gate and a switch for it is in reach, the walk ends at once and the lever is pulled (`levers.stops`). This happens once per gate and trip. A switch on the other side of the gate, or something else in the way, changes nothing.

Test: `tests/test_play_levers.py` (`test_with_the_lever_in_reach_she_does_not_try_to_get_past_the_gate_first`).
