# AI-797: No potion could be brewed with 56 kinds of ingredients in the pack

**Type:** AI Play / Harness (QA shim). **Status:** fixed by [#74](https://github.com/gnarlyman/viblivion-qa/pull/74), played. Found on 2026-12-27 in `batch1_knight_020` and `_021`.

**Seen:** `brew` ended with `mixture_failed` for Apple + Corn, time after time, with 11 and 9 of them in the pack.

**Cause:** the shim passes on at most 160 parts of a menu and reads a list from its end. A row of the ingredient list has four parts. With 56 rows the first 17 were on the screen and not in the view, Apple and Corn among them. In 60 recent sessions this list was cut off in 248 of 735 readings. No other menu was: the largest had 138.

**Fix, for every character:**
- The shim passes on up to 640 parts. New build in `E:\ViblivionQA\shims\play_lists`. The default proxy is not replaced yet.
- A pair that would not go into the mortar is left out until she has more or less of it. The next brew takes another one.

**Played:** `brew_lab_1` and `_2` (from Urzara's saves): Apple + Corn first (9 potions), 40 potions in one step.

**Code:** `tools/vib_shim/vib_sdl2_shim.cpp` (`kMenuTilesOut`), `chores.py` (`recipes`, `brew`). **Tests:** `tests/test_play_chores.py`.
