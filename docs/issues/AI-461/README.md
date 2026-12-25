# AI-461: To the place of a quest that nobody has given

**Status: FIXED on 2026-12-24 in code and tests. Live evidence is still to come.**

## Seen

`life_01_035`, decisions 266 to 287. The model knew of The Desolate Mine as a contract of the Fighters Guild in Cheydinhal and searched for
its title. The search found the mine, and the walk there went on without a question. Inside, the model noticed that it had no contract, and
went back to Cheydinhal to ask Burz gro-Khash.

## Cause

The search takes a title for a place. That the quest had not begun was known, but nobody said so.

## Fix

- A search for the title of a known quest that is not in the log says that nobody has given it yet, where it begins and with whom.
- The walk does not go on by itself in that case. The place can still be searched for by its own name.
- A quest that began after the last save counts as begun.

`talk.not_given`, `talk.leads`, `onward.asked`. Test: `tests/test_play_talk.py`.
