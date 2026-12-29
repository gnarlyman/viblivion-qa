# {ID}: A journal of more than 511 lines read as no journal at all

**Domain:** Harness (save reader), all characters

## What was wrong
`_parse_player_achr_tail` tried journal lengths up to 511. `batch1_neutral_118` had 509 lines at t13397 and 513 at t14308. From there on the whole tail of the player's record failed to read: journal, finished quests, active quest, skills and level-up counts. Veyra was played without them to the end of session 118 and in session 119. Elara stood at 510.

## Fix
The length is now limited only by the record itself, as in the save format (a 16-bit count). The saves that failed read again: 513 and 520 lines, in 1 ms.

## Test
`test_a_long_journal_is_read_to_its_last_line`: a real save, lengthened to 511, 512 and 2,000 lines.
