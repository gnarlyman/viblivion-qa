# AI-748: A notice of a new rank ended brewing and selling

**Type:** AI Play / Chores. **Status:** fixed in code and tests, not yet seen in a run. Found on 2026-12-26 in `rt_life_51`.

**Seen:** Mazgra brewed eight potions, and the game showed "You are now an Expert of Alchemy". The brewing ended with `menu_opened`. Ten clicks by hand followed: the notice, two ingredients, a mixture the game refused, and the way out of the menus.

**Cause:** The brewing knew only the tutorial with the answer "Continue". Any other box stopped it. Selling and buying had the same gap for a new rank in Mercantile. Repairing already knew its own.

**Fix, for every character:** A notice with a single answer is clicked away, and the brewing, selling or buying goes on. A box with a choice still stops it.

**Tests:** `tests/test_play_chores.py`, `tests/test_play_market.py`.
