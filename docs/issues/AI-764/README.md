# AI-764: The goal went on asking for a character to be made, and lessons showed raw key names

**Type:** AI Play / Prompts. **Status:** fixed in code and tests. Found on 2026-12-26 in `start_01_001` and `start_03_001`.

**Seen:**
- After Elara was made, her planner's strategy was for another class than the one she had.
- Lessons and quest entries read "To attack, &sUActnUse;".

**Causes:**
- The goal still said "Make a character of your own … are your choice". Who she had become stood nowhere in it.
- Five of the game's twelve key names were translated, the other seven were not.

**Fix, for every character:**
- Once she is made, the goal says who she is: name, sex, race, birthsign, class and skills (`creation.settle`). That also holds after a restart from a save.
- All twelve key names in `Oblivion.esm` are put into words, in menus and in quest entries (`v3.keys_named`).

**Tests:** `tests/test_play_creation.py`, `tests/test_play_clean_senses.py`.
