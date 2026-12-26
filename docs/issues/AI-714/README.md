# AI-714: She came for the Count's soldiers and never asked for them

**AI Play / Quests** · fixed in code and tests · found on 2026-12-26 in `rt_shara_53`

Shara closed the Oblivion gate at Leyawiin, which is what Count Caro wanted before he sends soldiers to Bruma. She went to him, answered a question about another quest and said goodbye. Her plan sent her back to "choose Aid for Bruma". The same thing happened again. That was about 90 seconds and two plans for nothing.

**Causes:**
- A topic she has heard is asked again once a quest has moved on (AI-663). The notice about the closed gate came up while the game was saving. The harness does not read notices then, so for it no quest had moved.
- The plan named the topic, but `ask` did not see what the plan said.
- He asks about the Orc each time. That question ended her asking, and nothing took it up again.

**Fix**, for every character and every driver:
- Each save is compared with the one before. A quest that is further on there counts as moved, notice or not.
- A topic named in the reason for the step is asked first, heard before or not.
- When a question of theirs has been answered, she goes on asking, unless what is left ends in that question again.

Tests: `tests/test_play_quest_log.py`, `tests/test_play_talk.py`.

Open: not yet seen in a new game run.
