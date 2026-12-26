# AI-749: A notice of a new rank ended a fight

**Type:** AI Play / Combat. **Status:** fixed in code and tests, not yet seen in a run. Found on 2026-12-26 in `rt_shara_60`.

**Seen:** Shara was fighting a Dremora Kynreeve when "As a Master of Heavy Armor …" came up. The fight ended with `menu_opened`, the notice took a decision of its own, and the fight began again from the start.

**Cause:** The fight clicks such a notice away and goes on. It looked for the notice only when the game had ended the step because a menu opened. This one came up with the last frame of a step, and the game reported "completed".

**Fix, for every character:** Whatever ended the step, an open menu is checked for the notice. Any other menu still ends the fight.

**Tests:** `tests/test_duel_promotion.py`.
