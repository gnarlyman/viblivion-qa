# AI-769: A career stopped because a notice was on the screen when a session began

**Type:** AI Play / Career. **Status:** fixed in code and tests. PR [#70](https://github.com/gnarlyman/viblivion-qa/pull/70). Found on 2026-12-26 in `batch1_neutral`.

**Seen:** Veyra delivered the Amulet in `batch1_neutral_002`. The next session did not start, three times in a row, and the career ended: "New Game continuation did not start in the parent save's cell".

**Cause:** Every session of a new character has to prove that it began in the world of the save before it. The proof accepted only a first look without a menu. `batch1_neutral_002` began with a DLC notice (menu 1011) already open. The place was right, and the session played on, but every save made in it was refused afterwards.

**Fix, for every character:** A notice over the world counts as the world, when the place is the one of the save. The title screen, any other menu and another place are still refused (`checkpoints._clean_start`).

**Note on the test run:** the three characters of `batch1` play on frozen code. This check is the only change made to it. It decides which saves may be loaded and has no part in how a character plays.

**Tests:** `tests/test_play_checkpoint_lineage.py`. The real save `batch1_neutral_002_t00358` is accepted now.
