# AI-137 · A quest completion could erase the next job directions

_Formerly H-331._

**Harness / QA Runner · fixed locally** in `progress.py`, `session.py` and `walkthrough.py`. Build 135, `L5_terra_47`. At decision 26 [Vilena named Azzan in Anvil and Burz in Cheydinhal](handoff.png). The save `_47_t00301` (`5574b8c2c5df`) confirms the guild membership and both directions. A lookup for “Fighters Guild contract” at decision 29 returned Unfinished Business, a later assignment. The pilot tried Modryn and Vilena again and ultimately started Canvas the Castle.

Preserve an actual topic reply on a completion notice separately from outstanding work. An uncorroborated notice still clears earlier advice. On broad searches require every query term in the recent reply and at least two distinctive additional terms in a candidate paragraph. A simple plural is accepted. Explicit chapter names, adjacent topics and page requests retain priority. Completions cannot automatically advance a chapter.

`L5_terra_49` resumed `_47_t00301`. The model saw the witnessed reply with completed set, asked for “Fighters Guild contracts” at decision 1, compared jobs and checked supplies. After considering Anvil it traveled to Cheydinhal. `_49_t00301` confirms a new mine contract from Burz. This tests the combined changes with [AI-139](../AI-139/README.md). `tests/test_play_jobs.py` and `test_play_new_game.py` check retrieval, unrelated replies, fading, missing speech and completion.
