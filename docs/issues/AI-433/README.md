# AI-433: She looked for a door that does not exist

**Status: FIXED on 2026-12-24, seen live.**

## Seen

`shara_after_047`, decisions 123 to 172, Two Sides of the Coin. Jorundr sits in the dungeon of Castle Bruma. The planner sent her to a door
in the castle yard (`0003627A`). She stood below it, looked up and down and to both sides, came back twice from other towns, and gave up.

## Cause

It is a `PrisonMarker`, the spot where the game puts a prisoner after their time. In the data it is a door that leads into the jail. In the
game nothing is there. The real way leads through the great hall. The game has 28 of these markers, at the jail of nearly every town.

## Fix

Markers of this kind are left out of the world index, of the door names and of what she sees around her. Every jail still has its real door.

Live: `shara_after_048`, decisions 25 to 38. She found Jorundr by way of the Great Hall and the barracks.

`esm_names.PRISON_MARKER`, `world._index`, `protocol.nearby_raw`. Test: `tests/test_play_world.py`.
