# AI-613: A talk that went on by her answers did not count as a talk

**AI Play** · fixed · seen in `rt_shara_16`, 2,967 to 2,987 s

Shara told Mazoga that the Count had sent her and promised to fetch Weebam-Na. The plan still had "travel Mazoga" and "ask Mazoga" open, and hid "travel Weebam-Na" behind them. She went off to another quest.

**Cause:** only a talk that ended by itself was remembered. One that stopped at a question, and went on with her answers, was not.

**Fix:** such a talk counts when she took her leave or when it brought news to the journal. An answer that ends the talk with nothing gained does not count, so she asks again.

Test: `tests/test_rt_play_life.py` (`test_a_talk_that_went_on_by_her_answers_counts_as_a_talk`).
