# AI-489: "You cannot change weapons while attacking."

**Status: FIXED on 2026-12-24 in code and tests. Live evidence is still to come.**

## Seen

`shara_after_060` opened her inventory three times during a blow (decisions 303 and 309), and went on at a ghost with the katana, which it
does not feel.

## Fix

The change of weapon waits until the blow is over, two seconds at most. `loot.py` (`finish_blow`), `immunity.py`. Tests:
`tests/test_play_immunity.py`.
