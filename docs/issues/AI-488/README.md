# AI-488: A body that came apart

**Status: FIXED on 2026-12-24 in code and tests, seen in a replay.**

## Seen

Warden Kastav's skeleton lay strewn on both sides of a boulder. `shara_after_061` aimed at the middle of it nine times, and that was the
boulder. It has the key to the door she needed.

## Fix

A body whose outline is far wider than anybody is long counts as strewn. She then looks over the floor around the two centres in rings,
slowly enough to catch an arm bone, until one of the pieces is under the crosshair. A body she names is searched however far away it is.

## Replay

`kastav_lab_1`, from `shara_after_061_t05987`: the key taken in 46 steps, and the door 000B1301 opened with it.

`skills.py` (`strewn`, `rummage`), `loot.py`. Tests: `tests/test_play_strewn.py`.
