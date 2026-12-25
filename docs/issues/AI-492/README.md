# AI-492: The arch in the well at Cheydinhal

**Status: FIXED on 2026-12-24, seen live.**

## Seen

The arch ends just above where one comes in, 440 deep, and the path from there to the ladder rises to 418. `onward_try_046` met the edge at
420 four times, out of breath. This was the live check of [AI-381](../AI-381/README.md), which it failed.

## Fix

Blocked under water, she tries the same leg a little deeper, and then a little higher.

Live: `onward_try_047` went down the well, took the ring and came out (decisions 1 to 37). The replay `well_lab_2` had shown the same.

`skills.py` (`SINKS`). Tests: `tests/test_play_swim.py`.
