# AI-398: "No mortar" beside an enemy

**Status: FIXED on 2026-12-24 in tests.** Not yet seen live.

`onward_try_019` called `brew` with a scamp near. The game said "You cannot create potions when enemies are nearby.", and `brew`
reported `no_mortar`. She took the map to Chorrol to look for a mortar, with hers in the pack.

`brew` now reports `hostile_near`, and says that the game allows no brewing while an enemy is near.
