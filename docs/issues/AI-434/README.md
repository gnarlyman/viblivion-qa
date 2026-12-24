# AI-434: The painting behind the crates, again

**Status: FIXED on 2026-12-24, seen live.**

## Seen

`onward_try_036`, Canvas the Castle. The Unusual Painting (`000348E0`) in the West Tower is the last clue. It hangs behind stacked crates.
She came for it four times, at decisions 275, 303, 326 and 377, and spent some 25 decisions on looking around the crates.

## Cause

`go_to` knows how to look at a thing from its other side (AI-379), and the planner finds the spot, 172 units behind the painting. But
that only came after a look from the usual distance. Here the crates stopped her 185 units away, and the look from there was the last.

## Fix

A look from where something holds her off is now followed by one from the other side as well.

Live: `onward_try_037`, decisions 77 to 83. She looked at the Unusual Painting from the other side of the crates and got the last clue.

`skills.go_to`. Test: `tests/test_play_walk_world.py`, which fails without the change.
