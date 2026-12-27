# AI-775: The Tactics panel showed no enemies in the middle of a fight

**Type:** AI Play / AI Sessions page. **Status:** fixed. PR [#70](https://github.com/gnarlyman/viblivion-qa/pull/70). Found by the user on 2026-12-26 in the running batch.

**Seen:** "Enemies" said "None nearby" while a character was fighting, or showed where the enemy had stood when the fight began ("1093 units away, 110° to the left" for a bandit in front of her face). Place, position and weapon were as old.

**Cause:** The page showed what the session writes down of the situation model. That happens when a decision is due, and a whole fight is one decision. In `batch1_good_009` an enemy was in the game's record in 1,198 steps, and in 14 of the 157 records of the model.

**Fix, for every session, running ones too:**

- The server runs the same situation model on the last steps of the game (`situation_v1/watch.py`, about 20 ms): enemies, advice, places to fight from, position, body, crosshair. Sessions in the classic mode have it too.
- The list is called "Enemies nearby". It also has those who have not noticed the character yet, and no crowd can hide an enemy.
- Words instead of codes: the name of the place, the weapon in hand, "open country" for a cell without a name, and the advice cards.

**Checked:** In 962 steps of the three running sessions the list had exactly the enemies of the game's record. The fight with the bandit was replayed from its recording: 44 units, straight ahead.

**Also new:** The page with all sessions shows each character's name, with the level in gold to the left.

**Tests:** `tests/test_situation_watch.py`, `tests/test_ai_web.py`, `tests/test_ai_viewer.py`.
