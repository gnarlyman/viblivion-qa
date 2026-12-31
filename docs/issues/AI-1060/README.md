**Class:** AI play issue (memory of what a door said). Not a game bug.

### What happened
`batch1_good_193` (Elara). Agarmir's door says that he is home and it is barred. Elara waited for other hours. At 16:00 and 17:30 the door showed an ordinary Average lock, so he was out, and they had 16 lockpicks. The harness refused the door as `says_the_same` ("nothing has changed since"), five times in all (decisions 104, 108, 111, 117, 120).

### Cause
`told.note` kept the position in `session.turns` where the door was used, and `told.refusal` looked for something done after it. Since the soak runs the list holds only the last 128 records (`TurnRing`). In a longer session that position is always past the end, so nothing ever counted as done since. Any door, shrine or lever that said the same thing twice stayed refused for the rest of the session, unless the things in the bag changed.

### Fix
`told` keeps the record of that use itself. If something was done after it (waiting, a fight, another door or lever), the door may be tried again. If the record is no longer among the kept ones, so much has happened that the door may be tried again too. No other code in play keeps a position in this list.

### Still to see
Elara trying the door again after a wait, in the live career.
