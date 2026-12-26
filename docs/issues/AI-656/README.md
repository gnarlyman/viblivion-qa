# AI-656: Walls of Ayleid ruins that open only from behind

**AI Play / Navigation** · fixed in code and tests, not yet seen in the game · found on 2026-12-26 in `rt_life_23`, and every earlier run in Miscarcand

Miscarcand's Great Welkynd Stone lies in Morimath. The nearest door there is behind a stone wall that sinks only when somebody comes from the other side. Mazgra stood before it, looked for a switch, and rode back and forth between Miscarcand and Cloud Ruler Temple. The right way is through Sel Vanua.

**Replaced by [AI-661](../AI-661/README.md):** the condition "when there is another way round" was wrong. Mazgra kept going to a gate for which none was known.

**First fix:** such walls are found in the game data (`levers.py`): a wall whose openers all lie behind it is shut from this side, when there is another way round. The door behind it is then no way in.

**Checked over the whole game:** 34 doors in about 20 ruins now count as shut from that side. All but one have another way. For Hame Wendesel to Hame (`00041DD5`) the check found none, so that one is still tried.

Tests: `tests/test_play_levers.py`.
