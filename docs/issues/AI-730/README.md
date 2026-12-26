# AI-730: Asked the same rulers for soldiers twice

**Type:** AI Play / Goals. **Status:** fixed in code and tests, not yet seen in a run. Found on 2026-12-26 in `rt_shara_55` and `rt_shara_56`.

**Seen:** For "Allies for Bruma" Shara went to the Countess of Chorrol and to the Count of Cheydinhal again. Both had promised their soldiers long ago. Only Skingrad and Kvatch are left.

**Causes:**

1. The goal text said "I closed the Oblivion Gate outside of Leyawiin. I should speak to the Count". That had been done. The harness took the entry with the highest stage for the furthest one. In this quest the order is hers, so a higher stage says nothing.
2. Nothing told her who was left.

**Fix, for every quest and every character** (`play/quest_targets.py`): each quest has a list of targets, and each target has conditions in the game's data. The save has what they ask for: the stages that are done and the variables of the quest. From these the harness works out whom the quest points at now, and the goal says so: "It points at these people now, and at nobody else: High Chancellor Ocato, Savlian Matius, Janus Hassildor". It says nothing when it is not sure, or when the quest has moved since the save.

In 23 quests where several targets are each settled by a stage of their own, the journal's newest entry counts, and not the one with the highest stage.

**Checked with real saves:** all 279 quest records of a save of Shara's are read to the last byte. For Mazgra it finds that "Breaking the Siege of Kvatch" waits for Savlian Matius.

**Tests:** `tests/test_play_quest_targets.py`.
