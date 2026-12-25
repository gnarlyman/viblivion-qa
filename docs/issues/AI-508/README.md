# AI-508: a Dwarven Cuirass left behind, too heavy to add to the steel one

**AI Play / Looting** · fixed in `src/vibqa/play/loot.py`, `shed.py`

## What happened

`life_01_048` killed a Marauder in a Dwarven Cuirass (armor 12.5, weight 40). It wore a Steel Cuirass (11.25, weight 35) and had
room for 33. The cuirass counted as too heavy and stayed on the body. In exchange for the worn one it adds only 5.

## Fix

- A heavy piece that beats what she wears in the same place is taken when the difference in weight fits.
- After the search she puts it on. If both together are too much to walk with, the old piece stays there. Else it is kept and
  sold like before.

Tests: `tests/test_play_loot.py`, `tests/test_play_shed.py`.
