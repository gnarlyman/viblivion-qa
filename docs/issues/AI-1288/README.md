# AI-1288 — "Persuasion" is opened again after it is used up

**Domain:** AI play. **Seen:** `batch1_good_236` steps 179–190 (raw #783), Cindanwe in Fellmoor.

The topic "Notebook" needs disposition 70. Free rounds were at their end ("Disposition Maxed"), the Charm had lifted it to 65, and no bribe was offered. The persuasion screen then has only "Done". Back in the dialogue the decision model chose "Persuasion" again, three times, and "Done" each time.

**How often:** 9 such dead ends in the last 40 sessions, opened again 5 times (4 of them here). About 50 frames each.

**Idea:** once the screen offers nothing but "Done", the dialogue does not offer "Persuasion" for this person until a Charm was cast or their disposition changed (owner `dialogue_gates`, which marks the rows of the menu).

**Beside it:** the other way of "Everything In Its Place" leads through the locked house, and a good character does not break in there ("To open this lock is a crime"). Three walks to the door and two casts at it ended that way. The quest should rest (`compass`).
