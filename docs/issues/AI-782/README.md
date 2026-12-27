# AI-782: Started again in the middle of a lost fight

**Type:** AI Play / Careers. **Status:** fixed in code and tests. Found on 2026-12-26 in `batch1_neutral_012`.

**Seen:** Veyra died in Fort Blueblood. The career went on from her newest save. That was made during the flight, on going through a door, with 38 of 111 health and the pack behind her. She lived 51 seconds.

**Cause:** a save on entering a new area is made even with enemies on her heels, so that a long way is not lost. After a death the newest save is always the first choice.

**Fix, for every character:** a save now notes whether she was being hunted, and with how much of her health. After a death, one with less than 60% is taken only when there is no other (`career._after_loss`). Older saves have no such note and count as before.

**Tests:** `tests/test_play_career.py`.
