# AI-630: She left without the amulet, because she had "just asked"

**AI Play** · fixed, not yet seen in the game · seen in `rt_shara_21`, decisions 214 to 376

Kud-Ei had two quests for Shara. As long as the guild's errand ran she spoke of nothing else, and Shara asked, waited and slept for ten minutes. The talk that ended the errand was the moment to ask again. Three plans in a row said so. The step was struck off each time: "Kud-Ei has told all they had, just now".

**Cause:** a talk counted as the last word of a person until something new was in the journal. What the talk itself had changed was not counted as new.

**Fix, for everybody:** when a quest ends in a talk, that person may be asked again (`pilot._hear`). A quest that only moves on is no reason, see AI-598.

Later in the same run she did ask once more, and got the amulet at once.

Test: `tests/test_rt_play_life.py` (`test_who_ended_a_quest_with_her_may_have_another`).
