# AI-699: No floor on the map where shallow lava lies

**AI Play / Navigation** · fixed in code and tests · found on 2026-12-26 in `rt_shara_49`

Shara fell into the pit of the Anguish Keep again. With the floors of [AI-698](../AI-698/README.md) on the map, every walk out of it still got stuck, and the session ended as stalled.

**Cause:** in the planes of Oblivion water counts as lava. The map left out every floor below its surface. The pit is 69 units deep. There she wades: her feet are on the ground, and she loses no health.

**Measured:** of 8,400 recorded moments in water less than 90 units deep she swam in 61. At 100 units and more she swam in all 4,150. The game burns only somebody whose head is under, from 104 units.

**Fix**, for every character:

- Floors down to 85 units below the surface are on the map.
- "She is in lava: get out" counts from the same depth, also for enemies and for things that fell in.
- Somebody who wades may use the ways round and over solid things. Before, only somebody dry could.

**Corrected:** the way out of the pit that the search found after this led through a rail, and did not work in the game. Nobody gets out of this pit. See [AI-703](../AI-703/README.md) for the falls and [AI-704](../AI-704/README.md) for closed pits.

Tests: `tests/test_play_lava.py`, `tests/test_play_solid.py`.
