# AI-642: Armor and weapon rules were made for a knight only

**AI Play** · fixed in code and tests · found on 2026-12-26 in `rt_shara_35`

Looting, buying, selling, storing, free gear, mending and the goals asked for "heavy armor" and for "Blade" in about 25 places. Both characters are knights, so nobody noticed. One in light armor would have sold what suits it and worn what does not.

**Fix:** `kit.py` answers what suits a character: the armor and weapon skill among its majors, else the one with the higher rank. All these places ask it now. The armor to reach before a hard fight has light values too, those of chainmail.

**Found with it, when all her gear came back after the dream:**
- She put on the Dwarven Helmet, and then the Iron one, which is weaker. It fills one slot less and was compared with nothing. Now one set is put together, the best piece first. A better piece also replaces one that fills fewer slots.
- Her sword stayed in the pack, and it took four decisions to draw it. Now an empty hand gets the best weapon of the pack along with the armor. That also helps after a prison.

**Open:** the plan for a level (`leveling.py`) still takes Heavy Armor and Blade for majors and Blunt for a minor. It needs the same before a character with another class is made.

Tests: `tests/test_play_kit.py`.
