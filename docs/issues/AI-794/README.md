# AI-794: Accused the culprit before she trusted her

**Type:** AI Play / Talking. **Status:** fixed by [#74](https://github.com/gnarlyman/viblivion-qa/pull/74), played. Found on 2026-12-27 in `canvas_1`, `canvas_3`, `canvas_4`; `batch1_good_017` (Elara) stalled at the same place on 2026-12-26.

**Seen:** all three clues found, then "Yes, I accuse you of the crime." with Chanel at 68. She confesses at 70. Below that the quest stands at "I need a confession", and there is nothing to report to the Countess.

**Cause:** the rule of AI-791 looks at topics. "Accuse" is open to anybody. Only the answer behind it takes a disposition.

**Rule now, for every character:** when a topic ends in a question of theirs, and one of the answers moves a quest only for whoever they like well enough, they are won over before the topic is raised: free rounds, a Charm, then gold. When nothing more helps, she asks anyway. The answer itself stays a decision.

**In the game data:** Canvas the Castle, and twice in Ushnar's Terror.

**Played:** both ways end with the quest done and its best outcome (stage 100).

- `canvas_5` won Chanel over from 68 in one free round, before the accusation. Confession, report to the Countess, about 3 minutes.
- `canvas_7` began after an accusation that came too early (stage 75). It won her over then, and got the confession, too.
- `canvas_6` ended with an error of ours: two hints for one answer. There is only one now.

**Code:** `dialogue_gates.py` (`Gates.leads`), `talk.py` (`win_first`), `onward.py`. **Tests:** `tests/test_play_liking.py`.
