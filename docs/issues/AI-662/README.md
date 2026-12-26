# AI-662: Fought enemies through the bars of a shut gate

**AI Play / Combat** · fixed in code and tests · found on 2026-12-26 in `rt_life_26`

Two goblins stood behind the iron gate `00018276` in Miscarcand. Mazgra swung at them through the bars for 53, 37 and 40 seconds. No blow landed, hers or theirs. Because they were so near, every walk away from them was cut short too, and a walk that began beside them skipped the check for shut gates.

**Fix:** a shut gate between her and an enemy means the two cannot reach each other. Such an enemy is no part of a fight (`reach.py`, the same mark as for an enemy on a ledge), so walks, fights and choices all pass it by, for every character and driver. It counts again when it has come round, when the gate opens, or when a blow does land.

**Also fixed:** right beside a gate the nearest point of the path can be the one behind it. She then counted as through, and the way to the block led by three doors instead of over the drop.

**Checked on 40 recorded sessions:** 11,486 moments with an enemy behind that gate, and no blow through it. At three other gates blows did land. There the character had pulled the lever, so the rule does not apply.

Tests: `tests/test_play_gates.py`.
