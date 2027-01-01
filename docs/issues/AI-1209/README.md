# Reading several different letters in a row counts as the same step and ends the session

**Domain:** AI play (`progress.py`, the "same action and result" rule). Seen in `vanilla_new_good_060` t496-503, 2027-01-01 11:09 MST.

## What happened

Brienne bought eight deeds for Battlehorn Castle from Nilphas Omellian and read them one after the other (`wear` with six different items). The session ended as "stalled": "Same action and result 4 times in this area", and a fifth time at t503. A stall ends the game process, so this costs a restart of a healthy game.

## Cause

`Progress` compares the steps by `key(row)` (about line 949): type, ref, dir, query, topic, page, key, option, outcome and so on. The `item` of `wear`, `buy`, `cast` and `drop` is not in it.

## Fix (not done)

Add `a.get("item")` to `key`. `progress.py` is one of the files in `checkpoints._CHECKED_BY`: a change makes the big careers read all of their history again (18-27 min each) unless `tools/carry_history_cache.py` runs right before the merge. So: together with the next change to one of those files.
