**Classification:** AI Play issue. Not a game bug.

## What happened
Veyrala (`vanilla_new_evil_126`, steps 24 to 33) chose "repair" ten times in a row: "something she wears is at 33%, no hammer is left, Shrouded Armor in her pack is better". Each time the pack opened and closed with nothing changed, and the answer said the armor was put on. The session stalled, and `vanilla_new_evil_127` began with the same.

## Cause
The worn Shrouded Armor had 145.9 health, the three in the pack 0. The save keeps copies that are alike in one entry with their number (extra data 0x2A). `probe_saves.spare_health` compared the number of pieces (4) with the number of entries (2) and took the rest for whole ones. Each "put on" led to a quicksave, and each quicksave brought the wrong answer back.

`probe_saves.broken_gear` had the same gap: three broken copies in one entry did not count as broken.

## Fix
Both count the pieces that an entry stands for. Read again with the fix, the save `vanilla_new_evil_126_t02162` gives 0 for the spare copies.

## Open
`wear` reports a piece as put on although it did not click anything, when the piece was worn already.

Merged as . Checked on the real save: the spare copies of vanilla_new_evil_126_t02162 read 0 instead of whole. Session 127 got out of the loop by itself with the old code. Not seen in a live career yet.

Correction: the note above is wrong, nothing is merged yet. The merge was held back because two tests failed under load (both pass alone). The suite is running again.

Now merged as #600, after a clean suite (9,319 passed, 2 known worktree-only failures). The caches of all six careers were carried over. Not seen in a live career yet.

Session 128 began before the merge, looped the same way (11 times) and stalled. **Verified live** in vanilla_new_evil_129, the first session with #600: worn Shrouded Armor 0, three spare ones 0 in one entry (the old code reads 'whole', the new one 0), no hammers. Eleven steps and two saves without a single 'repair'.
