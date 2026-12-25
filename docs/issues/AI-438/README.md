# AI-438: The journal shows an old step when an early entry comes late

**Status: FIXED on 2026-12-24, seen live.**

## Seen

`onward_try_037`, decisions 84 to 160, Canvas the Castle. She had reached stage 60: "I now have enough clues to make an accusation." Then the
Countess answered one more question, and that wrote the entry of stage 18. From then on every look into the journal gave her only stage 18,
"the only people who were unaccounted for", and she went back and forth between Chanel and Orgnolf for 60 decisions. `life_01_034` did the
same after decision 248, and gave the quest up at 294.

## Cause

The harness took the newest entry for the state of the quest.

## Fix

When the newest entry belongs to an earlier part than one she already has, the journal gives the furthest entry too and says which is which.
This applies to `consult`, to the list of open quests and to the advice on what to do next. Of the quests in three real saves only this one
is affected.

Live: `life_01_035`, decision 1. She read that the investigation was ready for an accusation, and went to Chanel.

`quest_log.further_on`, `quest_log._further`, `talk.open_quests`, `agenda._journal`. Test: `tests/test_play_quest_log.py`.
