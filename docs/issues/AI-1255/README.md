# A quest that moved on is called complete when its new entry is not known yet

**AI Play Issue, minor.** Raw incident #448 (`vanilla_new_good_066`, step 357).

## What happened
Mirisa told Brienne of two ways to end the goblin war, and "Goblin Trouble" went from stage 10 to 20. The three open
steps of the plan were dropped with the note that the quest is complete. The planner saw that the guide still
sends her for the Totem Head, reported it and planned the right steps. Nothing was lost.

## Cause
1. Stage 20 has two entries, and the game picks one by a condition that we do not read. Until a page with the text or
   the next save is read, `quest_log.Updates.entry` gives nothing, on purpose ("never guess a conditional variant").
   `quest_log.current` then leaves the open quest out.
2. `RtPilot._plan_quest_moved` takes "not in `current`" for "complete" (two places, since #440).

## How often
202 of 2,066 stages with text in the main file have several texts. In the last full session of each of the six careers
no quest reached one (0 of 94 quest moves).

## Proposed fix
- `pilot._plan_quest_moved`: say "complete" only for a quest in `quest_log.over(session)`, else "moved on".
- Optional, `quest_log.current`: keep an open quest whose entry is not known in the list, marked as such, so that the
  focus on it is not lost until the next save.
