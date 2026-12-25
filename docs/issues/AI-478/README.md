# AI-478: The quest list in the goal does not say the next step

**Status: FIXED on 2026-12-24 in code and tests. Live evidence is still to come.**

## Seen

Six sessions of the three characters (life_01_036/037, shara_after_058/059, onward_try_041/043) have 1,259 decisions, 723 of them asked of
the model. 44 of those opened the journal and 18 the pack. "Blood of the Daedra" was read nine times and said the same 86 characters each
time. `life_01_037` read "Join the Mages Guild" five times (decisions 10, 19, 34, 46, 60). `shara_after_060` asked for her pack at decisions
38 and 39 again, for things the entry names.

## Cause

The goal lists four quests. Each had its price, its risk or the first 160 characters of its entry, never all of them. The text ended with
the advice to open the journal for the next step.

## Fix

The first four quests carry the whole current entry, what of it is in the pack and what is not, the price and the risk. The others are
named, with their price. "Join the Mages Guild" also says which recommendations she has and which are left, read from the finished quests.

`tracker.py` (`_told`, `_halls`), `talk.py` (`open_quests`). Tests: `tests/test_play_talk.py`.
