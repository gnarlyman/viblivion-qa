# AI-482: "no_mortar" with a mortar in the pack

**Status: FIXED on 2026-12-24 in code and tests. Live evidence is still to come.**

## Seen

`life_01_038` was told so at decisions 196, 210 and 216. It travelled from Anvil to Chorrol to fetch another one, and in the end opened the
menu by hand. `shara_after_060` heard it five times in Sancre Tor (decisions 237, 252, 266, 287 and 300), with three Bergamot Seeds and
Ectoplasm to brew. `life_01_025` once (decision 35).

## Cause

The inventory opens where it was left: on the Alchemy tab and scrolled down past the mortar. The search only went further down.

## Fix

It looks down, then up. `brew` only starts with a mortar in the pack, so a menu that does not open is now called `mortar_not_opened`, with
the advice to brew again.

`chores.py` (`_Brew.open`). Tests: `tests/test_play_chores.py`.
