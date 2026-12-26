# AI-617: She went to a Sigil Stone that hangs in the air

**AI Play** · fixed · seen in `rt_life_12`, turns 8851 to 9091 and 13955 to 14203

The gate at Bruma stood open. Asked for the Sigil Stone, the search named the one of the siege engine (`000CA21E`), which hangs 1,138 units above the land until the engine comes. She walked 7,000 units, stood below it and got "wrong floor", twice. The same again after the gate was closed.

It had led `rt_shara_12` out of Oblivion as well (AI-586).

**Cause:** things on this side of a gate come before their namesakes beyond it. This one is on this side, but nobody can get to it.

**Fix:** a thing of the open world that is more than 500 units above the land, and above or below every path within 800, is marked as out of reach. It comes last, and does not hide the ones beyond the gate. That holds for 100 or so of 59,605 things.

Test: `tests/test_play_world.py` (`test_a_stone_that_hangs_in_the_air_is_not_the_one_beyond_the_gate`).
