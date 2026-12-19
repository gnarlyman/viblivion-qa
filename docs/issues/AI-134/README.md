# AI-134 · Repeated greetings and missing earlier interviews

_Formerly H-328._

**Harness / QA Runner · fixed locally** in `progress.py`, `quest_log.py`, `session.py`, the clean driver and searchable job reference.

In `L5_terra_44`, Guilbert kept telling the character he was going to see his brother. Repeated activation interrupted him. Replaying the recorded actions now yields a first advisory at decision 149, turn 1009, and again at 159, 161, 169, 171 and 180. Three matching physical conversations must have closed with a single reply and no selectable dialogue in the last 24 decisions. The speaker must still be present, alive and friendly. This does not force an action, stall or recovery.

`consult journal` with query `history <exact quest title>` retrieves at most three verified saved entries per page. Each ordinal and stage must match and newer pending notices suppress stale text. At `_45_t00852` the Canvas history includes Laythe's report about Orgnolf, the interview instructions and the original assignment. Ordinary title lookup returns only Laythe's report. The separate [Chorrol quest reference](https://www.supercheats.com/guides/the-elder-scrolls-iv-oblivion/chorrol-quests) informs the optional reunion and investigation passages. The game and its journal remain the sources for what the character actually did.

`tests/test_play_repeat_greetings.py` covers changed speakers, replies, live actors, actual choices, quest and scene changes, expiry and physical delivery. `tests/test_play_quest_log.py` covers history, absent or ambiguous records, pages and stale saves. `tests/test_play_outings.py` checks the reference lookups.

The [decision 149 frame](reply.png) confirms the reply. Stopped the old pilot at 329 decisions. Its last save still asked the character to meet the brothers. On the separate `_46_t01330` branch the saved journal records Guilbert's thanks. That pilot predates this advisory and provides an example of the expected outcome only.
