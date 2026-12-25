# AI-435: Finished parts of the main quest were listed as open

**Status: FIXED on 2026-12-24 in code and tests. Live evidence is still to come.**

## Seen

`shara_after_047` went to Martin three times (decisions 130, 154 and 199) to deliver the Mysterium Xarxes. She had given it to him long
before, and it lay on his table. Her goals said "Dagon Shrine: Now to deliver it to Martin at Cloud Ruler Temple", and "Spies: I should
speak to Martin". Both quests were over. They also took two of the four places in her list of quests.

## Cause

A quest counted as finished when its last journal entry was marked as the final one. The parts of the main quest end in a stage without a
journal entry, so their second to last entry stayed open for good.

## Fix

The save has the game's own mark for a completed quest, in the first byte of the quest's record (`TESQuest::SaveGame`). It decides now.
In Shara's save it finds 18 finished quests, where 9 were known before. A finished quest is left out of the goals, the journal pages
and the quest spots, and `consult journal` says that it is over.

`quest_log.SavedJournal.done`. Tests: `tests/test_play_quest_log.py`, `tests/test_play_talk.py`.
