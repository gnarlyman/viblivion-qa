**Classification:** Harness / QA Issue (`H-*`). Not a game bug: the saves are right, our reader cut them off.

## Observed
- `batch1_knight_228` / `229` (Urzara): about 250 decisions at Eridor for "Information at a Price" (incidents #661, #671). The brake for a quest that does not move (`quests/visits.py`, 160 decisions) never counted it: the quest was not in the current journal.
- The player's log read as 1,061 lines in every save since `batch1_knight_226` (turn ~18,700), though three more quests were begun.
- `batch1_good` (Elara): 798 lines in every save since `batch1_good_204`, 20 sessions ago.

## Root cause
`compare/ess_diff.py` `_parse_player_achr_tail` finds the log by searching backwards for a count that fits the number of lines behind it. The two bytes (stage, item) of an old line can read as exactly that number: stage 37, item 4 = 1061. The lines are stored newest first, so from then on every newer line is cut off, for good. What stands before the log is read from the wrong place as well: active quest, "ready to level up", skill advances.

## Effects
- Quests begun later are missing from the journal when their stage has two possible entries.
- No rest for a quest that does not move, no quest variables, wrong "ready to level up" between saves, wrong active quest.

## Fix
The list of topics stands right before the log. Of several counts that fit, the one with that list in front of it is the true one. Checked: 71 saves of all careers read the same as before, except those of the two characters after the break. The history cache is carried over for the four others; Elara's is read again from 204 on, Urzara's from 226 on.
