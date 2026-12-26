# AI-637: She drowned below the exit, with potions beside her, and opened her inventory after every pickup

**AI Play** · fixed, not yet seen in the game · reported by the user on 2026-12-25, `rt_shara_26`

In the Test of Courage Shara came down the shaft in 26 seconds, with ten seconds of air left. She stopped 112 units from the hatch, 220 from her eyes. The game measures its reach of 150 from the eyes. She turned her view about over the hatch 40 times until she drowned. Potions of Water Breathing lay in the pots she had passed.

The user also asked why she opened her inventory after each item she picked up. A check for better gear ran after every single pickup.

**Fix, for every character and every flooded place:**
- Under water she swims on until the thing is as near to her eyes as an arm is long (`skills._swim_up_to`).
- What lies near the way and helps against drowning is taken and used before the dive (`breath.beside`), and in need while she still has air (`breath.rescue`).
- The check of her gear comes once, after the last pickup, and only when something new could be worn (`loot._not_listed`, `bonuses.carried`).

Tests: `tests/test_play_swim.py`, `tests/test_play_bonuses.py`.
